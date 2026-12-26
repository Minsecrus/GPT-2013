"""RimeGrad :: the bridge to the C kernels.

Builds build/rimegrad_c.dll from csrc/ with gcc the first time it is needed
(or whenever the sources are newer), loads it with ctypes and declares every
signature. The rest of the package talks to the library only through the
helpers at the bottom.
"""

import ctypes
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "csrc")
OUT = os.path.join(ROOT, "build")
DLL = os.path.join(OUT, "rimegrad_c.dll" if os.name == "nt" else "librimegrad_c.so")

LL = ctypes.c_longlong
U64 = ctypes.c_uint64
I32 = ctypes.c_int
F64 = ctypes.c_double
PF = ctypes.POINTER(ctypes.c_float)
PD = ctypes.POINTER(ctypes.c_double)
PLL = ctypes.POINTER(LL)

CTYPE = {"f32": ctypes.c_float, "f64": ctypes.c_double}
ITEMSIZE = {"f32": 4, "f64": 8}
_PTR = {"f32": PF, "f64": PD}

_lib = None


def _sources():
    return [os.path.join(SRC, f) for f in sorted(os.listdir(SRC))]


def _needs_build():
    if not os.path.exists(DLL):
        return True
    t = os.path.getmtime(DLL)
    return any(os.path.getmtime(s) > t for s in _sources())


def build():
    os.makedirs(OUT, exist_ok=True)
    cc = os.environ.get("RIMEGRAD_CC", "gcc")
    cmd = [cc, "-O2", "-shared", "-static-libgcc", os.path.join(SRC, "kernels.c"), "-o", DLL]
    if os.name != "nt":
        cmd[1:1] = ["-fPIC"]
        cmd.append("-lm")
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode != 0:
        raise RuntimeError("building the RimeGrad C kernels failed:\n" + r.stdout)


def _declare(lib):
    def sig(name, argtypes):
        fn = getattr(lib, name)
        fn.argtypes = argtypes
        fn.restype = None

    for sfx, P in (("_f32", PF), ("_f64", PD)):
        sig("rg_fill_randn" + sfx, [P, LL, U64])
        sig("rg_fill_uniform" + sfx, [P, LL, U64, F64, F64])
        sig("rg_ew_binary" + sfx, [I32, LL, PLL, P, P, PLL, P, PLL])
        sig("rg_ew_unary" + sfx, [I32, LL, P, P])
        sig("rg_reduce_sum" + sfx, [LL, PLL, P, PLL, P, PLL])
        sig("rg_strided_copy" + sfx, [LL, PLL, P, P, PLL])
        sig("rg_gemm" + sfx, [I32, I32, LL, LL, LL, F64, P, LL, P, LL, F64, P, LL])
        sig("rg_conv2d_fwd" + sfx, [LL] * 11 + [P, P, P, P])
        sig("rg_conv2d_bwd_x" + sfx, [LL] * 11 + [P, P, P])
        sig("rg_conv2d_bwd_wb" + sfx, [LL] * 11 + [P, P, P, P])
        sig("rg_softmax_rows" + sfx, [LL, LL, P, P])
        sig("rg_logsoftmax_rows" + sfx, [LL, LL, P, P])
        sig("rg_softmax_xent_fwd" + sfx, [LL, LL, P, P, P, P, P])
        sig("rg_softmax_xent_bwd" + sfx, [LL, LL, P, P, P, F64, P])
        sig("rg_attn_fwd" + sfx, [LL, LL, LL, LL, P, P, P, P, F64])
        sig("rg_sgd_step" + sfx, [LL, P, P, P, F64, F64, F64])
        sig("rg_adam_step" + sfx, [LL, P, P, P, P, F64, F64, F64, F64, LL, F64])
    sig("rg_cast_f32_f64", [LL, PF, PD])
    sig("rg_cast_f64_f32", [LL, PD, PF])


def lib():
    global _lib
    if _lib is None:
        if _needs_build():
            build()
        _lib = ctypes.CDLL(DLL)
        _declare(_lib)
    return _lib


def fn(name, dtype):
    """The kernel `name` for `dtype` ('f32' or 'f64')."""
    return getattr(lib(), "rg_" + name + "_" + dtype)


def alloc(dtype, n):
    """A zero-initialised buffer of n elements."""
    return (CTYPE[dtype] * max(n, 1))()


def ptr(buf, dtype, off=0):
    """A typed pointer `off` elements into `buf`."""
    return ctypes.cast(ctypes.addressof(buf) + off * ITEMSIZE[dtype], _PTR[dtype])


def ll_array(seq):
    seq = list(seq)
    return (LL * max(len(seq), 1))(*seq)
