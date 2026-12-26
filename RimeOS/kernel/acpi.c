/*
 * Rime OS :: ACPI, the static tables only.
 *
 * The kernel needs three things from the firmware: which processors exist,
 * where the I/O APIC is, and how the legacy ISA interrupts are wired to it.
 * All three are in the MADT, a plain table. There is deliberately no AML
 * interpreter here: PCI devices use MSI-X, so the _PRT methods that would
 * need one are never consulted.
 */
#include "kernel.h"
#include "cpu.h"

struct acpi_info acpi;

struct rsdp {
    char sig[8];
    u8   csum;
    char oem[6];
    u8   rev;
    u32  rsdt;
    u32  len;
    u64  xsdt;
    u8   xcsum;
    u8   rsv[3];
} PACKED;

struct sdt {
    char sig[4];
    u32  len;
    u8   rev;
    u8   csum;
    char oem[6];
    char oem_table[8];
    u32  oem_rev;
    u32  creator;
    u32  creator_rev;
} PACKED;

static u16 rd16(const u8 *p) { u16 v; memcpy(&v, p, 2); return v; }
static u32 rd32(const u8 *p) { u32 v; memcpy(&v, p, 4); return v; }
static u64 rd64(const u8 *p) { u64 v; memcpy(&v, p, 8); return v; }

static bool sum_ok(const void *p, usize n)
{
    u8 s = 0;
    for (usize i = 0; i < n; i++)
        s += ((const u8 *)p)[i];
    return s == 0;
}

static const struct rsdp *scan(u64 pa, u64 len)
{
    for (u64 off = 0; off + sizeof(struct rsdp) <= len; off += 16) {
        const struct rsdp *r = phys_to_virt(pa + off);
        if (memcmp(r->sig, "RSD PTR ", 8) == 0 && sum_ok(r, 20))
            return r;
    }
    return NULL;
}

static void add_cpu(u32 apic_id)
{
    if (acpi.ncpus < MAX_CPUS)
        acpi.lapic_ids[acpi.ncpus++] = apic_id;
}

static void parse_madt(const struct sdt *h)
{
    const u8 *base = (const u8 *)h;
    const u8 *p = base + 44, *end = base + h->len;

    acpi.lapic_addr = rd32(base + 36);
    while (p + 2 <= end) {
        u8 type = p[0], len = p[1];
        if (len < 2 || p + len > end)
            break;
        switch (type) {
        case 0:                                 /* processor local APIC */
            if (rd32(p + 4) & 1)
                add_cpu(p[3]);
            break;
        case 1:                                 /* I/O APIC */
            if (!acpi.ioapic_addr) {
                acpi.ioapic_addr = rd32(p + 4);
                acpi.ioapic_gsi_base = rd32(p + 8);
            }
            break;
        case 2:                                 /* interrupt source override */
            if (p[3] < 16) {
                acpi.isa_override[p[3]].present = 1;
                acpi.isa_override[p[3]].gsi = rd32(p + 4);
                acpi.isa_override[p[3]].flags = rd16(p + 8);
            }
            break;
        case 5:                                 /* 64-bit local APIC address */
            acpi.lapic_addr = rd64(p + 4);
            break;
        case 9:                                 /* x2APIC */
            if (rd32(p + 8) & 1)
                add_cpu(rd32(p + 4));
            break;
        }
        p += len;
    }
}

void acpi_init(void)
{
    acpi.lapic_addr = 0xFEE00000;
    acpi.ioapic_addr = 0;

    u64 ebda = (u64)rd16(phys_to_virt(0x40E)) << 4;
    const struct rsdp *r = ebda >= 0x80000 && ebda < 0xA0000 ? scan(ebda, 1024) : NULL;
    if (!r)
        r = scan(0xE0000, 0x20000);
    if (!r) {
        klog("acpi: no RSDP, assuming a single processor\n");
        goto out;
    }

    bool use_xsdt = r->rev >= 2 && r->xsdt;
    const struct sdt *root = phys_to_virt(use_xsdt ? r->xsdt : r->rsdt);
    if (!sum_ok(root, root->len)) {
        klog("acpi: root table checksum is wrong\n");
        goto out;
    }
    u32 width = use_xsdt ? 8 : 4;
    u32 n = (root->len - sizeof(struct sdt)) / width;
    const u8 *ent = (const u8 *)root + sizeof(struct sdt);
    for (u32 i = 0; i < n; i++) {
        u64 pa = use_xsdt ? rd64(ent + i * 8) : rd32(ent + i * 4);
        const struct sdt *t = phys_to_virt(pa);
        if (memcmp(t->sig, "APIC", 4) == 0 && sum_ok(t, t->len))
            parse_madt(t);
    }
    klog("acpi: %.6s rev %u, %u processor(s), I/O APIC at %llx\n", r->oem, r->rev, acpi.ncpus,
         acpi.ioapic_addr);
out:
    if (acpi.ncpus == 0)
        add_cpu(0);
    if (!acpi.ioapic_addr)
        acpi.ioapic_addr = 0xFEC00000;
}
