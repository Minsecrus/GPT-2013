"""Rime OS self-checks: `python build.py test`.

Two boots of the real image under QEMU. The first has a NAT network (the
guest can ping its gateway); the second has a virtual cable whose other end
is tools/wire.py, so the guest can be pinged and probed from outside.
"""

import re
import time

import wire

BOOT_SCREEN = [
    "x86_64 Bare-Metal]",
    "[MMU] 4-level paging online",
    "[SMP] ",
    "[CAP] Capability object table initialized",
    "[RING] rime_ring lockless SQ/CQ ready per-core",
    "[NIC] Intel 82576 Gigabit PHY up | eBPF-RX hook attached",
]


def number(pattern, text, default=-1):
    m = re.search(pattern, text)
    return int(m.group(1)) if m else default


def free_mib(s):
    return number(r"(\d+) MiB free", s.run("mem"))


def local_checks(s, c, ncpus):
    c.ok("boot: the six lines of the boot screen", all(l in s.boot for l in BOOT_SCREEN), s.boot)
    m = re.search(r"bpf: self-test (\d+)/(\d+) passed", s.boot)
    c.ok("boot: eBPF verifier/interpreter/JIT self-test", bool(m) and m.group(1) == m.group(2), s.boot)
    smp_line = "[SMP] %d physical CPU cores awakened" % ncpus if ncpus > 1 else "[SMP] 1 physical CPU core (BSP only)"
    c.ok("boot: all cores came up", smp_line in s.boot, s.boot)

    out = s.run("ps")
    c.ok("ps: init and sh are running", " init" in out and " sh" in out, out)
    out = s.run("hello rime")
    c.ok("spawn: a program runs and gets its arguments", "hello from user space rime" in out, out)
    out = s.run("ls")
    c.ok("fs: directory listing", "bin/sh" in out and "etc/motd" in out, out)
    out = s.run("cat etc/motd")
    c.ok("fs: file read through a ring", "Rime" in out, out)

    for core in range(1, ncpus):
        out = s.run("on %d hello from-core-%d" % (core, core))
        c.ok("thread-per-core: spawn on core %d and wait across cores" % core,
             "from-core-%d" % core in out, out)

    out = s.run("without sysinfo hello")
    c.ok("capabilities: a withheld capability is simply not there", "no sysinfo capability" in out, out)
    out = s.run("without console hello")
    c.ok("capabilities: no console, no output", "hello from user space" not in out, out)
    out = s.run("caps")
    c.ok("capabilities: table lists console, mempool, net, ring",
         all(w in out for w in ("console", "mempool", "net", "ring")), out)

    before = free_mib(s)
    for how, what in (("null", "page fault"), ("kernel", "page fault"), ("priv", "general protection"),
                      ("exec", "page fault"), ("stack", "page fault")):
        out = s.run("crash " + how)
        c.ok("isolation: crash %s kills only the program" % how, what in out and "still alive" not in out, out)
    out = s.run("limit 8 memstress")
    c.ok("memory pool: the limit holds", "the pool said: out of memory" in out and ", 0 errors" in out, out)
    out = s.run("memstress 48", timeout=60)
    c.ok("memory: 48 MiB allocated, verified, released", "got 48 MiB" in out and ", 0 errors" in out, out)
    after = free_mib(s)
    c.ok("memory: nothing leaked by exited programs", before > 0 and after >= before - 1,
         "free before %d MiB, after %d MiB" % (before, after))

    out = s.run("ringbench 4000", timeout=90)
    single = number(r"one by one .* (\d+) kernel entries", out)
    batched = number(r"batched .* (\d+) kernel entries", out)
    polled = number(r"polled .* (\d+) kernel entries", out)
    c.ok("rime_ring: one kernel entry per operation when used naively", single >= 4000, out)
    c.ok("rime_ring: batching cuts kernel entries by 30x or more", 0 < batched <= single // 30, out)
    c.ok("rime_ring: a polled ring needs no kernel entry at all", 0 <= polled <= 8, out)
    if ncpus > 1:
        c.ok("rime_ring: the polled ring's kernel half ran on another core", "was serviced by core" in out, out)

    s.send("spin 60\n")
    s.expect("busy for 60 s", 10)
    time.sleep(0.5)
    s.send("\x03")
    out = s.expect(wire_prompt(), 10)
    c.ok("shell: Ctrl-C kills the foreground program", "^C" in out, out)

    for case, why in (("no-bounds", "data_end"), ("loop", "loop"), ("null", "NULL"), ("leak", "verdict"),
                      ("uninit", "before it was written")):
        out = s.run("bpf try " + case)
        c.ok("verifier: refuses %s" % case, "refused" in out and why in out, out)

    out = s.run("ping 192.168.40.2 3", timeout=30)
    c.ok("net: ARP + ICMP echo to the gateway", "3 sent, 3 received" in out, out)
    out = s.run("net")
    c.ok("net: link up, hook counting", "link up" in out and number(r"hook: pass (\d+)", out) >= 3, out)
    out = s.run("monitor on")
    out = s.run("cores")
    c.ok("cores: per-core statistics", out.count("%") >= ncpus, out)
    s.run("monitor off")


def wire_prompt():
    from rimetest import PROMPT
    return PROMPT


def wire_checks(s, c, w, ncpus):
    mac = w.arp()
    c.ok("wire: the guest answers ARP for 192.168.40.8", mac == bytes.fromhex("525400400808"), repr(mac))
    if not mac:
        return

    rtts = [w.ping(seq) for seq in range(1, 11)]
    good = [r for r in rtts if r is not None]
    c.ok("wire: ping 192.168.40.8 from outside, 10 of 10", len(good) == 10, rtts)
    if good:
        print("        ping round trip: min %.0f us, median %.0f us" %
              (min(good) * 1e6, sorted(good)[len(good) // 2] * 1e6))

    # UDP echo through a ring
    s.send("udpecho 4080 40\n")
    s.expect("listening on UDP port 4080", 10)
    ok = 0
    for i in range(40):
        payload = ("datagram %d " % i).encode() * (1 + i % 5)
        r = w.udp(4080, payload, sport=6000 + i)
        ok += bool(r and r[0] == payload)
    out = s.expect(wire_prompt(), 10)
    c.ok("wire: 40 UDP datagrams echoed by a user process", ok == 40 and "echoed 40 datagrams" in out,
         "%d/40\n%s" % (ok, out))

    # the same, with the ring polled by another core: no system call per datagram
    s.send("udpecho -p 4080 60\n")
    s.expect("listening on UDP port 4080", 10)
    time.sleep(0.2)
    ok = 0
    rt = []
    for i in range(60):
        payload = ("polled %d " % i).encode() * (1 + i % 7)
        r = w.udp(4080, payload, sport=8000 + i)
        if r and r[0] == payload:
            ok += 1
            rt.append(r[1])
    out = s.expect(wire_prompt(), 10)
    calls = number(r"with (\d+) system calls", out)
    c.ok("wire: 60 datagrams echoed through a polled ring, bound socket and buffer",
         ok == 60 and 0 <= calls <= 30, "%d/60, %d system calls\n%s" % (ok, calls, out))
    if rt:
        print("        polled UDP echo round trip: min %.0f us, median %.0f us" %
              (min(rt) * 1e6, sorted(rt)[len(rt) // 2] * 1e6))

    # kill a polled server in mid-flight; its port must become free again
    s.send("udpecho -p 4080\n")
    s.expect("listening on UDP port 4080", 10)
    for i in range(5):
        w.udp(4080, b"about to die", sport=8500 + i)
    s.send("\x03")
    s.expect(wire_prompt(), 10)
    time.sleep(0.3)
    s.send("udpecho 4080 3\n")
    s.expect("listening on UDP port 4080", 10)
    ok = sum(bool(w.udp(4080, b"again %d" % i, sport=8600 + i)) for i in range(3))
    out = s.expect(wire_prompt(), 10)
    c.ok("wire: killing a polled server frees its port, ring and socket", ok == 3 and "echoed 3" in out,
         "%d/3\n%s" % (ok, out))

    # receive-side scaling: many flows should land on more than one queue
    for i in range(64):
        w.send(w.udp_frame(9, b"x" * 20, sport=10000 + i * 7))
    time.sleep(0.3)
    out = s.run("net")
    m = re.search(r"rx per queue:((?: \d+)+)", out)
    queues = [int(x) for x in m.group(1).split()] if m else []
    if ncpus > 1:
        c.ok("wire: RSS spreads flows over the per-core queues", sum(1 for q in queues if q > 4) >= 2, out)

    # the packet hook
    out = s.run("bpf drop-icmp")
    c.ok("hook: drop-icmp verified, compiled and attached", "attached" in out and "verified" in out, out)
    lost = [w.ping(100 + i, timeout=0.3) for i in range(3)]
    c.ok("hook: pings are now dropped in the driver", lost == [None, None, None], lost)
    out = s.run("bpf stats")
    c.ok("hook: the per-core map counted them", number(r"(\d+) packets so far", out) == 3, out)
    r = w.udp(4080, b"still here?", timeout=0.2)
    out = s.run("bpf off")
    c.ok("hook: detach restores ping", w.ping(200) is not None, out)

    out = s.run("bpf bounce 9000")
    r = w.udp(9000, b"bounce me", sport=7777)
    c.ok("hook: UDP echoed from inside the driver (TX verdict)", bool(r) and r[0] == b"bounce me", (out, r))
    if r:
        print("        in-driver echo round trip: %.0f us" % (r[1] * 1e6))

    out = s.run("bpf count-src")
    w.aliases = [wire.ip4("192.168.40.50"), wire.ip4("192.168.40.51")]
    w.ping(300)
    w.ping(301, src_ip=wire.ip4("192.168.40.50"))
    w.ping(302, src_ip=wire.ip4("192.168.40.51"))
    w.ping(303, src_ip=wire.ip4("192.168.40.51"))
    out = s.run("bpf stats")
    c.ok("hook: per-source hash map, summed across cores",
         all(ip in out for ip in ("192.168.40.1 ", "192.168.40.50", "192.168.40.51")), out)
    s.run("bpf off")


def run_all(img, args, qemu_cmd, Session, Check):
    c = Check()
    only = args.only

    if only in ("", "local"):
        print("boot 1: %d cores, NAT network" % args.smp)
        args.net = "user"
        s = Session(img, args, qemu_cmd)
        try:
            local_checks(s, c, args.smp)
        except Exception as e:              # a hang or crash is a failed check, not a traceback
            c.ok("session survived", False, e)
        finally:
            s.close()

    if only in ("", "wire"):
        print("boot 2: %d cores, virtual cable to tools/wire.py" % args.smp)
        args.net = "wire"
        w = wire.Wire()
        s = None
        try:
            s = Session(img, args, qemu_cmd)
            wire_checks(s, c, w, args.smp)
        except Exception as e:
            c.ok("session survived", False, e)
        finally:
            if s:
                s.close()
            w.close()

    print("%d passed, %d failed" % (c.passed, len(c.failed)))
    return 1 if c.failed else 0
