#!/usr/bin/env python3
"""Drive a running Rime OS through its serial console.

As a library: Session boots build/rime.img under QEMU with the serial port on
a TCP socket, waits for the shell prompt, and runs commands.

As a script, for poking at the system by hand:

    python tools/rimetest.py "ps" "hello world" "crash null"

`python build.py test` calls main() below, which runs the self-checks.
"""

import os
import re
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build")
PROMPT = "rime@neu-408:/# "
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class Session:
    def __init__(self, img, args, qemu_cmd, extra=(), port=45460, boot_timeout=60):
        self.log = open(os.path.join(OUT, "serial.log"), "w", encoding="utf-8", newline="\n")
        cmd = qemu_cmd(img, args, ["-display", "none",
                                   "-serial", "tcp:127.0.0.1:%d,server=on,wait=on" % port] + list(extra))
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        deadline = time.time() + 15
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=1)
                break
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError("QEMU exited: " + self.proc.stderr.read().decode(errors="replace"))
                if time.time() > deadline:
                    raise
                time.sleep(0.1)
        self.sock.settimeout(0.2)
        self.buf = ""
        try:
            self.boot = self.expect(PROMPT, boot_timeout)
        except BaseException:
            self.close()                    # never leave a QEMU behind holding the image
            raise

    def _pump(self):
        try:
            data = self.sock.recv(65536)
        except socket.timeout:
            return False
        except OSError:
            return False
        if not data:
            return False
        text = data.decode("utf-8", errors="replace").replace("\r", "")
        self.log.write(text)
        self.log.flush()
        self.buf += text
        return True

    def expect(self, what, timeout=20):
        """Wait until `what` shows up; return everything before it."""
        deadline = time.time() + timeout
        while True:
            i = self.buf.find(what)
            if i >= 0:
                out = self.buf[:i]
                self.buf = self.buf[i + len(what):]
                return ANSI.sub("", out)
            if time.time() > deadline:
                raise TimeoutError("timed out waiting for %r; got:\n%s" % (what, ANSI.sub("", self.buf)[-2000:]))
            if self.proc.poll() is not None and not self._pump():
                raise RuntimeError("QEMU exited while waiting for %r; got:\n%s" % (what, self.buf[-2000:]))
            self._pump()

    def send(self, text):
        for ch in text:                     # the guest UART has a 16-byte FIFO: go gently
            self.sock.sendall(ch.encode())
            time.sleep(0.004)

    def run(self, command, timeout=30):
        """Type a command, wait for the next prompt, return its output."""
        self.send(command + "\n")
        out = self.expect(PROMPT, timeout)
        lines = out.split("\n")
        if lines and lines[0].strip() == command.strip():   # drop the echo
            lines = lines[1:]
        return "\n".join(lines).rstrip("\n")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass
        self.proc.kill()
        self.proc.wait()
        self.log.close()


class Check:
    def __init__(self):
        self.failed = []
        self.passed = 0

    def ok(self, name, cond, detail=""):
        if cond:
            self.passed += 1
            print("  ok    " + name)
        else:
            self.failed.append(name)
            print("  FAIL  " + name)
            if detail:
                for line in str(detail).strip().split("\n")[-25:]:
                    print("        | " + line)


def main(img, args, qemu_cmd):
    import checks
    return checks.run_all(img, args, qemu_cmd, Session, Check)


if __name__ == "__main__":
    sys.path.insert(0, ROOT)
    import argparse
    import build

    ap = argparse.ArgumentParser()
    ap.add_argument("--smp", type=int, default=4)
    ap.add_argument("--mem", type=int, default=4096)
    ap.add_argument("--net", default="user")
    ap.add_argument("--accel", default="")
    ap.add_argument("--timeout", type=float, default=40)
    ap.add_argument("--debug", default="")
    ap.add_argument("commands", nargs="*")
    a = ap.parse_args()
    extra = ["-d", a.debug, "-D", os.path.join(OUT, "qemu.log")] if a.debug else []
    s = Session(os.path.join(OUT, "rime.img"), a, build.qemu_cmd, extra)
    try:
        print(s.boot.rstrip())
        for c in a.commands:
            print(PROMPT + c)
            print(s.run(c, a.timeout))
    finally:
        s.close()
