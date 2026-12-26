"""The OpenCL backend against the CPU kernels. Skipped cleanly on machines
with no OpenCL runtime."""

import time
import unittest

import rimegrad as rg
from rimegrad import ocl


@unittest.skipUnless(ocl.available(), "no OpenCL runtime on this machine")
class TestOpenCL(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev = ocl.Device()

    @classmethod
    def tearDownClass(cls):
        cls.dev.close()

    def test_matmul_matches_cpu(self):
        rg.manual_seed(8)
        a = rg.randn(192, 160)
        b = rg.randn(160, 176)
        cpu = (a @ b).tolist()
        gpu = self.dev.matmul(a, b).tolist()
        worst = max(abs(x - y)
                    for rx, ry in zip(cpu, gpu) for x, y in zip(rx, ry))
        self.assertLess(worst, 2e-3, "float32 sums may differ slightly, not this much")

    def test_benchmark_prints(self):
        rg.manual_seed(9)
        n = 512
        a = rg.randn(n, n)
        b = rg.randn(n, n)
        self.dev.matmul(a, b)                       # warm up (JIT + transfers)
        t0 = time.perf_counter()
        self.dev.matmul(a, b)
        gpu_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        with rg.no_grad():
            a @ b
        cpu_s = time.perf_counter() - t0
        flops = 2.0 * n ** 3
        print("\n[ocl %s] %d^3 matmul: device %.1f ms (%.1f GFLOP/s incl. transfers), "
              "cpu %.1f ms (%.1f GFLOP/s)"
              % (self.dev.name, n, gpu_s * 1e3, flops / gpu_s / 1e9,
                 cpu_s * 1e3, flops / cpu_s / 1e9))


if __name__ == "__main__":
    unittest.main()
