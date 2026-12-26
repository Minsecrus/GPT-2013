"""The fused attention kernel: correctness against the composed path, and a
benchmark that prints the measured speedup (the number chapter 39 talks
about; here it is CPU vs CPU, so only the ratio means anything)."""

import time
import unittest

import rimegrad as rg
from rimegrad import F


def _flat(t):
    out = []

    def go(v):
        if isinstance(v, list):
            for i in v:
                go(i)
        else:
            out.append(v)

    go(t.tolist())
    return out


class TestAttention(unittest.TestCase):
    def test_fused_equals_composed(self):
        rg.manual_seed(4)
        for shape in ((1, 1, 7, 4), (2, 4, 33, 16), (1, 2, 128, 64)):
            q, k, v = (rg.randn(*shape) for _ in range(3))
            with rg.no_grad():
                a = F.attention(q, k, v, fused=True)
                b = F.attention(q, k, v, fused=False)
            diff = max(abs(x - y) for x, y in zip(_flat(a), _flat(b)))
            self.assertLess(diff, 3e-5, shape)

    def test_fused_never_runs_when_grads_needed(self):
        q = rg.randn(1, 1, 4, 4, requires_grad=True)
        k, v = rg.randn(1, 1, 4, 4), rg.randn(1, 1, 4, 4)
        out = F.attention(q, k, v, fused=True)
        self.assertIsNotNone(out._fn, "must fall back to the differentiable path")
        out.sum().backward()
        self.assertIsNotNone(q.grad)

    def test_benchmark_prints(self):
        rg.manual_seed(5)
        B, H, L, D = 1, 8, 256, 64
        q, k, v = (rg.randn(B, H, L, D) for _ in range(3))
        with rg.no_grad():
            F.attention(q, k, v, fused=True)            # warm both paths up
            F.attention(q, k, v, fused=False)
            t0 = time.perf_counter()
            for _ in range(3):
                F.attention(q, k, v, fused=True)
            fused = (time.perf_counter() - t0) / 3
            t0 = time.perf_counter()
            for _ in range(3):
                F.attention(q, k, v, fused=False)
            composed = (time.perf_counter() - t0) / 3
        print("\n[attention %dx%dx%dx%d] fused %.1f ms, composed %.1f ms, speedup %.2fx"
              % (B, H, L, D, fused * 1e3, composed * 1e3, composed / fused))
        self.assertGreater(composed / fused, 0.5, "fused path should not be dramatically slower")


if __name__ == "__main__":
    unittest.main()
