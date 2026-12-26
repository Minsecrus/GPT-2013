"""RimeGrad :: the layers that have their own C kernels.

linear and conv2d because they carry the FLOPs, cross_entropy because the
fused kernel is both faster and numerically safer than composing log and
gather, and attention because the fused forward kernel is the whole point
of chapter 39.
"""

import math

from . import _cnative as C
from .tensor import (Tensor, _B_ADD, _raw_binary, _raw_gemm, _result, _th,
                     _TRACE, is_grad_enabled, permute, softmax, sum_, tensor)


def linear(x, w, b=None):
    """x (N, in) @ w (out, in)^T + b. Weight layout matches PyTorch."""
    N, cin = x.shape
    cout = w.shape[0]
    out = Tensor((N, cout), x.dtype)
    _raw_gemm(out, 0, x, 0, w, 0, N, cout, cin, False, True)

    def bwd(g):
        dx = Tensor((N, cin), x.dtype)
        _raw_gemm(dx, 0, g, 0, w, 0, N, cin, cout, False, False)
        dw = Tensor((cout, cin), x.dtype)
        _raw_gemm(dw, 0, g, 0, x, 0, cout, cin, N, True, False)
        return [dx, dw]

    out = _result(out, [x, w], bwd)
    if b is not None:
        out = _add_rowwise(out, b)
    return out


def _add_rowwise(a, b):
    """a (N, C) + b (C): one node, so the bias gradient is just a column sum."""
    out = _raw_binary(_B_ADD, a, b)

    def bwd(g):
        return [g, sum_(g, axis=0)]

    return _result(out, [a, b], bwd)


def conv2d(x, w, b=None, stride=1, padding=0):
    """NCHW convolution. w is (Cout, Cin, KH, KW), like PyTorch."""
    sh, sw = (stride, stride) if isinstance(stride, int) else stride
    ph, pw = (padding, padding) if isinstance(padding, int) else padding
    N, Ci, H, W = x.shape
    Co, Ci2, KH, KW = w.shape
    if Ci != Ci2:
        raise ValueError("conv2d: %d input channels, weight has %d" % (Ci, Ci2))
    OH = (H + 2 * ph - KH) // sh + 1
    OW = (W + 2 * pw - KW) // sw + 1
    if OH <= 0 or OW <= 0:
        raise ValueError("conv2d: empty output for input %r kernel %r" % (x.shape, w.shape))
    dims = (N, Ci, H, W, Co, KH, KW, sh, sw, ph, pw)
    out = Tensor((N, Co, OH, OW), x.dtype)
    C.fn("conv2d_fwd", x.dtype)(*dims, x.ptr(), w.ptr(),
                                b.ptr() if b is not None else None, out.ptr())
    _th("conv2d", dims=dims, x=x, w=w, b=b, out=out)

    def bwd(g):
        dx = Tensor(x.shape, x.dtype)
        C.fn("conv2d_bwd_x", x.dtype)(*dims, g.ptr(), w.ptr(), dx.ptr())
        dw = Tensor(w.shape, x.dtype)
        db = Tensor((Co,), x.dtype)
        C.fn("conv2d_bwd_wb", x.dtype)(*dims, x.ptr(), g.ptr(), dw.ptr(), db.ptr())
        return [dx, dw, db] if b is not None else [dx, dw]

    return _result(out, [x, w, b] if b is not None else [x, w], bwd)


def cross_entropy(logits, target, weight=None):
    """Softmax cross entropy, fused: loss = mean_i w_i * nll_i.

    logits (N, C); target holds N class indices (a list or a Tensor);
    weight, if given, scales each sample - the policy-gradient trainer
    passes advantages there. Gradients flow to logits only.
    """
    if _TRACE[0] is not None:
        raise RuntimeError("the exporter supports inference graphs only")
    N, Cc = logits.shape
    if not isinstance(target, Tensor):
        target = tensor([float(v) for v in target], dtype=logits.dtype)
    if target.dtype != logits.dtype:
        target = target.to(logits.dtype)
    if weight is not None and weight.dtype != logits.dtype:
        weight = weight.to(logits.dtype)
    probs = Tensor((N, Cc), logits.dtype)
    loss = Tensor((), logits.dtype)
    C.fn("softmax_xent_fwd", logits.dtype)(
        N, Cc, logits.ptr(), target.ptr(),
        weight.ptr() if weight is not None else None, probs.ptr(), loss.ptr())

    def bwd(g):
        d = Tensor((N, Cc), logits.dtype)
        C.fn("softmax_xent_bwd", logits.dtype)(
            N, Cc, probs.ptr(), target.ptr(),
            weight.ptr() if weight is not None else None, g.item(), d.ptr())
        return [d]

    return _result(loss, [logits], bwd)


def attention(q, k, v, scale=None, fused=True):
    """Scaled dot-product attention over (B, H, L, D) tensors.

    The fused C kernel is forward-only; whenever gradients are needed (or
    fused=False) the composed path - two batched matmuls and a softmax -
    runs instead, and autograd differentiates through it.
    """
    B, H, L, D = q.shape
    if scale is None:
        scale = 1.0 / math.sqrt(D)
    needs_grad = is_grad_enabled() and any(t.requires_grad for t in (q, k, v))
    if fused and not needs_grad and D <= 256:
        out = Tensor(q.shape, q.dtype)
        C.fn("attn_fwd", q.dtype)(B, H, L, D, q.ptr(), k.ptr(), v.ptr(), out.ptr(), scale)
        _th("attn", B=B, H=H, L=L, D=D, scale=scale, q=q, k=k, v=v, out=out)
        return out
    kt = permute(k, 0, 1, 3, 2)
    scores = (q @ kt) * scale
    return softmax(scores) @ v
