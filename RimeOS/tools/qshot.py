#!/usr/bin/env python3
"""Boot build/rime.img headless for a few seconds, save the serial log and a
screenshot of the framebuffer, then quit QEMU.

    python tools/qshot.py [--wait SECONDS] [--smp N] [--mem MiB] [--keys "text"] [-- extra qemu args]

Outputs: build/serial.log, build/screen.png
"""

import argparse
import os
import socket
import struct
import subprocess
import sys
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build")
sys.path.insert(0, ROOT)
import build  # noqa: E402


def ppm_to_png(ppm_path, png_path):
    with open(ppm_path, "rb") as f:
        data = f.read()
    # P6\n<w> <h>\n<max>\n<rgb...>
    parts = []
    pos = 0
    while len(parts) < 4:
        while data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b"#":
            pos = data.index(b"\n", pos) + 1
            continue
        end = pos
        while not data[end:end + 1].isspace():
            end += 1
        parts.append(data[pos:end])
        pos = end
    pos += 1
    w, h = int(parts[1]), int(parts[2])
    raw = data[pos:pos + w * h * 3]
    rows = b"".join(b"\0" + raw[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b"")
    with open(png_path, "wb") as f:
        f.write(png)
    return w, h


class Monitor:
    """QEMU human monitor over TCP."""

    def __init__(self, port):
        deadline = time.time() + 10
        while True:
            try:
                self.s = socket.create_connection(("127.0.0.1", port), timeout=2)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.1)
        self.s.settimeout(0.5)
        self._drain()

    def _drain(self):
        buf = b""
        try:
            while True:
                d = self.s.recv(65536)
                if not d:
                    break
                buf += d
        except OSError:
            pass
        return buf

    def cmd(self, line, settle=0.3):
        self.s.sendall(line.encode() + b"\n")
        time.sleep(settle)
        return self._drain().decode(errors="replace")


KEYMAP = {" ": "spc", "\n": "ret", "-": "minus", ".": "dot", "/": "slash", "=": "equal",
          ",": "comma", ";": "semicolon", "'": "apostrophe", "[": "bracket_left",
          "]": "bracket_right", "\\": "backslash", "`": "grave_accent", "\t": "tab"}
SHIFTED = {"_": "minus", "|": "backslash", ":": "semicolon", "!": "1", "@": "2", "#": "3", "$": "4",
           "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0", "+": "equal", "?": "slash",
           ">": "dot", "<": "comma", '"': "apostrophe", "~": "grave_accent", "{": "bracket_left",
           "}": "bracket_right"}


def send_keys(mon, text):
    for ch in text:
        if ch in KEYMAP:
            key = KEYMAP[ch]
        elif ch in SHIFTED:
            key = "shift-" + SHIFTED[ch]
        elif ch.isupper():
            key = "shift-" + ch.lower()
        else:
            key = ch
        mon.cmd("sendkey " + key, settle=0.04)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=float, default=6.0)
    ap.add_argument("--smp", type=int, default=4)
    ap.add_argument("--mem", type=int, default=4096)
    ap.add_argument("--net", default="user")
    ap.add_argument("--accel", default="")
    ap.add_argument("--keys", default="", help="text typed on the PS/2 keyboard after boot (\\n = Enter)")
    ap.add_argument("--after", type=float, default=2.0, help="seconds to wait after typing")
    ap.add_argument("--debug", default="", help="QEMU -d flags, logged to build/qemu.log")
    ap.add_argument("--out", default=os.path.join(OUT, "screen.png"))
    ap.add_argument("extra", nargs="*")
    args = ap.parse_args()

    img = os.path.join(OUT, "rime.img")
    serial = os.path.join(OUT, "serial.log")
    ppm = os.path.join(OUT, "screen.ppm")
    for p in (serial, ppm):
        if os.path.exists(p):
            os.remove(p)
    port = 45454
    extra = ["-display", "none", "-serial", "file:" + serial,
             "-monitor", "tcp:127.0.0.1:%d,server=on,wait=off" % port]
    if args.debug:
        extra += ["-d", args.debug, "-D", os.path.join(OUT, "qemu.log")]
    cmd = build.qemu_cmd(img, args, extra + args.extra)
    proc = subprocess.Popen(cmd)
    try:
        mon = Monitor(port)
        time.sleep(args.wait)
        if args.keys:
            send_keys(mon, args.keys.replace("\\n", "\n"))
            time.sleep(args.after)
        mon.cmd("screendump " + ppm.replace("\\", "/"), settle=0.8)
        try:
            mon.cmd("quit", settle=0.2)
        except OSError:
            pass
    finally:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    if os.path.exists(ppm):
        w, h = ppm_to_png(ppm, args.out)
        print("screenshot %dx%d -> %s" % (w, h, args.out))
    if os.path.exists(serial):
        with open(serial, "r", encoding="utf-8", errors="replace") as f:
            sys.stdout.write(f.read())


if __name__ == "__main__":
    main()
