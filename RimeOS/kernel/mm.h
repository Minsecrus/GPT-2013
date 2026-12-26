/*
 * Rime OS :: memory management.
 */
#ifndef RIME_MM_H
#define RIME_MM_H

#include "kernel.h"

/* ---- pmm.c: physical pages ---------------------------------------------
 * A global pool of free extents sits behind a spinlock; in front of it every
 * core keeps a private stack of free pages. The common case, allocate or
 * free one page, touches only the calling core's stack.
 */
void pmm_init(void);
u64  pmm_alloc_page(void);                  /* physical address, 0 when out of memory */
u64  pmm_alloc_zpage(void);                 /* same, zero-filled */
void pmm_free_page(u64 pa);
u64  pmm_alloc_contig(u64 npages);          /* physically contiguous run */
void pmm_free_contig(u64 pa, u64 npages);
u64  pmm_total_pages(void);
u64  pmm_free_pages(void);                  /* approximate: reads other cores' counters */
u64  pmm_max_phys(void);                    /* end of the highest usable region */
u64  pmm_ram_bytes(void);                   /* sum of all usable regions */

/* ---- vmm.c: page tables ------------------------------------------------ */
#define PTE_P    0x001ull
#define PTE_W    0x002ull
#define PTE_U    0x004ull
#define PTE_PWT  0x008ull
#define PTE_PCD  0x010ull
#define PTE_A    0x020ull
#define PTE_D    0x040ull
#define PTE_PS   0x080ull
#define PTE_G    0x100ull
#define PTE_NX   (1ull << 63)
#define PTE_ADDR 0x000FFFFFFFFFF000ull
#define PTE_WC   PTE_PWT                    /* PAT slot 1, reprogrammed to write-combining */
#define PTE_UC   (PTE_PCD | PTE_PWT)        /* PAT slot 3: uncached */

extern u64 kernel_pml4;                     /* physical */

void  vmm_init(void);
int   vmm_map(u64 pml4, u64 va, u64 pa, u64 flags);
void  vmm_unmap(u64 pml4, u64 va);
bool  vmm_lookup(u64 pml4, u64 va, u64 *pa, u64 *flags);
u64   vmm_new_aspace(void);                 /* fresh PML4 sharing the kernel half */
void  vmm_free_aspace(u64 pml4);            /* frees the user-half tables, not the frames */
void *ioremap(u64 pa, u64 size, u64 cache_flags);
void *kstack_alloc(u32 npages);             /* returns the stack TOP; a guard page sits below */
void *vmm_map_exec(u64 pa, u32 npages);     /* read+execute alias in the JIT region */
void  vmm_unmap_exec(void *va, u32 npages);
void  vmm_low_identity(bool on);            /* first 2 MiB mapped 1:1, for AP bring-up */

/* ---- kheap.c: small kernel objects ------------------------------------- */
void *kmalloc(usize size);                  /* size <= 2048 */
void *kzalloc(usize size);
void  kfree(void *p);                       /* from any core */
void *kmalloc_pages(u64 npages);            /* zeroed, contiguous, direct-mapped */
void  kfree_pages(void *p, u64 npages);

#endif
