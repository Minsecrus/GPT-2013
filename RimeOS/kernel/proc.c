/*
 * Rime OS :: processes.
 *
 * A process is an address space, a capability table and one thread, bound
 * to one core for life. It is built by whoever spawns it (on the spawner's
 * core), handed to its home core through a mailbox, and from then on only
 * that core ever touches it.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"
#include "sched.h"
#include "kring.h"

#define USER_IMAGE_MIN   0x0000000000010000ull
#define USER_MMAP_BASE   0x0000100000000000ull
#define USER_STACK_TOP   0x00007FFFFFFFE000ull
#define USER_STACK_PAGES 16

_Static_assert(sizeof(struct proc) <= 2048, "struct proc must fit the largest slab class");

struct rime_sys_proc proc_table[MAX_PROCS];
static u32 next_pid = 1;

extern void task_bootstrap_user(void);

/* ---- ELF64 ------------------------------------------------------------- */

struct elf64_ehdr {
    u8  ident[16];
    u16 type, machine;
    u32 version;
    u64 entry, phoff, shoff;
    u32 flags;
    u16 ehsize, phentsize, phnum, shentsize, shnum, shstrndx;
} PACKED;

struct elf64_phdr {
    u32 type, flags;
    u64 offset, vaddr, paddr, filesz, memsz, align;
} PACKED;

#define PT_LOAD 1
#define PF_X 1
#define PF_W 2
#define PF_R 4

struct vma *proc_find_vma(struct proc *p, u64 va)
{
    list_for_each(pos, &p->vmas) {
        struct vma *v = list_entry(pos, struct vma, link);
        if (va >= v->start && va < v->start + v->npages * PAGE_SIZE)
            return v;
    }
    return NULL;
}

int proc_map(struct proc *p, struct frame *f, u64 va, u64 frame_off, u64 npages, u32 prot, u64 *out_va)
{
    if (npages == 0 || frame_off + npages > f->npages || frame_off + npages < frame_off)
        return -E_INVAL;
    if (va == 0) {
        va = p->mmap_next;
        p->mmap_next += (npages + 1) * PAGE_SIZE;       /* leave a hole between mappings */
    }
    if ((va & (PAGE_SIZE - 1)) || va < USER_IMAGE_MIN || va >= USER_TOP ||
        npages > (USER_TOP - va) / PAGE_SIZE)
        return -E_INVAL;
    u64 end = va + npages * PAGE_SIZE;
    list_for_each(pos, &p->vmas) {
        struct vma *v = list_entry(pos, struct vma, link);
        if (va < v->start + v->npages * PAGE_SIZE && v->start < end)
            return -E_EXIST;
    }

    struct vma *v = kzalloc(sizeof *v);
    if (!v)
        return -E_NOMEM;
    u64 flags = PTE_U | (prot & VM_W ? PTE_W : 0) | (!(prot & VM_X) && cpu_has_nx ? PTE_NX : 0);
    for (u64 i = 0; i < npages; i++) {
        if (vmm_map(p->pml4, va + i * PAGE_SIZE, f->pa + (frame_off + i) * PAGE_SIZE, flags)) {
            while (i--)
                vmm_unmap(p->pml4, va + i * PAGE_SIZE);
            kfree(v);
            return -E_NOMEM;
        }
    }
    kobj_get(&f->obj);
    v->start = va;
    v->npages = npages;
    v->frame = f;
    v->frame_off = frame_off;
    v->prot = prot;
    list_add_tail(&p->vmas, &v->link);
    p->pages += npages;
    if (out_va)
        *out_va = va;
    return 0;
}

/* Unmaps exactly one earlier mapping. */
int proc_unmap(struct proc *p, u64 va, u64 npages)
{
    struct vma *v = proc_find_vma(p, va);
    if (!v || v->start != va || v->npages != npages)
        return -E_INVAL;
    for (u64 i = 0; i < npages; i++)
        vmm_unmap(p->pml4, va + i * PAGE_SIZE);
    list_del(&v->link);
    p->pages -= npages;
    kobj_put(&v->frame->obj);
    kfree(v);
    return 0;
}

static int user_copy(struct proc *p, u64 uaddr, u8 *kbuf, usize len, bool to_user)
{
    if (uaddr >= USER_TOP || len > USER_TOP - uaddr)
        return -E_FAULT;
    while (len) {
        u64 pa, flags;
        if (!vmm_lookup(p->pml4, uaddr, &pa, &flags) || !(flags & PTE_U) ||
            (to_user && !(flags & PTE_W)))
            return -E_FAULT;
        usize n = PAGE_SIZE - (uaddr & (PAGE_SIZE - 1));
        if (n > len)
            n = len;
        if (to_user)
            memcpy(phys_to_virt(pa), kbuf, n);
        else
            memcpy(kbuf, phys_to_virt(pa), n);
        uaddr += n;
        kbuf += n;
        len -= n;
    }
    return 0;
}

int copy_from_user(struct proc *p, void *dst, u64 src, usize len)
{
    return user_copy(p, src, dst, len, false);
}

int copy_to_user(struct proc *p, u64 dst, const void *src, usize len)
{
    return user_copy(p, dst, (u8 *)src, len, true);
}

static int load_elf(struct proc *p, const u8 *img, usize len, u64 *entry)
{
    struct elf64_ehdr eh;
    if (len < sizeof eh)
        return -E_NOEXEC;
    memcpy(&eh, img, sizeof eh);
    if (memcmp(eh.ident, "\x7f" "ELF", 4) != 0 || eh.ident[4] != 2 || eh.ident[5] != 1 ||
        eh.type != 2 || eh.machine != 62 || eh.phentsize != sizeof(struct elf64_phdr) ||
        eh.phnum == 0 || eh.phnum > 16 || eh.phoff > len ||
        (len - eh.phoff) / sizeof(struct elf64_phdr) < eh.phnum)
        return -E_NOEXEC;

    for (u32 i = 0; i < eh.phnum; i++) {
        struct elf64_phdr ph;
        memcpy(&ph, img + eh.phoff + i * sizeof ph, sizeof ph);
        if (ph.type != PT_LOAD || ph.memsz == 0)
            continue;
        if (ph.filesz > ph.memsz || ph.offset > len || ph.filesz > len - ph.offset ||
            ph.vaddr < USER_IMAGE_MIN || ph.memsz > USER_MMAP_BASE ||
            ph.vaddr > USER_MMAP_BASE - ph.memsz)
            return -E_NOEXEC;
        u64 start = ALIGN_DOWN(ph.vaddr, PAGE_SIZE);
        u64 npages = (ALIGN_UP(ph.vaddr + ph.memsz, PAGE_SIZE) - start) / PAGE_SIZE;
        struct frame *f = frame_alloc(p->pool, npages);
        if (!f)
            return -E_NOMEM;
        memcpy((u8 *)phys_to_virt(f->pa) + (ph.vaddr - start), img + ph.offset, ph.filesz);
        u32 prot = (ph.flags & PF_R ? VM_R : 0) | (ph.flags & PF_W ? VM_W : 0) |
                   (ph.flags & PF_X ? VM_X : 0);
        int r = proc_map(p, f, start, 0, npages, prot, NULL);
        kobj_put(&f->obj);              /* the mapping keeps its own reference */
        if (r)
            return r;
    }
    if (eh.entry < USER_IMAGE_MIN || eh.entry >= USER_MMAP_BASE)
        return -E_NOEXEC;
    *entry = eh.entry;
    return 0;
}

/* ---- life cycle --------------------------------------------------------- */

static void proc_destroy(struct kobj *o)
{
    kfree(container_of(o, struct proc, obj));
}

static void release_memory(struct proc *p)
{
    list_for_each_safe(pos, tmp, &p->vmas) {
        struct vma *v = list_entry(pos, struct vma, link);
        list_del(&v->link);
        kobj_put(&v->frame->obj);
        kfree(v);
    }
    if (p->pml4) {
        if (read_cr3() == p->pml4)
            write_cr3(kernel_pml4);
        vmm_free_aspace(p->pml4);
        p->pml4 = 0;
    }
}

/*
 * Build a process that is ready to run but not yet started: image loaded,
 * stack mapped, empty capability table. The caller fills in capabilities
 * and then calls proc_start().
 */
int proc_create(const char *name, const u8 *image, usize image_len, struct mempool *pool,
                const char *args, u32 args_len, u32 cpu, struct proc **out)
{
    int r = -E_NOMEM;
    u64 entry = 0;
    struct proc *p = kzalloc(sizeof *p);
    if (!p)
        return -E_NOMEM;
    kobj_init(&p->obj, CAP_T_PROC, proc_destroy);
    list_init(&p->vmas);
    list_init(&p->rings);
    list_init(&p->waiters);
    list_init(&p->link);
    strlcpy(p->name, name, sizeof p->name);
    p->cpu = cpu;
    p->pool = pool;
    kobj_get(&pool->obj);
    p->mmap_next = USER_MMAP_BASE;
    p->slot = MAX_PROCS;
    p->pml4 = vmm_new_aspace();
    if (!p->pml4)
        goto fail;

    r = load_elf(p, image, image_len, &entry);
    if (r)
        goto fail;

    r = -E_NOMEM;
    struct frame *sf = frame_alloc(pool, USER_STACK_PAGES);
    if (!sf)
        goto fail;
    r = proc_map(p, sf, USER_STACK_TOP - USER_STACK_PAGES * PAGE_SIZE, 0, USER_STACK_PAGES,
                 VM_R | VM_W, NULL);
    kobj_put(&sf->obj);
    if (r)
        goto fail;

    /* The command line sits at the very top of the stack. */
    if (args_len > 1024)
        args_len = 1024;
    u64 sp = USER_STACK_TOP - ALIGN_UP(args_len + 1, 16);
    if (args_len && copy_to_user(p, sp, args, args_len)) {
        r = -E_FAULT;
        goto fail;
    }

    r = -E_NOMEM;
    struct task *t = kmalloc_pages(1);
    void *ktop = t ? kstack_get() : NULL;
    if (!ktop) {
        kfree_pages(t, 1);
        goto fail;
    }
    t->kstack_top = (u64)ktop;
    t->proc = p;
    t->cpu = cpu;
    t->state = TASK_BLOCKED;
    strlcpy(t->name, name, sizeof t->name);
    *(u16 *)&t->fpu[0] = 0x037F;        /* x87 control word: all exceptions masked */
    *(u32 *)&t->fpu[24] = 0x1F80;       /* MXCSR likewise */

    struct trapframe *tf = (struct trapframe *)ktop - 1;
    memset(tf, 0, sizeof *tf);
    tf->rip = entry;
    tf->cs = USER_CS;
    tf->rflags = 0x202;                 /* interrupts on */
    tf->rsp = sp;
    tf->ss = USER_DS;
    tf->rdi = sp;                       /* _start(args, args_len) */
    tf->rsi = args_len;
    u64 *ksp = (u64 *)tf;
    *--ksp = (u64)task_bootstrap_user;
    for (int i = 0; i < 6; i++)
        *--ksp = 0;                     /* rbp rbx r12 r13 r14 r15 */
    t->rsp = (u64)ksp;
    p->task = t;

    p->pid = atomic_fetch_add(&next_pid, 1);
    for (u32 i = 0; i < MAX_PROCS; i++) {
        u32 expect = RIME_PROC_FREE;
        if (atomic_cas(&proc_table[i].state, &expect, RIME_PROC_BLOCKED)) {
            p->slot = i;
            proc_table[i].pid = p->pid;
            proc_table[i].cpu = cpu;
            proc_table[i].pages = p->pages;
            proc_table[i].cpu_ns = 0;
            strlcpy(proc_table[i].name, name, sizeof proc_table[i].name);
            break;
        }
    }
    if (p->slot == MAX_PROCS) {
        kstack_put(ktop);
        kfree_pages(t, 1);
        r = -E_NOSPC;
        goto fail;
    }
    *out = p;
    return 0;

fail:
    release_memory(p);
    kobj_put(&pool->obj);
    kobj_put(&p->obj);
    return r;
}

static void adopt_msg(u64 proc, u64 unused)
{
    struct proc *p = (struct proc *)proc;
    struct cpu *c = this_cpu();
    list_add_tail(&c->procs, &p->link);
    proc_table[p->slot].state = RIME_PROC_RUNNING;
    sched_add(p->task);
}

/* Hands the process to its home core. The creator must not touch it again. */
void proc_start(struct proc *p)
{
    cpu_send(p->cpu, adopt_msg, (u64)p, 0);
}

/* Throw away a process that was created but never started. */
void proc_abort(struct proc *p)
{
    cspace_clear(&p->cs);
    release_memory(p);
    proc_table[p->slot].state = RIME_PROC_FREE;
    kstack_put((void *)p->task->kstack_top);
    kfree_pages(p->task, 1);
    kobj_put(&p->pool->obj);
    kobj_put(&p->obj);
}

NORETURN void proc_exit(s32 code)
{
    irq_disable();
    struct task *t = current_task();
    struct proc *p = t->proc;

    if (code != 0)
        klog("proc: %s (pid %u) exited with %d\n", p->name, p->pid, code);
    p->exit_code = code;
    ring_destroy_all(p);
    cspace_clear(&p->cs);
    release_memory(p);
    list_del(&p->link);
    proc_table[p->slot].state = RIME_PROC_FREE;
    atomic_store(&p->exited, true);

    /* Everyone waiting for us gets the exit code. */
    list_for_each_safe(pos, tmp, &p->waiters) {
        struct ring_op *op = list_entry(pos, struct ring_op, wait_link);
        list_del(&op->wait_link);
        ring_op_complete(op, code, 0, 0, NULL, 0);
    }
    kobj_put(&p->pool->obj);
    t->proc = NULL;
    kobj_put(&p->obj);                  /* holders of a PROC capability keep the husk */
    task_exit_self();
}

/* A user program did something the CPU refused. Only that program dies. */
void proc_fault(struct trapframe *tf, const char *what)
{
    struct proc *p = current_proc();
    char msg[160];
    int n = snprintf(msg, sizeof msg, "\n[%s: %s at rip %llx, address %llx]\n", p->name, what, tf->rip,
                     tf->vector == 14 ? read_cr2() : 0);
    console_write(msg, (usize)n);
    klog("proc: %s (pid %u) killed: %s, rip %llx cr2 %llx err %llx\n", p->name, p->pid, what, tf->rip,
         read_cr2(), tf->error);
    proc_exit(-E_FAULT);
}

static void kill_msg(u64 proc, u64 unused)
{
    struct proc *p = (struct proc *)proc;
    if (!p->exited) {
        p->killed = true;
        task_wake(p->task);             /* if it sleeps in the kernel, let it notice */
    }
    kobj_put(&p->obj);
}

void proc_kill(struct proc *p)
{
    kobj_get(&p->obj);
    cpu_send(p->cpu, kill_msg, (u64)p, 0);
}

/* ---- waiting for a process to exit -------------------------------------- */

static void wait_cancel_msg(u64 opp, u64 unused)
{
    struct ring_op *op = (struct ring_op *)opp;
    if (!list_empty(&op->wait_link)) {  /* still parked: nobody will complete it */
        list_del(&op->wait_link);
        ring_op_complete(op, -E_CANCELED, 0, 0, NULL, 0);
    }
}

static void wait_cancel(struct ring_op *op)
{
    struct proc *p = container_of(op->obj, struct proc, obj);
    cpu_send(p->cpu, wait_cancel_msg, (u64)op, 0);
}

static void wait_msg(u64 proc, u64 opp)
{
    struct proc *p = (struct proc *)proc;
    struct ring_op *op = (struct ring_op *)opp;
    if (p->exited)
        ring_op_complete(op, p->exit_code, 0, 0, NULL, 0);
    else
        list_add_tail(&p->waiters, &op->wait_link);
}

/* Park `op` until `p` exits. The process may live on any core. */
void proc_wait(struct proc *p, struct ring_op *op)
{
    op->remote = true;
    op->cancel = wait_cancel;
    cpu_send(p->cpu, wait_msg, (u64)p, (u64)op);
}

void proc_publish(struct proc *p)
{
    struct rime_sys_proc *e = &proc_table[p->slot];
    e->pages = p->pages;
    e->ncaps = p->cs.used;
    e->syscalls = p->stat_syscalls;
    if (p->task)
        e->cpu_ns = p->task->cpu_ns;
}

void proc_init(void)
{
    memset(proc_table, 0, sizeof proc_table);
}
