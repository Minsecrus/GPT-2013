"""RimeGrad :: optimizers.

The update rules live in C and mutate the parameter buffers in place; no
graph is recorded (an optimizer step is not a differentiable operation).
"""

from . import _cnative as C


class _Optimizer:
    def __init__(self, params):
        self.params = []
        seen = set()
        for p in params:
            if id(p) not in seen:
                seen.add(id(p))
                self.params.append(p)

    def zero_grad(self):
        for p in self.params:
            p.grad = None


class SGD(_Optimizer):
    def __init__(self, params, lr, momentum=0.0, weight_decay=0.0):
        super().__init__(params)
        self.lr = lr
        self.momentum = momentum
        self.weight_decay = weight_decay
        self._mom = {}

    def step(self):
        for p in self.params:
            if p.grad is None:
                continue
            mom_ptr = None
            if self.momentum:
                buf = self._mom.get(id(p))
                if buf is None:
                    buf = self._mom[id(p)] = C.alloc(p.dtype, p.numel)
                mom_ptr = C.ptr(buf, p.dtype)
            C.fn("sgd_step", p.dtype)(p.numel, p.ptr(), p.grad.ptr(), mom_ptr,
                                      self.lr, self.momentum, self.weight_decay)


class Adam(_Optimizer):
    def __init__(self, params, lr=1e-3, betas=(0.9, 0.999), eps=1e-8, weight_decay=0.0):
        super().__init__(params)
        self.lr = lr
        self.b1, self.b2 = betas
        self.eps = eps
        self.weight_decay = weight_decay
        self.t = 0
        self._m = {}
        self._v = {}

    def step(self):
        self.t += 1
        for p in self.params:
            if p.grad is None:
                continue
            m = self._m.get(id(p))
            if m is None:
                m = self._m[id(p)] = C.alloc(p.dtype, p.numel)
                self._v[id(p)] = C.alloc(p.dtype, p.numel)
            v = self._v[id(p)]
            C.fn("adam_step", p.dtype)(p.numel, p.ptr(), p.grad.ptr(),
                                       C.ptr(m, p.dtype), C.ptr(v, p.dtype),
                                       self.lr, self.b1, self.b2, self.eps,
                                       self.t, self.weight_decay)
