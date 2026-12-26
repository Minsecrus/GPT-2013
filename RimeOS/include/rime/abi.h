/*
 * Rime OS :: kernel/user ABI.
 *
 * System calls are deliberately few. Everything that is I/O goes through a
 * rime_ring (see ring.h); what is left here creates objects, moves
 * capabilities around and maps memory.
 *
 * Calling convention: SYSCALL with the number in RAX and arguments in
 * RDI, RSI, RDX, R10, R8, R9. The result comes back in RAX; negative values
 * are -E_* error codes.
 */
#ifndef RIME_ABI_H
#define RIME_ABI_H

#include <rime/types.h>

/* ---- errors ------------------------------------------------------------ */
#define E_OK        0
#define E_INVAL     1   /* malformed argument */
#define E_NOMEM     2   /* out of memory or over the memory pool's limit */
#define E_NOCAP     3   /* no capability in that slot, or one of the wrong type */
#define E_PERM      4   /* the capability lacks a required right */
#define E_NOENT     5   /* no such file / object */
#define E_FAULT     6   /* bad user address */
#define E_BUSY      7
#define E_AGAIN     8   /* would block / ring full */
#define E_TIMEDOUT  9
#define E_NOSYS     10  /* unknown system call or ring opcode */
#define E_TOOBIG    11
#define E_EXIST     12
#define E_IO        13
#define E_NOSPC     14  /* capability table or other fixed table is full */
#define E_NOEXEC    15  /* not a loadable ELF image */
#define E_VERIFY    16  /* eBPF program rejected by the verifier */
#define E_CANCELED  17
#define E_UNREACH   18  /* no route / no ARP answer */

/* ---- capabilities ------------------------------------------------------ */
typedef s32 cap_t;      /* index into the caller's capability table */
#define CAP_NULL (-1)

enum cap_type {
    CAP_T_NONE = 0,
    CAP_T_MEMPOOL,      /* the right to take physical pages, up to a limit */
    CAP_T_FRAME,        /* a run of physical pages */
    CAP_T_PROC,         /* a process: wait for it, kill it */
    CAP_T_RING,         /* a rime_ring instance */
    CAP_T_CONSOLE,      /* the text console */
    CAP_T_FS,           /* the boot file system: look up files */
    CAP_T_FILE,         /* one open file */
    CAP_T_NET,          /* the network interface: sockets, hooks, stats */
    CAP_T_UDP,          /* one bound UDP port */
    CAP_T_BPF_PROG,     /* a verified, JIT-compiled packet program */
    CAP_T_BPF_MAP,      /* a per-core eBPF map */
    CAP_T_SYSINFO,      /* read-only view of kernel statistics */
    CAP_T_CPUSET,       /* the right to place processes on cores */
    CAP_T_MAX
};

#define CAP_R_READ   0x01u
#define CAP_R_WRITE  0x02u
#define CAP_R_EXEC   0x04u      /* map executable / spawn from */
#define CAP_R_GRANT  0x08u      /* may be copied into another process */
#define CAP_R_MANAGE 0x10u      /* type-specific control: attach hooks, kill, split */
#define CAP_R_ALL    0x1Fu

struct cap_info {
    u32 type;
    u32 rights;
    u64 a;              /* type-specific: frame pages, pool limit, file size, pid, ... */
    u64 b;
};

/* Conventional slots: a parent hands these to a child at spawn time. A slot
 * the parent chose not to fill simply is not there for the child. */
#define CAP_CONSOLE  0
#define CAP_FS       1
#define CAP_MEM      2
#define CAP_SYSINFO  3
#define CAP_NET      4
#define CAP_CPUSET   5
#define CAP_SPAWN_SLOTS 6

/* ---- system calls ------------------------------------------------------ */
enum {
    SYS_exit = 0,           /* (code) */
    SYS_yield,              /* () */
    SYS_debug_write,        /* (buf, len)            kernel log; no capability needed */
    SYS_cap_info,           /* (cap, struct cap_info *) */
    SYS_cap_copy,           /* (cap, rights) -> cap  same object, rights masked down */
    SYS_cap_drop,           /* (cap) */
    SYS_frame_alloc,        /* (mempool, npages) -> frame */
    SYS_vm_map,             /* (frame, vaddr, page_off, npages, prot) -> vaddr */
    SYS_vm_unmap,           /* (vaddr, npages) */
    SYS_mempool_split,      /* (mempool, npages) -> mempool  a smaller pool carved off */
    SYS_ring_setup,         /* (entries, flags, struct rime_ring_info *) -> ring */
    SYS_ring_enter,         /* (ring, to_submit, min_complete, timeout_ns) -> submitted */
    SYS_open,               /* (fs, path, len) -> file */
    SYS_readdir,            /* (fs, index, struct rime_dirent *) */
    SYS_spawn,              /* (struct rime_spawn *) -> proc */
    SYS_kill,               /* (proc) */
    SYS_udp_bind,           /* (net, port) -> udp */
    SYS_bpf_map_create,     /* (net, struct rime_bpf_map_attr *) -> map */
    SYS_bpf_map_op,         /* (map, op, key, value, cpu) */
    SYS_bpf_prog_load,      /* (net, struct rime_bpf_load *) -> prog */
    SYS_net_attach,         /* (net, prog or CAP_NULL) */
    SYS_sysinfo,            /* (sysinfo, what, buf, len) -> bytes */
    SYS_clock,              /* () -> nanoseconds since boot */
    SYS_net_config,         /* (net, struct rime_net_config *) */
    SYS_ring_bind,          /* (ring, cap) -> index usable in entries flagged RIME_SQE_BOUND */
    SYS_MAX
};

/* vm_map protection */
#define VM_R 0x1u
#define VM_W 0x2u
#define VM_X 0x4u

struct rime_dirent {
    char name[48];
    u64  size;
};

struct rime_spawn {
    cap_t file;             /* CAP_T_FILE with EXEC: the ELF image */
    cap_t cpuset;           /* CAP_T_CPUSET, or CAP_NULL to stay on the caller's core */
    u32   cpu;              /* target core (needs cpuset unless it is the caller's own) */
    u32   ncaps;
    u64   caps;             /* cap_t[ncaps]: copied into child slots 0..ncaps-1 */
    u64   args;             /* command line, not NUL-terminated */
    u32   args_len;
    u32   flags;
    char  name[24];
};

/* ---- sysinfo ----------------------------------------------------------- */
#define SYSINFO_SYSTEM 0
#define SYSINFO_CPUS   1
#define SYSINFO_PROCS  2
#define SYSINFO_NET    3
#define SYSINFO_DMESG  4

struct rime_sys_system {
    char version[16];
    u32  ncpus;
    u32  page_size;
    u64  total_pages;
    u64  free_pages;
    u64  uptime_ns;
    u64  tsc_hz;
};

struct rime_sys_cpu {
    u32 id;
    u32 apic_id;
    u64 busy_ns;
    u64 idle_ns;
    u64 switches;
    u64 irqs;
    u64 syscalls;
    u64 ring_ops;
    u64 page_cache;         /* pages parked in this core's allocator cache */
    u64 msgs_in;            /* cross-core messages received */
};

#define RIME_PROC_FREE    0
#define RIME_PROC_RUNNING 1
#define RIME_PROC_BLOCKED 2
#define RIME_PROC_ZOMBIE  3

struct rime_sys_proc {
    u32  pid;
    u32  cpu;
    u32  state;
    u32  ncaps;
    u64  pages;
    u64  cpu_ns;
    u64  ring_ops;
    u64  syscalls;
    char name[24];
};

struct rime_sys_net {
    u8  mac[6];
    u8  link_up;
    u8  hook_attached;
    u32 ip;                 /* network byte order */
    u32 netmask;
    u32 gateway;
    u32 nqueues;
    u32 speed_mbps;
    u64 rx_packets, rx_bytes, tx_packets, tx_bytes;
    u64 rx_dropped;         /* by the stack: malformed, no listener */
    u64 hook_pass, hook_drop, hook_tx, hook_ns;
    u64 per_queue_rx[8];
};

struct rime_net_config {
    u32 ip;                 /* network byte order */
    u32 netmask;
    u32 gateway;
};

#endif
