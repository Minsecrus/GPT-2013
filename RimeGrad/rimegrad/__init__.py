"""RimeGrad (雾凇梯度) :: a define-by-run dynamic tensor library.

写给厌倦了在 Python 里先画静态图、再开 Session 盲调的工程师——
一种运行即定义的动态张量尝试。

    import rimegrad as rg

    x = rg.randn(32, 10, requires_grad=True)
    w = rg.randn(5, 10, requires_grad=True)
    loss = rg.F.cross_entropy(rg.F.linear(x, w), [i % 5 for i in range(32)])
    loss.backward()        # the graph existed only while the line above ran
"""

__version__ = "1.0"

from .tensor import (Tensor, add, broadcast_to, cast, div, exp, gt,
                     is_grad_enabled, log, log_softmax, manual_seed, matmul,
                     maximum, mean, mul, neg, no_grad, ones, ones_like,
                     permute, rand, randn, relu, reshape, softmax, sqrt, sub,
                     sum_ as sum, tanh, tensor, zeros, zeros_like, full)
from .gradcheck import gradcheck
from . import functional as F
from . import nn
from . import optim
from . import trace
from . import interop
