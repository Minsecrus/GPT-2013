#!/usr/bin/env python3
"""Rime OS build driver.

    python build.py              build build/rime.img
    python build.py run          build, then boot it in QEMU (window + serial on stdio)
    python build.py run --headless
    python build.py test         build, boot headless and run the self-checks
    python build.py clean

    python build.py run --net wire   the NIC is a cable to tools/wire.py

Needs: gcc + ld + objcopy + nm from MinGW-w64 (the link steps are written for
its PE linker), nasm, and qemu-system-x86_64 8.0 or later for run/test.

The kernel is linked as a higher-half PE image and flattened with objcopy;
user programs are linked the same way and repackaged as static ELF64. The
boot image is  [MBR][stage 2][kernel][initrd].
"""

import argparse
import concurrent.futures as cf
import os
import shutil
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "build")

CC = os.environ.get("RIME_CC", "gcc")
LD = os.environ.get("RIME_LD", "ld")
OBJCOPY = os.environ.get("RIME_OBJCOPY", "objcopy")
NM = os.environ.get("RIME_NM", "nm")
NASM = os.environ.get("RIME_NASM", "nasm")

KERNEL_BASE = 0xFFFFFFFF80000000
KERNEL_PHYS = 0x00100000
USER_BASE = 0x00400000
SECTOR = 512
STAGE2_SECTORS = 63
WIRE_HOST_PORT = 45470                  # tools/wire.py listens here
WIRE_GUEST_PORT = 45471                 # QEMU's end of the virtual cable

COMMON_CFLAGS = [
    "-std=c11", "-ffreestanding", "-nostdlib", "-nostdinc",
    "-mabi=sysv",                       # System V calling convention everywhere
    "-fno-stack-protector", "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
    "-mno-stack-arg-probe", "-fno-ident", "-fno-strict-aliasing", "-fno-common",
    "-fno-omit-frame-pointer", "-fno-tree-loop-distribute-patterns",
    "-O2", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-sign-compare",
    "-Werror=implicit-function-declaration", "-Werror=return-type",
    "-I" + os.path.join(ROOT, "include"),
]
KERNEL_CFLAGS = COMMON_CFLAGS + [
    "-mno-red-zone", "-mno-80387", "-mno-mmx", "-mno-sse", "-mno-sse2",
    "-D__RIME_KERNEL__", "-I" + os.path.join(ROOT, "kernel"),
]
USER_CFLAGS = COMMON_CFLAGS + ["-I" + os.path.join(ROOT, "user", "lib")]

LD_COMMON = ["--disable-dynamicbase", "--disable-reloc-section", "--subsystem", "native", "-nostdlib"]


def log(msg):
    print(msg, flush=True)


def run(cmd, **kw):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)
    if r.returncode != 0:
        sys.stdout.write(" ".join(cmd) + "\n" + r.stdout)
        raise SystemExit(1)
    if r.stdout.strip():
        sys.stdout.write(r.stdout)
    return r.stdout


def newer(src, dst):
    return not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst)


def deps_changed(obj):
    """True if obj is missing or any file listed in its .d file is newer."""
    dep = obj + ".d"
    if not os.path.exists(obj) or not os.path.exists(dep):
        return True
    t = os.path.getmtime(obj)
    if os.path.getmtime(__file__) > t:
        return True
    with open(dep, "r", encoding="utf-8", errors="replace") as f:
        text = f.read().replace("\\\n", " ")
    for part in text.split(":", 1)[-1].split() if ":" in text else []:
        part = part.replace("\\ ", " ")
        if part.endswith(":"):
            continue
        if not os.path.exists(part) or os.path.getmtime(part) > t:
            return True
    return False


def compile_c(src, obj, flags):
    cmd = [CC] + flags + ["-MMD", "-MF", obj + ".d", "-c", src, "-o", obj]
    stamp = obj + ".cmd"                # rebuild when the command line changes, too
    line = " ".join(cmd)
    same = os.path.exists(stamp) and open(stamp, encoding="utf-8").read() == line
    if same and not deps_changed(obj):
        return False
    os.makedirs(os.path.dirname(obj), exist_ok=True)
    run(cmd)
    with open(stamp, "w", encoding="utf-8") as f:
        f.write(line)
    return True


def assemble(src, obj, fmt, extra=()):
    if not newer(src, obj) and os.path.getmtime(__file__) < os.path.getmtime(obj):
        return False
    os.makedirs(os.path.dirname(obj), exist_ok=True)
    run([NASM, "-f", fmt, "-I", os.path.dirname(src) + os.sep] + list(extra) + [src, "-o", obj])
    return True


def sources(subdir, exts):
    d = os.path.join(ROOT, subdir)
    if not os.path.isdir(d):
        return []
    return sorted(os.path.join(d, f) for f in os.listdir(d) if os.path.splitext(f)[1] in exts)


def build_objects(srcs, outdir, cflags):
    jobs = []
    objs = []
    with cf.ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        for src in srcs:
            base = os.path.splitext(os.path.basename(src))[0]
            if src.endswith(".c"):
                obj = os.path.join(outdir, base + ".o")
                jobs.append(pool.submit(compile_c, src, obj, cflags))
            else:
                obj = os.path.join(outdir, base + ".asm.o")
                jobs.append(pool.submit(assemble, src, obj, "win64"))
            objs.append(obj)
        for j in jobs:
            j.result()
    return objs


def symbols(image):
    syms = {}
    for line in subprocess.run([NM, image], stdout=subprocess.PIPE, text=True).stdout.splitlines():
        parts = line.split()
        if len(parts) == 3:
            try:
                syms[parts[2]] = int(parts[0], 16)
            except ValueError:
                pass
    return syms


# --------------------------------------------------------------------------
# kernel
# --------------------------------------------------------------------------

def build_kernel(version):
    outdir = os.path.join(OUT, "kernel")
    flags = KERNEL_CFLAGS + ['-DRIME_VERSION="%s"' % version]
    objs = build_objects(sources("kernel", {".c", ".asm"}) + sources("lib", {".c"}), outdir, flags)
    entry = os.path.join(outdir, "entry.asm.o")
    objs.remove(entry)
    pe = os.path.join(OUT, "kernel.pe")
    run([LD, "-T", os.path.join(ROOT, "kernel", "kernel.ld"),
         "--image-base=0x%X" % KERNEL_BASE, "-e", "kstart",
         "-Map", os.path.join(OUT, "kernel.map"), "-o", pe, entry] + objs + LD_COMMON)
    binf = os.path.join(OUT, "kernel.bin")
    run([OBJCOPY, "-O", "binary", pe, binf])
    with open(os.path.join(OUT, "kernel.sym"), "w") as f:
        f.write(subprocess.run([NM, "-n", pe], stdout=subprocess.PIPE, text=True).stdout)
    syms = symbols(pe)
    start = KERNEL_BASE + KERNEL_PHYS
    if syms.get("kstart") != start:
        raise SystemExit("kernel entry is not at the start of the image")
    with open(binf, "rb") as f:
        head = f.read(16)
    if head[8:16] != b"RIMEKRNL":
        raise SystemExit("kernel header magic missing")
    memsz = syms["__kernel_end"] - start
    return binf, memsz


# --------------------------------------------------------------------------
# user space: PE link at 0x400000, then repackage as a static ELF64
# --------------------------------------------------------------------------

def pe_to_elf(pe_path, elf_path):
    with open(pe_path, "rb") as f:
        pe = f.read()
    peoff = struct.unpack_from("<I", pe, 0x3C)[0]
    if pe[peoff:peoff + 4] != b"PE\0\0":
        raise SystemExit("not a PE image: " + pe_path)
    nsec, = struct.unpack_from("<H", pe, peoff + 6)
    optsz, = struct.unpack_from("<H", pe, peoff + 20)
    opt = peoff + 24
    entry_rva, = struct.unpack_from("<I", pe, opt + 16)
    image_base, = struct.unpack_from("<Q", pe, opt + 24)
    segs = []
    sec = opt + optsz
    for i in range(nsec):
        name, vsize, vaddr, rawsz, rawptr, _, _, _, _, chars = struct.unpack_from(
            "<8sIIIIIIHHI", pe, sec + 40 * i)
        if chars & 0x02000000 or vsize == 0:          # discardable / empty
            continue
        data = pe[rawptr:rawptr + min(rawsz, vsize)] if rawptr else b""
        flags = (4 if chars & 0x40000000 else 0) | (2 if chars & 0x80000000 else 0) | \
                (1 if chars & 0x20000000 else 0)
        segs.append((image_base + vaddr, vsize, data, flags or 4))
    segs.sort()
    ehsize, phsize = 64, 56
    off = (ehsize + phsize * len(segs) + 0xFFF) & ~0xFFF
    phdrs = b""
    blobs = []
    for vaddr, memsz, data, flags in segs:
        if vaddr & 0xFFF:
            raise SystemExit("unaligned section in " + pe_path)
        phdrs += struct.pack("<IIQQQQQQ", 1, flags, off, vaddr, vaddr, len(data), memsz, 0x1000)
        blobs.append((off, data))
        off = (off + len(data) + 0xFFF) & ~0xFFF
    ident = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\0" * 8
    ehdr = ident + struct.pack("<HHIQQQIHHHHHH", 2, 62, 1, image_base + entry_rva,
                               ehsize, 0, 0, ehsize, phsize, len(segs), 0, 0, 0)
    out = bytearray(off)
    out[0:len(ehdr)] = ehdr
    out[ehsize:ehsize + len(phdrs)] = phdrs
    for o, data in blobs:
        out[o:o + len(data)] = data
    while len(out) > 0x1000 and out[-1] == 0 and len(out) > blobs[-1][0] + len(blobs[-1][1]):
        del out[-1]
    with open(elf_path, "wb") as f:
        f.write(out)


def build_user():
    """Returns a list of (name-in-initrd, path)."""
    libdir = os.path.join(OUT, "user", "lib")
    libobjs = build_objects(sources(os.path.join("user", "lib"), {".c", ".asm"}) + sources("lib", {".c"}),
                            libdir, USER_CFLAGS)
    files = []
    bindir = os.path.join(OUT, "user", "bin")
    os.makedirs(bindir, exist_ok=True)
    progs = sources(os.path.join("user", "bin"), {".c"})
    objs = build_objects(progs, bindir, USER_CFLAGS)
    crt0 = [o for o in libobjs if os.path.basename(o) == "crt0.asm.o"]
    rest = [o for o in libobjs if o not in crt0]
    for src, obj in zip(progs, objs):
        name = os.path.splitext(os.path.basename(src))[0]
        pe = os.path.join(bindir, name + ".pe")
        run([LD, "-T", os.path.join(ROOT, "user", "user.ld"), "--image-base=0x%X" % USER_BASE,
             "-e", "_start", "-o", pe] + crt0 + [obj] + rest + LD_COMMON)
        elf = os.path.join(bindir, name)
        pe_to_elf(pe, elf)
        files.append(("bin/" + name, elf))
    etc = os.path.join(ROOT, "user", "etc")
    if os.path.isdir(etc):
        for f in sorted(os.listdir(etc)):
            files.append(("etc/" + f, os.path.join(etc, f)))
    return files


def make_initrd(files, path):
    """RIMEFS1: 16-byte header, 64-byte directory entries, then file data."""
    hdr = struct.pack("<8sII", b"RIMEFS1\0", len(files), 0)
    off = (len(hdr) + 64 * len(files) + 15) & ~15
    table = b""
    body = bytearray()
    for name, src in files:
        with open(src, "rb") as f:
            data = f.read()
        nb = name.encode()
        if len(nb) > 47:
            raise SystemExit("initrd name too long: " + name)
        table += struct.pack("<48sQQ", nb, off + len(body), len(data))
        body += data
        body += b"\0" * (-len(body) % 16)
    with open(path, "wb") as f:
        f.write(hdr + table)
        f.write(b"\0" * (off - len(hdr) - len(table)))
        f.write(body)


# --------------------------------------------------------------------------
# boot image
# --------------------------------------------------------------------------

def build_image(args):
    os.makedirs(OUT, exist_ok=True)
    mbr = os.path.join(OUT, "mbr.bin")
    stage2 = os.path.join(OUT, "stage2.bin")
    for src, dst in ((os.path.join(ROOT, "boot", "mbr.asm"), mbr),
                     (os.path.join(ROOT, "boot", "stage2.asm"), stage2)):
        if newer(src, dst):
            run([NASM, "-f", "bin", src, "-o", dst])
    kernel, memsz = build_kernel(args.version)
    initrd = os.path.join(OUT, "initrd.img")
    make_initrd(build_user(), initrd)

    with open(mbr, "rb") as f:
        mbr_b = bytearray(f.read())
    with open(stage2, "rb") as f:
        s2 = bytearray(f.read())
    with open(kernel, "rb") as f:
        k = f.read()
    with open(initrd, "rb") as f:
        rd = f.read()
    if len(mbr_b) != SECTOR or len(s2) != STAGE2_SECTORS * SECTOR or s2[4:8] != b"RIME":
        raise SystemExit("boot stages have the wrong shape")

    def pad(b):
        return b + b"\0" * (-len(b) % SECTOR)

    k_lba = 1 + STAGE2_SECTORS
    k_sec = len(pad(k)) // SECTOR
    rd_lba = k_lba + k_sec
    rd_sec = len(pad(rd)) // SECTOR
    cmdline = args.cmdline.encode()
    if len(cmdline) > 127:
        raise SystemExit("kernel command line too long")
    struct.pack_into("<IIIIIIHH", s2, 8, k_lba, k_sec, memsz, rd_lba, rd_sec, len(rd),
                     args.width, args.height)
    s2[36:36 + 128] = cmdline + b"\0" * (128 - len(cmdline))

    img = bytes(mbr_b) + bytes(s2) + pad(k) + pad(rd)
    img += b"\0" * (-len(img) % (1 << 20))
    img = bytearray(img)
    struct.pack_into("<I", img, 0x1CA, len(img) // SECTOR - 1)
    path = os.path.join(OUT, "rime.img")
    with open(path, "wb") as f:
        f.write(img)
    log("rime.img: kernel %d KiB (%d KiB in memory), initrd %d KiB, image %d MiB"
        % (len(k) // 1024, memsz // 1024, len(rd) // 1024, len(img) >> 20))
    return path


# --------------------------------------------------------------------------
# QEMU
# --------------------------------------------------------------------------

def find_qemu():
    for cand in (os.environ.get("RIME_QEMU"), shutil.which("qemu-system-x86_64"),
                 r"C:\Program Files\qemu\qemu-system-x86_64.exe"):
        if cand and os.path.exists(cand):
            return cand
    raise SystemExit("qemu-system-x86_64 not found (set RIME_QEMU)")


def qemu_cmd(img, args, extra=()):
    cmd = [find_qemu(), "-machine", "q35", "-cpu", "max", "-smp", str(args.smp), "-m", str(args.mem),
           "-drive", "format=raw,file=" + img, "-no-reboot"]
    if args.accel:
        cmd += ["-accel", args.accel]
    if args.net == "user":
        # slirp: guest 192.168.40.8, gateway .2; host UDP 4080 reaches the guest
        cmd += ["-netdev", "user,id=n0,net=192.168.40.0/24,dhcpstart=192.168.40.8,"
                           "hostfwd=udp:127.0.0.1:4080-192.168.40.8:4080",
                "-device", "igb,netdev=n0,mac=52:54:00:40:08:08"]
    elif args.net == "wire":
        # raw Ethernet frames as UDP datagrams, for tools/wire.py to talk to
        cmd += ["-netdev", "dgram,id=n0,local.type=inet,local.host=127.0.0.1,local.port=%d,"
                           "remote.type=inet,remote.host=127.0.0.1,remote.port=%d"
                           % (WIRE_GUEST_PORT, WIRE_HOST_PORT),
                "-device", "igb,netdev=n0,mac=52:54:00:40:08:08"]
    elif args.net == "none":
        cmd += ["-nic", "none"]
    return cmd + list(extra)


def cmd_run(args):
    img = build_image(args)
    extra = ["-serial", "stdio"]
    if args.headless:
        extra += ["-display", "none"]
    cmd = qemu_cmd(img, args, extra)
    log(" ".join(cmd))
    return subprocess.call(cmd)


def cmd_test(args):
    img = build_image(args)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import rimetest
    return rimetest.main(img, args, qemu_cmd)


def cmd_clean(args):
    shutil.rmtree(OUT, ignore_errors=True)
    return 0


def main():
    ap = argparse.ArgumentParser(description="Rime OS build driver")
    ap.add_argument("action", nargs="?", default="build", choices=["build", "run", "test", "clean"])
    ap.add_argument("--version", default="0.2", help="version string in the boot banner")
    ap.add_argument("--cmdline", default="", help="kernel command line")
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=768)
    ap.add_argument("--smp", type=int, default=4)
    ap.add_argument("--mem", type=int, default=4096, help="guest RAM in MiB")
    ap.add_argument("--accel", default="", help="QEMU accelerator (tcg, whpx, kvm)")
    ap.add_argument("--net", default="user", choices=["user", "wire", "none"])
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--only", default="", help="test: run only the named checks")
    args = ap.parse_args()
    if args.action == "clean":
        return cmd_clean(args)
    if args.action == "run":
        return cmd_run(args)
    if args.action == "test":
        return cmd_test(args)
    build_image(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
