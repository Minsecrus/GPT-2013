/*
 * Rime OS :: tasks and processes.
 *
 * Thread-per-core: a task is created on one core and stays there for life.
 * Each core has its own run queue and runs its own round-robin; there is no
 * load balancer and no run-queue lock, because no other core ever looks.
 */
#ifndef RIME_SCHED_H
#define RIME_SCHED_H

#include "kernel.h"
#include "cpu.h"
#include "cap.h"

enum task_state { TASK_RUNNABLE, TASK_RUNNING, TASK_BLOCKED, TASK_ZOMBIE };

struct task {
    u64 rsp;                    /* saved stack pointer; first field (syscall.asm) */
    u64 kstack_top;
    struct proc *proc;          /* NULL for kernel threads */
    struct list rq_link;
    u32 state;
    u32 cpu;
    bool is_idle;
    char name[24];
    u64 cpu_ns;
    u64 slice_start;
    struct ktimer sleep_timer;
    u8 fpu[512] ALIGNED(16);    /* FXSAVE image, user tasks only */
};

/* One mapped region of a process: a window onto a frame object. */
struct vma {
    struct list link;
    u64 start;
    u64 npages;
    struct frame *frame;
    u64 frame_off;              /* in pages */
    u32 prot;                   /* VM_R | VM_W | VM_X */
};

#define MAX_PROCS 64

struct proc {
    struct kobj obj;            /* CAP_T_PROC */
    u32 pid;
    u32 cpu;                    /* the core it lives on, for good */
    char name[24];
    u64 pml4;
    struct cspace cs;
    struct list vmas;
    struct list link;           /* on cpu->procs */
    struct list rings;          /* rings it owns */
    struct list waiters;        /* pending WAIT operations, completed when it exits */
    struct task *task;
    struct mempool *pool;       /* pays for the image and the stack */
    u64 mmap_next;
    bool exited;
    bool killed;                /* asked to die: acts on it at the next kernel exit */
    s32 exit_code;
    u32 slot;                   /* index into proc_table */
    u64 pages;
    u64 stat_syscalls;
};

/* What `ps` sees. Each process keeps its own counters; its core copies them
 * here from the tick, so the cache lines of this table move between cores a
 * thousand times a second rather than on every system call. Other cores
 * read it without synchronisation: a torn read costs one odd number on a
 * status screen. */
extern struct rime_sys_proc proc_table[MAX_PROCS];
void proc_publish(struct proc *p);

/* ---- sched.c ----------------------------------------------------------- */
void sched_init_cpu(struct cpu *c);             /* adopt the current stack as the idle task */
struct task *kthread_create(const char *name, void (*fn)(void *), void *arg);
void *kstack_get(void);                         /* top of a 16 KiB kernel stack */
void kstack_put(void *top);
void sched_add(struct task *t);                 /* make runnable on this core */
void schedule(void);
void sched_finish_switch(void);
void sched_tick(struct trapframe *tf);
NORETURN void sched_idle(void);
NORETURN void task_exit_self(void);
void task_wake(struct task *t);                 /* same core only */
void task_wake_remote(struct task *t);          /* any core */
/* Sleep until woken. Call with interrupts off, after checking the condition. */
void task_block(void);
void task_sleep_ns(u64 ns);

/* ---- proc.c ------------------------------------------------------------ */
void proc_init(void);
int  proc_create(const char *name, const u8 *image, usize image_len, struct mempool *pool,
                 const char *args, u32 args_len, u32 cpu, struct proc **out);
void proc_start(struct proc *p);                /* hand a created process to its core */
void proc_abort(struct proc *p);                /* discard one that was never started */
NORETURN void proc_exit(s32 code);
void proc_fault(struct trapframe *tf, const char *what);
void proc_kill(struct proc *p);
struct vma *proc_find_vma(struct proc *p, u64 va);
int  proc_map(struct proc *p, struct frame *f, u64 va, u64 frame_off, u64 npages, u32 prot, u64 *out_va);
int  proc_unmap(struct proc *p, u64 va, u64 npages);
/* Copy between kernel memory and a process's address space, page by page
 * through the direct map. Works whatever CR3 happens to be loaded. */
int  copy_from_user(struct proc *p, void *dst, u64 src, usize len);
int  copy_to_user(struct proc *p, u64 dst, const void *src, usize len);
static inline struct proc *current_proc(void) { return current_task()->proc; }

/* ---- syscall.c --------------------------------------------------------- */
void syscall_dispatch(struct trapframe *tf);

#endif
