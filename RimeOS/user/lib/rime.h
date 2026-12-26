/*
 * Rime OS :: user-space library.
 */
#ifndef RIME_USER_H
#define RIME_USER_H

#include <rime/types.h>
#include <rime/abi.h>
#include <rime/lib.h>
#include <rime/ring.h>
#include <rime/bpf.h>

/* ---- system calls ------------------------------------------------------ */
static inline s64 rime_syscall(u64 n, u64 a0, u64 a1, u64 a2, u64 a3, u64 a4, u64 a5)
{
    register u64 r10 __asm__("r10") = a3;
    register u64 r8 __asm__("r8") = a4;
    register u64 r9 __asm__("r9") = a5;
    s64 ret;
    __asm__ volatile("syscall"
                     : "=a"(ret)
                     : "a"(n), "D"(a0), "S"(a1), "d"(a2), "r"(r10), "r"(r8), "r"(r9)
                     : "rcx", "r11", "memory");
    return ret;
}
#define SC0(n)                rime_syscall(n, 0, 0, 0, 0, 0, 0)
#define SC1(n, a)             rime_syscall(n, (u64)(a), 0, 0, 0, 0, 0)
#define SC2(n, a, b)          rime_syscall(n, (u64)(a), (u64)(b), 0, 0, 0, 0)
#define SC3(n, a, b, c)       rime_syscall(n, (u64)(a), (u64)(b), (u64)(c), 0, 0, 0)
#define SC4(n, a, b, c, d)    rime_syscall(n, (u64)(a), (u64)(b), (u64)(c), (u64)(d), 0, 0)
#define SC5(n, a, b, c, d, e) rime_syscall(n, (u64)(a), (u64)(b), (u64)(c), (u64)(d), (u64)(e), 0)

NORETURN void sys_exit(s32 code);
static inline s64   sys_yield(void) { return SC0(SYS_yield); }
static inline s64   sys_debug_write(const char *s, u64 len) { return SC2(SYS_debug_write, s, len); }
static inline s64   sys_cap_info(cap_t c, struct cap_info *i) { return SC2(SYS_cap_info, c, i); }
static inline cap_t sys_cap_copy(cap_t c, u32 rights) { return (cap_t)SC2(SYS_cap_copy, c, rights); }
static inline s64   sys_cap_drop(cap_t c) { return SC1(SYS_cap_drop, c); }
static inline cap_t sys_frame_alloc(cap_t pool, u64 npages) { return (cap_t)SC2(SYS_frame_alloc, pool, npages); }
static inline s64   sys_vm_map(cap_t frame, u64 va, u64 off, u64 npages, u32 prot)
{
    return SC5(SYS_vm_map, frame, va, off, npages, prot);
}
static inline s64   sys_vm_unmap(u64 va, u64 npages) { return SC2(SYS_vm_unmap, va, npages); }
static inline cap_t sys_mempool_split(cap_t pool, u64 npages) { return (cap_t)SC2(SYS_mempool_split, pool, npages); }
static inline cap_t sys_ring_setup(u32 entries, u32 flags, struct rime_ring_info *info)
{
    return (cap_t)SC3(SYS_ring_setup, entries, flags, info);
}
static inline s64   sys_ring_enter(cap_t ring, u32 to_submit, u32 min_complete, u64 timeout_ns)
{
    return SC4(SYS_ring_enter, ring, to_submit, min_complete, timeout_ns);
}
static inline s64   sys_ring_bind(cap_t ring, cap_t cap) { return SC2(SYS_ring_bind, ring, cap); }
static inline cap_t sys_open(cap_t fs, const char *path) { return (cap_t)SC3(SYS_open, fs, path, strlen(path)); }
static inline s64   sys_readdir(cap_t fs, u32 index, struct rime_dirent *d) { return SC3(SYS_readdir, fs, index, d); }
static inline cap_t sys_spawn(const struct rime_spawn *req) { return (cap_t)SC1(SYS_spawn, req); }
static inline s64   sys_kill(cap_t proc) { return SC1(SYS_kill, proc); }
static inline cap_t sys_udp_bind(cap_t net, u16 port) { return (cap_t)SC2(SYS_udp_bind, net, port); }
static inline cap_t sys_bpf_map_create(cap_t net, const struct rime_bpf_map_attr *attr)
{
    return (cap_t)SC2(SYS_bpf_map_create, net, attr);
}
static inline s64   sys_bpf_map_op(cap_t map, u32 op, const void *key, void *value, u32 cpu)
{
    return SC5(SYS_bpf_map_op, map, op, key, value, cpu);
}
static inline cap_t sys_bpf_prog_load(cap_t net, const struct rime_bpf_load *req)
{
    return (cap_t)SC2(SYS_bpf_prog_load, net, req);
}
static inline s64   sys_net_attach(cap_t net, cap_t prog) { return SC2(SYS_net_attach, net, prog); }
static inline s64   sys_net_config(cap_t net, const struct rime_net_config *cfg) { return SC2(SYS_net_config, net, cfg); }
static inline s64   sys_sysinfo(cap_t si, u32 what, void *buf, u64 len) { return SC4(SYS_sysinfo, si, what, buf, len); }
static inline u64   sys_clock(void) { return (u64)SC0(SYS_clock); }

/* ---- rime_ring, the user half ------------------------------------------ */
struct uring {
    cap_t cap;
    struct rime_ring_hdr *hdr;
    struct rime_sqe *sqes;
    struct rime_cqe *cqes;
    u32 sq_mask, cq_mask;
    u32 sq_tail;            /* next entry to fill; published by uring_submit() */
    u32 unsubmitted;
    u32 service_cpu;        /* the core running the kernel's half */
};

int  uring_init(struct uring *r, u32 entries, u32 flags);
struct rime_sqe *uring_sqe(struct uring *r);            /* a zeroed entry, or NULL if the queue is full */
int  uring_submit(struct uring *r);                     /* publish; enters the kernel only if it must */
int  uring_wait(struct uring *r, u32 n, u64 timeout_ns);    /* publish and sleep until n completions */
bool uring_peek(struct uring *r, struct rime_cqe *out); /* take one completion if there is one */
u32  uring_ready(struct uring *r);

/* ---- blocking wrappers: one operation through a private ring ----------- */
s32 rime_read(cap_t cap, void *buf, u32 len, u64 off);
s32 rime_write(cap_t cap, const void *buf, u32 len);
s32 rime_sleep_ns(u64 ns);
s32 rime_wait(cap_t proc);
s32 rime_ping(cap_t net, u32 ip, u32 seq, u64 timeout_ns, u64 *rtt_ns);
s32 rime_udp_send(cap_t sock, u32 ip, u16 port, const void *buf, u32 len);
s32 rime_udp_recv(cap_t sock, void *buf, u32 len, u32 *ip, u16 *port, u64 timeout_ns);

/* ---- console ----------------------------------------------------------- */
int  printf(const char *fmt, ...) PRINTF_LIKE(1, 2);
void print(const char *s);
int  getchar(void);
int  readline(char *buf, int size);     /* edits in place; returns the length, -1 on end of input */

/* ---- heap -------------------------------------------------------------- */
void *malloc(usize n);
void *calloc(usize n, usize size);
void  free(void *p);

/* ---- odds and ends ----------------------------------------------------- */
/* The time-stamp counter: a clock that costs no system call. Its rate is in
 * struct rime_sys_system (tsc_hz). */
static inline u64 rime_rdtsc(void)
{
    u32 lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((u64)hi << 32) | lo;
}
const char *rime_strerror(s64 err);
const char *rime_cap_type_name(u32 type);
char *format_ip(char *buf, usize size, u32 ip);
cap_t rime_spawn(const char *path, const char *args, const cap_t *caps, u32 ncaps, cap_t cpuset, u32 cpu);
void  bpf_command(int argc, char **argv);       /* bpfdemo.c: the shell's `bpf` command */

#define ANSI_RESET "\x1b[0m"
#define ANSI_ACC   "\x1b[36m"
#define ANSI_DIM   "\x1b[90m"
#define ANSI_WARN  "\x1b[33m"

int main(int argc, char **argv);

#endif
