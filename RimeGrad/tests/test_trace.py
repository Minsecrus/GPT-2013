"""The exporter: trace a model, emit C, compile it with gcc, run it, and
compare against the Python forward - element by element."""

import os
import subprocess
import unittest

import rimegrad as rg
from rimegrad import nn, trace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "build", "trace_test")


def _fmt(vals):
    def one(v):
        s = "%.9g" % v
        if "." not in s and "e" not in s and "E" not in s:
            s += ".0"
        return s + "f"
    return ",".join(one(v) for v in vals)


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


class TestExport(unittest.TestCase):
    def test_export_compile_compare(self):
        rg.manual_seed(31)
        net = nn.Sequential(
            nn.Conv2d(2, 4, 3, padding=1), nn.BatchNorm2d(4), nn.ReLU(),
            nn.Conv2d(4, 4, 3, stride=2, padding=1), nn.ReLU(),
            nn.Flatten(), nn.Linear(4 * 3 * 3, 3))
        for _ in range(3):                      # give the BN real running stats
            net(rg.randn(8, 2, 6, 6))
        net.eval()

        x = rg.randn(2, 2, 6, 6)
        fn = lambda t: rg.softmax(net(t))
        os.makedirs(WORK, exist_ok=True)
        model_c = os.path.join(WORK, "model.c")
        stats = trace.export_c(fn, x, model_c)
        y = stats.pop("reference_output")

        self.assertGreater(stats["ops"], 10)
        self.assertLess(stats["arena_bytes"], stats["naive_bytes"],
                        "the arena must reuse buffers")

        main_c = os.path.join(WORK, "main.c")
        with open(main_c, "w", newline="\n") as f:
            f.write(
                '#include <stdio.h>\n#include <math.h>\n'
                'void rimegrad_forward(const float *in0, float *out);\n'
                'static const float x[] = {%s};\n'
                'static const float ref[] = {%s};\n'
                'int main(void) {\n'
                '    static float out[%d];\n'
                '    rimegrad_forward(x, out);\n'
                '    double worst = 0;\n'
                '    for (int i = 0; i < %d; i++) {\n'
                '        double d = fabs((double)out[i] - ref[i]);\n'
                '        if (d > worst) worst = d;\n'
                '    }\n'
                '    printf("max diff %%.3g\\n", worst);\n'
                '    return worst < 1e-4 ? 0 : 1;\n'
                '}\n' % (_fmt(_flat(x)), _fmt(_flat(y)), y.numel, y.numel))

        exe = os.path.join(WORK, "t.exe")
        r = subprocess.run(["gcc", "-O2", model_c, main_c, "-o", exe],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "gcc failed:\n" + r.stdout + r.stderr)
        r = subprocess.run([exe], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "exported model disagrees: " + r.stdout)

    def test_training_graphs_are_refused(self):
        lin = nn.Linear(4, 2)
        x = rg.randn(3, 4)
        with self.assertRaises(RuntimeError):
            trace.export_c(lambda t: rg.F.cross_entropy(lin(t), [0, 1, 0]), x,
                           os.path.join(WORK, "never.c"))


if __name__ == "__main__":
    unittest.main()
