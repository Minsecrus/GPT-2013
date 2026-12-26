/*
 * Rime OS :: rime_ring, kernel side.
 *
 * See include/rime/ring.h for the shared layout and the rules both sides
 * follow. This file is the consumer of the submission queue and the
 * producer of the completion queue.
 *
 * Every ring has one servicing core, and everything here that touches the
 * kernel's half of a ring runs on that core with interrupts off, so it is
 * plain single-threaded code. For an ordinary ring the servicing core is
 * the one its process lives on. For a polled ring it is a different core:
 * then the program and the kernel are on the ring at the same instant, and
 * the only things they share are the ring pages themselves and three
 * atomically accessed words (`waiting`, `dying`, `nbound`).
 *
 * The program on the other end is never trusted. The kernel keeps private
 * copies of the two indices it owns and of the ring geometry, copies each
 * submission out before decoding it, and masks every index.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"
#include "sched.h"
#include "kring.h"
#include "fs.h"
#include "net.h"

#define RING_MIN_ENTRIES 4
#define RING_MAX_ENTRIES 1024
#define RING_HDR_BYTES   PAGE_SIZE

struct ring_priv {                      /* the kernel's own copies of its two indices */
    u32 sq_head;
    u32 cq_tail;
};
/* Kept right behind struct ring, out of the program's reach. */
static inline struct ring_priv *priv(struct ring *r) { return (struct ring_priv *)(r + 1); }

/* Where an operation's data lives: in a frame bound to the ring, or at an
 * address in the owner's address space (ordinary rings only). */
struct ring_buf {
    struct frame *frame;
    u64 addr;
};

static void ring_destroy(struct kobj *o)
{
    struct ring *r = container_of(o, struct ring, obj);
    for (u32 i = 0; i < r->nbound; i++)
        kobj_put(r->bound[i].obj);
    kobj_put(&r->mem->obj);
    kfree(r);
}

/* Completions the program has not consumed yet, as the servicing core sees
 * it. A program that lies about cq_head can only stall itself. */
static u32 cq_ready(struct ring *r)
{
    u32 n = priv(r)->cq_tail - atomic_load_acquire(&r->hdr->cq_head);
    return n > r->cq_entries ? r->cq_entries : n;
}

/* The same, from the owner's core, which must not look at priv(). */
static u32 cq_ready_shared(struct ring *r)
{
    u32 n = atomic_load_acquire(&r->hdr->cq_tail) - atomic_load_relaxed(&r->hdr->cq_head);
    return n > r->cq_entries ? r->cq_entries : n;
}

static void wake_msg(u64 rp, u64 unused)
{
    struct ring *r = (struct ring *)rp;
    if (r->waiter)
        task_wake(r->waiter);
    kobj_put(&r->obj);
}

static void post_cqe(struct ring *r, u64 user_data, s32 res, u32 aux, u64 aux2)
{
    struct ring_priv *pv = priv(r);
    struct rime_cqe *c = &r->cqes[pv->cq_tail & (r->cq_entries - 1)];

    c->user_data = user_data;
    c->res = res;
    c->aux = aux;
    c->aux2 = aux2;
    pv->cq_tail++;
    atomic_store_release(&r->hdr->cq_tail, pv->cq_tail);    /* publish after the entry is whole */
    r->inflight--;
    r->stat_completed++;

    if (!r->remote) {
        if (r->waiter && cq_ready(r) >= r->wait_for)
            task_wake(r->waiter);
        return;
    }
    /* The owner may be going to sleep on another core right now. It stores
     * `waiting` and then re-reads cq_tail; we stored cq_tail and now read
     * `waiting`. With a full barrier on both sides, at least one of us sees
     * the other. The exchange makes sure only one wake-up is sent. */
    smp_mb();
    u32 want = atomic_load_relaxed(&r->waiting);
    if (want && cq_ready(r) >= want && atomic_xchg(&r->waiting, 0)) {
        kobj_get(&r->obj);
        cpu_send(r->owner_cpu, wake_msg, (u64)r, 0);
    }
}

/* The object an entry names: through the bind table, or (ordinary rings)
 * through the owner's capability table. */
static struct kobj *sqe_obj(struct ring *r, const struct rime_sqe *s, u32 type, u32 rights, int *err)
{
    if (!(s->flags & RIME_SQE_BOUND)) {
        if (r->remote) {                /* another core's capability table is off limits */
            *err = -E_INVAL;
            return NULL;
        }
        return cap_get(&r->owner->cs, s->cap, type, rights, err);
    }
    if (s->cap < 0 || (u32)s->cap >= atomic_load_acquire(&r->nbound)) {
        *err = -E_NOCAP;
        return NULL;
    }
    struct kobj *o = r->bound[s->cap].obj;
    if (type && o->type != type) {
        *err = -E_NOCAP;
        return NULL;
    }
    if ((r->bound[s->cap].rights & rights) != rights) {
        *err = -E_PERM;
        return NULL;
    }
    return o;
}

static int buf_resolve(struct ring *r, const struct rime_sqe *s, bool will_write, struct ring_buf *b)
{
    if (!(s->flags & RIME_SQE_BOUND)) {
        if (r->remote)                  /* ... and so are its page tables */
            return -E_INVAL;
        b->frame = NULL;
        b->addr = s->addr;
        return 0;
    }
    if (s->buf >= atomic_load_acquire(&r->nbound) || r->bound[s->buf].obj->type != CAP_T_FRAME)
        return -E_NOCAP;
    if (!(r->bound[s->buf].rights & (will_write ? CAP_R_WRITE : CAP_R_READ)))
        return -E_PERM;
    struct frame *f = container_of(r->bound[s->buf].obj, struct frame, obj);
    u64 size = f->npages * PAGE_SIZE;
    if (s->addr > size || s->len > size - s->addr)
        return -E_FAULT;
    b->frame = f;
    b->addr = s->addr;
    return 0;
}

static int buf_get(struct ring *r, const struct ring_buf *b, u64 at, void *dst, u32 n)
{
    if (b->frame) {
        memcpy(dst, (u8 *)phys_to_virt(b->frame->pa) + b->addr + at, n);
        return 0;
    }
    return copy_from_user(r->owner, dst, b->addr + at, n);
}

static int buf_put(struct ring *r, const struct ring_buf *b, u64 at, const void *src, u32 n)
{
    if (b->frame) {
        memcpy((u8 *)phys_to_virt(b->frame->pa) + b->addr + at, src, n);
        return 0;
    }
    return copy_to_user(r->owner, b->addr + at, src, n);
}

static struct ring_op *op_new(struct ring *r, const struct rime_sqe *s, struct kobj *obj,
                              const struct ring_buf *b)
{
    struct ring_op *op = kzalloc(sizeof *op);
    if (!op)
        return NULL;
    op->ring = r;
    op->user_data = s->user_data;
    op->len = s->len;
    op->arg = s->arg;
    op->off = s->off;
    op->op = s->op;
    op->cpu = r->cpu;
    op->obj = obj;
    if (b) {
        op->buf_frame = b->frame;
        op->addr = b->addr;
    }
    if (obj)
        kobj_get(obj);
    list_init(&op->wait_link);
    list_add_tail(&r->ops, &op->link);
    return op;
}

/* Home core, interrupts off. Posts the completion (unless the ring is gone)
 * and frees the operation. */
static void op_finish(struct ring_op *op, s32 res, u32 aux, u64 aux2, const void *data, u32 len)
{
    struct ring *r = op->ring;

    timer_cancel(&op->timer);
    if (!list_empty(&op->wait_link))
        list_del(&op->wait_link);
    if (r) {
        list_del(&op->link);
        if (data && res > 0) {
            struct ring_buf b = { op->buf_frame, op->addr };
            u32 n = (u32)res < len ? (u32)res : len;
            if (n > op->len)
                n = op->len;
            res = buf_put(r, &b, 0, data, n) ? -E_FAULT : (s32)n;
        }
        post_cqe(r, op->user_data, res, aux, aux2);
    }
    if (op->obj)
        kobj_put(op->obj);
    kfree(op);
}

struct remote_done {
    s32 res;
    u32 aux;
    u64 aux2;
    u32 len;
    u8  data[];
};

static void complete_msg(u64 opp, u64 dp)
{
    struct ring_op *op = (struct ring_op *)opp;
    struct remote_done *d = (struct remote_done *)dp;
    op_finish(op, d->res, d->aux, d->aux2, d->len ? d->data : NULL, d->len);
    kfree(d);
}

void ring_op_complete(struct ring_op *op, s32 res, u32 aux, u64 aux2, const void *data, u32 len)
{
    u64 f = irq_save();
    if (op->cpu == this_cpu()->id) {
        op_finish(op, res, aux, aux2, data, len);
        irq_restore(f);
        return;
    }
    if (!data || res <= 0)
        len = 0;
    if (len > 2000)
        len = 2000;
    struct remote_done *d = kmalloc(sizeof *d + len);
    if (!d) {                           /* cannot carry the payload: say so instead */
        d = kmalloc(sizeof *d);
        res = -E_NOMEM;
        len = 0;
    }
    if (d) {
        d->res = res;
        d->aux = aux;
        d->aux2 = aux2;
        d->len = len;
        if (len)
            memcpy(d->data, data, len);
        cpu_send(op->cpu, complete_msg, (u64)op, (u64)d);
    }
    irq_restore(f);
}

/* Home core. Stop an operation that is still in flight. */
static void op_cancel(struct ring_op *op)
{
    if (op->remote) {
        op->cancel(op);                 /* the answer comes back as a completion */
        return;
    }
    if (op->cancel)
        op->cancel(op);
    op_finish(op, -E_CANCELED, 0, 0, NULL, 0);
}

static void timeout_fire(void *arg)
{
    op_finish(arg, 0, 0, 0, NULL, 0);
}

static s32 write_console(struct ring *r, const struct ring_buf *b, u32 len)
{
    char buf[256];
    u32 done = 0;
    if (len > 65536)
        len = 65536;
    while (done < len) {
        u32 n = len - done < sizeof buf ? len - done : (u32)sizeof buf;
        if (buf_get(r, b, done, buf, n))
            return done ? (s32)done : -E_FAULT;
        console_write(buf, n);
        done += n;
    }
    return (s32)done;
}

static s32 write_udp(struct ring *r, struct kobj *sock, const struct ring_buf *b, const struct rime_sqe *s)
{
    u8 payload[UDP_MAX_PAYLOAD];
    if (s->len > sizeof payload)
        return -E_TOOBIG;
    if (buf_get(r, b, 0, payload, s->len))
        return -E_FAULT;
    return udp_send(sock, payload, s->len, (u32)s->off, (u16)s->arg);
}

/* Decode and start one submission. `s` is the kernel's private copy. */
static void ring_exec(struct ring *r, const struct rime_sqe *s)
{
    struct kobj *o;
    struct ring_op *op;
    struct ring_buf b;
    int err = 0;
    s32 res;

    this_cpu()->stat_ring_ops++;
    switch (s->op) {
    case RIME_OP_NOP:
        post_cqe(r, s->user_data, 0, 0, 0);
        return;

    case RIME_OP_TIMEOUT:
        op = op_new(r, s, NULL, NULL);
        if (!op)
            break;
        timer_arm(&op->timer, ktime_ns() + s->off, timeout_fire, op);
        return;

    case RIME_OP_WRITE:
        o = sqe_obj(r, s, 0, CAP_R_WRITE, &err);
        if (o)
            err = buf_resolve(r, s, false, &b);
        if (!o || err) {
            post_cqe(r, s->user_data, err, 0, 0);
            return;
        }
        if (o->type == CAP_T_CONSOLE)
            res = write_console(r, &b, s->len);
        else if (o->type == CAP_T_UDP)
            res = write_udp(r, o, &b, s);
        else
            res = -E_INVAL;
        post_cqe(r, s->user_data, res, 0, 0);
        return;

    case RIME_OP_READ:
        o = sqe_obj(r, s, 0, CAP_R_READ, &err);
        if (o)
            err = buf_resolve(r, s, true, &b);
        if (!o || err) {
            post_cqe(r, s->user_data, err, 0, 0);
            return;
        }
        if (o->type == CAP_T_FILE) {
            struct file *f = container_of(o, struct file, obj);
            u64 n = s->off < f->size ? f->size - s->off : 0;
            if (n > s->len)
                n = s->len;
            res = n && buf_put(r, &b, 0, f->data + s->off, (u32)n) ? -E_FAULT : (s32)n;
            post_cqe(r, s->user_data, res, 0, 0);
            return;
        }
        if (o->type != CAP_T_CONSOLE && o->type != CAP_T_UDP) {
            post_cqe(r, s->user_data, -E_INVAL, 0, 0);
            return;
        }
        op = op_new(r, s, o, &b);
        if (!op)
            break;
        if (o->type == CAP_T_CONSOLE)
            tty_read(op);
        else
            udp_recv(o, op);
        return;

    case RIME_OP_WAIT:
        o = sqe_obj(r, s, CAP_T_PROC, CAP_R_READ, &err);
        if (!o) {
            post_cqe(r, s->user_data, err, 0, 0);
            return;
        }
        op = op_new(r, s, o, NULL);
        if (!op)
            break;
        proc_wait(container_of(o, struct proc, obj), op);
        return;

    case RIME_OP_PING:
        o = sqe_obj(r, s, CAP_T_NET, CAP_R_WRITE, &err);
        if (!o) {
            post_cqe(r, s->user_data, err, 0, 0);
            return;
        }
        op = op_new(r, s, o, NULL);
        if (!op)
            break;
        net_ping(op, (u32)s->off, s->arg);
        return;

    case RIME_OP_CANCEL:
        res = -E_NOENT;
        list_for_each(pos, &r->ops) {
            struct ring_op *t = list_entry(pos, struct ring_op, link);
            if (t->user_data == s->addr) {
                op_cancel(t);
                res = 0;
                break;
            }
        }
        post_cqe(r, s->user_data, res, 0, 0);
        return;

    default:
        post_cqe(r, s->user_data, -E_NOSYS, 0, 0);
        return;
    }
    post_cqe(r, s->user_data, -E_NOMEM, 0, 0);
}

/* Take up to `max` submissions off the queue. Servicing core, interrupts off. */
static u32 ring_consume(struct ring *r, u32 max)
{
    struct ring_priv *pv = priv(r);
    u32 n = 0;
    u32 tail = atomic_load_acquire(&r->hdr->sq_tail);

    while (n < max && pv->sq_head != tail) {
        /* Back-pressure: never accept more than the completion queue can
         * hold, so a completion always has a slot waiting for it. */
        if (r->inflight + cq_ready(r) >= r->cq_entries)
            break;
        struct rime_sqe sqe = r->sqes[pv->sq_head & (r->sq_entries - 1)];   /* one read, then ours */
        pv->sq_head++;
        atomic_store_release(&r->hdr->sq_head, pv->sq_head);
        r->inflight++;
        r->stat_submitted++;
        ring_exec(r, &sqe);
        n++;
    }
    return n;
}

/* A polled ring wants a core that has nothing better to do: the highest
 * one with no process on it, failing that simply the next one along. */
static u32 pick_service_core(u32 owner)
{
    if (ncpus < 2)
        return owner;
    for (u32 i = ncpus; i-- > 0;)
        if (i != owner && list_empty(&cpus[i].procs))   /* a glance at another core's list head */
            return i;
    return (owner + 1) % ncpus;
}

static void kpoll_register_msg(u64 rp, u64 unused)
{
    struct ring *r = (struct ring *)rp;
    list_add_tail(&this_cpu()->kpoll_rings, &r->kpoll_link);
}

int ring_create(struct proc *p, u32 entries, u32 flags, struct rime_ring_info *info, struct ring **out)
{
    if (!IS_POW2(entries) || entries < RING_MIN_ENTRIES || entries > RING_MAX_ENTRIES ||
        (flags & ~RIME_SETUP_KPOLL))
        return -E_INVAL;

    u32 cq_entries = entries * 2;
    u64 sq_bytes = ALIGN_UP((u64)entries * sizeof(struct rime_sqe), PAGE_SIZE);
    u64 cq_bytes = ALIGN_UP((u64)cq_entries * sizeof(struct rime_cqe), PAGE_SIZE);
    u64 npages = (RING_HDR_BYTES + sq_bytes + cq_bytes) / PAGE_SIZE;

    struct ring *r = kzalloc(sizeof *r + sizeof(struct ring_priv));
    if (!r)
        return -E_NOMEM;
    r->mem = frame_alloc(p->pool, npages);
    if (!r->mem) {
        kfree(r);
        return -E_NOMEM;
    }
    kobj_init(&r->obj, CAP_T_RING, ring_destroy);
    list_init(&r->ops);
    list_init(&r->kpoll_link);
    r->owner = p;
    r->owner_cpu = p->cpu;
    r->cpu = flags & RIME_SETUP_KPOLL ? pick_service_core(p->cpu) : p->cpu;
    r->remote = r->cpu != r->owner_cpu;
    r->sq_entries = entries;
    r->cq_entries = cq_entries;
    r->setup_flags = flags;
    r->hdr = phys_to_virt(r->mem->pa);
    r->sqes = (struct rime_sqe *)((u8 *)r->hdr + RING_HDR_BYTES);
    r->cqes = (struct rime_cqe *)((u8 *)r->sqes + sq_bytes);

    struct rime_ring_hdr *h = r->hdr;
    h->sq_entries = entries;
    h->cq_entries = cq_entries;
    h->sq_mask = entries - 1;
    h->cq_mask = cq_entries - 1;
    h->sqe_off = RING_HDR_BYTES;
    h->cqe_off = (u32)(RING_HDR_BYTES + sq_bytes);
    h->setup_flags = flags;
    h->flags = flags & RIME_SETUP_KPOLL ? 0 : RIME_RING_NEED_ENTER;

    int err = proc_map(p, r->mem, 0, 0, npages, VM_R | VM_W, &r->uaddr);
    if (err) {
        kobj_put(&r->obj);
        return err;
    }
    list_add_tail(&p->rings, &r->link);
    if (r->remote) {
        kobj_get(&r->obj);              /* the servicing core's reference */
        cpu_send(r->cpu, kpoll_register_msg, (u64)r, 0);
    } else if (flags & RIME_SETUP_KPOLL) {
        list_add_tail(&this_cpu()->kpoll_rings, &r->kpoll_link);
    }

    info->addr = r->uaddr;
    info->size = (u32)(npages * PAGE_SIZE);
    info->sq_entries = entries;
    info->cq_entries = cq_entries;
    info->service_cpu = r->cpu;
    *out = r;
    return 0;
}

/*
 * Attach an object to the ring so that entries can name it by a small
 * index. The reference lasts as long as the ring does. Owner's core; the
 * servicing core learns of the new entry when it reads `nbound`.
 */
int ring_bind(struct ring *r, struct kobj *obj, u32 rights)
{
    u32 n = r->nbound;
    if (n == RIME_RING_MAX_BOUND)
        return -E_NOSPC;
    switch (obj->type) {
    case CAP_T_FRAME:
    case CAP_T_CONSOLE:
    case CAP_T_FILE:
    case CAP_T_NET:
    case CAP_T_UDP:
    case CAP_T_PROC:
        break;
    default:
        return -E_INVAL;
    }
    kobj_get(obj);
    r->bound[n].obj = obj;
    r->bound[n].rights = rights;
    atomic_store_release(&r->nbound, n + 1);
    if (r->remote && obj->type == CAP_T_UDP)
        udp_move(obj, r->cpu);          /* its datagrams should arrive where the ring is serviced */
    return (int)n;
}

static void enter_timeout(void *task)
{
    task_wake(task);
}

static void kick_msg(u64 a, u64 b)
{
    /* Nothing to do: taking the interrupt is what gets the poller going. */
}

/*
 * The one system call of the I/O path: "I queued `to_submit` entries, and I
 * would like to sleep until `min_complete` completions are there."
 * Either number may be zero. Always runs on the owner's core.
 */
s64 ring_enter(struct ring *r, u32 to_submit, u32 min_complete, u64 timeout_ns)
{
    struct task *t = current_task();
    u32 n = to_submit;

    if (r->owner != t->proc)
        return -E_PERM;
    if (r->remote)
        cpu_send(r->cpu, kick_msg, 0, 0);       /* in case the poller dozed off */
    else
        n = ring_consume(r, r->setup_flags & RIME_SETUP_KPOLL ? U32_MAX : to_submit);

    if (min_complete > r->cq_entries)
        min_complete = r->cq_entries;
    u64 deadline = timeout_ns ? ktime_ns() + timeout_ns : 0;

    while (min_complete && cq_ready_shared(r) < min_complete) {
        /* Every submission yields exactly one completion: if nothing is
         * outstanding, nothing will ever arrive. */
        bool idle = r->remote
            ? (s32)(atomic_load_acquire(&r->hdr->sq_tail) - atomic_load_acquire(&r->hdr->cq_tail)) <= 0
            : r->inflight == 0;
        if (idle || t->proc->killed)
            break;
        if (deadline) {
            if (ktime_ns() >= deadline)
                break;
            timer_arm(&t->sleep_timer, deadline, enter_timeout, t);
        }
        r->waiter = t;
        if (r->remote) {
            atomic_store(&r->waiting, min_complete);        /* store, full barrier ... */
            if (cq_ready_shared(r) >= min_complete) {       /* ... then look again */
                atomic_store(&r->waiting, 0);
                r->waiter = NULL;
                timer_cancel(&t->sleep_timer);
                break;
            }
            task_block();
            atomic_store(&r->waiting, 0);
        } else {
            r->wait_for = min_complete;
            task_block();
        }
        r->waiter = NULL;
        timer_cancel(&t->sleep_timer);
    }
    return n;
}

/* Service the polled rings of this core. From the tick and the idle loop. */
u32 ring_kpoll(struct cpu *c)
{
    u32 n = 0;
    list_for_each(pos, &c->kpoll_rings) {
        struct ring *r = list_entry(pos, struct ring, kpoll_link);
        if (atomic_load_relaxed(&r->dying) || (!r->remote && !r->owner))
            continue;
        if (r->remote && atomic_load_relaxed(&r->hdr->flags))
            atomic_store_relaxed(&r->hdr->flags, 0);        /* awake again: no kick needed */
        n += ring_consume(r, 64);
    }
    return n;
}

/*
 * This core is about to halt. Tell the producer of every ring serviced here
 * that it has to kick from now on, then look at each queue one last time.
 * Store NEED_ENTER, full barrier, load sq_tail: together with the mirror
 * image in the program (store sq_tail, barrier, load flags) this cannot
 * lose a submission. Returns true if there is work after all.
 */
bool ring_kpoll_park(struct cpu *c)
{
    bool work = false;
    list_for_each(pos, &c->kpoll_rings) {
        struct ring *r = list_entry(pos, struct ring, kpoll_link);
        if (!r->remote || atomic_load_relaxed(&r->dying))
            continue;
        atomic_store(&r->hdr->flags, RIME_RING_NEED_ENTER);
        if (atomic_load_acquire(&r->hdr->sq_tail) != priv(r)->sq_head)
            work = true;
    }
    return work;
}

/* Servicing core. Nothing may complete into this ring again. */
static void ring_cancel_all(struct ring *r)
{
    list_for_each_safe(pos, tmp, &r->ops) {
        struct ring_op *op = list_entry(pos, struct ring_op, link);
        list_del(&op->link);
        op->ring = NULL;                /* whoever completes it will find nobody home */
        op_cancel(op);
    }
    if (!list_empty(&r->kpoll_link))
        list_del(&r->kpoll_link);
}

static void kpoll_detach_msg(u64 rp, u64 unused)
{
    struct ring *r = (struct ring *)rp;
    ring_cancel_all(r);
    kobj_put(&r->obj);                  /* the reference taken at registration */
}

/* The owning process is exiting. Owner's core. */
void ring_destroy_all(struct proc *p)
{
    list_for_each_safe(pos, tmp, &p->rings) {
        struct ring *r = list_entry(pos, struct ring, link);
        list_del(&r->link);
        r->owner = NULL;
        r->waiter = NULL;
        if (r->remote) {
            atomic_store(&r->dying, true);
            cpu_send(r->cpu, kpoll_detach_msg, (u64)r, 0);
        } else {
            ring_cancel_all(r);
        }
    }
}

void ring_init(void)
{
}
