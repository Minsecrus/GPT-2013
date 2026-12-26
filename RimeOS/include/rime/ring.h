/*
 * rime_ring :: asynchronous I/O over a pair of shared-memory rings.
 *
 * A ring is a few pages shared between one process and the kernel:
 *
 *     +--------------------+
 *     | header             |   indices and masks
 *     +--------------------+
 *     | SQ: rime_sqe[N]    |   submissions, user -> kernel
 *     +--------------------+
 *     | CQ: rime_cqe[2N]   |   completions, kernel -> user
 *     +--------------------+
 *
 * To do I/O a program fills in submission entries and advances sq_tail. The
 * kernel consumes them, and for each one eventually appends a completion
 * and advances cq_tail. Nothing is copied through a system call and no
 * call is needed per operation.
 *
 * Two ways to run a ring
 * ----------------------
 * Entered (the default). The kernel looks at the submission queue when the
 * program calls ring_enter(). A hundred requests cost the same single
 * kernel entry as one.
 *
 * Polled (RIME_SETUP_KPOLL). The kernel side of the ring is moved to
 * another core, which watches the submission queue by itself. The program
 * then submits by storing to sq_tail and collects by reading cq_tail: on
 * its hot path there is no system call at all, and the two halves of the
 * ring really do run at the same time on two processors. Because that
 * other core cannot look into the program's capability table or page
 * tables, a polled ring only accepts operations on objects that were bound
 * to it beforehand with ring_bind() (see RIME_SQE_BOUND).
 *
 * Why there are no locks
 * ----------------------
 * Each queue has exactly one producer and one consumer, and each of the four
 * indices is written by exactly one side:
 *
 *     sq_tail  user        sq_head  kernel
 *     cq_tail  kernel      cq_head  user
 *
 * Indices are free-running 32-bit counters; an entry lives at index & mask.
 * The producer writes the entry first and publishes the new tail second
 * (a release store); the consumer reads the tail (an acquire load) and only
 * then the entries below it. On x86 both are plain moves: the processor
 * never reorders two stores, or two loads, so "entry, then tail" on one
 * side and "tail, then entry" on the other is enough.
 *
 * The one place a real barrier is needed is going to sleep. "Is there work?
 * No. Then sleep." races with "Here is work. Is anyone asleep? No." unless
 * each side's store is visible to the other side's load, and x86 does let
 * a store sit in the store buffer while a later load goes ahead. Both sides
 * therefore put a full barrier (MFENCE or a locked instruction) between
 * their store and their load:
 *
 *     program                           kernel poller
 *     -------                           -------------
 *     sq_tail = new tail                flags = NEED_ENTER
 *     MFENCE                            MFENCE
 *     if (flags & NEED_ENTER)           if (sq_tail != sq_head)
 *         ring_enter()   -- a kick          keep polling
 *                                       else sleep
 *
 * At least one of the two loads sees the other side's store, so either the
 * program kicks or the poller stays awake. The same argument, mirrored,
 * covers a program that goes to sleep waiting for completions. The full
 * reasoning is in docs/rime_ring.md.
 *
 * The kernel never trusts the ring: every submission entry is copied out
 * before it is looked at, the kernel keeps private copies of the indices
 * it owns, and every index is masked before use.
 */
#ifndef RIME_RING_H
#define RIME_RING_H

#include <rime/types.h>

/* ---- opcodes ----------------------------------------------------------- */
enum {
    RIME_OP_NOP = 0,        /* completes at once with res = 0 */
    RIME_OP_READ,           /* cap: FILE (off = file offset), CONSOLE, UDP */
    RIME_OP_WRITE,          /* cap: CONSOLE, UDP (off = IPv4 address, arg = port) */
    RIME_OP_TIMEOUT,        /* off = nanoseconds; res = 0 when it fires */
    RIME_OP_WAIT,           /* cap: PROC; res = exit code */
    RIME_OP_PING,           /* cap: NET; off = IPv4 address, arg = sequence; res = TTL, aux2 = RTT in ns */
    RIME_OP_CANCEL,         /* addr = user_data of the operation to cancel */
    RIME_OP_MAX
};

/* sqe->flags */
#define RIME_SQE_BOUND 0x1  /* `cap` and `buf` are indices returned by ring_bind();
                             * `addr` is an offset into the bound frame `buf` */

struct rime_sqe {
    u8  op;
    u8  flags;
    u16 buf;                /* with RIME_SQE_BOUND: which bound frame holds the data */
    s32 cap;                /* capability the operation acts on */
    u64 user_data;          /* handed back untouched in the completion */
    u64 addr;               /* buffer address, or offset into the bound frame */
    u32 len;
    u32 arg;
    u64 off;
    u64 _pad[3];
};
_Static_assert(sizeof(struct rime_sqe) == 64, "sqe is one cache line");

struct rime_cqe {
    u64 user_data;
    s32 res;                /* >= 0: result; < 0: -E_* */
    u32 aux;                /* READ on UDP: source port */
    u64 aux2;               /* READ on UDP: source IPv4 address; PING: round trip in ns */
};
_Static_assert(sizeof(struct rime_cqe) == 24, "cqe layout");

/* ---- shared header ------------------------------------------------------ */
struct rime_ring_hdr {
    u32 sq_head ALIGNED(CACHE_LINE);    /* kernel writes */
    u32 sq_tail ALIGNED(CACHE_LINE);    /* user writes */
    u32 cq_head ALIGNED(CACHE_LINE);    /* user writes */
    u32 cq_tail ALIGNED(CACHE_LINE);    /* kernel writes */
    u32 flags   ALIGNED(CACHE_LINE);    /* kernel writes: RIME_RING_* */
    u32 sq_entries ALIGNED(CACHE_LINE); /* constant after setup, from here on */
    u32 cq_entries;
    u32 sq_mask;
    u32 cq_mask;
    u32 sqe_off;                        /* byte offsets from the start of the header */
    u32 cqe_off;
    u32 setup_flags;
};

/* hdr->flags */
#define RIME_RING_NEED_ENTER 0x1u   /* nobody is polling: call ring_enter after submitting */

/* ring_setup flags */
#define RIME_SETUP_KPOLL 0x1u       /* another core polls the submission queue */

#define RIME_RING_MAX_BOUND 16

struct rime_ring_info {
    u64 addr;                       /* where the ring is mapped in the caller */
    u32 size;                       /* bytes */
    u32 sq_entries;
    u32 cq_entries;
    u32 service_cpu;                /* the core running the kernel half of this ring */
};

#endif
