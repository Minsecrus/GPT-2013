/*
 * udpecho: a UDP echo server driven entirely by one rime_ring.
 *
 *     udpecho [-p] [port] [count]     default port 4080; stop after `count` datagrams
 *
 * Eight receives are kept outstanding at all times. Each batch of
 * completions is answered with a batch of submissions: the replies, and the
 * same eight slots listening again.
 *
 * Without -p the ring is an ordinary one: the program sleeps in ring_enter()
 * and each trip into the kernel handles however many datagrams have arrived.
 *
 * With -p the ring is polled: the socket and the buffer are bound to the
 * ring, another core receives, queues and transmits, and this program never
 * leaves user mode while there is traffic. A datagram then travels
 *
 *     NIC queue -> kernel on the servicing core -> completion ring -> here
 *     here -> submission ring -> kernel on the servicing core -> NIC queue
 *
 * and nothing on that path is a system call or a lock.
 */
#include "rime.h"

#define SLOTS   8
#define BUF_LEN 2048
#define SPIN_NS 50000000ull         /* polled mode: how long to spin before sleeping */

static u8 *bufs;                    /* SLOTS * BUF_LEN bytes, inside one frame */
static bool polled;
static u16 sock_idx, frame_idx;     /* bind-table indices, polled mode */
static cap_t sock;

static struct rime_sqe *prepare(struct uring *r, u8 op, u32 slot, u32 len)
{
    struct rime_sqe *s = uring_sqe(r);
    s->op = op;
    s->len = len;
    if (polled) {
        s->flags = RIME_SQE_BOUND;
        s->cap = sock_idx;
        s->buf = frame_idx;
        s->addr = (u64)slot * BUF_LEN;
    } else {
        s->cap = sock;
        s->addr = (u64)(bufs + (u64)slot * BUF_LEN);
    }
    return s;
}

static u64 my_syscalls(void)
{
    struct rime_sys_proc procs[64];
    s64 n = sys_sysinfo(CAP_SYSINFO, SYSINFO_PROCS, procs, sizeof procs);
    u64 best = 0;
    for (s64 i = 0; i < n / (s64)sizeof procs[0]; i++)      /* ours is the newest udpecho */
        if (!strcmp(procs[i].name, "udpecho"))
            best = procs[i].syscalls;
    return best;
}

int main(int argc, char **argv)
{
    int arg = 1;
    if (argc > arg && !strcmp(argv[arg], "-p")) {
        polled = true;
        arg++;
    }
    u16 port = argc > arg ? (u16)strtou64(argv[arg], NULL, 10) : 4080;
    u64 limit = argc > arg + 1 ? strtou64(argv[arg + 1], NULL, 10) : 0;
    u64 echoed = 0;
    struct uring ring;

    sock = sys_udp_bind(CAP_NET, port);
    if (sock < 0) {
        printf("udpecho: cannot bind port %u: %s\n", port, rime_strerror(sock));
        return 1;
    }
    cap_t frame = sys_frame_alloc(CAP_MEM, SLOTS * BUF_LEN / PAGE_SIZE);
    s64 va = frame < 0 ? frame : sys_vm_map(frame, 0, 0, SLOTS * BUF_LEN / PAGE_SIZE, VM_R | VM_W);
    if (va < 0 || uring_init(&ring, 32, polled ? RIME_SETUP_KPOLL : 0) < 0) {
        print("udpecho: out of memory\n");
        return 1;
    }
    bufs = (u8 *)va;
    if (polled) {
        s64 a = sys_ring_bind(ring.cap, sock), b = sys_ring_bind(ring.cap, frame);
        if (a < 0 || b < 0) {
            printf("udpecho: cannot bind to the ring: %s\n", rime_strerror(a < 0 ? a : b));
            return 1;
        }
        sock_idx = (u16)a;
        frame_idx = (u16)b;
        printf("udpecho: listening on UDP port %u, ring polled by core %u\n", port, ring.service_cpu);
    } else {
        printf("udpecho: listening on UDP port %u\n", port);
    }

    struct rime_sys_system sys = { .tsc_hz = 3000000000ull };
    sys_sysinfo(CAP_SYSINFO, SYSINFO_SYSTEM, &sys, sizeof sys);
    u64 spin_ticks = sys.tsc_hz / 1000000000ull * SPIN_NS;

    u64 calls0 = my_syscalls();
    for (u32 i = 0; i < SLOTS; i++)
        prepare(&ring, RIME_OP_READ, i, BUF_LEN)->user_data = i;
    uring_submit(&ring);

    u64 last_seen = rime_rdtsc();
    while (!limit || echoed < limit) {
        struct rime_cqe c;
        u32 replies = 0;
        while (uring_peek(&ring, &c)) {
            if (c.user_data >= SLOTS)               /* a reply went out: nothing to do */
                continue;
            u32 slot = (u32)c.user_data;
            if (c.res < 0) {
                printf("udpecho: receive failed: %s\n", rime_strerror(c.res));
                return 1;
            }
            struct rime_sqe *s = prepare(&ring, RIME_OP_WRITE, slot, (u32)c.res);   /* the reply ... */
            s->off = c.aux2;                        /* source address */
            s->arg = c.aux;                         /* source port */
            s->user_data = SLOTS + slot;
            prepare(&ring, RIME_OP_READ, slot, BUF_LEN)->user_data = slot;  /* ... and listen again */
            echoed++;
            replies++;
        }
        if (limit && echoed >= limit)
            break;
        if (!polled) {
            /* One kernel entry: hand over the replies, then sleep until
             * something beyond their own completions shows up. */
            uring_wait(&ring, replies + 1, 0);
            continue;
        }
        /* Polled: stay in user mode. Submitting is a store and a barrier;
         * the clock is the time-stamp counter. Only when the line has been
         * quiet for a while is it worth a system call to go to sleep. */
        if (replies) {
            uring_submit(&ring);
            last_seen = rime_rdtsc();
        } else if (rime_rdtsc() - last_seen > spin_ticks) {
            uring_wait(&ring, 1, 0);
            last_seen = rime_rdtsc();
        } else {
            cpu_relax();
        }
    }
    uring_submit(&ring);                            /* flush the last replies */
    rime_sleep_ns(20000000);
    printf("udpecho: echoed %llu datagrams with %llu system calls\n", echoed, my_syscalls() - calls0);
    return 0;
}
