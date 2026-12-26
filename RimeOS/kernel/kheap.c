/*
 * Rime OS :: kernel heap.
 *
 * A slab allocator with one heap per core. A page is dedicated to a single
 * size class; its first object slot holds a small header naming the core
 * that owns the page.
 *
 * Allocation and same-core free touch only the owner's free lists. A free
 * from another core pushes the object onto the owner's `heap_remote` stack
 * with a compare-and-swap; the owner takes the whole stack with one atomic
 * exchange the next time it runs dry. Many pushers, a single consumer that
 * always takes everything: no ABA, no lock.
 */
#include "kernel.h"
#include "mm.h"
#include "cpu.h"

#define SLAB_MAGIC 0x52494D45u          /* "RIME" */

struct slab_hdr {
    u32 magic;
    u16 cpu;
    u16 class;
};

static const u16 class_size[KHEAP_CLASSES] = { 32, 64, 128, 256, 512, 1024, 2048 };

static inline struct slab_hdr *slab_of(void *p)
{
    return (struct slab_hdr *)((u64)p & ~(PAGE_SIZE - 1));
}

static int size_class(usize size)
{
    for (int i = 0; i < KHEAP_CLASSES; i++)
        if (size <= class_size[i])
            return i;
    return -1;
}

/* Interrupts off. Moves everything other cores freed for us back home. */
static void drain_remote(struct cpu *c)
{
    void *obj = atomic_xchg(&c->heap_remote, NULL);
    while (obj) {
        void *next = *(void **)obj;
        int cls = slab_of(obj)->class;
        *(void **)obj = c->heap_free[cls];
        c->heap_free[cls] = obj;
        obj = next;
    }
}

static bool grow(struct cpu *c, int cls)
{
    u64 pa = pmm_alloc_page();
    if (!pa)
        return false;
    u8 *page = phys_to_virt(pa);
    struct slab_hdr *h = (struct slab_hdr *)page;
    h->magic = SLAB_MAGIC;
    h->cpu = (u16)c->id;
    h->class = (u16)cls;
    usize sz = class_size[cls];
    for (usize off = sz; off + sz <= PAGE_SIZE; off += sz) {    /* slot 0 is the header */
        *(void **)(page + off) = c->heap_free[cls];
        c->heap_free[cls] = page + off;
    }
    return true;
}

void *kmalloc(usize size)
{
    int cls = size_class(size);
    if (cls < 0)
        panic("kmalloc(%llu): too large, use kmalloc_pages", size);

    struct cpu *c = this_cpu();
    u64 f = irq_save();
    if (!c->heap_free[cls]) {
        drain_remote(c);
        if (!c->heap_free[cls] && !grow(c, cls)) {
            irq_restore(f);
            return NULL;
        }
    }
    void *obj = c->heap_free[cls];
    c->heap_free[cls] = *(void **)obj;
    irq_restore(f);
    return obj;
}

void *kzalloc(usize size)
{
    void *p = kmalloc(size);
    if (p)
        memset(p, 0, size);
    return p;
}

void kfree(void *p)
{
    if (!p)
        return;
    struct slab_hdr *h = slab_of(p);
    kassert(h->magic == SLAB_MAGIC && h->cpu < MAX_CPUS);

    struct cpu *c = this_cpu();
    if (h->cpu == c->id) {
        u64 f = irq_save();
        *(void **)p = c->heap_free[h->class];
        c->heap_free[h->class] = p;
        irq_restore(f);
        return;
    }
    struct cpu *owner = &cpus[h->cpu];
    void *old = atomic_load(&owner->heap_remote);
    do {
        *(void **)p = old;
    } while (!atomic_cas(&owner->heap_remote, &old, p));
}

void *kmalloc_pages(u64 npages)
{
    u64 pa = npages == 1 ? pmm_alloc_page() : pmm_alloc_contig(npages);
    if (!pa)
        return NULL;
    void *p = phys_to_virt(pa);
    memset(p, 0, npages * PAGE_SIZE);
    return p;
}

void kfree_pages(void *p, u64 npages)
{
    if (p)
        pmm_free_contig(virt_to_phys(p), npages);
}
