/*
 * Rime OS :: local APIC, I/O APIC and the per-core tick.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"

#define LAPIC_ID        0x020
#define LAPIC_TPR       0x080
#define LAPIC_EOI       0x0B0
#define LAPIC_SVR       0x0F0
#define LAPIC_ESR       0x280
#define LAPIC_ICR_LO    0x300
#define LAPIC_ICR_HI    0x310
#define LAPIC_LVT_TIMER 0x320
#define LAPIC_LVT_LINT0 0x350
#define LAPIC_LVT_LINT1 0x360
#define LAPIC_LVT_ERR   0x370
#define LAPIC_TMR_INIT  0x380
#define LAPIC_TMR_CUR   0x390
#define LAPIC_TMR_DIV   0x3E0

static volatile u32 *lapic;
static bool x2apic;
static bool lapic_ready;
static u32 timer_reload;                /* LAPIC timer counts per tick */

static u32 lapic_read(u32 reg)
{
    return x2apic ? (u32)rdmsr(0x800 + (reg >> 4)) : lapic[reg / 4];
}

static void lapic_write(u32 reg, u32 v)
{
    if (x2apic)
        wrmsr(0x800 + (reg >> 4), v);
    else
        lapic[reg / 4] = v;
}

void lapic_init(void)
{
    u64 base = rdmsr(MSR_APIC_BASE);
    if (!lapic_ready) {
        x2apic = (base >> 10) & 1;      /* the firmware chose x2APIC mode */
        if (!x2apic)
            lapic = ioremap(acpi.lapic_addr, PAGE_SIZE, 0);
        lapic_ready = true;
    }
    wrmsr(MSR_APIC_BASE, base | (1ull << 11));
    lapic_write(LAPIC_TPR, 0);
    lapic_write(LAPIC_LVT_LINT0, 0x10000);          /* masked: the 8259 is not used */
    lapic_write(LAPIC_LVT_LINT1, 0x10000);
    lapic_write(LAPIC_LVT_ERR, 0x10000);
    lapic_write(LAPIC_LVT_TIMER, 0x10000);
    lapic_write(LAPIC_SVR, 0x100 | VEC_SPURIOUS);   /* software enable */
    if (!x2apic)
        lapic_write(LAPIC_ESR, 0);
    lapic_write(LAPIC_EOI, 0);
}

void lapic_eoi(void)
{
    lapic_write(LAPIC_EOI, 0);
}

u32 lapic_id(void)
{
    u32 v = lapic_read(LAPIC_ID);
    return x2apic ? v : v >> 24;
}

static void icr_send(u32 apic_id, u32 lo)
{
    if (x2apic) {
        wrmsr(0x830, ((u64)apic_id << 32) | lo);
        return;
    }
    lapic_write(LAPIC_ICR_HI, apic_id << 24);
    lapic_write(LAPIC_ICR_LO, lo);
    while (lapic_read(LAPIC_ICR_LO) & (1u << 12))   /* delivery pending */
        cpu_relax();
}

void lapic_ipi(u32 apic_id, u8 vector)
{
    if (lapic_ready)
        icr_send(apic_id, vector);
}

/* INIT: put the target into wait-for-SIPI. Assert, then de-assert. */
void lapic_ipi_init(u32 apic_id)
{
    icr_send(apic_id, 0x0000C500);
    udelay(200);
    icr_send(apic_id, 0x00008500);
}

/* STARTUP: the target begins executing in real mode at page * 4096. */
void lapic_ipi_startup(u32 apic_id, u8 page)
{
    icr_send(apic_id, 0x00000600 | page);
}

/* Measure how fast the LAPIC timer counts, using the calibrated TSC. */
void lapic_timer_calibrate(void)
{
    lapic_write(LAPIC_TMR_DIV, 0x3);                /* divide by 16 */
    lapic_write(LAPIC_TMR_INIT, 0xFFFFFFFF);
    udelay(10000);
    u32 elapsed = 0xFFFFFFFF - lapic_read(LAPIC_TMR_CUR);
    lapic_write(LAPIC_TMR_INIT, 0);
    timer_reload = (u32)((u64)elapsed * 100 / HZ);
    if (timer_reload == 0)
        timer_reload = 1;
    klog("lapic: timer runs at %llu Hz, %u counts per tick\n", (u64)elapsed * 100 * 16, timer_reload);
}

void lapic_timer_start(void)
{
    lapic_write(LAPIC_TMR_DIV, 0x3);
    lapic_write(LAPIC_LVT_TIMER, VEC_TIMER | 0x20000);  /* periodic */
    lapic_write(LAPIC_TMR_INIT, timer_reload);
}

/* ---- I/O APIC ---------------------------------------------------------- */

static volatile u32 *ioapic;

static u32 ioapic_read(u32 reg)
{
    ioapic[0] = reg;
    return ioapic[4];
}

static void ioapic_write(u32 reg, u32 v)
{
    ioapic[0] = reg;
    ioapic[4] = v;
}

void ioapic_init(void)
{
    /* Park the two 8259s: remap them out of the exception range, mask all. */
    outb(0x20, 0x11); outb(0xA0, 0x11);
    outb(0x21, 0x20); outb(0xA1, 0x28);
    outb(0x21, 0x04); outb(0xA1, 0x02);
    outb(0x21, 0x01); outb(0xA1, 0x01);
    outb(0x21, 0xFF); outb(0xA1, 0xFF);

    ioapic = ioremap(acpi.ioapic_addr, PAGE_SIZE, 0);
    u32 pins = ((ioapic_read(1) >> 16) & 0xFF) + 1;
    for (u32 i = 0; i < pins; i++) {
        ioapic_write(0x10 + 2 * i, 0x10000);        /* masked */
        ioapic_write(0x11 + 2 * i, 0);
    }
    klog("ioapic: %u pins at %llx\n", pins, acpi.ioapic_addr);
}

/* Route ISA interrupt `irq` to `vector` on one core, honouring the polarity
 * and trigger mode the MADT gives for it. */
void ioapic_route_isa(u8 irq, u8 vector, u32 apic_id)
{
    u32 gsi = irq;
    u16 flags = 0;
    if (irq < 16 && acpi.isa_override[irq].present) {
        gsi = acpi.isa_override[irq].gsi;
        flags = acpi.isa_override[irq].flags;
    }
    u32 lo = vector;
    if ((flags & 3) == 3)
        lo |= 1u << 13;                             /* active low */
    if (((flags >> 2) & 3) == 3)
        lo |= 1u << 15;                             /* level triggered */
    u32 pin = gsi - acpi.ioapic_gsi_base;
    ioapic_write(0x11 + 2 * pin, apic_id << 24);
    ioapic_write(0x10 + 2 * pin, lo);
}
