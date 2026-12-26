"""RimeGrad :: lossless weight interchange with PyTorch (chapter 34's bridge).

A PyTorch checkpoint is a zip archive: a pickle (data.pkl) describing the
tensors, and one raw little-endian blob per storage. Both halves are plain
formats, so this module reads and writes them without PyTorch installed:
the pickle is produced by the standard library against stand-in classes
that carry the right module paths ("torch.FloatStorage",
"torch._utils._rebuild_tensor_v2"), and parsed by an Unpickler that maps
those names back. If the real torch is importable its own classes are used
instead, so the files stay bit-identical either way.

    interop.save_pt(model.state_dict(), "model.pt")   # torch.load() opens it
    sd = interop.load_pt("model.pt")                  # torch.save()d files open here
"""

import ctypes
import pickle
import sys
import types
import zipfile
from collections import OrderedDict

from . import _cnative as C
from .tensor import Tensor, _contig_strides

_ROOT = "archive"
_STORAGE_DTYPE = {"FloatStorage": "f32", "DoubleStorage": "f64"}
_DTYPE_STORAGE = {v: k for k, v in _STORAGE_DTYPE.items()}


def _torch_names():
    """(rebuild_fn, {dtype: storage_class}, fakes_to_register)."""
    try:
        import torch
        return (torch._utils._rebuild_tensor_v2,
                {"f32": torch.FloatStorage, "f64": torch.DoubleStorage}, {})
    except ImportError:
        pass
    tmod = types.ModuleType("torch")
    umod = types.ModuleType("torch._utils")

    def _rebuild_tensor_v2(*a, **k):
        raise RuntimeError("stand-in, never called")

    _rebuild_tensor_v2.__module__ = "torch._utils"
    _rebuild_tensor_v2.__qualname__ = "_rebuild_tensor_v2"
    umod._rebuild_tensor_v2 = _rebuild_tensor_v2

    class FloatStorage(object):
        pass

    class DoubleStorage(object):
        pass

    FloatStorage.__module__ = DoubleStorage.__module__ = "torch"
    FloatStorage.__qualname__ = "FloatStorage"
    DoubleStorage.__qualname__ = "DoubleStorage"
    tmod.FloatStorage = FloatStorage
    tmod.DoubleStorage = DoubleStorage
    tmod._utils = umod
    return (_rebuild_tensor_v2, {"f32": FloatStorage, "f64": DoubleStorage},
            {"torch": tmod, "torch._utils": umod})


class _StorageRef:
    def __init__(self, idx, cls, numel):
        self.idx = idx
        self.cls = cls
        self.numel = numel


class _TensorProxy:
    def __init__(self, rebuild, ref, shape):
        self._rebuild = rebuild
        self._ref = ref
        self._shape = shape

    def __reduce__(self):
        stride = tuple(_contig_strides(self._shape))
        return (self._rebuild,
                (self._ref, 0, tuple(self._shape), stride, False, OrderedDict()))


class _Pickler(pickle.Pickler):
    def persistent_id(self, obj):
        if isinstance(obj, _StorageRef):
            return ("storage", obj.cls, str(obj.idx), "cpu", obj.numel)
        return None


def save_pt(state_dict, path):
    """Write {name: Tensor} as a PyTorch-format .pt zip archive."""
    rebuild, storage_cls, fakes = _torch_names()
    proxies = OrderedDict()
    blobs = []
    for i, (name, t) in enumerate(state_dict.items()):
        if not isinstance(t, Tensor):
            raise TypeError("%r is not a Tensor" % name)
        nbytes = t.numel * C.ITEMSIZE[t.dtype]
        blobs.append(ctypes.string_at(ctypes.addressof(t._buf), nbytes))
        proxies[name] = _TensorProxy(rebuild, _StorageRef(i, storage_cls[t.dtype], t.numel),
                                     t.shape)

    saved = {}
    for mod, obj in fakes.items():
        saved[mod] = sys.modules.get(mod)
        sys.modules[mod] = obj
    try:
        import io
        buf = io.BytesIO()
        _Pickler(buf, protocol=2).dump(proxies)
        payload = buf.getvalue()
    finally:
        for mod in fakes:
            if saved[mod] is None:
                sys.modules.pop(mod, None)
            else:
                sys.modules[mod] = saved[mod]

    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        z.writestr(_ROOT + "/data.pkl", payload)
        z.writestr(_ROOT + "/byteorder", b"little")
        for i, blob in enumerate(blobs):
            z.writestr(_ROOT + "/data/%d" % i, blob)
        z.writestr(_ROOT + "/version", b"3\n")


def load_pt(path):
    """Read a PyTorch-format .pt archive into {name: Tensor}."""
    with zipfile.ZipFile(path, "r") as z:
        names = z.namelist()
        root = names[0].split("/", 1)[0]
        data_pkl = z.read(root + "/data.pkl")
        raw = {n.rsplit("/", 1)[1]: z.read(n) for n in names
               if n.startswith(root + "/data/")}

    class _Marker:
        dtype = None

    markers = {}
    for sname, dt in _STORAGE_DTYPE.items():
        markers[sname] = type(sname, (), {"dtype": dt})

    def rebuild(ref, offset, shape, stride, requires_grad, hooks, metadata=None):
        dtype, key, numel = ref
        shape = tuple(int(s) for s in shape)
        if list(stride) != _contig_strides(shape) and shape != ():
            raise ValueError("only contiguous tensors are supported, got stride %r" % (stride,))
        t = Tensor(shape, dtype)
        item = C.ITEMSIZE[dtype]
        blob = raw[key][offset * item:(offset + t.numel) * item]
        ctypes.memmove(t._buf, blob, len(blob))
        return t

    class _Unpickler(pickle.Unpickler):
        def find_class(self, module, name):
            if module == "torch._utils" and name == "_rebuild_tensor_v2":
                return rebuild
            if module == "torch" and name in markers:
                return markers[name]
            if module == "collections" and name == "OrderedDict":
                return OrderedDict
            raise pickle.UnpicklingError("refusing %s.%s" % (module, name))

        def persistent_load(self, pid):
            tag, cls, key, location, numel = pid
            if tag != "storage":
                raise pickle.UnpicklingError("unknown persistent id %r" % (pid,))
            return (cls.dtype, key, numel)

    import io
    obj = _Unpickler(io.BytesIO(data_pkl)).load()
    return dict(obj)
