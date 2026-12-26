"""The C kernels against numpy, shape by shape."""

import math
import unittest

import numpy as np

import rimegrad as rg
from rimegrad import F
from helpers import t2n, n2t, max_diff


class TestKernels(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(11)
        rg.manual_seed(11)

    def test_matmul_all_transposes(self):
        A = self.rng.standard_normal((23, 17))
        B = self.rng.standard_normal((17, 29))
        self.assertLess(max_diff(n2t(A) @ n2t(B), A @ B), 1e-4)
        # the backward pass exercises NT and TN through linear()
        x, w = self.rng.standard_normal((9, 6)), self.rng.standard_normal((4, 6))
        xt, wt = n2t(x, requires_grad=True), n2t(w, requires_grad=True)
        out = F.linear(xt, wt)
        g = self.rng.standard_normal(out.shape)
        out.backward(n2t(g))
        self.assertLess(max_diff(xt.grad, g @ w), 1e-4)
        self.assertLess(max_diff(wt.grad, g.T @ x), 1e-4)

    def test_batched_matmul(self):
        A = self.rng.standard_normal((2, 3, 4, 5))
        B = self.rng.standard_normal((2, 3, 5, 6))
        self.assertLess(max_diff(n2t(A) @ n2t(B), A @ B), 1e-4)

    def test_broadcasting(self):
        A = self.rng.standard_normal((3, 1, 5))
        B = self.rng.standard_normal((4, 1))
        self.assertLess(max_diff(n2t(A) * n2t(B), A * B), 1e-5)
        self.assertLess(max_diff(n2t(A) - 2.5, A - 2.5), 1e-5)

    def test_reductions(self):
        X = self.rng.standard_normal((3, 4, 5))
        xt = n2t(X)
        self.assertLess(max_diff(xt.sum(axis=(0, 2)), X.sum(axis=(0, 2))), 1e-4)
        self.assertLess(max_diff(xt.mean(axis=1, keepdims=True), X.mean(axis=1, keepdims=True)), 1e-5)
        self.assertAlmostEqual(xt.sum().item(), X.sum(), places=3)

    def test_permute_reshape(self):
        X = self.rng.standard_normal((2, 3, 4))
        self.assertLess(max_diff(n2t(X).permute(2, 0, 1), X.transpose(2, 0, 1)), 1e-6)
        self.assertLess(max_diff(n2t(X).reshape(4, 6), X.reshape(4, 6)), 1e-6)

    def test_conv2d_against_numpy(self):
        X = self.rng.standard_normal((2, 3, 6, 7))
        W = self.rng.standard_normal((4, 3, 3, 3))
        B = self.rng.standard_normal(4)
        for s, p in ((1, 1), (2, 1), (1, 0)):
            OH = (6 + 2 * p - 3) // s + 1
            OW = (7 + 2 * p - 3) // s + 1
            xp = np.pad(X, ((0, 0), (0, 0), (p, p), (p, p)))
            ref = np.zeros((2, 4, OH, OW))
            for n in range(2):
                for co in range(4):
                    for oh in range(OH):
                        for ow in range(OW):
                            patch = xp[n, :, oh * s:oh * s + 3, ow * s:ow * s + 3]
                            ref[n, co, oh, ow] = (patch * W[co]).sum() + B[co]
            got = F.conv2d(n2t(X), n2t(W), n2t(B), stride=s, padding=p)
            self.assertLess(max_diff(got, ref), 1e-4, "stride %d padding %d" % (s, p))

    def test_softmax_cross_entropy(self):
        L = self.rng.standard_normal((6, 5))
        T = self.rng.integers(0, 5, 6)
        e = np.exp(L - L.max(1, keepdims=True))
        P = e / e.sum(1, keepdims=True)
        self.assertLess(max_diff(rg.softmax(n2t(L)), P), 1e-5)
        self.assertLess(max_diff(rg.log_softmax(n2t(L)), np.log(P)), 1e-5)
        loss = F.cross_entropy(n2t(L), [int(v) for v in T])
        self.assertAlmostEqual(loss.item(), -np.log(P[np.arange(6), T]).mean(), places=5)

    def test_attention_fused_matches_numpy(self):
        Q, K, V = (self.rng.standard_normal((2, 3, 10, 8)) for _ in range(3))
        sc = 1 / math.sqrt(8)
        S = (Q @ K.transpose(0, 1, 3, 2)) * sc
        Pm = np.exp(S - S.max(-1, keepdims=True))
        Pm /= Pm.sum(-1, keepdims=True)
        with rg.no_grad():
            got = F.attention(n2t(Q), n2t(K), n2t(V))
        self.assertLess(max_diff(got, Pm @ V), 1e-5)

    def test_randn_statistics_and_determinism(self):
        rg.manual_seed(123)
        a = rg.randn(50000)
        rg.manual_seed(123)
        b = rg.randn(50000)
        arr = t2n(a)
        self.assertLess(abs(arr.mean()), 0.02)
        self.assertLess(abs(arr.std() - 1), 0.02)
        self.assertEqual(a.tolist()[:10], b.tolist()[:10])


if __name__ == "__main__":
    unittest.main()
