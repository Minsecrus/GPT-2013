/*
 * Rime OS :: PCI.
 *
 * Configuration access through ports 0xCF8/0xCFC, which every PC supports.
 * Devices are found by walking the bus tree once at boot. Interrupts are
 * MSI-X only: there is no ACPI interpreter to ask how INTx pins are wired.
 */
#include "kernel.h"
#include "dev.h"
#include "mm.h"

#define MAX_PCI_DEVS 32

static struct pci_dev devs[MAX_PCI_DEVS];
static int ndevs;

static u32 cfg_addr(u8 bus, u8 dev, u8 fn, u8 off)
{
    return 0x80000000u | ((u32)bus << 16) | ((u32)dev << 11) | ((u32)fn << 8) | (off & 0xFC);
}

static u32 cfg_read32(u8 bus, u8 dev, u8 fn, u8 off)
{
    outl(0xCF8, cfg_addr(bus, dev, fn, off));
    return inl(0xCFC);
}

static void cfg_write32(u8 bus, u8 dev, u8 fn, u8 off, u32 v)
{
    outl(0xCF8, cfg_addr(bus, dev, fn, off));
    outl(0xCFC, v);
}

u32 pci_read32(const struct pci_dev *d, u8 off) { return cfg_read32(d->bus, d->dev, d->fn, off); }
u16 pci_read16(const struct pci_dev *d, u8 off) { return (u16)(pci_read32(d, off) >> ((off & 2) * 8)); }
u8  pci_read8(const struct pci_dev *d, u8 off)  { return (u8)(pci_read32(d, off) >> ((off & 3) * 8)); }

void pci_write32(const struct pci_dev *d, u8 off, u32 v) { cfg_write32(d->bus, d->dev, d->fn, off, v); }

void pci_write16(const struct pci_dev *d, u8 off, u16 v)
{
    u32 shift = (off & 2) * 8;
    u32 old = pci_read32(d, off);
    if ((off & 0xFC) == 0x04)
        old &= 0x0000FFFF;              /* status bits are write-one-to-clear: write zeroes */
    pci_write32(d, off, (old & ~(0xFFFFu << shift)) | ((u32)v << shift));
}

/* Size the base address registers. Decoding is switched off meanwhile so a
 * BAR that briefly reads all ones cannot claim someone else's addresses. */
static void probe_bars(struct pci_dev *d)
{
    u16 cmd = pci_read16(d, 0x04);
    pci_write16(d, 0x04, cmd & ~0x3);
    for (int i = 0; i < 6; i++) {
        u8 off = 0x10 + i * 4;
        u32 lo = pci_read32(d, off);
        pci_write32(d, off, 0xFFFFFFFF);
        u32 mask = pci_read32(d, off);
        pci_write32(d, off, lo);
        if (mask == 0 || mask == 0xFFFFFFFF)
            continue;
        if (lo & 1) {                               /* I/O ports */
            d->bar_io[i] = true;
            d->bar[i] = lo & ~0x3u;
            d->bar_size[i] = (~(mask & ~0x3u) + 1) & 0xFFFF;
            continue;
        }
        u64 base = lo & ~0xFull;
        u64 size_mask = mask & ~0xFull;
        if ((lo & 0x6) == 0x4) {                    /* 64-bit: the next BAR holds the top half */
            u32 hi = pci_read32(d, off + 4);
            pci_write32(d, off + 4, 0xFFFFFFFF);
            u32 hmask = pci_read32(d, off + 4);
            pci_write32(d, off + 4, hi);
            base |= (u64)hi << 32;
            size_mask |= (u64)hmask << 32;
            d->bar[i] = base;
            d->bar_size[i] = ~size_mask + 1;
            i++;
            continue;
        }
        d->bar[i] = base;
        d->bar_size[i] = (u32)(~(u32)size_mask + 1);
    }
    pci_write16(d, 0x04, cmd);
}

static void find_caps(struct pci_dev *d)
{
    if (!(pci_read16(d, 0x06) & 0x10))              /* no capability list */
        return;
    u8 ptr = pci_read8(d, 0x34) & 0xFC;
    for (int guard = 0; ptr && guard < 48; guard++) {
        u8 id = pci_read8(d, ptr);
        if (id == 0x11)
            d->msix_cap = ptr;
        ptr = pci_read8(d, ptr + 1) & 0xFC;
    }
}

static void scan_bus(u8 bus);

static void scan_fn(u8 bus, u8 dev, u8 fn)
{
    u32 id = cfg_read32(bus, dev, fn, 0);
    if ((id & 0xFFFF) == 0xFFFF || ndevs == MAX_PCI_DEVS)
        return;
    struct pci_dev *d = &devs[ndevs++];
    memset(d, 0, sizeof *d);
    d->bus = bus;
    d->dev = dev;
    d->fn = fn;
    d->vendor = (u16)id;
    d->device = (u16)(id >> 16);
    u32 cls = pci_read32(d, 0x08);
    d->class = (u8)(cls >> 24);
    d->subclass = (u8)(cls >> 16);
    d->prog_if = (u8)(cls >> 8);
    d->irq_line = pci_read8(d, 0x3C);
    u8 type = pci_read8(d, 0x0E) & 0x7F;
    if (type == 0) {
        probe_bars(d);
        find_caps(d);
    }
    klog("pci: %02x:%02x.%u %04x:%04x class %02x%02x%s\n", bus, dev, fn, d->vendor, d->device, d->class,
         d->subclass, d->msix_cap ? " msi-x" : "");
    if (type == 1 && d->class == 0x06 && d->subclass == 0x04) {
        u8 secondary = pci_read8(d, 0x19);
        if (secondary > bus)
            scan_bus(secondary);
    }
}

static void scan_bus(u8 bus)
{
    for (u8 dev = 0; dev < 32; dev++) {
        if ((cfg_read32(bus, dev, 0, 0) & 0xFFFF) == 0xFFFF)
            continue;
        bool multi = (cfg_read32(bus, dev, 0, 0x0C) >> 16) & 0x80;
        for (u8 fn = 0; fn < (multi ? 8 : 1); fn++)
            scan_fn(bus, dev, fn);
    }
}

void pci_init(void)
{
    scan_bus(0);
    klog("pci: %d device(s)\n", ndevs);
}

int pci_count(void) { return ndevs; }
struct pci_dev *pci_get(int i) { return i >= 0 && i < ndevs ? &devs[i] : NULL; }

struct pci_dev *pci_find(u16 vendor, u16 device)
{
    for (int i = 0; i < ndevs; i++)
        if (devs[i].vendor == vendor && devs[i].device == device)
            return &devs[i];
    return NULL;
}

struct pci_dev *pci_find_class(u8 class, u8 subclass, int nth)
{
    for (int i = 0; i < ndevs; i++)
        if (devs[i].class == class && devs[i].subclass == subclass && nth-- == 0)
            return &devs[i];
    return NULL;
}

/* Memory decoding and bus mastering on, legacy INTx off. */
void pci_enable(struct pci_dev *d)
{
    pci_write16(d, 0x04, pci_read16(d, 0x04) | 0x0406);
}

/* Switch the device to MSI-X with every vector masked. */
int pci_msix_enable(struct pci_dev *d)
{
    if (!d->msix_cap)
        return -E_NOSYS;
    u16 ctrl = pci_read16(d, d->msix_cap + 2);
    u32 table = pci_read32(d, d->msix_cap + 4);
    u32 bir = table & 7;
    if (bir >= 6 || !d->bar[bir] || d->bar_io[bir])
        return -E_IO;
    d->msix_count = (ctrl & 0x7FF) + 1;
    d->msix_table = ioremap(d->bar[bir] + (table & ~7u), (u64)d->msix_count * 16, 0);
    pci_write16(d, d->msix_cap + 2, ctrl | 0xC000);         /* enable, all masked */
    for (u32 i = 0; i < d->msix_count; i++)
        d->msix_table[i * 4 + 3] = 1;
    pci_write16(d, d->msix_cap + 2, (ctrl | 0x8000) & ~0x4000);
    return 0;
}

void pci_msix_route(struct pci_dev *d, u32 entry, u32 apic_id, u8 vector)
{
    if (entry >= d->msix_count)
        return;
    volatile u32 *e = &d->msix_table[entry * 4];
    e[3] = 1;                                       /* mask while it changes */
    e[0] = 0xFEE00000u | (apic_id << 12);
    e[1] = 0;
    e[2] = vector;
    e[3] = 0;
}
