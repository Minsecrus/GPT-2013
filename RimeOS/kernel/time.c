/*
 * Rime OS :: time.
 *
 * The clock is the TSC, calibrated once against the PIT. Timers are per
 * core: a short sorted list, run from that core's tick.
 */
#include "kernel.h"
#include "cpu.h"

u64 tsc_hz;
static u64 tsc_boot;
static u64 ns_per_tick_fp;              /* nanoseconds per TSC tick, 32.32 fixed point */

#define PIT_HZ 1193182

/* TSC ticks that elapse while PIT channel 2 counts down `ms` milliseconds. */
static u64 pit_measure(u32 ms)
{
    u32 count = PIT_HZ / 1000 * ms;
    outb(0x61, (inb(0x61) & ~0x02) | 0x01);         /* gate up, speaker off */
    outb(0x43, 0xB0);                               /* channel 2, mode 0, lo/hi */
    outb(0x42, (u8)count);
    outb(0x42, (u8)(count >> 8));
    u64 t0 = rdtsc();
    while (!(inb(0x61) & 0x20))                     /* OUT2 rises at terminal count */
        ;
    return rdtsc() - t0;
}

void time_init(void)
{
    u64 best = U64_MAX;
    for (int i = 0; i < 3; i++) {                   /* the shortest run had the least noise */
        u64 d = pit_measure(10);
        if (d < best)
            best = d;
    }
    tsc_hz = best * 100;
    ns_per_tick_fp = (1000000000ull << 32) / tsc_hz;
    tsc_boot = rdtsc();
    klog("time: TSC at %llu.%03llu MHz%s\n", tsc_hz / 1000000, tsc_hz / 1000 % 1000,
         cpu_has_invariant_tsc ? " (invariant)" : "");
}

u64 ktime_ns(void)
{
    if (!tsc_hz)
        return 0;
    return (u64)(((unsigned __int128)(rdtsc() - tsc_boot) * ns_per_tick_fp) >> 32);
}

/* Converts a TSC interval to nanoseconds. */
u64 tsc_to_ns(u64 ticks)
{
    return (u64)(((unsigned __int128)ticks * ns_per_tick_fp) >> 32);
}

void udelay(u64 us)
{
    u64 end = rdtsc() + tsc_hz / 1000000 * us;
    while (rdtsc() < end)
        cpu_relax();
}

/* Arm (or re-arm) a timer on the calling core. */
void timer_arm(struct ktimer *t, u64 deadline_ns, void (*fn)(void *), void *arg)
{
    struct cpu *c = this_cpu();
    u64 f = irq_save();

    if (t->armed)
        list_del(&t->link);
    t->deadline = deadline_ns;
    t->fn = fn;
    t->arg = arg;
    t->armed = true;
    struct list *pos = c->timers.next;
    while (pos != &c->timers && list_entry(pos, struct ktimer, link)->deadline <= deadline_ns)
        pos = pos->next;
    list_add_tail(pos, &t->link);                   /* insert before `pos` */
    irq_restore(f);
}

void timer_cancel(struct ktimer *t)
{
    u64 f = irq_save();
    if (t->armed) {
        list_del(&t->link);
        t->armed = false;
    }
    irq_restore(f);
}

/* From the tick interrupt. */
void timers_run(struct cpu *c)
{
    u64 now = ktime_ns();
    while (!list_empty(&c->timers)) {
        struct ktimer *t = list_entry(c->timers.next, struct ktimer, link);
        if (t->deadline > now)
            break;
        list_del(&t->link);
        t->armed = false;
        t->fn(t->arg);
    }
}
