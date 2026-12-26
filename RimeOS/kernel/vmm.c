/*
 * Rime OS :: page tables.
 *
 * Four-level paging. The upper half of every address space is the kernel's
 * and is identical everywhere: all PML4s share the same PDPT pages for the
 * kernel regions, so a mapping added there shows up in every process without
 * touching their tables.
 *
 * A process lives on exactly one core, so changing its user mappings never
 * needs a cross-core TLB shootdown.
 */
#include "kernel.h"
#include "mm.h"
#include "cpu.h"

u64 kernel_pml4;

static struct spinlock kvm_lock;        /* kernel-half edits and the bump pointers */
static u64 mmio_next = MMIO_BASE;
static u64 kstack_next = KSTACK_BASE;
static u64 jit_next = JIT_BASE;
static u64 low_pdpt;                    /* identity map of the first GiB, for AP boot */

extern char __kernel_start[], __text_start[], __text_end[], __rodata_start[], __rodata_end[];
extern char __data_start[], __kernel_end[];

#define PT_INDEX(va, level) (((va) >> (12 + 9 * (level))) & 0x1FF)

/* Returns the PTE for `va`, building intermediate tables if asked to. */
static u64 *pte_walk(u64 pml4, u64 va, bool create)
{
    u64 *table = phys_to_virt(pml4);
    u64 inter = PTE_P | PTE_W | (va < USER_TOP ? PTE_U : 0);

    for (int level = 3; level > 0; level--) {
        u64 *e = &table[PT_INDEX(va, level)];
        if (!(*e & PTE_P)) {
            if (!create)
                return NULL;
            u64 pa = pmm_alloc_zpage();
            if (!pa)
                return NULL;
            *e = pa | inter;
        } else if (*e & PTE_PS) {
            return NULL;                /* a large page is in the way */
        }
        table = phys_to_virt(*e & PTE_ADDR);
    }
    return &table[PT_INDEX(va, 0)];
}

int vmm_map(u64 pml4, u64 va, u64 pa, u64 flags)
{
    u64 *pte = pte_walk(pml4, va, true);
    if (!pte)
        return -E_NOMEM;
    *pte = (pa & PTE_ADDR) | flags | PTE_P;
    invlpg(va);
    return 0;
}

void vmm_unmap(u64 pml4, u64 va)
{
    u64 *pte = pte_walk(pml4, va, false);
    if (pte && (*pte & PTE_P)) {
        *pte = 0;
        invlpg(va);
    }
}

bool vmm_lookup(u64 pml4, u64 va, u64 *pa, u64 *flags)
{
    u64 *table = phys_to_virt(pml4);
    for (int level = 3; level > 0; level--) {
        u64 e = table[PT_INDEX(va, level)];
        if (!(e & PTE_P))
            return false;
        if (e & PTE_PS) {
            u64 span = 1ull << (12 + 9 * level);
            if (pa)
                *pa = (e & PTE_ADDR & ~(span - 1)) + (va & (span - 1));
            if (flags)
                *flags = e & ~PTE_ADDR;
            return true;
        }
        table = phys_to_virt(e & PTE_ADDR);
    }
    u64 e = table[PT_INDEX(va, 0)];
    if (!(e & PTE_P))
        return false;
    if (pa)
        *pa = (e & PTE_ADDR) + (va & (PAGE_SIZE - 1));
    if (flags)
        *flags = e & ~PTE_ADDR;
    return true;
}

static void map_kernel_range(const char *start, const char *end, u64 flags)
{
    for (u64 va = ALIGN_DOWN((u64)start, PAGE_SIZE); va < (u64)end; va += PAGE_SIZE)
        if (vmm_map(kernel_pml4, va, va - KERNEL_VMA, flags))
            panic("out of memory mapping the kernel");
}

void vmm_init(void)
{
    kernel_pml4 = pmm_alloc_zpage();
    kassert(kernel_pml4 && kernel_pml4 < 0x100000000ull);       /* APs load it with a 32-bit mov */
    u64 *pml4 = phys_to_virt(kernel_pml4);
    u64 nx = cpu_has_nx ? PTE_NX : 0;

    /* Direct map: every byte of RAM, and at least the first 4 GiB so the
     * firmware tables below it stay reachable. 2 MiB pages. */
    u64 top = ALIGN_UP(MAX(pmm_max_phys(), 0x100000000ull), 1ull << 30);
    u64 pdpt_pa = pmm_alloc_zpage();
    kassert(pdpt_pa);
    pml4[PT_INDEX(HHDM_BASE, 3)] = pdpt_pa | PTE_P | PTE_W;
    u64 *pdpt = phys_to_virt(pdpt_pa);
    kassert(top <= (512ull << 30));
    for (u64 gb = 0; gb < top >> 30; gb++) {
        u64 pd_pa = pmm_alloc_zpage();
        kassert(pd_pa);
        pdpt[gb] = pd_pa | PTE_P | PTE_W;
        u64 *pd = phys_to_virt(pd_pa);
        for (u64 i = 0; i < 512; i++)
            pd[i] = ((gb << 30) + (i << 21)) | PTE_P | PTE_W | PTE_PS | PTE_G | nx;
    }

    /* The kernel image, with the permissions each part deserves. */
    map_kernel_range(__text_start, __text_end, PTE_G);
    map_kernel_range(__rodata_start, __rodata_end, PTE_G | nx);
    map_kernel_range(__data_start, __kernel_end, PTE_G | PTE_W | nx);

    /* Give the other kernel regions their top-level table now, so that every
     * address space created later shares it. */
    static const u64 regions[] = { MMIO_BASE, KSTACK_BASE, JIT_BASE };
    for (u32 i = 0; i < ARRAY_SIZE(regions); i++) {
        u64 pa = pmm_alloc_zpage();
        kassert(pa);
        pml4[PT_INDEX(regions[i], 3)] = pa | PTE_P | PTE_W;
    }

    /* Identity map of the first GiB, switched in only while APs boot. */
    low_pdpt = pmm_alloc_zpage();
    u64 low_pd = pmm_alloc_zpage();
    kassert(low_pdpt && low_pd);
    ((u64 *)phys_to_virt(low_pdpt))[0] = low_pd | PTE_P | PTE_W;
    for (u64 i = 0; i < 512; i++)
        ((u64 *)phys_to_virt(low_pd))[i] = (i << 21) | PTE_P | PTE_W | PTE_PS;

    write_cr3(kernel_pml4);
}

void vmm_low_identity(bool on)
{
    u64 *pml4 = phys_to_virt(kernel_pml4);
    pml4[0] = on ? (low_pdpt | PTE_P | PTE_W) : 0;
    write_cr3(read_cr3());
}

u64 vmm_new_aspace(void)
{
    u64 pa = pmm_alloc_zpage();
    if (!pa)
        return 0;
    u64 *dst = phys_to_virt(pa);
    const u64 *src = phys_to_virt(kernel_pml4);
    for (int i = 256; i < 512; i++)
        dst[i] = src[i];
    return pa;
}

static void free_tables(u64 table_pa, int level)
{
    u64 *table = phys_to_virt(table_pa);
    if (level > 0) {
        for (int i = 0; i < (level == 3 ? 256 : 512); i++)
            if ((table[i] & PTE_P) && !(table[i] & PTE_PS))
                free_tables(table[i] & PTE_ADDR, level - 1);
    }
    pmm_free_page(table_pa);
}

void vmm_free_aspace(u64 pml4)
{
    free_tables(pml4, 3);
}

/* Maps a device's registers. Uncached unless told otherwise. */
void *ioremap(u64 pa, u64 size, u64 cache_flags)
{
    u64 off = pa & (PAGE_SIZE - 1);
    u64 npages = ALIGN_UP(size + off, PAGE_SIZE) / PAGE_SIZE;
    u64 flags = PTE_W | PTE_G | (cpu_has_nx ? PTE_NX : 0) | (cache_flags ? cache_flags : PTE_UC);

    u64 f = spin_lock_irqsave(&kvm_lock);
    u64 va = mmio_next;
    mmio_next += (npages + 1) * PAGE_SIZE;
    for (u64 i = 0; i < npages; i++)
        if (vmm_map(kernel_pml4, va + i * PAGE_SIZE, pa - off + i * PAGE_SIZE, flags))
            panic("ioremap: out of memory");
    spin_unlock_irqrestore(&kvm_lock, f);
    return (void *)(va + off);
}

/* A kernel stack with an unmapped page below it: running off the end is a
 * clean double fault instead of silent corruption. */
void *kstack_alloc(u32 npages)
{
    u64 flags = PTE_W | PTE_G | (cpu_has_nx ? PTE_NX : 0);
    u64 f = spin_lock_irqsave(&kvm_lock);
    u64 va = kstack_next + PAGE_SIZE;
    kstack_next += (npages + 1) * PAGE_SIZE;
    for (u32 i = 0; i < npages; i++) {
        u64 pa = pmm_alloc_zpage();
        if (!pa || vmm_map(kernel_pml4, va + i * PAGE_SIZE, pa, flags)) {
            spin_unlock_irqrestore(&kvm_lock, f);
            return NULL;
        }
    }
    spin_unlock_irqrestore(&kvm_lock, f);
    return (void *)(va + (u64)npages * PAGE_SIZE);
}

/* Second mapping of already-written pages, readable and executable but not
 * writable. The JIT writes through the direct map and runs through this. */
void *vmm_map_exec(u64 pa, u32 npages)
{
    u64 f = spin_lock_irqsave(&kvm_lock);
    u64 va = jit_next;
    jit_next += ((u64)npages + 1) * PAGE_SIZE;
    for (u32 i = 0; i < npages; i++)
        if (vmm_map(kernel_pml4, va + i * PAGE_SIZE, pa + i * PAGE_SIZE, PTE_G))
            panic("vmm_map_exec: out of memory");
    spin_unlock_irqrestore(&kvm_lock, f);
    return (void *)va;
}

static void invlpg_msg(u64 va, u64 npages)
{
    for (u64 i = 0; i < npages; i++)
        invlpg(va + i * PAGE_SIZE);
}

/* Take an executable alias away again, on every core. The address range is
 * not reused; the pages behind it are the caller's to free. */
void vmm_unmap_exec(void *va, u32 npages)
{
    u64 f = spin_lock_irqsave(&kvm_lock);
    for (u32 i = 0; i < npages; i++)
        vmm_unmap(kernel_pml4, (u64)va + (u64)i * PAGE_SIZE);
    spin_unlock_irqrestore(&kvm_lock, f);
    for (u32 c = 0; c < ncpus; c++)
        if (c != this_cpu()->id)
            cpu_send(c, invlpg_msg, (u64)va, npages);
}
