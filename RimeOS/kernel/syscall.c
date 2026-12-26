/*
 * Rime OS :: system calls.
 *
 * There are few of them, and none does I/O: that is what rings are for.
 * Every call that names an object does so through a capability, and the
 * first thing it does is cap_get() with the type and the rights it needs.
 *
 * System calls run with interrupts off from entry to exit (or to the point
 * where they block). They are short, and it means a core's kernel state is
 * never seen half-updated by one of its own interrupt handlers.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"
#include "sched.h"
#include "kring.h"
#include "fs.h"
#include "net.h"
#include "kbpf.h"

#define ARG(n) (a[n])
typedef s64 (*syscall_fn)(struct proc *p, const u64 *a);

static s64 sys_exit(struct proc *p, const u64 *a)
{
    proc_exit((s32)ARG(0));
}

static s64 sys_yield(struct proc *p, const u64 *a)
{
    schedule();
    return 0;
}

static s64 sys_debug_write(struct proc *p, const u64 *a)
{
    char buf[200];
    u64 len = ARG(1) < sizeof buf - 1 ? ARG(1) : sizeof buf - 1;
    if (copy_from_user(p, buf, ARG(0), len))
        return -E_FAULT;
    buf[len] = 0;
    klog("%s[%u]: %s\n", p->name, p->pid, buf);
    return (s64)len;
}

static s64 sys_cap_info(struct proc *p, const u64 *a)
{
    int err;
    struct kobj *o = cap_get(&p->cs, (cap_t)ARG(0), 0, 0, &err);
    if (!o)
        return err;
    struct cap_info info = { .type = o->type, .rights = p->cs.slot[ARG(0)].rights };
    switch (o->type) {
    case CAP_T_MEMPOOL: {
        struct mempool *m = container_of(o, struct mempool, obj);
        info.a = m->limit;
        info.b = atomic_load_relaxed(&m->used);
        break;
    }
    case CAP_T_FRAME: {
        struct frame *f = container_of(o, struct frame, obj);
        info.a = f->npages;
        break;
    }
    case CAP_T_PROC: {
        struct proc *t = container_of(o, struct proc, obj);
        info.a = t->pid;
        info.b = t->exited;
        break;
    }
    case CAP_T_FILE: {
        struct file *f = container_of(o, struct file, obj);
        info.a = f->size;
        break;
    }
    case CAP_T_RING: {
        struct ring *r = container_of(o, struct ring, obj);
        info.a = r->sq_entries;
        info.b = r->stat_completed;
        break;
    }
    case CAP_T_UDP:
        info.a = udp_port_of(o);
        break;
    }
    return copy_to_user(p, ARG(1), &info, sizeof info);
}

/* A second handle to the same object, with no more rights than the first. */
static s64 sys_cap_copy(struct proc *p, const u64 *a)
{
    int err;
    struct kobj *o = cap_get(&p->cs, (cap_t)ARG(0), 0, 0, &err);
    if (!o)
        return err;
    return cap_install(&p->cs, o, p->cs.slot[ARG(0)].rights & (u32)ARG(1));
}

static s64 sys_cap_drop(struct proc *p, const u64 *a)
{
    return cap_drop(&p->cs, (cap_t)ARG(0));
}

static s64 sys_frame_alloc(struct proc *p, const u64 *a)
{
    int err;
    struct mempool *m = cap_get(&p->cs, (cap_t)ARG(0), CAP_T_MEMPOOL, CAP_R_WRITE, &err);
    if (!m)
        return err;
    struct frame *f = frame_alloc(m, ARG(1));
    if (!f)
        return -E_NOMEM;
    cap_t h = cap_install(&p->cs, &f->obj, CAP_R_READ | CAP_R_WRITE | CAP_R_EXEC | CAP_R_GRANT);
    kobj_put(&f->obj);
    return h;
}

static s64 sys_vm_map(struct proc *p, const u64 *a)
{
    int err;
    u32 prot = (u32)ARG(4);
    u32 need = CAP_R_READ | (prot & VM_W ? CAP_R_WRITE : 0) | (prot & VM_X ? CAP_R_EXEC : 0);
    if (prot & ~(VM_R | VM_W | VM_X))
        return -E_INVAL;
    struct frame *f = cap_get(&p->cs, (cap_t)ARG(0), CAP_T_FRAME, need, &err);
    if (!f)
        return err;
    u64 va = 0;
    err = proc_map(p, f, ARG(1), ARG(2), ARG(3), prot, &va);
    return err ? err : (s64)va;
}

static s64 sys_vm_unmap(struct proc *p, const u64 *a)
{
    return proc_unmap(p, ARG(0), ARG(1));
}

static s64 sys_mempool_split(struct proc *p, const u64 *a)
{
    int err;
    struct mempool *m = cap_get(&p->cs, (cap_t)ARG(0), CAP_T_MEMPOOL, CAP_R_MANAGE, &err);
    if (!m)
        return err;
    struct mempool *child = mempool_create(m, ARG(1));
    if (!child)
        return -E_NOMEM;
    cap_t h = cap_install(&p->cs, &child->obj, CAP_R_ALL);
    kobj_put(&child->obj);
    return h;
}

static s64 sys_ring_setup(struct proc *p, const u64 *a)
{
    struct rime_ring_info info;
    struct ring *r;
    int err = ring_create(p, (u32)ARG(0), (u32)ARG(1), &info, &r);
    if (err)
        return err;
    cap_t h = cap_install(&p->cs, &r->obj, CAP_R_READ | CAP_R_WRITE);
    kobj_put(&r->obj);                  /* the table (if it took it) holds the ring now */
    if (h < 0)
        return h;
    if (copy_to_user(p, ARG(2), &info, sizeof info)) {
        cap_drop(&p->cs, h);
        return -E_FAULT;
    }
    return h;
}

static s64 sys_ring_enter(struct proc *p, const u64 *a)
{
    int err;
    struct ring *r = cap_get(&p->cs, (cap_t)ARG(0), CAP_T_RING, CAP_R_WRITE, &err);
    if (!r)
        return err;
    return ring_enter(r, (u32)ARG(1), (u32)ARG(2), ARG(3));
}

static s64 sys_ring_bind(struct proc *p, const u64 *a)
{
    int err;
    struct ring *r = cap_get(&p->cs, (cap_t)ARG(0), CAP_T_RING, CAP_R_WRITE, &err);
    if (!r)
        return err;
    if (r->owner != p)
        return -E_PERM;
    struct kobj *o = cap_get(&p->cs, (cap_t)ARG(1), 0, 0, &err);
    if (!o)
        return err;
    return ring_bind(r, o, p->cs.slot[ARG(1)].rights);
}

static s64 sys_open(struct proc *p, const u64 *a)
{
    int err;
    char path[48];
    if (!cap_get(&p->cs, (cap_t)ARG(0), CAP_T_FS, CAP_R_READ, &err))
        return err;
    if (ARG(2) == 0 || ARG(2) >= sizeof path)
        return -E_INVAL;
    if (copy_from_user(p, path, ARG(1), ARG(2)))
        return -E_FAULT;
    path[ARG(2)] = 0;
    struct file *f;
    err = ramfs_open(path, &f);
    if (err)
        return err;
    cap_t h = cap_install(&p->cs, &f->obj, CAP_R_READ | CAP_R_EXEC | CAP_R_GRANT);
    kobj_put(&f->obj);
    return h;
}

static s64 sys_readdir(struct proc *p, const u64 *a)
{
    int err;
    struct rime_dirent d;
    if (!cap_get(&p->cs, (cap_t)ARG(0), CAP_T_FS, CAP_R_READ, &err))
        return err;
    err = ramfs_readdir((u32)ARG(1), &d);
    return err ? err : copy_to_user(p, ARG(2), &d, sizeof d);
}

/*
 * Start a program. The child gets exactly the capabilities listed in the
 * request, at the same indices, and nothing else. Its memory comes from the
 * pool passed in slot CAP_MEM, so the parent decides how much it may use.
 */
static s64 sys_spawn(struct proc *p, const u64 *a)
{
    struct rime_spawn req;
    cap_t caps[CSPACE_SLOTS];
    char *args = NULL;
    struct proc *child = NULL;
    int err;

    if (copy_from_user(p, &req, ARG(0), sizeof req))
        return -E_FAULT;
    if (req.ncaps > CSPACE_SLOTS || req.args_len > 1024)
        return -E_INVAL;
    if (req.ncaps && copy_from_user(p, caps, req.caps, req.ncaps * sizeof(cap_t)))
        return -E_FAULT;
    req.name[sizeof req.name - 1] = 0;

    struct file *file = cap_get(&p->cs, req.file, CAP_T_FILE, CAP_R_READ | CAP_R_EXEC, &err);
    if (!file)
        return err;
    u32 cpu = this_cpu()->id;
    if (req.cpuset != CAP_NULL) {       /* placing a process elsewhere takes authority */
        if (!cap_get(&p->cs, req.cpuset, CAP_T_CPUSET, CAP_R_WRITE, &err))
            return err;
        if (req.cpu >= ncpus)
            return -E_INVAL;
        cpu = req.cpu;
    }
    if (req.ncaps <= CAP_MEM || caps[CAP_MEM] == CAP_NULL)
        return -E_INVAL;
    struct mempool *pool = cap_get(&p->cs, caps[CAP_MEM], CAP_T_MEMPOOL, CAP_R_WRITE | CAP_R_GRANT, &err);
    if (!pool)
        return err;

    if (req.args_len) {
        args = kmalloc(req.args_len);
        if (!args)
            return -E_NOMEM;
        if (copy_from_user(p, args, req.args, req.args_len)) {
            kfree(args);
            return -E_FAULT;
        }
    }
    err = proc_create(req.name[0] ? req.name : file->name, file->data, file->size, pool, args,
                      req.args_len, cpu, &child);
    kfree(args);
    if (err)
        return err;

    for (u32 i = 0; i < req.ncaps; i++) {
        if (caps[i] == CAP_NULL)
            continue;
        struct kobj *o = cap_get(&p->cs, caps[i], 0, CAP_R_GRANT, &err);
        if (!o || (err = cap_install_at(&child->cs, i, o, p->cs.slot[caps[i]].rights))) {
            proc_abort(child);
            return err;
        }
    }
    cap_t h = cap_install(&p->cs, &child->obj, CAP_R_READ | CAP_R_MANAGE | CAP_R_GRANT);
    if (h < 0) {
        proc_abort(child);
        return h;
    }
    proc_start(child);
    return h;
}

static s64 sys_kill(struct proc *p, const u64 *a)
{
    int err;
    struct proc *t = cap_get(&p->cs, (cap_t)ARG(0), CAP_T_PROC, CAP_R_MANAGE, &err);
    if (!t)
        return err;
    proc_kill(t);
    return 0;
}

static s64 sys_udp_bind(struct proc *p, const u64 *a)
{
    int err;
    if (!cap_get(&p->cs, (cap_t)ARG(0), CAP_T_NET, CAP_R_READ | CAP_R_WRITE, &err))
        return err;
    struct kobj *sock;
    err = udp_bind((u16)ARG(1), &sock);
    if (err)
        return err;
    cap_t h = cap_install(&p->cs, sock, CAP_R_READ | CAP_R_WRITE | CAP_R_GRANT);
    kobj_put(sock);
    return h;
}

static s64 sys_bpf_map_create(struct proc *p, const u64 *a)
{
    int err;
    struct rime_bpf_map_attr attr;
    if (!cap_get(&p->cs, (cap_t)ARG(0), CAP_T_NET, CAP_R_MANAGE, &err))
        return err;
    if (copy_from_user(p, &attr, ARG(1), sizeof attr))
        return -E_FAULT;
    struct bpf_map *m;
    err = bpf_map_create(&attr, &m);
    if (err)
        return err;
    cap_t h = cap_install(&p->cs, &m->obj, CAP_R_READ | CAP_R_WRITE | CAP_R_GRANT);
    kobj_put(&m->obj);
    return h;
}

static s64 sys_bpf_map_op(struct proc *p, const u64 *a)
{
    int err;
    u32 op = (u32)ARG(1);
    struct bpf_map *m = cap_get(&p->cs, (cap_t)ARG(0), CAP_T_BPF_MAP,
                                op == RIME_BPF_MAP_LOOKUP || op == RIME_BPF_MAP_NEXT_KEY
                                    ? CAP_R_READ : CAP_R_WRITE, &err);
    if (!m)
        return err;
    return bpf_map_user_op(p, m, op, ARG(2), ARG(3), (u32)ARG(4));
}

static s64 sys_bpf_prog_load(struct proc *p, const u64 *a)
{
    int err;
    struct rime_bpf_load req;
    if (!cap_get(&p->cs, (cap_t)ARG(0), CAP_T_NET, CAP_R_MANAGE, &err))
        return err;
    if (copy_from_user(p, &req, ARG(1), sizeof req))
        return -E_FAULT;
    struct bpf_prog *prog;
    err = bpf_prog_load_user(p, &req, &prog);
    if (err)
        return err;
    cap_t h = cap_install(&p->cs, &prog->obj, CAP_R_READ | CAP_R_GRANT);
    kobj_put(&prog->obj);
    return h;
}

/* Hang a verified program on the receive path, or take it off (CAP_NULL). */
static s64 sys_net_attach(struct proc *p, const u64 *a)
{
    int err;
    if (!cap_get(&p->cs, (cap_t)ARG(0), CAP_T_NET, CAP_R_MANAGE, &err))
        return err;
    struct bpf_prog *prog = NULL;
    if ((cap_t)ARG(1) != CAP_NULL) {
        prog = cap_get(&p->cs, (cap_t)ARG(1), CAP_T_BPF_PROG, CAP_R_READ, &err);
        if (!prog)
            return err;
    }
    return net_attach_hook(prog);
}

static s64 sys_net_config(struct proc *p, const u64 *a)
{
    int err;
    struct rime_net_config cfg;
    if (!cap_get(&p->cs, (cap_t)ARG(0), CAP_T_NET, CAP_R_MANAGE, &err))
        return err;
    if (copy_from_user(p, &cfg, ARG(1), sizeof cfg))
        return -E_FAULT;
    net_configure(cfg.ip, cfg.netmask, cfg.gateway);
    return 0;
}

static s64 sys_sysinfo(struct proc *p, const u64 *a)
{
    int err;
    u64 len = ARG(3);
    if (!cap_get(&p->cs, (cap_t)ARG(0), CAP_T_SYSINFO, CAP_R_READ, &err))
        return err;

    switch (ARG(1)) {
    case SYSINFO_SYSTEM: {
        struct rime_sys_system s;
        memset(&s, 0, sizeof s);
        strlcpy(s.version, RIME_VERSION, sizeof s.version);
        s.ncpus = ncpus;
        s.page_size = PAGE_SIZE;
        s.total_pages = pmm_total_pages();
        s.free_pages = pmm_free_pages();
        s.uptime_ns = ktime_ns();
        s.tsc_hz = tsc_hz;
        if (len < sizeof s)
            return -E_INVAL;
        return copy_to_user(p, ARG(2), &s, sizeof s) ? -E_FAULT : (s64)sizeof s;
    }
    case SYSINFO_CPUS: {
        u32 n = 0;
        for (u32 i = 0; i < ncpus && (n + 1) * sizeof(struct rime_sys_cpu) <= len; i++, n++) {
            struct cpu *c = &cpus[i];
            struct rime_sys_cpu s = {
                .id = c->id, .apic_id = c->apic_id, .busy_ns = c->stat_busy_ns,
                .idle_ns = c->stat_idle_ns, .switches = c->stat_switches, .irqs = c->stat_irqs,
                .syscalls = c->stat_syscalls, .ring_ops = c->stat_ring_ops,
                .page_cache = c->pc_count, .msgs_in = c->stat_msgs_in,
            };
            if (copy_to_user(p, ARG(2) + n * sizeof s, &s, sizeof s))
                return -E_FAULT;
        }
        return (s64)(n * sizeof(struct rime_sys_cpu));
    }
    case SYSINFO_PROCS: {
        u32 n = 0;
        proc_publish(p);                /* the caller at least sees itself up to date */
        for (u32 i = 0; i < MAX_PROCS && (n + 1) * sizeof(struct rime_sys_proc) <= len; i++) {
            struct rime_sys_proc s = proc_table[i];
            if (s.state == RIME_PROC_FREE)
                continue;
            if (copy_to_user(p, ARG(2) + n * sizeof s, &s, sizeof s))
                return -E_FAULT;
            n++;
        }
        return (s64)(n * sizeof(struct rime_sys_proc));
    }
    case SYSINFO_NET: {
        struct rime_sys_net s;
        net_stats(&s);
        if (len < sizeof s)
            return -E_INVAL;
        return copy_to_user(p, ARG(2), &s, sizeof s) ? -E_FAULT : (s64)sizeof s;
    }
    case SYSINFO_DMESG: {
        if (len == 0)
            return 0;
        if (len > 65536)
            len = 65536;
        u64 npages = ALIGN_UP(len, PAGE_SIZE) / PAGE_SIZE;
        char *buf = kmalloc_pages(npages);
        if (!buf)
            return -E_NOMEM;
        usize n = dmesg_read(buf, len);
        err = copy_to_user(p, ARG(2), buf, n);
        kfree_pages(buf, npages);
        return err ? -E_FAULT : (s64)n;
    }
    }
    return -E_INVAL;
}

static s64 sys_clock(struct proc *p, const u64 *a)
{
    return (s64)ktime_ns();
}

static const syscall_fn table[SYS_MAX] = {
    [SYS_exit] = sys_exit,
    [SYS_yield] = sys_yield,
    [SYS_debug_write] = sys_debug_write,
    [SYS_cap_info] = sys_cap_info,
    [SYS_cap_copy] = sys_cap_copy,
    [SYS_cap_drop] = sys_cap_drop,
    [SYS_frame_alloc] = sys_frame_alloc,
    [SYS_vm_map] = sys_vm_map,
    [SYS_vm_unmap] = sys_vm_unmap,
    [SYS_mempool_split] = sys_mempool_split,
    [SYS_ring_setup] = sys_ring_setup,
    [SYS_ring_enter] = sys_ring_enter,
    [SYS_open] = sys_open,
    [SYS_readdir] = sys_readdir,
    [SYS_spawn] = sys_spawn,
    [SYS_kill] = sys_kill,
    [SYS_udp_bind] = sys_udp_bind,
    [SYS_bpf_map_create] = sys_bpf_map_create,
    [SYS_bpf_map_op] = sys_bpf_map_op,
    [SYS_bpf_prog_load] = sys_bpf_prog_load,
    [SYS_net_attach] = sys_net_attach,
    [SYS_sysinfo] = sys_sysinfo,
    [SYS_clock] = sys_clock,
    [SYS_net_config] = sys_net_config,
    [SYS_ring_bind] = sys_ring_bind,
};

void syscall_dispatch(struct trapframe *tf)
{
    struct cpu *c = this_cpu();
    struct proc *p = c->current->proc;
    const u64 a[6] = { tf->rdi, tf->rsi, tf->rdx, tf->r10, tf->r8, tf->r9 };

    c->stat_syscalls++;
    p->stat_syscalls++;
    tf->rax = tf->rax < SYS_MAX && table[tf->rax] ? (u64)table[tf->rax](p, a) : (u64)-E_NOSYS;

    if (p->killed)
        proc_exit(-E_CANCELED);
    if (c->need_resched)
        schedule();
}
