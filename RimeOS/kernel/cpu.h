/*
 * Rime OS :: per-core state, traps, interrupt controllers, time, and the
 * cross-core mailboxes.
 *
 * The design rule of the whole kernel lives in struct cpu: everything a core
 * touches on a hot path is in *its own* struct cpu, and no other core ever
 * writes there. Cores talk to each other only by posting messages into
 * single-producer/single-consumer rings (the mailboxes below).
 */
#ifndef RIME_CPU_H
#define RIME_CPU_H

#include "kernel.h"

struct task;
struct proc;
struct ring;
struct net_cpu;

/* Saved register state. The layout is fixed by isr.asm and syscall.asm. */
struct trapframe {
    u64 r15, r14, r13, r12, r11, r10, r9, r8;
    u64 rbp, rdi, rsi, rdx, rcx, rbx, rax;
    u64 vector, error;
    u64 rip, cs, rflags, rsp, ss;
};

#define KERNEL_CS 0x08
#define KERNEL_DS 0x10
#define USER_DS   0x23
#define USER_CS   0x2B
#define TSS_SEL   0x30

/* Interrupt vectors. */
#define VEC_IRQ_BASE 0x20           /* ISA IRQ n arrives on 0x20 + n */
#define VEC_KBD      0x21
#define VEC_SERIAL   0x24
#define VEC_NIC_BASE 0x30           /* NIC receive queue n */
#define VEC_NIC_MISC 0x3E           /* NIC link change */
#define VEC_TIMER    0xF0
#define VEC_MAILBOX  0xF1
#define VEC_STOP     0xF2
#define VEC_SPURIOUS 0xFF
#define VEC_SYSCALL  0x100          /* not a real vector: marks syscall frames */

struct tss {
    u32 rsv0;
    u64 rsp0, rsp1, rsp2;
    u64 rsv1;
    u64 ist[7];
    u64 rsv2;
    u16 rsv3;
    u16 iomap;
} PACKED;

/* ---- cross-core mailbox --------------------------------------------------
 * One ring per (sender, receiver) pair, so each ring has exactly one
 * producer and one consumer and needs no lock: the producer owns `tail`,
 * the consumer owns `head`, and each only reads the other's index.
 */
struct mailbox_msg {
    void (*fn)(u64 a, u64 b);
    u64 a, b;
};

#define MAILBOX_SLOTS 256           /* power of two */

struct mailbox {
    u32 tail ALIGNED(CACHE_LINE);   /* written by the sending core only */
    u32 head ALIGNED(CACHE_LINE);   /* written by the receiving core only */
    struct mailbox_msg slot[MAILBOX_SLOTS] ALIGNED(CACHE_LINE);
};

/* ---- timers (per core, run from that core's tick) ----------------------- */
struct ktimer {
    struct list link;
    u64 deadline;                   /* ktime_ns() value */
    void (*fn)(void *arg);
    void *arg;
    bool armed;
};

/* ---- kernel heap size classes (see kheap.c) ----------------------------- */
#define KHEAP_CLASSES 7             /* 32 .. 2048 bytes */

struct cpu {
    /* Offsets used from assembly; do not reorder. */
    struct cpu *self;               /* gs:0  */
    u64 user_rsp;                   /* gs:8   scratch slot for syscall entry */
    u64 kernel_rsp;                 /* gs:16  top of the current task's kernel stack */
    struct task *current;           /* gs:24 */

    u32 id;
    u32 apic_id;
    bool online;
    bool need_resched;
    bool in_idle;

    u64 gdt[8];
    struct tss tss;

    /* scheduler */
    struct list runq;
    struct task *idle;
    u64 tick;

    /* page allocator cache: a private stack of free pages */
    u64 pc_head;                    /* physical address of the first free page, 0 if empty */
    u32 pc_count;

    /* kernel heap */
    void *heap_free[KHEAP_CLASSES];
    void *heap_remote;              /* objects freed here by other cores (lock-free stack) */

    /* timers */
    struct list timers;

    /* inbound mailboxes, one per possible sender */
    struct mailbox *inbox[MAX_CPUS];
    u32 ipi_pending;                /* set by senders, cleared when draining */

    /* rings with kernel-side submission polling registered on this core */
    struct list kpoll_rings;
    struct list procs;              /* processes living on this core */

    struct net_cpu *net;

    /* statistics (written by the owner, read racily by `ps`/monitor) */
    u64 stat_irqs, stat_syscalls, stat_switches, stat_ring_ops, stat_msgs_in;
    u64 stat_busy_ns, stat_idle_ns, stat_stamp;
} ALIGNED(CACHE_LINE);

extern struct cpu cpus[MAX_CPUS];
extern u32 ncpus;                   /* cores that are up */

static ALWAYS_INLINE struct cpu *this_cpu(void)
{
    struct cpu *c;
    __asm__("movq %%gs:0, %0" : "=r"(c));
    return c;
}
static ALWAYS_INLINE struct task *current_task(void)
{
    struct task *t;
    __asm__("movq %%gs:24, %0" : "=r"(t));
    return t;
}

/* ---- cpu.c ------------------------------------------------------------- */
void cpu_init(struct cpu *c);       /* GDT, TSS, IDT, control registers, MSRs */
u32  cpu_id_safe(void);             /* works even before GS is set up */
extern bool cpu_has_nx, cpu_has_smep, cpu_has_x2apic, cpu_has_invariant_tsc;
extern char cpu_brand[49];

/* ---- trap.c ------------------------------------------------------------ */
typedef void (*irq_handler_t)(struct trapframe *tf);
void trap_dispatch(struct trapframe *tf);
void irq_register(u32 vector, irq_handler_t fn);
void trapframe_dump(const struct trapframe *tf);

/* ---- acpi.c ------------------------------------------------------------ */
struct acpi_info {
    u32 ncpus;
    u32 lapic_ids[MAX_CPUS];
    u64 lapic_addr;
    u64 ioapic_addr;
    u32 ioapic_gsi_base;
    struct { u8 present; u32 gsi; u16 flags; } isa_override[16];
};
extern struct acpi_info acpi;
void acpi_init(void);

/* ---- apic.c ------------------------------------------------------------ */
void lapic_init(void);              /* per core */
void lapic_eoi(void);
u32  lapic_id(void);
void lapic_ipi(u32 apic_id, u8 vector);
void lapic_ipi_init(u32 apic_id);
void lapic_ipi_startup(u32 apic_id, u8 page);
void lapic_timer_calibrate(void);   /* BSP, needs time_init */
void lapic_timer_start(void);       /* per core: periodic tick at HZ */
void ioapic_init(void);
void ioapic_route_isa(u8 irq, u8 vector, u32 apic_id);

#define HZ 1000

/* ---- time.c ------------------------------------------------------------ */
extern u64 tsc_hz;
void time_init(void);               /* calibrate the TSC against the PIT */
u64  ktime_ns(void);                /* monotonic nanoseconds since boot */
u64  tsc_to_ns(u64 ticks);
void udelay(u64 us);                /* busy wait */
void timer_arm(struct ktimer *t, u64 deadline_ns, void (*fn)(void *), void *arg);
void timer_cancel(struct ktimer *t);
void timers_run(struct cpu *c);

/* ---- smp.c ------------------------------------------------------------- */
void smp_init(void);                /* wake the application processors */
void smp_stop_others(void);         /* panic path */
void cpu_send(u32 cpu, void (*fn)(u64, u64), u64 a, u64 b);
void mailbox_drain(struct cpu *c);
void mailbox_init(void);

#endif
