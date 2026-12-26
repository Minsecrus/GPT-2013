#!/usr/bin/env python3
"""The other end of the cable.

With `--net wire`, QEMU sends every Ethernet frame the guest transmits as one
UDP datagram to 127.0.0.1:45470 and feeds whatever arrives on 45471 to the
guest's 82576. This module is the machine plugged into that cable: it speaks
just enough ARP, ICMP and UDP to exercise Rime OS from the outside.

    python build.py run --net wire          (in one terminal)
    python tools/wire.py ping               (in another)
    python tools/wire.py udp 4080 hello
"""

import socket
import struct
import sys
import time

HOST_PORT = 45470
GUEST_PORT = 45471


def csum(data, seed=0):
    if len(data) % 2:
        data += b"\0"
    s = seed + sum(struct.unpack("!%dH" % (len(data) // 2), data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def ip4(s):
    return socket.inet_aton(s)


class Wire:
    def __init__(self, my_ip="192.168.40.1", guest_ip="192.168.40.8", my_mac="52:54:00:12:34:56"):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", HOST_PORT))
        self.peer = ("127.0.0.1", GUEST_PORT)
        self.my_ip = ip4(my_ip)
        self.guest_ip = ip4(guest_ip)
        self.my_mac = bytes.fromhex(my_mac.replace(":", ""))
        self.guest_mac = None
        self.ip_id = 1

    def close(self):
        self.sock.close()

    # ---- raw frames ----
    def send(self, frame):
        if len(frame) < 60:
            frame += b"\0" * (60 - len(frame))
        self.sock.sendto(frame, self.peer)

    def recv(self, timeout):
        self.sock.settimeout(max(timeout, 0.001))
        try:
            data, _ = self.sock.recvfrom(4096)
            return data
        except (socket.timeout, ConnectionResetError):
            return None

    def wait_for(self, match, timeout):
        """First frame for which match(frame) returns something truthy."""
        deadline = time.perf_counter() + timeout
        while True:
            left = deadline - time.perf_counter()
            if left <= 0:
                return None
            frame = self.recv(left)
            if frame is None:
                continue
            if frame[12:14] == b"\x08\x06":
                self._answer_arp(frame)
            r = match(frame)
            if r:
                return r

    def drain(self):
        while self.recv(0.01) is not None:
            pass

    # ---- ARP ----
    def _answer_arp(self, frame):
        """The guest asks who has an address we use: tell it."""
        if len(frame) < 42:
            return
        oper, = struct.unpack("!H", frame[20:22])
        target = frame[38:42]
        if oper == 1 and (target == self.my_ip or target in getattr(self, "aliases", ())):
            reply = frame[6:12] + self.my_mac + b"\x08\x06" + struct.pack("!HHBBH", 1, 0x0800, 6, 4, 2) + \
                self.my_mac + target + frame[22:28] + frame[28:32]
            self.send(reply)

    def arp(self, timeout=2.0):
        """Resolve the guest's MAC address."""
        req = b"\xff" * 6 + self.my_mac + b"\x08\x06" + struct.pack("!HHBBH", 1, 0x0800, 6, 4, 1) + \
            self.my_mac + self.my_ip + b"\0" * 6 + self.guest_ip
        self.send(req)

        def match(f):
            if f[12:14] == b"\x08\x06" and len(f) >= 42 and f[20:22] == b"\x00\x02" and f[28:32] == self.guest_ip:
                return f[22:28]
        self.guest_mac = self.wait_for(match, timeout)
        return self.guest_mac

    # ---- IPv4 ----
    def ip_frame(self, proto, payload, src_ip=None):
        src = src_ip or self.my_ip
        hdr = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), self.ip_id, 0x4000, 64, proto, 0,
                          src, self.guest_ip)
        self.ip_id = (self.ip_id + 1) & 0xFFFF
        hdr = hdr[:10] + struct.pack("!H", csum(hdr)) + hdr[12:]
        return (self.guest_mac or b"\xff" * 6) + self.my_mac + b"\x08\x00" + hdr + payload

    def ping(self, seq=1, size=56, timeout=1.0, src_ip=None):
        """Returns the round-trip time in seconds, or None."""
        body = bytes((0x61 + i % 26) for i in range(size))
        icmp = struct.pack("!BBHHH", 8, 0, 0, 0x4242, seq) + body
        icmp = icmp[:2] + struct.pack("!H", csum(icmp)) + icmp[4:]
        frame = self.ip_frame(1, icmp, src_ip)

        def match(f):
            if f[12:14] != b"\x08\x00" or len(f) < 42 or f[23] != 1:
                return None
            ihl = (f[14] & 0xF) * 4
            p = f[14 + ihl:]
            if p[0] == 0 and struct.unpack("!HH", p[4:8]) == (0x4242, seq) and csum(p[:8 + size]) == 0 \
                    and p[8:8 + size] == body:
                return time.perf_counter()
        t0 = time.perf_counter()
        self.send(frame)
        t1 = self.wait_for(match, timeout)
        return t1 - t0 if t1 else None

    def udp_frame(self, dport, payload, sport=5555, src_ip=None):
        src = src_ip or self.my_ip
        udp = struct.pack("!HHHH", sport, dport, 8 + len(payload), 0) + payload
        pseudo = sum(struct.unpack("!4H", src + self.guest_ip)) + 17 + len(udp)
        c = csum(udp, pseudo) or 0xFFFF
        udp = udp[:6] + struct.pack("!H", c) + udp[8:]
        return self.ip_frame(17, udp, src_ip)

    def udp(self, dport, payload, sport=5555, timeout=1.0, src_ip=None):
        """Send a datagram; returns (payload, seconds) of the reply to `sport`, or None."""
        def match(f):
            if f[12:14] != b"\x08\x00" or len(f) < 42 or f[23] != 17:
                return None
            ihl = (f[14] & 0xF) * 4
            p = f[14 + ihl:]
            sp, dp, ln, _ = struct.unpack("!HHHH", p[:8])
            if dp == sport and sp == dport:
                return (p[8:ln], time.perf_counter())
        t0 = time.perf_counter()
        self.send(self.udp_frame(dport, payload, sport, src_ip))
        r = self.wait_for(match, timeout)
        return (r[0], r[1] - t0) if r else None


def main():
    w = Wire()
    try:
        mac = w.arp()
        if not mac:
            print("no ARP answer from 192.168.40.8: is Rime OS running with --net wire?")
            return 1
        print("192.168.40.8 is at " + ":".join("%02x" % b for b in mac))
        what = sys.argv[1] if len(sys.argv) > 1 else "ping"
        if what == "ping":
            n = int(sys.argv[2]) if len(sys.argv) > 2 else 4
            for seq in range(1, n + 1):
                rtt = w.ping(seq)
                if rtt is None:
                    print("icmp_seq=%d: no reply" % seq)
                else:
                    print("64 bytes from 192.168.40.8: icmp_seq=%d ttl=64 time=%.3f ms" % (seq, rtt * 1000))
                time.sleep(0.2)
        elif what == "udp":
            port = int(sys.argv[2])
            payload = (sys.argv[3] if len(sys.argv) > 3 else "hello").encode()
            r = w.udp(port, payload)
            print("no reply" if r is None else "reply %r in %.3f ms" % (r[0], r[1] * 1000))
        else:
            print(__doc__)
    finally:
        w.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
