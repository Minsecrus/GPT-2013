"""RimeGrad :: tensors and define-by-run automatic differentiation.

There is no graph to declare and no session to open. Every operation runs
the moment it is written, on real numbers you can print; if any input wants
gradients, the operation also leaves behind one small record - the parents
it read and a closure that maps the output's gradient to theirs. backward()
walks those records once, newest to oldest. That tape is the whole
framework: 什么时候算，图就什么时候长出来。

Storage is a flat ctypes buffer per tensor (float32 by default, float64 for
the gradient self-check); every kernel lives in C (_cnative). Tensors are
always contiguous: views are copies, which keeps aliasing out of the
autograd's way at the price of a memcpy.
"""

import ctypes

from . import _cnative as C

# ---------------------------------------------------------------------------
# globals
# ---------------------------------------------------------------------------

_grad_enabled = [True]
_TRACE = [None]            # set by trace.py while recording a graph for export
_MASK64 = (1 << 64) - 1
_seed = [0x52696D65]       # "Rime"


def manual_seed(n):
    _seed[0] = int(n) & _MASK64


def _next_seed():
    _seed[0] = (_seed[0] * 6364136223846793005 + 1442695040888963407) & _MASK64
    return _seed[0]


class no_grad:
    """Context manager: run without growing the tape."""

    def __enter__(self):
        self._saved = _grad_enabled[0]
        _grad_enabled[0] = False
        return self

    def __exit__(self, *exc):
        _grad_enabled[0] = self._saved
        return False


def is_grad_enabled():
    return _grad_enabled[0]


def _th(kind, **kw):
    if _TRACE[0] is not None:
        _TRACE[0].emit(kind, kw)


# ---------------------------------------------------------------------------
# shape helpers
# ---------------------------------------------------------------------------

def _prod(shape):
    r = 1
    for v in shape:
        r *= v
    return r


def _contig_strides(shape):
    s = [0] * len(shape)
    acc = 1
    for i in range(len(shape) - 1, -1, -1):
        s[i] = acc
        acc *= shape[i]
    return s


def _broadcast_shape(sa, sb):
    la, lb = len(sa), len(sb)
    n = max(la, lb)
    out = []
    for i in range(n):
        a = sa[i - n + la] if i - n + la >= 0 else 1
        b = sb[i - n + lb] if i - n + lb >= 0 else 1
        if a != b and a != 1 and b != 1:
            raise ValueError("shapes %r and %r do not broadcast" % (sa, sb))
        out.append(max(a, b))
    return tuple(out)


def _broadcast_strides(shape, oshape):
    """Element strides of `shape` seen through `oshape` (0 = broadcast)."""
    k = len(oshape) - len(shape)
    st = _contig_strides(shape)
    out = [0] * len(oshape)
    for i in range(len(oshape)):
        j = i - k
        if j >= 0 and not (shape[j] == 1 and oshape[i] != 1):
            out[i] = st[j]
    return out


def _flatten(data, out):
    if isinstance(data, (list, tuple)):
        for item in data:
            _flatten(item, out)
    else:
        out.append(float(data))


def _nested_shape(data):
    shape = []
    d = data
    while isinstance(d, (list, tuple)):
        shape.append(len(d))
        d = d[0]
    return tuple(shape)


# ---------------------------------------------------------------------------
# the tensor
# ---------------------------------------------------------------------------

class _Fn:
    __slots__ = ("parents", "bwd")

    def __init__(self, parents, bwd):
        self.parents = parents
        self.bwd = bwd


class Tensor:
    __slots__ = ("shape", "dtype", "_buf", "requires_grad", "grad", "_fn")

    def __init__(self, shape, dtype="f32", buf=None, requires_grad=False):
        self.shape = tuple(int(v) for v in shape)
        self.dtype = dtype
        self._buf = buf if buf is not None else C.alloc(dtype, _prod(self.shape))
        self.requires_grad = bool(requires_grad)
        self.grad = None
        self._fn = None

    # ---- bookkeeping ----
    @property
    def numel(self):
        return _prod(self.shape)

    @property
    def ndim(self):
        return len(self.shape)

    def ptr(self, off=0):
        return C.ptr(self._buf, self.dtype, off)

    def item(self):
        if self.numel != 1:
            raise ValueError("item() needs a one-element tensor, not %r" % (self.shape,))
        return float(self._buf[0])

    def tolist(self):
        flat = list(self._buf[:self.numel])

        def build(shape, off):
            if not shape:
                return flat[off]
            step = _prod(shape[1:])
            return [build(shape[1:], off + i * step) for i in range(shape[0])]

        return build(self.shape, 0)

    def copy_(self, other):
        """Overwrite this tensor's data in place (no autograd)."""
        if isinstance(other, Tensor):
            if other.shape != self.shape:
                raise ValueError("copy_: shape %r vs %r" % (other.shape, self.shape))
            src = other.to(self.dtype) if other.dtype != self.dtype else other
            ctypes.memmove(self._buf, src._buf, self.numel * C.ITEMSIZE[self.dtype])
        else:
            flat = []
            _flatten(other, flat)
            if len(flat) != self.numel:
                raise ValueError("copy_: %d values into shape %r" % (len(flat), self.shape))
            self._buf[:self.numel] = flat
        return self

    def detach(self):
        out = Tensor(self.shape, self.dtype)
        ctypes.memmove(out._buf, self._buf, self.numel * C.ITEMSIZE[self.dtype])
        return out

    def __repr__(self):
        vals = list(self._buf[:min(self.numel, 8)])
        body = ", ".join("%.4g" % v for v in vals) + (", ..." if self.numel > 8 else "")
        tag = ", requires_grad" if self.requires_grad else ""
        return "Tensor(shape=%r, %s%s, [%s])" % (self.shape, self.dtype, tag, body)

    # ---- autograd ----
    def backward(self, grad=None):
        if grad is None:
            if self.numel != 1:
                raise ValueError("backward() without a gradient needs a scalar loss")
            grad = ones(*self.shape, dtype=self.dtype)

        # Post-order over the tape: children before parents.
        topo, seen, stack = [], set(), [(self, False)]
        while stack:
            t, done = stack.pop()
            if done:
                topo.append(t)
                continue
            if t._fn is None or id(t) in seen:
                continue
            seen.add(id(t))
            stack.append((t, True))
            for p in t._fn.parents:
                stack.append((p, False))

        grads = {id(self): grad}
        if self._fn is None:
            if self.requires_grad:
                self.grad = grad if self.grad is None else _raw_binary(0, self.grad, grad)
            return
        with no_grad():
            for t in reversed(topo):
                g = grads.pop(id(t), None)
                if g is None:
                    continue
                for p, pg in zip(t._fn.parents, t._fn.bwd(g)):
                    if pg is None or not p.requires_grad:
                        continue
                    if p._fn is None:                      # a leaf: accumulate .grad
                        p.grad = pg if p.grad is None else p.grad + pg
                    elif id(p) in grads:
                        grads[id(p)] = grads[id(p)] + pg
                    else:
                        grads[id(p)] = pg

    # ---- operators ----
    def __add__(self, other):
        return add(self, other)

    __radd__ = __add__

    def __sub__(self, other):
        return sub(self, other)

    def __rsub__(self, other):
        return sub(other, self)

    def __mul__(self, other):
        return mul(self, other)

    __rmul__ = __mul__

    def __truediv__(self, other):
        return div(self, other)

    def __rtruediv__(self, other):
        return div(other, self)

    def __neg__(self):
        return neg(self)

    def __pow__(self, p):
        return pow_(self, p)

    def __matmul__(self, other):
        return matmul(self, other)

    # ---- methods mirroring the module-level ops ----
    def sum(self, axis=None, keepdims=False):
        return sum_(self, axis, keepdims)

    def mean(self, axis=None, keepdims=False):
        return mean(self, axis, keepdims)

    def reshape(self, *shape):
        return reshape(self, *shape)

    def permute(self, *perm):
        return permute(self, *perm)

    def transpose(self, d0=-2, d1=-1):
        perm = list(range(self.ndim))
        perm[d0], perm[d1] = perm[d1], perm[d0]
        return permute(self, *perm)

    @property
    def T(self):
        return self.transpose()

    def broadcast_to(self, *shape):
        return broadcast_to(self, *shape)

    def to(self, dtype):
        return cast(self, dtype)

    def double(self):
        return cast(self, "f64")

    def float(self):
        return cast(self, "f32")

    def relu(self):
        return relu(self)

    def exp(self):
        return exp(self)

    def log(self):
        return log(self)

    def tanh(self):
        return tanh(self)

    def sqrt(self):
        return sqrt(self)

    def gt(self, other):
        return gt(self, other)

    def softmax(self):
        return softmax(self)

    def log_softmax(self):
        return log_softmax(self)


# ---------------------------------------------------------------------------
# construction
# ---------------------------------------------------------------------------

def tensor(data, dtype="f32", requires_grad=False):
    if isinstance(data, Tensor):
        out = data.detach()
        out.requires_grad = requires_grad
        return out
    if isinstance(data, (int, float)):
        out = Tensor((), dtype, requires_grad=requires_grad)
        out._buf[0] = float(data)
        return out
    shape = _nested_shape(data)
    flat = []
    _flatten(data, flat)
    if len(flat) != _prod(shape):
        raise ValueError("ragged nested list")
    out = Tensor(shape, dtype, requires_grad=requires_grad)
    out._buf[:len(flat)] = flat
    return out


def zeros(*shape, dtype="f32", requires_grad=False):
    return Tensor(shape, dtype, requires_grad=requires_grad)


def ones(*shape, dtype="f32", requires_grad=False):
    return full(*shape, value=1.0, dtype=dtype, requires_grad=requires_grad)


def full(*shape, value, dtype="f32", requires_grad=False):
    out = Tensor(shape, dtype, requires_grad=requires_grad)
    out._buf[:out.numel] = [float(value)] * out.numel
    return out


def zeros_like(t):
    return Tensor(t.shape, t.dtype)


def ones_like(t):
    return full(*t.shape, value=1.0, dtype=t.dtype)


def randn(*shape, dtype="f32", requires_grad=False, _seed_override=None):
    out = Tensor(shape, dtype, requires_grad=requires_grad)
    s = _next_seed() if _seed_override is None else _seed_override
    C.fn("fill_randn", dtype)(out.ptr(), out.numel, s)
    return out


def rand(*shape, lo=0.0, hi=1.0, dtype="f32", requires_grad=False):
    out = Tensor(shape, dtype, requires_grad=requires_grad)
    C.fn("fill_uniform", dtype)(out.ptr(), out.numel, _next_seed(), lo, hi)
    return out


def _as_tensor(v, dtype):
    if isinstance(v, Tensor):
        return v
    return tensor(v, dtype=dtype)


# ---------------------------------------------------------------------------
# raw layer: C calls + trace hook, no autograd
# ---------------------------------------------------------------------------

_B_ADD, _B_SUB, _B_MUL, _B_DIV, _B_MAX, _B_POW, _B_GT = range(7)
_U_NEG, _U_EXP, _U_LOG, _U_RELU, _U_TANH, _U_SQRT = range(6)


def _raw_binary(op, a, b):
    if a.dtype != b.dtype:
        raise TypeError("dtype mismatch: %s vs %s" % (a.dtype, b.dtype))
    oshape = _broadcast_shape(a.shape, b.shape)
    out = Tensor(oshape, a.dtype)
    astr = _broadcast_strides(a.shape, oshape)
    bstr = _broadcast_strides(b.shape, oshape)
    C.fn("ew_binary", a.dtype)(op, len(oshape), C.ll_array(oshape), out.ptr(),
                               a.ptr(), C.ll_array(astr), b.ptr(), C.ll_array(bstr))
    _th("binary", op=op, shape=list(oshape), a=a, astr=astr, b=b, bstr=bstr, out=out)
    return out


def _raw_unary(op, a):
    out = Tensor(a.shape, a.dtype)
    C.fn("ew_unary", a.dtype)(op, a.numel, out.ptr(), a.ptr())
    _th("unary", op=op, n=a.numel, a=a, out=out)
    return out


def _raw_copy(a, oshape, istr):
    """out[contiguous oshape] = a[istr . idx]; covers reshape/permute/broadcast."""
    out = Tensor(oshape, a.dtype)
    C.fn("strided_copy", a.dtype)(len(oshape), C.ll_array(oshape), out.ptr(), a.ptr(),
                                  C.ll_array(istr))
    _th("copy", shape=list(oshape), a=a, istr=list(istr), out=out)
    return out


def _raw_reduce_sum(a, axes, keep_shape):
    out = Tensor(keep_shape, a.dtype)                   # zero-initialised
    ostr_keep = _contig_strides(keep_shape)
    ostr = [0 if i in axes else ostr_keep[i] for i in range(len(a.shape))]
    istr = _contig_strides(a.shape)
    C.fn("reduce_sum", a.dtype)(len(a.shape), C.ll_array(a.shape), a.ptr(),
                                C.ll_array(istr), out.ptr(), C.ll_array(ostr))
    _th("reduce", shape=list(a.shape), a=a, istr=istr, out=out, ostr=ostr)
    return out


def _raw_gemm(out, ooff, a, aoff, b, boff, M, N, K, ta, tb):
    lda = M if ta else K
    ldb = K if tb else N
    C.fn("gemm", a.dtype)(int(ta), int(tb), M, N, K, 1.0, a.ptr(aoff), lda,
                          b.ptr(boff), ldb, 0.0, out.ptr(ooff), N)
    _th("gemm", M=M, N=N, K=K, ta=int(ta), tb=int(tb),
        a=a, aoff=aoff, b=b, boff=boff, out=out, ooff=ooff)


def _raw_matmul(a, b, ta=False, tb=False):
    """(batch..., M, K) @ (batch..., K, N) with equal batch dims; 2-d included."""
    if a.ndim < 2 or b.ndim != a.ndim:
        raise ValueError("matmul needs equal-rank tensors of rank >= 2")
    if a.shape[:-2] != b.shape[:-2]:
        raise ValueError("matmul batch dims differ: %r vs %r" % (a.shape, b.shape))
    M = a.shape[-1] if ta else a.shape[-2]
    Ka = a.shape[-2] if ta else a.shape[-1]
    Kb = b.shape[-1] if tb else b.shape[-2]
    N = b.shape[-2] if tb else b.shape[-1]
    if Ka != Kb:
        raise ValueError("matmul inner dims differ: %r vs %r" % (a.shape, b.shape))
    batch = _prod(a.shape[:-2])
    out = Tensor(a.shape[:-2] + (M, N), a.dtype)
    sa, sb, so = a.shape[-2] * a.shape[-1], b.shape[-2] * b.shape[-1], M * N
    for i in range(batch):
        _raw_gemm(out, i * so, a, i * sa, b, i * sb, M, N, Ka, ta, tb)
    return out


def _raw_softmax(a, log_):
    rows = a.numel // a.shape[-1]
    out = Tensor(a.shape, a.dtype)
    C.fn("logsoftmax_rows" if log_ else "softmax_rows", a.dtype)(rows, a.shape[-1],
                                                                 a.ptr(), out.ptr())
    _th("logsoftmax" if log_ else "softmax", rows=rows, cols=a.shape[-1], a=a, out=out)
    return out


def _raw_cast(a, dtype):
    if _TRACE[0] is not None:
        raise RuntimeError("the exporter supports float32 graphs only (no casts)")
    out = Tensor(a.shape, dtype)
    if a.dtype == dtype:
        ctypes.memmove(out._buf, a._buf, a.numel * C.ITEMSIZE[dtype])
    elif a.dtype == "f32":
        C.lib().rg_cast_f32_f64(a.numel, a.ptr(), out.ptr())
    else:
        C.lib().rg_cast_f64_f32(a.numel, a.ptr(), out.ptr())
    return out


# ---------------------------------------------------------------------------
# autograd layer
# ---------------------------------------------------------------------------

def _result(out, parents, bwd):
    if _grad_enabled[0] and any(p.requires_grad for p in parents):
        out.requires_grad = True
        out._fn = _Fn(parents, bwd)
    return out


def _unbroadcast(g, shape):
    if g.shape == shape:
        return g
    k = g.ndim - len(shape)
    axes = tuple(i for i in range(g.ndim)
                 if i < k or (shape[i - k] == 1 and g.shape[i] != 1))
    r = sum_(g, axis=axes, keepdims=True) if axes else g
    return reshape(r, *shape) if r.shape != shape else r


def add(a, b):
    a = _as_tensor(a, b.dtype if isinstance(b, Tensor) else "f32")
    b = _as_tensor(b, a.dtype)
    out = _raw_binary(_B_ADD, a, b)
    return _result(out, [a, b],
                   lambda g: [_unbroadcast(g, a.shape), _unbroadcast(g, b.shape)])


def sub(a, b):
    a = _as_tensor(a, b.dtype if isinstance(b, Tensor) else "f32")
    b = _as_tensor(b, a.dtype)
    out = _raw_binary(_B_SUB, a, b)
    return _result(out, [a, b],
                   lambda g: [_unbroadcast(g, a.shape), _unbroadcast(neg(g), b.shape)])


def mul(a, b):
    a = _as_tensor(a, b.dtype if isinstance(b, Tensor) else "f32")
    b = _as_tensor(b, a.dtype)
    out = _raw_binary(_B_MUL, a, b)
    return _result(out, [a, b],
                   lambda g: [_unbroadcast(g * b, a.shape), _unbroadcast(g * a, b.shape)])


def div(a, b):
    a = _as_tensor(a, b.dtype if isinstance(b, Tensor) else "f32")
    b = _as_tensor(b, a.dtype)
    out = _raw_binary(_B_DIV, a, b)

    def bwd(g):
        return [_unbroadcast(g / b, a.shape),
                _unbroadcast(neg(g * a / (b * b)), b.shape)]

    return _result(out, [a, b], bwd)


def maximum(a, b):
    a = _as_tensor(a, b.dtype if isinstance(b, Tensor) else "f32")
    b = _as_tensor(b, a.dtype)
    out = _raw_binary(_B_MAX, a, b)

    def bwd(g):
        mask = _raw_binary(_B_GT, a, b)                 # ties go to b
        return [_unbroadcast(g * mask, a.shape),
                _unbroadcast(g * (1.0 - mask), b.shape)]

    return _result(out, [a, b], bwd)


def pow_(a, p):
    if not isinstance(p, (int, float)):
        raise TypeError("only scalar exponents are supported")
    pt = tensor(float(p), dtype=a.dtype)
    out = _raw_binary(_B_POW, a, pt)
    return _result(out, [a], lambda g: [g * float(p) * pow_(a, p - 1)])


def gt(a, b):
    """a > b, elementwise, as 0.0/1.0. Never carries gradients."""
    a = _as_tensor(a, b.dtype if isinstance(b, Tensor) else "f32")
    b = _as_tensor(b, a.dtype)
    return _raw_binary(_B_GT, a, b)


def neg(a):
    out = _raw_unary(_U_NEG, a)
    return _result(out, [a], lambda g: [neg(g)])


def exp(a):
    out = _raw_unary(_U_EXP, a)
    return _result(out, [a], lambda g: [g * out])


def log(a):
    out = _raw_unary(_U_LOG, a)
    return _result(out, [a], lambda g: [g / a])


def relu(a):
    out = _raw_unary(_U_RELU, a)
    return _result(out, [a], lambda g: [g * gt(a, tensor(0.0, dtype=a.dtype))])


def tanh(a):
    out = _raw_unary(_U_TANH, a)
    return _result(out, [a], lambda g: [g * (1.0 - out * out)])


def sqrt(a):
    out = _raw_unary(_U_SQRT, a)
    return _result(out, [a], lambda g: [g * 0.5 / out])


def matmul(a, b):
    out = _raw_matmul(a, b)

    def bwd(g):
        return [_raw_matmul(g, b, ta=False, tb=True),
                _raw_matmul(a, g, ta=True, tb=False)]

    return _result(out, [a, b], bwd)


def sum_(a, axis=None, keepdims=False):
    if axis is None:
        axes = tuple(range(a.ndim))
    elif isinstance(axis, int):
        axes = (axis % a.ndim,)
    else:
        axes = tuple(ax % a.ndim for ax in axis)
    keep_shape = tuple(1 if i in axes else s for i, s in enumerate(a.shape))
    out = _raw_reduce_sum(a, set(axes), keep_shape)

    def bwd(g):
        gk = reshape(g, *keep_shape) if g.shape != keep_shape else g
        return [broadcast_to(gk, *a.shape)]

    out = _result(out, [a], bwd)
    if not keepdims:
        final = tuple(s for i, s in enumerate(a.shape) if i not in axes)
        out = reshape(out, *final)
    return out


def mean(a, axis=None, keepdims=False):
    if axis is None:
        cnt = a.numel
    elif isinstance(axis, int):
        cnt = a.shape[axis % a.ndim]
    else:
        cnt = _prod([a.shape[ax % a.ndim] for ax in axis])
    return sum_(a, axis, keepdims) * (1.0 / cnt)


def reshape(a, *shape):
    if len(shape) == 1 and isinstance(shape[0], (tuple, list)):
        shape = tuple(shape[0])
    shape = list(shape)
    if shape.count(-1) == 1:
        i = shape.index(-1)
        rest = _prod([s for s in shape if s != -1])
        shape[i] = a.numel // max(rest, 1)
    shape = tuple(shape)
    if _prod(shape) != a.numel:
        raise ValueError("cannot reshape %r to %r" % (a.shape, shape))
    out = _raw_copy(a, shape, _contig_strides(shape))
    return _result(out, [a], lambda g: [reshape(g, *a.shape)])


def permute(a, *perm):
    if len(perm) == 1 and isinstance(perm[0], (tuple, list)):
        perm = tuple(perm[0])
    perm = tuple(p % a.ndim for p in perm)
    if sorted(perm) != list(range(a.ndim)):
        raise ValueError("bad permutation %r" % (perm,))
    oshape = tuple(a.shape[p] for p in perm)
    st = _contig_strides(a.shape)
    out = _raw_copy(a, oshape, [st[p] for p in perm])
    inv = [0] * a.ndim
    for i, p in enumerate(perm):
        inv[p] = i
    return _result(out, [a], lambda g: [permute(g, *inv)])


def broadcast_to(a, *shape):
    if len(shape) == 1 and isinstance(shape[0], (tuple, list)):
        shape = tuple(shape[0])
    if _broadcast_shape(a.shape, shape) != tuple(shape):
        raise ValueError("cannot broadcast %r to %r" % (a.shape, shape))
    out = _raw_copy(a, tuple(shape), _broadcast_strides(a.shape, tuple(shape)))
    return _result(out, [a], lambda g: [_unbroadcast(g, a.shape)])


def cast(a, dtype):
    if a.dtype == dtype:
        return a
    out = _raw_cast(a, dtype)
    return _result(out, [a], lambda g: [_raw_cast(g, a.dtype)])


def softmax(a):
    out = _raw_softmax(a, log_=False)

    def bwd(g):
        dot = sum_(g * out, axis=-1, keepdims=True)
        return [(g - dot) * out]

    return _result(out, [a], bwd)


def log_softmax(a):
    out = _raw_softmax(a, log_=True)

    def bwd(g):
        gsum = sum_(g, axis=-1, keepdims=True)
        return [g - exp(out) * gsum]

    return _result(out, [a], bwd)
