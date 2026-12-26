/*
 * Rime OS :: rime_ring, kernel side.
 */
#ifndef RIME_KRING_H
#define RIME_KRING_H

#include "kernel.h"
#include "cpu.h"
#include "cap.h"
#include <rime/ring.h>

struct proc;
struct task;

struct ring {
    struct kobj obj;                /* CAP_T_RING */

    /* ---- touched only by the core the owning process lives on ---- */
    struct proc *owner;             /* NULL once the process is gone */
    struct list link;               /* on owner->rings */
    struct task *waiter;            /* task asleep in ring_enter */
    u64 uaddr;                      /* where the ring is mapped in the owner */

    /* ---- constant after creation ---- */
    struct frame *mem;              /* the shared pages */
    struct rime_ring_hdr *hdr;      /* the kernel's own mapping of them */
    struct rime_sqe *sqes;
    struct rime_cqe *cqes;
    u32 sq_entries, cq_entries;
    u32 setup_flags;
    u32 owner_cpu;
    u32 cpu;                        /* the core that services this ring */
    bool remote;                    /* cpu != owner_cpu: the two halves run concurrently */

    /* ---- objects bound to the ring: appended by the owner's core, read by
     *      the servicing core; `nbound` is published after the entry ---- */
    u32 nbound;
    struct {
        struct kobj *obj;
        u32 rights;
    } bound[RIME_RING_MAX_BOUND];

    /* ---- written by one side, read by the other, always atomically ---- */
    u32 waiting;                    /* completions the owner sleeps for; 0 = awake */
    bool dying;

    /* ---- touched only by the servicing core ---- */
    struct list kpoll_link;         /* on cpu->kpoll_rings */
    struct list ops;                /* operations still in flight */
    u32 inflight;
    u32 wait_for;                   /* local rings: completions `waiter` wants */
    u64 stat_submitted, stat_completed;
};

/* An accepted operation that could not complete on the spot. */
struct ring_op {
    struct list link;               /* ring->ops */
    struct list wait_link;          /* wherever the operation is parked */
    struct ring *ring;              /* NULL once cancelled */
    struct kobj *obj;               /* the object it acts on (holds a reference) */
    void (*cancel)(struct ring_op *op);     /* unpark; called on the home core */
    struct frame *buf_frame;        /* destination buffer: a bound frame ... */
    u64 addr;                       /* ... and the offset in it, or a user address */
    u64 user_data;
    u64 off;
    u32 len;
    u32 arg;
    u32 cpu;                        /* home core: the one servicing the ring */
    u8  op;
    bool remote;                    /* parked on another core's list */
    struct ktimer timer;
    u64 t0;
};

void ring_init(void);
int  ring_create(struct proc *p, u32 entries, u32 flags, struct rime_ring_info *info, struct ring **out);
int  ring_bind(struct ring *r, struct kobj *obj, u32 rights);
s64  ring_enter(struct ring *r, u32 to_submit, u32 min_complete, u64 timeout_ns);
u32  ring_kpoll(struct cpu *c);             /* returns the number of submissions consumed */
bool ring_kpoll_park(struct cpu *c);        /* about to halt: true if work turned up after all */
void ring_destroy_all(struct proc *p);

/*
 * Finish an operation. May be called on any core and in interrupt context:
 * if this is not the operation's home core, the result (and a copy of
 * `data`, if any) travels there through a mailbox. `data` is copied into
 * the buffer the operation named.
 */
void ring_op_complete(struct ring_op *op, s32 res, u32 aux, u64 aux2, const void *data, u32 len);

/* Objects that can park an operation. */
void tty_read(struct ring_op *op);                      /* tty.c */
void tty_init(void);
void proc_wait(struct proc *p, struct ring_op *op);     /* proc.c */

#endif
