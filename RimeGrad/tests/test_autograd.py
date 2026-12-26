"""The gradient self-check across the whole op set, in float64.

This is chapter 24's "梯度自检" as a regression suite: every analytic
gradient against a central finite difference.
"""

import unittest

import rimegrad as rg
from rimegrad import F, gradcheck


def _r(*shape):
    return rg.randn(*shape, dtype="f64", requires_grad=True)


class TestGradcheck(unittest.TestCase):
    def setUp(self):
        rg.manual_seed(2015)

    def test_arithmetic(self):
        gradcheck(lambda a, b: a * b + a / (b * b + 2.0) - 3.0 * b, [_r(3, 4), _r(3, 4)])

    def test_broadcast(self):
        gradcheck(lambda a, b: a * b + b, [_r(3, 1, 5), _r(4, 1)])

    def test_pow_sqrt_unaries(self):
        gradcheck(lambda a: (a.tanh() + (a * a + 1.0).sqrt().log()).exp(), [_r(3, 3)])
        gradcheck(lambda a: (a * a + 0.5) ** 1.5, [_r(7,)])

    def test_relu_maximum(self):
        gradcheck(lambda a, b: rg.maximum(a, b) + (a + 0.3).relu(), [_r(17), _r(17)])

    def test_matmul(self):
        gradcheck(lambda a, b: a @ b, [_r(4, 6), _r(6, 3)])
        gradcheck(lambda a, b: a @ b, [_r(2, 3, 4, 5), _r(2, 3, 5, 2)])

    def test_reductions_shapes(self):
        gradcheck(lambda a: a.sum(axis=(0, 2), keepdims=True).sum() + a.mean(axis=1).sum(),
                  [_r(3, 4, 5)])
        gradcheck(lambda a: a.reshape(6, 4).T.reshape(2, 12), [_r(2, 3, 4)])
        gradcheck(lambda a: a.broadcast_to(5, 3, 4), [_r(3, 4)])

    def test_softmax_family(self):
        gradcheck(lambda a: rg.softmax(a), [_r(5, 7)])
        gradcheck(lambda a: rg.log_softmax(a), [_r(5, 7)])
        gradcheck(lambda l: F.cross_entropy(l, [1, 0, 3, 2, 3]), [_r(5, 4)])
        gradcheck(lambda l: F.cross_entropy(l, [2, 1, 0],
                                            weight=rg.tensor([0.5, -1.5, 2.0], dtype="f64")),
                  [_r(3, 4)])

    def test_linear_conv(self):
        gradcheck(lambda x, w, b: F.linear(x, w, b), [_r(5, 4), _r(3, 4), _r(3)])
        gradcheck(lambda x, w, b: F.conv2d(x, w, b, 1, 1),
                  [_r(2, 2, 5, 5), _r(3, 2, 3, 3), _r(3)])
        gradcheck(lambda x, w: F.conv2d(x, w, None, 2, 0), [_r(1, 2, 7, 6), _r(2, 2, 3, 3)])

    def test_attention_composed(self):
        gradcheck(lambda q, k, v: F.attention(q, k, v),
                  [_r(1, 2, 5, 4), _r(1, 2, 5, 4), _r(1, 2, 5, 4)])

    def test_batchnorm_composition(self):
        def bn(x, g, b):
            mu = x.mean(axis=(0, 2, 3), keepdims=True)
            var = ((x - mu) ** 2).mean(axis=(0, 2, 3), keepdims=True)
            return (x - mu) / (var + 1e-5).sqrt() * g.reshape(1, 3, 1, 1) + b.reshape(1, 3, 1, 1)

        gradcheck(bn, [_r(4, 3, 2, 2), _r(3), _r(3)])


class TestTapeSemantics(unittest.TestCase):
    def test_accumulation_and_reuse(self):
        x = rg.tensor(3.0, requires_grad=True)
        y = x * x + x * x                      # x read through two paths
        y.backward()
        self.assertAlmostEqual(x.grad.item(), 12.0, places=5)

    def test_grad_accumulates_across_backwards(self):
        x = rg.tensor(2.0, requires_grad=True)
        (x * x).backward()
        (x * x).backward()
        self.assertAlmostEqual(x.grad.item(), 8.0, places=5)

    def test_no_grad_blocks_the_tape(self):
        x = rg.tensor(2.0, requires_grad=True)
        with rg.no_grad():
            y = x * x
        self.assertIsNone(y._fn)
        self.assertFalse(y.requires_grad)

    def test_detach_cuts_the_graph(self):
        x = rg.tensor(2.0, requires_grad=True)
        y = (x * x).detach() * x
        y.backward()
        self.assertAlmostEqual(x.grad.item(), 4.0, places=5)

    def test_non_scalar_backward_needs_gradient(self):
        x = rg.randn(3, requires_grad=True)
        with self.assertRaises(ValueError):
            (x * 2).backward()


if __name__ == "__main__":
    unittest.main()
