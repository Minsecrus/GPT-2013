/*
 * Rime OS :: physical page allocator.
 *
 * Usable memory comes from the BIOS E820 map and nowhere else. The first
 * megabyte, the kernel image and the initrd are cut out; what remains is a
 * short list of extents.
 *
 * Allocation is two-level:
 *
 *   per-core cache   a stack of free pages linked through their first word.
 *                    No lock: only the owning core pushes and pops.
 *   global pool      the extents plus a list of pages handed back by cores
 *                    whose cache overflowed. One spinlock, taken only to
 *                    move a batch of pages between the pool and a cache.
 *
 * Nothing is ever placed at a fixed physical address on the grounds that it
 * happens to be free in an emulator: whatever E820 does not mark usable
 * belongs to the firmware, and real boards keep ACPI tables and device
 * windows in places QEMU leaves empty.
 */
#include "kernel.h"
#include "mm.h"
#include "boot.h"
#include "cpu.h"

#define MAX_EXTENTS 32
#define PC_BATCH    32          /* pages moved per refill */
#define PC_HIGH     256         /* cache size that triggers a give-back */

struct extent {
    u64 base;
    u64 npages;
};

static struct extent pool[MAX_EXTENTS];
static u32 npool;
static u64 pool_free;           /* pages still inside extents */
static u64 returned_head;       /* pages given back by per-core caches */
static u64 returned_count;
static struct spinlock pool_lock;

static u64 total_pages;
static u64 max_phys;
static u64 ram_bytes;

static void extent_add(u64 base, u64 end)
{
    base = ALIGN_UP(base, PAGE_SIZE);
    end = ALIGN_DOWN(end, PAGE_SIZE);
    if (end <= base || npool == MAX_EXTENTS)
        return;
    pool[npool].base = base;
    pool[npool].npages = (end - base) / PAGE_SIZE;
    npool++;
}

/* Remove [base, end) from every extent, splitting where needed. */
static void extent_cut(u64 base, u64 end)
{
    base = ALIGN_DOWN(base, PAGE_SIZE);
    end = ALIGN_UP(end, PAGE_SIZE);
    u32 n = npool;
    for (u32 i = 0; i < n; i++) {
        u64 b = pool[i].base, e = b + pool[i].npages * PAGE_SIZE;
        if (end <= b || base >= e)
            continue;
        if (base <= b && end >= e) {
            pool[i].npages = 0;
        } else if (base <= b) {
            pool[i].base = end;
            pool[i].npages = (e - end) / PAGE_SIZE;
        } else if (end >= e) {
            pool[i].npages = (base - b) / PAGE_SIZE;
        } else {
            pool[i].npages = (base - b) / PAGE_SIZE;
            extent_add(end, e);
        }
    }
}

void pmm_init(void)
{
    const struct e820_entry *map = phys_to_virt(boot.e820_addr);

    for (u32 i = 0; i < boot.e820_count; i++) {
        u64 base = map[i].base, end = base + map[i].len;
        klog("e820: %012llx-%012llx %s\n", base, end,
             map[i].type == E820_USABLE ? "usable" :
             map[i].type == E820_ACPI ? "ACPI tables" :
             map[i].type == E820_NVS ? "ACPI NVS" : "reserved");
        if (map[i].type != E820_USABLE)
            continue;
        ram_bytes += map[i].len;
        if (end > max_phys)
            max_phys = end;
        extent_add(base, end);
    }
    /* Anything a non-usable entry overlaps is not ours, whatever a sloppy
     * BIOS said in an overlapping "usable" entry. */
    for (u32 i = 0; i < boot.e820_count; i++)
        if (map[i].type != E820_USABLE)
            extent_cut(map[i].base, map[i].base + map[i].len);

    extent_cut(0, 0x100000);                /* real-mode memory, BIOS data, AP trampoline */
    extent_cut(boot.kernel_phys, boot.kernel_phys + boot.kernel_memsz);
    if (boot.initrd_size)
        extent_cut(boot.initrd_phys, boot.initrd_phys + boot.initrd_size);

    /* Keep the list sorted by address: early allocations must come from low
     * memory, which is all the boot page tables map. */
    for (u32 i = 1; i < npool; i++) {
        struct extent e = pool[i];
        u32 j = i;
        for (; j > 0 && pool[j - 1].base > e.base; j--)
            pool[j] = pool[j - 1];
        pool[j] = e;
    }
    for (u32 i = 0; i < npool; i++)
        pool_free += pool[i].npages;
    total_pages = pool_free;
    if (total_pages < 1024)
        panic("not enough usable memory (%llu pages)", total_pages);
}

/* Called with the pool lock held. */
static u64 pool_take_page(void)
{
    if (returned_head) {
        u64 pa = returned_head;
        returned_head = *(u64 *)phys_to_virt(pa);
        returned_count--;
        return pa;
    }
    for (u32 i = 0; i < npool; i++) {
        if (pool[i].npages) {
            u64 pa = pool[i].base;
            pool[i].base += PAGE_SIZE;
            pool[i].npages--;
            pool_free--;
            return pa;
        }
    }
    return 0;
}

u64 pmm_alloc_page(void)
{
    struct cpu *c = this_cpu();
    u64 f = irq_save();

    if (!c->pc_head) {
        spin_lock(&pool_lock);
        for (int i = 0; i < PC_BATCH; i++) {
            u64 pa = pool_take_page();
            if (!pa)
                break;
            *(u64 *)phys_to_virt(pa) = c->pc_head;
            c->pc_head = pa;
            c->pc_count++;
        }
        spin_unlock(&pool_lock);
    }
    u64 pa = c->pc_head;
    if (pa) {
        c->pc_head = *(u64 *)phys_to_virt(pa);
        c->pc_count--;
    }
    irq_restore(f);
    return pa;
}

u64 pmm_alloc_zpage(void)
{
    u64 pa = pmm_alloc_page();
    if (pa)
        memset(phys_to_virt(pa), 0, PAGE_SIZE);
    return pa;
}

void pmm_free_page(u64 pa)
{
    struct cpu *c = this_cpu();
    u64 f = irq_save();

    *(u64 *)phys_to_virt(pa) = c->pc_head;
    c->pc_head = pa;
    c->pc_count++;
    if (c->pc_count > PC_HIGH) {
        spin_lock(&pool_lock);
        for (int i = 0; i < PC_HIGH / 2; i++) {
            u64 p = c->pc_head;
            c->pc_head = *(u64 *)phys_to_virt(p);
            c->pc_count--;
            *(u64 *)phys_to_virt(p) = returned_head;
            returned_head = p;
            returned_count++;
        }
        spin_unlock(&pool_lock);
    }
    irq_restore(f);
}

u64 pmm_alloc_contig(u64 npages)
{
    u64 pa = 0;
    u64 f = spin_lock_irqsave(&pool_lock);
    for (u32 i = 0; i < npool; i++) {
        if (pool[i].npages >= npages) {
            pa = pool[i].base;
            pool[i].base += npages * PAGE_SIZE;
            pool[i].npages -= npages;
            pool_free -= npages;
            break;
        }
    }
    spin_unlock_irqrestore(&pool_lock, f);
    return pa;
}

void pmm_free_contig(u64 pa, u64 npages)
{
    for (u64 i = 0; i < npages; i++)
        pmm_free_page(pa + i * PAGE_SIZE);
}

u64 pmm_total_pages(void) { return total_pages; }
u64 pmm_max_phys(void)    { return max_phys; }
u64 pmm_ram_bytes(void)   { return ram_bytes; }

u64 pmm_free_pages(void)
{
    u64 n = pool_free + returned_count;
    for (u32 i = 0; i < ncpus; i++)
        n += cpus[i].pc_count;
    return n;
}
