"""零依赖边缘导出 (chapters 24/34/37): trace a model, emit one C file,
compile it with gcc, and check it against the Python forward.

The emitted file has no dependencies beyond libm - the story drops its
counterpart onto a Jetson TK1 inside the factory box; here it runs on the
host, which proves the code, not the board. The print at the end is the
memory-reuse number from the thesis defence in chapter 37: how much arena
the straight-line graph needs after liveness-based buffer reuse, against
the sum of all intermediates.

    python examples/export_demo.py
"""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rimegrad as rg
from rimegrad import nn, trace
from defect_resnet import DefectNet

WORK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "build", "export_demo")


def cfloat(v):
    s = "%.9g" % v
    if "." not in s and "e" not in s and "E" not in s:
        s += ".0"
    return s + "f"


def flat(t):
    out = []

    def go(v):
        if isinstance(v, list):
            for i in v:
                go(i)
        else:
            out.append(v)

    go(t.tolist())
    return out


def main():
    rg.manual_seed(37)
    net = DefectNet(8)
    for _ in range(4):                      # realistic running stats for the BN layers
        net(rg.randn(8, 1, 20, 20))
    net.eval()

    x = rg.randn(1, 1, 20, 20)
    os.makedirs(WORK, exist_ok=True)
    model_c = os.path.join(WORK, "model.c")
    stats = trace.export_c(lambda t: rg.softmax(net(t)), x, model_c)
    y = stats.pop("reference_output")

    print("traced %d kernel calls -> %s" % (stats["ops"], model_c))
    print("weights baked in: %.1f KB" % (stats["const_bytes"] / 1024))
    print("intermediates:    %.1f KB if every buffer were kept" % (stats["naive_bytes"] / 1024))
    print("arena after reuse: %.1f KB  (%.0f%% saved - 内存复用)"
          % (stats["arena_bytes"] / 1024,
             100 * (1 - stats["arena_bytes"] / stats["naive_bytes"])))

    main_c = os.path.join(WORK, "main.c")
    with open(main_c, "w", newline="\n") as f:
        f.write('#include <stdio.h>\n#include <math.h>\n'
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
                '    printf("exported model vs python: max diff %%.3g\\n", worst);\n'
                '    return worst < 1e-4 ? 0 : 1;\n'
                '}\n' % (",".join(cfloat(v) for v in flat(x)),
                         ",".join(cfloat(v) for v in flat(y)), y.numel, y.numel))

    exe = os.path.join(WORK, "edge_test.exe")
    r = subprocess.run(["gcc", "-O2", model_c, main_c, "-o", exe],
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stdout + r.stderr)
        return 1
    size = os.path.getsize(exe)
    r = subprocess.run([exe], capture_output=True, text=True)
    print(r.stdout.strip() + "  |  self-contained binary: %.0f KB" % (size / 1024))
    print("RESULT: " + ("PASS" if r.returncode == 0 else "FAIL"))
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
