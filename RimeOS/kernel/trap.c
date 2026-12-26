/*
 * Rime OS :: exception and interrupt dispatch.
 */
#include "kernel.h"
#include "cpu.h"
#include "sched.h"

static irq_handler_t handlers[256];

static const char *const exc_name[32] = {
    "divide error", "debug", "NMI", "breakpoint", "overflow", "bound range",
    "invalid opcode", "device not available", "double fault", "coprocessor overrun",
    "invalid TSS", "segment not present", "stack fault", "general protection",
    "page fault", "reserved", "x87 error", "alignment check", "machine check",
    "SIMD error", "virtualization", "control protection", "reserved", "reserved",
    "reserved", "reserved", "reserved", "reserved", "reserved", "reserved",
    "security", "reserved",
};

void irq_register(u32 vector, irq_handler_t fn)
{
    kassert(vector >= 32 && vector < 256);
    handlers[vector] = fn;
}

/* The register dump that goes out on the serial line when the kernel dies.
 * Written without the log lock: whoever held it may be the one that died. */
void trapframe_dump(const struct trapframe *tf)
{
    kemerg("  rip %016llx  cs %04llx  rflags %08llx  err %llx\n", tf->rip, tf->cs, tf->rflags, tf->error);
    kemerg("  rsp %016llx  ss %04llx  cr2 %016llx  cr3 %016llx\n", tf->rsp, tf->ss, read_cr2(), read_cr3());
    kemerg("  rax %016llx  rbx %016llx  rcx %016llx  rdx %016llx\n", tf->rax, tf->rbx, tf->rcx, tf->rdx);
    kemerg("  rsi %016llx  rdi %016llx  rbp %016llx  r8  %016llx\n", tf->rsi, tf->rdi, tf->rbp, tf->r8);
    kemerg("  r9  %016llx  r10 %016llx  r11 %016llx  r12 %016llx\n", tf->r9, tf->r10, tf->r11, tf->r12);
    kemerg("  r13 %016llx  r14 %016llx  r15 %016llx\n", tf->r13, tf->r14, tf->r15);
}

static void exception(struct trapframe *tf)
{
    u64 v = tf->vector;

    if (v == 2) {                       /* NMI: note it and carry on */
        if (!panicking)
            klog("NMI on core %u at %llx\n", cpu_id_safe(), tf->rip);
        return;
    }
    if (tf->cs & 3) {                   /* a user program misbehaved: only it pays */
        proc_fault(tf, exc_name[v]);
        return;
    }
    irq_disable();
    /* One dump at a time: if several cores fault together, the first one
     * through gets to speak and stops the rest. */
    static u32 dumping;
    while (atomic_xchg(&dumping, 1))
        cpu_halt();
    kemerg("\n*** %s in kernel mode, core %u\n", exc_name[v], cpu_id_safe());
    trapframe_dump(tf);
    panic("unhandled %s at %llx", exc_name[v], tf->rip);
}

void trap_dispatch(struct trapframe *tf)
{
    u64 v = tf->vector;

    if (v < 32) {
        exception(tf);
    } else {
        struct cpu *c = this_cpu();
        c->stat_irqs++;
        irq_handler_t fn = handlers[v];
        if (fn)
            fn(tf);
        else if (v != VEC_SPURIOUS)
            klog("core %u: unexpected interrupt vector %llu\n", c->id, v);
        if (v != VEC_SPURIOUS)
            lapic_eoi();
    }

    /* Preempt only user code and the idle loop. Kernel code always runs to
     * the point where it chooses to block, which is why per-core kernel data
     * needs no locks. */
    struct cpu *c = this_cpu();
    if (c->need_resched && c->current && ((tf->cs & 3) || c->current->is_idle))
        schedule();
}
