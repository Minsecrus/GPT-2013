#!/usr/bin/env python3
"""Turn kernel addresses into function names.

    python tools/symbolize.py ffffffff80103251 ffffffff8010d338 ...
    python tools/symbolize.py < build/serial.log      (annotates a panic backtrace)

Uses build/kernel.sym, which build.py writes next to the kernel image.
"""
import bisect
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    syms = []
    with open(os.path.join(ROOT, "build", "kernel.sym")) as f:
        for line in f:
            parts = line.split()
            if len(parts) == 3 and parts[1] in "tT":
                syms.append((int(parts[0], 16), parts[2]))
    syms.sort()
    return syms


def lookup(syms, addr):
    i = bisect.bisect_right(syms, (addr, "\xff")) - 1
    if i < 0:
        return "?"
    base, name = syms[i]
    return "%s+0x%x" % (name, addr - base)


def main():
    syms = load()
    if len(sys.argv) > 1:
        for a in sys.argv[1:]:
            print("%s  %s" % (a, lookup(syms, int(a, 16))))
        return
    for line in sys.stdin:
        sys.stdout.write(line)
        if "backtrace:" in line or " rip " in line:
            for a in re.findall(r"\bffffffff8[0-9a-f]{7}\b", line):
                print("    %s  %s" % (a, lookup(syms, int(a, 16))))


if __name__ == "__main__":
    main()
