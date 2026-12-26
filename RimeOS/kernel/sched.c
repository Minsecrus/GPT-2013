/*
 * Rime OS :: the per-core scheduler.
 *
 * Round-robin over a list only this core touches. The kernel is not
 * preemptible: a task in kernel mode runs until it blocks or returns to user
 * mode. With one owner per data structure and no preemption inside the
 * kernel, the only concurrency left on a core is "an interrupt arrives",
 * and that is handled by turning interrupts off for a few instructions.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"
#include "sched.h"
#include "kring.h"

#define KSTACK_PAGES 4
#define SLICE_TICKS  10

extern void context_switch(struct task *prev, struct task *next);
extern void task_bootstrap(void);

static struct task idle_tasks[MAX_CPUS];

/* Kernel stacks are recycled through one list for the whole machine, threaded
 * through the lowest word of each free stack. A stack is taken on the core
 * that creates a process and given back on the core the process died on,
 * which are often different, so per-core lists would slowly drain one core
 * into another. Creating a process is a slow path; one lock is fine here. */
static u64 free_stacks;
static struct spinlock stack_lock;

void *kstack_get(void)
{
    u64 f = spin_lock_irqsave(&stack_lock);
    u64 top = free_stacks;
    if (top)
        free_stacks = *(u64 *)(top - KSTACK_PAGES * PAGE_SIZE);
    spin_unlock_irqrestore(&stack_lock, f);
    return top ? (void *)top : kstack_alloc(KSTACK_PAGES);
}

void kstack_put(void *top)
{
    u64 f = spin_lock_irqsave(&stack_lock);
    *(u64 *)((u64)top - KSTACK_PAGES * PAGE_SIZE) = free_stacks;
    free_stacks = (u64)top;
    spin_unlock_irqrestore(&stack_lock, f);
}

void sched_init_cpu(struct cpu *c)
{
    struct task *t = &idle_tasks[c->id];
    memset(t, 0, sizeof *t);
    t->is_idle = true;
    t->state = TASK_RUNNING;
    t->cpu = c->id;
    snprintf(t->name, sizeof t->name, "idle/%u", c->id);
    c->idle = t;
    c->current = t;
    c->stat_stamp = ktime_ns();
}

struct task *kthread_create(const char *name, void (*fn)(void *), void *arg)
{
    struct task *t = kmalloc_pages(1);
    if (!t)
        return NULL;
    void *top = kstack_get();
    if (!top) {
        kfree_pages(t, 1);
        return NULL;
    }
    t->kstack_top = (u64)top;
    t->cpu = this_cpu()->id;
    t->state = TASK_BLOCKED;
    strlcpy(t->name, name, sizeof t->name);

    /* The frame context_switch() pops: r15 r14 r13 r12 rbx rbp, return address. */
    u64 *sp = top;
    *--sp = (u64)task_bootstrap;
    *--sp = 0;                          /* rbp */
    *--sp = 0;                          /* rbx */
    *--sp = (u64)fn;                    /* r12 */
    *--sp = (u64)arg;                   /* r13 */
    *--sp = 0;                          /* r14 */
    *--sp = 0;                          /* r15 */
    t->rsp = (u64)sp;
    return t;
}

void sched_add(struct task *t)
{
    u64 f = irq_save();
    struct cpu *c = this_cpu();
    kassert(t->cpu == c->id);
    t->state = TASK_RUNNABLE;
    list_add_tail(&c->runq, &t->rq_link);
    c->need_resched = true;
    irq_restore(f);
}

static void account(struct cpu *c)
{
    u64 now = ktime_ns();
    u64 d = now - c->stat_stamp;
    c->stat_stamp = now;
    if (c->current->is_idle) {
        c->stat_idle_ns += d;
    } else {
        c->stat_busy_ns += d;
        c->current->cpu_ns += d;
    }
}

void schedule(void)
{
    u64 f = irq_save();
    struct cpu *c = this_cpu();
    struct task *prev = c->current, *next;

    c->need_resched = false;
    if (prev->state == TASK_RUNNING) {
        prev->state = TASK_RUNNABLE;
        if (!prev->is_idle)
            list_add_tail(&c->runq, &prev->rq_link);
    } else if (prev->state == TASK_BLOCKED && prev->proc) {
        proc_table[prev->proc->slot].state = RIME_PROC_BLOCKED;
    }
    if (list_empty(&c->runq)) {
        next = c->idle;
    } else {
        next = list_entry(c->runq.next, struct task, rq_link);
        list_del(&next->rq_link);
    }
    next->state = TASK_RUNNING;

    if (next != prev) {
        account(c);
        c->stat_switches++;
        if (prev->proc)
            __asm__ volatile("fxsave64 %0" : "=m"(prev->fpu));
        c->current = next;
        c->kernel_rsp = next->kstack_top;
        c->tss.rsp0 = next->kstack_top;
        if (next->proc) {
            __asm__ volatile("fxrstor64 %0" : : "m"(next->fpu));
            if (read_cr3() != next->proc->pml4)
                write_cr3(next->proc->pml4);
        }
        next->slice_start = c->tick;
        context_switch(prev, next);
        sched_finish_switch();          /* we are `prev` again, possibly much later */
    }
    irq_restore(f);
}

/* Runs on the new task's stack right after every switch. The task that just
 * left cannot free its own stack, so the next one does it. */
static struct task *zombie[MAX_CPUS];

void sched_finish_switch(void)
{
    struct cpu *c = this_cpu();
    struct task *z = zombie[c->id];
    if (z && z != c->current) {
        zombie[c->id] = NULL;
        kstack_put((void *)z->kstack_top);
        kfree_pages(z, 1);
    }
}

NORETURN void task_exit_self(void)
{
    irq_disable();
    struct cpu *c = this_cpu();
    struct task *t = c->current;
    t->state = TASK_ZOMBIE;
    if (read_cr3() != kernel_pml4)
        write_cr3(kernel_pml4);         /* its address space may be gone already */
    zombie[c->id] = t;
    schedule();
    panic("zombie task ran again");
}

void task_block(void)
{
    kassert(!irqs_enabled());
    current_task()->state = TASK_BLOCKED;
    schedule();
}

void task_wake(struct task *t)
{
    u64 f = irq_save();
    struct cpu *c = this_cpu();
    kassert(t->cpu == c->id);
    if (t->state == TASK_BLOCKED) {
        t->state = TASK_RUNNABLE;
        list_add_tail(&c->runq, &t->rq_link);
        c->need_resched = true;
        if (t->proc)
            proc_table[t->proc->slot].state = RIME_PROC_RUNNING;
    }
    irq_restore(f);
}

static void wake_msg(u64 task, u64 unused)
{
    task_wake((struct task *)task);
}

void task_wake_remote(struct task *t)
{
    cpu_send(t->cpu, wake_msg, (u64)t, 0);
}

static void sleep_timeout(void *arg)
{
    task_wake(arg);
}

void task_sleep_ns(u64 ns)
{
    struct task *t = current_task();
    u64 f = irq_save();
    timer_arm(&t->sleep_timer, ktime_ns() + ns, sleep_timeout, t);
    task_block();
    timer_cancel(&t->sleep_timer);
    irq_restore(f);
}

/* The timer interrupt, HZ times a second on every core. */
void sched_tick(struct trapframe *tf)
{
    struct cpu *c = this_cpu();
    c->tick++;
    account(c);
    if (c->current->proc)
        proc_publish(c->current->proc);
    timers_run(c);
    ring_kpoll(c);
    if (!list_empty(&c->runq) && (c->current->is_idle || c->tick - c->current->slice_start >= SLICE_TICKS))
        c->need_resched = true;
}

/*
 * What a core does when it has no task to run.
 *
 * A core that services polled rings does not go to sleep the moment its
 * queues are empty: it keeps looking for a short while, because the next
 * submission usually follows the last one closely and an interrupt to wake
 * a halted core costs far more than a few more looks. Only after
 * IDLE_SPIN_NS without work does it tell the producers "kick me from now
 * on" (ring_kpoll_park) and halt.
 */
#define IDLE_SPIN_NS 200000

NORETURN void sched_idle(void)
{
    struct cpu *c = this_cpu();
    u64 last_work = 0;

    for (;;) {
        irq_disable();
        mailbox_drain(c);
        u32 work = ring_kpoll(c);
        if (!list_empty(&c->runq)) {
            schedule();
            continue;
        }
        if (!list_empty(&c->kpoll_rings)) {
            u64 now = ktime_ns();
            if (work)
                last_work = now;
            if (now - last_work < IDLE_SPIN_NS) {
                irq_enable();           /* let interrupts in between two looks */
                cpu_relax();
                continue;
            }
            if (ring_kpoll_park(c)) {   /* something arrived while we were deciding */
                last_work = now;
                continue;
            }
        }
        c->in_idle = true;
        __asm__ volatile("sti; hlt");   /* STI takes effect after HLT starts: no lost wake-up */
        c->in_idle = false;
    }
}
