#!/usr/bin/env python3
"""RimeGrad build and test driver.

    python build.py                build the C kernels (also happens on import)
    python build.py test           the whole test suite
    python build.py demo-defect    residual defect QC (chapter 24)   [--quick]
    python build.py demo-go        9x9 self-play Go (chapter 26)     [--quick]
    python build.py demo-attn      fused attention bench (chapter 39)[--quick]
    python build.py demo-export    zero-dependency C export (ch 34/37)
    python build.py clean

Needs gcc and Python 3; numpy only for the test oracles.
"""

import argparse
import os
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))

DEMOS = {
    "demo-defect": os.path.join("examples", "defect_resnet.py"),
    "demo-go": os.path.join("examples", "go9", "selfplay.py"),
    "demo-attn": os.path.join("examples", "attn_bench.py"),
    "demo-export": os.path.join("examples", "export_demo.py"),
}


def main():
    ap = argparse.ArgumentParser(description="RimeGrad build driver")
    ap.add_argument("action", nargs="?", default="build",
                    choices=["build", "test"] + sorted(DEMOS) + ["clean"])
    ap.add_argument("--quick", action="store_true", help="smaller, faster demo settings")
    args = ap.parse_args()

    if args.action == "clean":
        shutil.rmtree(os.path.join(ROOT, "build"), ignore_errors=True)
        for dirpath, dirnames, _ in os.walk(ROOT):
            if "__pycache__" in dirnames:
                shutil.rmtree(os.path.join(dirpath, "__pycache__"), ignore_errors=True)
        return 0

    sys.path.insert(0, ROOT)
    from rimegrad import _cnative
    _cnative.lib()                              # builds the DLL if it is stale

    if args.action == "build":
        print("kernels ready: %s" % _cnative.DLL)
        return 0

    if args.action == "test":
        suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"))
        result = unittest.TextTestRunner(verbosity=1).run(suite)
        return 0 if result.wasSuccessful() else 1

    cmd = [sys.executable, os.path.join(ROOT, DEMOS[args.action])]
    if args.quick and args.action != "demo-export":
        cmd.append("--quick")
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
