"""The fused attention kernel vs the composed path (chapter 39).

Both compute softmax(QK^T * scale) V. The composed path materialises the
L x L score matrix (two GEMMs and a softmax over it); the fused kernel
streams one output row at a time with an online softmax and never allocates
the score matrix at all.

Chapter 39's "单卡吞吐甩开一倍以上" is a GPU memory-bandwidth story. On a
CPU with these naive kernels the honest result is different - run it and
see. What survives the port is the *memory* claim, which this prints too.

    python examples/attn_bench.py [--quick]
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rimegrad as rg
from rimegrad import F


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


def bench(B, H, L, D, reps):
    rg.manual_seed(39)
    q, k, v = (rg.randn(B, H, L, D) for _ in range(3))
    with rg.no_grad():
        a = F.attention(q, k, v, fused=True)
        b = F.attention(q, k, v, fused=False)
        diff = max(abs(x - y) for x, y in zip(flat(a), flat(b)))

        t0 = time.perf_counter()
        for _ in range(reps):
            F.attention(q, k, v, fused=True)
        fused = (time.perf_counter() - t0) / reps

        t0 = time.perf_counter()
        for _ in range(reps):
            F.attention(q, k, v, fused=False)
        composed = (time.perf_counter() - t0) / reps

    scores_mb = B * H * L * L * 4 / 1e6            # what the composed path allocates
    flops = 4.0 * B * H * L * L * D
    print("%4d x %d x %4d x %3d | fused %8.1f ms (%5.2f GFLOP/s) | composed %8.1f ms"
          " | ratio %.2fx | scores skipped: %.1f MB | max diff %.1e"
          % (B, H, L, D, fused * 1e3, flops / fused / 1e9, composed * 1e3,
             composed / fused, scores_mb * 2, diff))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    print("   B x H x    L x   D | (CPU, single thread; only the ratio means anything)")
    sizes = [(1, 8, 128, 64), (1, 8, 256, 64), (1, 8, 512, 64)]
    if not args.quick:
        sizes.append((1, 8, 1024, 64))
    for B, H, L, D in sizes:
        bench(B, H, L, D, reps=2 if L >= 512 else 4)


if __name__ == "__main__":
    main()
