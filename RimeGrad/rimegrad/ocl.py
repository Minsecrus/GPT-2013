"""RimeGrad :: an OpenCL device backend.

A deliberate deviation from the story. Chapter 24's RimeGrad wraps CUDA and
cuBLAS; this machine has no NVIDIA GPU, so the CUDA backend would be code
that was never once executed - worthless here. What this module proves
instead is the layering the story describes: the tensor library on top, a
device backend underneath, verified against the CPU kernels. It drives
whatever OpenCL device the machine offers (an Intel Arc, here).

Kept intentionally small: matmul only, float32, blocking transfers.

    from rimegrad import ocl
    if ocl.available():
        dev = ocl.Device()
        c = dev.matmul(a, b)        # a, b: 2-d float32 Tensors
"""

import ctypes
import ctypes.util
import os

from .tensor import Tensor

CL_DEVICE_TYPE_GPU = 1 << 2
CL_DEVICE_TYPE_ALL = 0xFFFFFFFF
CL_DEVICE_NAME = 0x102B
CL_MEM_READ_ONLY = 1 << 2
CL_MEM_WRITE_ONLY = 1 << 1
CL_MEM_COPY_HOST_PTR = 1 << 5
CL_PROGRAM_BUILD_LOG = 0x1183

_KERNELS = b"""
__kernel void matmul(const int M, const int N, const int K,
                     __global const float *A, __global const float *B,
                     __global float *C)
{
    int j = get_global_id(0), i = get_global_id(1);
    if (i < M && j < N) {
        float acc = 0.0f;
        for (int k = 0; k < K; ++k)
            acc += A[i * K + k] * B[k * N + j];
        C[i * N + j] = acc;
    }
}
"""


class OpenCLUnavailable(RuntimeError):
    pass


def _load():
    try:
        if os.name == "nt":
            return ctypes.CDLL("OpenCL.dll")
        name = ctypes.util.find_library("OpenCL")
        return ctypes.CDLL(name or "libOpenCL.so.1")
    except OSError:
        return None


def available():
    cl = _load()
    if cl is None:
        return False
    n = ctypes.c_uint(0)
    return cl.clGetPlatformIDs(0, None, ctypes.byref(n)) == 0 and n.value > 0


def _ck(code, what):
    if code != 0:
        raise OpenCLUnavailable("%s failed with CL error %d" % (what, code))


class Device:
    def __init__(self):
        cl = _load()
        if cl is None:
            raise OpenCLUnavailable("no OpenCL runtime")
        self.cl = cl
        for fn in ("clCreateContext", "clCreateCommandQueueWithProperties",
                   "clCreateCommandQueue", "clCreateProgramWithSource",
                   "clCreateKernel", "clCreateBuffer"):
            if hasattr(cl, fn):
                getattr(cl, fn).restype = ctypes.c_void_p

        nplat = ctypes.c_uint(0)
        _ck(cl.clGetPlatformIDs(0, None, ctypes.byref(nplat)), "clGetPlatformIDs")
        if not nplat.value:
            raise OpenCLUnavailable("no OpenCL platforms")
        plats = (ctypes.c_void_p * nplat.value)()
        _ck(cl.clGetPlatformIDs(nplat, plats, None), "clGetPlatformIDs")

        self.dev = None
        for want in (CL_DEVICE_TYPE_GPU, CL_DEVICE_TYPE_ALL):
            for p in plats:
                dev = ctypes.c_void_p()
                cnt = ctypes.c_uint(0)
                if cl.clGetDeviceIDs(ctypes.c_void_p(p), ctypes.c_ulonglong(want), 1,
                                     ctypes.byref(dev), ctypes.byref(cnt)) == 0 and cnt.value:
                    self.dev = dev
                    break
            if self.dev is not None:
                break
        if self.dev is None:
            raise OpenCLUnavailable("no OpenCL devices")

        buf = ctypes.create_string_buffer(256)
        sz = ctypes.c_size_t(0)
        cl.clGetDeviceInfo(self.dev, CL_DEVICE_NAME, 256, buf, ctypes.byref(sz))
        self.name = buf.value.decode(errors="replace")

        err = ctypes.c_int(0)
        self.ctx = ctypes.c_void_p(cl.clCreateContext(None, 1, ctypes.byref(self.dev),
                                                      None, None, ctypes.byref(err)))
        _ck(err.value, "clCreateContext")
        if hasattr(cl, "clCreateCommandQueueWithProperties"):
            self.queue = ctypes.c_void_p(cl.clCreateCommandQueueWithProperties(
                self.ctx, self.dev, None, ctypes.byref(err)))
        else:
            self.queue = ctypes.c_void_p(cl.clCreateCommandQueue(
                self.ctx, self.dev, ctypes.c_ulonglong(0), ctypes.byref(err)))
        _ck(err.value, "command queue")

        src = ctypes.c_char_p(_KERNELS)
        self.prog = ctypes.c_void_p(cl.clCreateProgramWithSource(
            self.ctx, 1, ctypes.byref(src), None, ctypes.byref(err)))
        _ck(err.value, "clCreateProgramWithSource")
        if cl.clBuildProgram(self.prog, 1, ctypes.byref(self.dev), b"", None, None) != 0:
            log = ctypes.create_string_buffer(1 << 16)
            cl.clGetProgramBuildInfo(self.prog, self.dev, CL_PROGRAM_BUILD_LOG,
                                     len(log), log, None)
            raise OpenCLUnavailable("kernel build failed:\n" + log.value.decode(errors="replace"))
        self.k_matmul = ctypes.c_void_p(cl.clCreateKernel(self.prog, b"matmul",
                                                          ctypes.byref(err)))
        _ck(err.value, "clCreateKernel")

    def matmul(self, a, b):
        """C = A @ B for 2-d float32 tensors, computed on the device."""
        if a.dtype != "f32" or b.dtype != "f32" or a.ndim != 2 or b.ndim != 2:
            raise TypeError("ocl.matmul wants 2-d float32 tensors")
        M, K = a.shape
        K2, N = b.shape
        if K != K2:
            raise ValueError("inner dims differ: %r vs %r" % (a.shape, b.shape))
        cl = self.cl
        err = ctypes.c_int(0)

        def inbuf(t):
            m = ctypes.c_void_p(cl.clCreateBuffer(
                self.ctx, ctypes.c_ulonglong(CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR),
                ctypes.c_size_t(t.numel * 4), t._buf, ctypes.byref(err)))
            _ck(err.value, "clCreateBuffer")
            return m

        out = Tensor((M, N), "f32")
        ma, mb = inbuf(a), inbuf(b)
        mc = ctypes.c_void_p(cl.clCreateBuffer(
            self.ctx, ctypes.c_ulonglong(CL_MEM_WRITE_ONLY),
            ctypes.c_size_t(out.numel * 4), None, ctypes.byref(err)))
        _ck(err.value, "clCreateBuffer out")

        for idx, val in enumerate((ctypes.c_int(M), ctypes.c_int(N), ctypes.c_int(K))):
            _ck(cl.clSetKernelArg(self.k_matmul, idx, ctypes.sizeof(val), ctypes.byref(val)),
                "clSetKernelArg")
        for idx, mem in ((3, ma), (4, mb), (5, mc)):
            _ck(cl.clSetKernelArg(self.k_matmul, idx, ctypes.sizeof(mem), ctypes.byref(mem)),
                "clSetKernelArg")

        rnd = lambda v: (v + 15) // 16 * 16
        gsz = (ctypes.c_size_t * 2)(rnd(N), rnd(M))
        _ck(cl.clEnqueueNDRangeKernel(self.queue, self.k_matmul, 2, None, gsz, None,
                                      0, None, None), "clEnqueueNDRangeKernel")
        _ck(cl.clEnqueueReadBuffer(self.queue, mc, 1, 0,
                                   ctypes.c_size_t(out.numel * 4), out._buf,
                                   0, None, None), "clEnqueueReadBuffer")
        for m in (ma, mb, mc):
            cl.clReleaseMemObject(m)
        return out

    def close(self):
        cl = self.cl
        cl.clReleaseKernel(self.k_matmul)
        cl.clReleaseProgram(self.prog)
        cl.clReleaseCommandQueue(self.queue)
        cl.clReleaseContext(self.ctx)
