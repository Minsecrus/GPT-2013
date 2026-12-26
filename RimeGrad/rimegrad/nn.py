"""RimeGrad :: modules.

A Module owns parameters, buffers and submodules, found by assignment:
a Tensor with requires_grad becomes a parameter, any other Tensor a buffer
(running statistics and the like), a Module a child. state_dict() flattens
the tree into "conv1.weight"-style names, the same convention and the same
weight layouts as PyTorch - which is what makes interop.save_pt() useful.
"""

import math

from . import functional as F
from .tensor import Tensor, no_grad, ones, rand, zeros


def _uniform_param(shape, fan_in):
    bound = math.sqrt(1.0 / fan_in)
    t = rand(*shape, lo=-bound, hi=bound)
    t.requires_grad = True
    return t


class Module:
    def __init__(self):
        object.__setattr__(self, "_params", {})
        object.__setattr__(self, "_buffers", {})
        object.__setattr__(self, "_modules", {})
        object.__setattr__(self, "training", True)

    def __setattr__(self, name, value):
        if isinstance(value, Module):
            self._modules[name] = value
            self._params.pop(name, None)
        elif isinstance(value, Tensor):
            if value.requires_grad:
                self._params[name] = value
                self._buffers.pop(name, None)
            else:
                self._buffers[name] = value
                self._params.pop(name, None)
        object.__setattr__(self, name, value)

    # ---- introspection ----
    def named_parameters(self, prefix=""):
        for k, v in self._params.items():
            yield prefix + k, v
        for k, m in self._modules.items():
            yield from m.named_parameters(prefix + k + ".")

    def parameters(self):
        return [p for _, p in self.named_parameters()]

    def state_dict(self, prefix="", out=None):
        if out is None:
            out = {}
        for k, v in self._params.items():
            out[prefix + k] = v
        for k, v in self._buffers.items():
            out[prefix + k] = v
        for k, m in self._modules.items():
            m.state_dict(prefix + k + ".", out)
        return out

    def load_state_dict(self, sd):
        own = self.state_dict()
        missing = [k for k in own if k not in sd]
        extra = [k for k in sd if k not in own]
        if missing or extra:
            raise KeyError("state dict mismatch: missing %r, unexpected %r" % (missing, extra))
        for k, t in own.items():
            t.copy_(sd[k])

    # ---- mode ----
    def train(self, mode=True):
        object.__setattr__(self, "training", mode)
        for m in self._modules.values():
            m.train(mode)
        return self

    def eval(self):
        return self.train(False)

    def zero_grad(self):
        for p in self.parameters():
            p.grad = None

    def __call__(self, *args, **kw):
        return self.forward(*args, **kw)


class Sequential(Module):
    def __init__(self, *mods):
        super().__init__()
        for i, m in enumerate(mods):
            setattr(self, str(i), m)

    def forward(self, x):
        for m in self._modules.values():
            x = m(x)
        return x


class Linear(Module):
    def __init__(self, in_features, out_features, bias=True):
        super().__init__()
        self.weight = _uniform_param((out_features, in_features), in_features)
        self.bias = _uniform_param((out_features,), in_features) if bias else None

    def forward(self, x):
        return F.linear(x, self.weight, self.bias)


class Conv2d(Module):
    def __init__(self, in_channels, out_channels, kernel_size, stride=1, padding=0, bias=True):
        super().__init__()
        k = kernel_size
        fan_in = in_channels * k * k
        self.weight = _uniform_param((out_channels, in_channels, k, k), fan_in)
        self.bias = _uniform_param((out_channels,), fan_in) if bias else None
        self.stride = stride
        self.padding = padding

    def forward(self, x):
        return F.conv2d(x, self.weight, self.bias, self.stride, self.padding)


class BatchNorm2d(Module):
    def __init__(self, channels, eps=1e-5, momentum=0.1):
        super().__init__()
        self.weight = ones(channels, requires_grad=True)
        self.bias = zeros(channels, requires_grad=True)
        self.running_mean = zeros(channels)
        self.running_var = ones(channels)
        self.eps = eps
        self.momentum = momentum
        self.channels = channels

    def forward(self, x):
        c = self.channels
        if self.training:
            mu = x.mean(axis=(0, 2, 3), keepdims=True)
            var = ((x - mu) ** 2).mean(axis=(0, 2, 3), keepdims=True)
            with no_grad():
                m = self.momentum
                self.running_mean.copy_(self.running_mean * (1 - m) + mu.reshape(c) * m)
                self.running_var.copy_(self.running_var * (1 - m) + var.reshape(c) * m)
        else:
            mu = self.running_mean.reshape(1, c, 1, 1)
            var = self.running_var.reshape(1, c, 1, 1)
        xhat = (x - mu) / (var + self.eps).sqrt()
        return xhat * self.weight.reshape(1, c, 1, 1) + self.bias.reshape(1, c, 1, 1)


class LayerNorm(Module):
    def __init__(self, dim, eps=1e-5):
        super().__init__()
        self.weight = ones(dim, requires_grad=True)
        self.bias = zeros(dim, requires_grad=True)
        self.eps = eps

    def forward(self, x):
        mu = x.mean(axis=-1, keepdims=True)
        var = ((x - mu) ** 2).mean(axis=-1, keepdims=True)
        return (x - mu) / (var + self.eps).sqrt() * self.weight + self.bias


class ReLU(Module):
    def forward(self, x):
        return x.relu()


class Flatten(Module):
    def forward(self, x):
        return x.reshape(x.shape[0], -1)


class GlobalAvgPool(Module):
    """(N, C, H, W) -> (N, C): mean over the spatial axes."""

    def forward(self, x):
        return x.mean(axis=(2, 3))


class MultiheadSelfAttention(Module):
    """Self-attention over (B, L, dim). With fused=True inference runs the
    single-pass C kernel; training always takes the composed path, which
    autograd can differentiate."""

    def __init__(self, dim, heads, fused=True):
        super().__init__()
        if dim % heads:
            raise ValueError("dim %d not divisible by %d heads" % (dim, heads))
        self.q_proj = Linear(dim, dim)
        self.k_proj = Linear(dim, dim)
        self.v_proj = Linear(dim, dim)
        self.out_proj = Linear(dim, dim)
        self.dim = dim
        self.heads = heads
        self.fused = fused

    def forward(self, x):
        B, L, dim = x.shape
        H, Dh = self.heads, dim // self.heads
        flat = x.reshape(B * L, dim)

        def split(t):
            return t.reshape(B, L, H, Dh).permute(0, 2, 1, 3)

        q = split(self.q_proj(flat))
        k = split(self.k_proj(flat))
        v = split(self.v_proj(flat))
        o = F.attention(q, k, v, fused=self.fused)
        o = o.permute(0, 2, 1, 3).reshape(B * L, dim)
        return self.out_proj(o).reshape(B, L, dim)
