/*
 * Rime OS :: waking the other cores, and how cores talk afterwards.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"
#include "sched.h"

#define AP_TRAMP_PHYS 0x8000ull

extern u8 ap_tramp_start[], ap_tramp_end[];
extern u8 ap_tramp_cr3[], ap_tramp_efer[], ap_tramp_stack[], ap_tramp_cpu[], ap_tramp_entry[];

static void *tramp(const u8 *sym)
{
    return (u8 *)phys_to_virt(AP_TRAMP_PHYS) + (sym - ap_tramp_start);
}

/* First C code an application processor runs. */
static void ap_main(struct cpu *c)
{
    cpu_init(c);
    lapic_init();
    sched_init_cpu(c);
    lapic_timer_start();
    atomic_store(&c->online, true);
    sched_idle();
}

/* ---- mailboxes --------------------------------------------------------- */

void mailbox_init(void)
{
    for (u32 r = 0; r < MAX_CPUS; r++) {
        for (u32 s = 0; s < MAX_CPUS; s++) {
            if (r == s)
                continue;
            u64 npages = ALIGN_UP(sizeof(struct mailbox), PAGE_SIZE) / PAGE_SIZE;
            cpus[r].inbox[s] = kmalloc_pages(npages);
            if (!cpus[r].inbox[s])
                panic("out of memory for mailboxes");
        }
    }
}

/*
 * Run fn(a, b) on another core, in interrupt context, some time soon.
 *
 * Wake-up protocol (the same shape rime_ring uses with user space):
 *
 *     sender                         receiver
 *     ------                         --------
 *     store message, bump tail       ipi_pending = 0      (full barrier)
 *     old = xchg(ipi_pending, 1)     read every tail, drain
 *     if (!old) send IPI
 *
 * Both sides do "store mine, then load yours" with a full barrier between.
 * Under x86 TSO at least one of them must see the other's store, so either
 * the receiver drains the message in its current pass or the sender finds
 * ipi_pending clear and raises a new interrupt. A message is never left
 * sitting without a wake-up on its way.
 */
void cpu_send(u32 target, void (*fn)(u64, u64), u64 a, u64 b)
{
    u64 f = irq_save();
    struct cpu *me = this_cpu();

    if (target == me->id) {
        fn(a, b);
        irq_restore(f);
        return;
    }
    struct cpu *to = &cpus[target];
    struct mailbox *mb = to->inbox[me->id];
    u32 tail = mb->tail;
    while (tail - atomic_load_acquire(&mb->head) >= MAILBOX_SLOTS) {
        mailbox_drain(me);              /* do not deadlock against a core that is waiting on us */
        cpu_relax();
    }
    struct mailbox_msg *m = &mb->slot[tail & (MAILBOX_SLOTS - 1)];
    m->fn = fn;
    m->a = a;
    m->b = b;
    atomic_store_release(&mb->tail, tail + 1);
    if (!atomic_xchg(&to->ipi_pending, 1))
        lapic_ipi(to->apic_id, VEC_MAILBOX);
    irq_restore(f);
}

/* Interrupts off. Safe to re-enter: head is published before each call. */
void mailbox_drain(struct cpu *c)
{
    atomic_store(&c->ipi_pending, 0);
    for (u32 s = 0; s < MAX_CPUS; s++) {
        struct mailbox *mb = c->inbox[s];
        if (!mb)
            continue;
        for (;;) {
            u32 head = mb->head;
            if (head == atomic_load_acquire(&mb->tail))
                break;
            struct mailbox_msg m = mb->slot[head & (MAILBOX_SLOTS - 1)];
            atomic_store_release(&mb->head, head + 1);
            c->stat_msgs_in++;
            m.fn(m.a, m.b);
        }
    }
}

static void mailbox_irq(struct trapframe *tf)
{
    mailbox_drain(this_cpu());
}

static void stop_irq(struct trapframe *tf)
{
    for (;;) {
        irq_disable();
        cpu_halt();
    }
}

void smp_stop_others(void)
{
    u32 me = cpu_id_safe();
    for (u32 i = 0; i < ncpus; i++)
        if (i != me && cpus[i].online)
            lapic_ipi(cpus[i].apic_id, VEC_STOP);
}

/* ---- bring-up ---------------------------------------------------------- */

void smp_init(void)
{
    irq_register(VEC_MAILBOX, mailbox_irq);
    irq_register(VEC_STOP, stop_irq);
    mailbox_init();

    struct cpu *bsp = this_cpu();
    bsp->apic_id = lapic_id();
    bsp->online = true;
    if (acpi.ncpus <= 1)
        return;

    memcpy(phys_to_virt(AP_TRAMP_PHYS), ap_tramp_start, (usize)(ap_tramp_end - ap_tramp_start));
    vmm_low_identity(true);

    for (u32 i = 0; i < acpi.ncpus && ncpus < MAX_CPUS; i++) {
        u32 apic_id = acpi.lapic_ids[i];
        if (apic_id == bsp->apic_id)
            continue;

        struct cpu *c = &cpus[ncpus];   /* still all zeroes apart from its mailboxes */
        c->apic_id = apic_id;
        void *stack = kstack_alloc(4);
        if (!stack)
            panic("out of memory for AP stacks");

        *(u32 *)tramp(ap_tramp_cr3) = (u32)kernel_pml4;
        *(u32 *)tramp(ap_tramp_efer) = (1u << 8) | (cpu_has_nx ? 1u << 11 : 0);
        *(u64 *)tramp(ap_tramp_stack) = (u64)stack;
        *(u64 *)tramp(ap_tramp_cpu) = (u64)c;
        *(u64 *)tramp(ap_tramp_entry) = (u64)ap_main;

        /*
         * The universal start-up algorithm of the Intel MP specification
         * (B.4): INIT, wait 10 ms, STARTUP, wait 200 us, STARTUP again.
         * An emulator will start the AP however sloppy the timing is. Real
         * silicon will not: the AP needs the full 10 ms to finish its INIT
         * reset, and a STARTUP that arrives early is simply lost.
         */
        lapic_ipi_init(apic_id);
        udelay(10000);
        lapic_ipi_startup(apic_id, AP_TRAMP_PHYS >> 12);
        udelay(200);
        if (!atomic_load(&c->online)) {
            lapic_ipi_startup(apic_id, AP_TRAMP_PHYS >> 12);
            udelay(200);
        }

        u64 deadline = ktime_ns() + 500000000ull;
        while (!atomic_load(&c->online) && ktime_ns() < deadline)
            cpu_relax();
        if (atomic_load(&c->online)) {
            ncpus++;
            klog("smp: core %u up (APIC id %u)\n", c->id, apic_id);
        } else {
            klog("smp: APIC id %u did not answer\n", apic_id);
        }
    }
    vmm_low_identity(false);
}
