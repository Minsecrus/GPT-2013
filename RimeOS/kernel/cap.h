/*
 * Rime OS :: kernel objects and capabilities.
 *
 * Every resource user space can touch is a kernel object with a reference
 * count, and the only way to name one is a capability: an index into the
 * process's own capability table, which lives in the kernel. A capability
 * pairs the object with the rights its holder has over it. There is no
 * global namespace and no superuser: a process can use exactly what was put
 * in its table by whoever started it, and what it then built from those.
 */
#ifndef RIME_CAP_H
#define RIME_CAP_H

#include "kernel.h"

struct kobj {
    u32 type;                           /* enum cap_type */
    u32 refs;                           /* atomic */
    void (*destroy)(struct kobj *);     /* NULL for objects that live forever */
};

static inline void kobj_init(struct kobj *o, u32 type, void (*destroy)(struct kobj *))
{
    o->type = type;
    o->refs = 1;
    o->destroy = destroy;
}
static inline void kobj_get(struct kobj *o) { atomic_add(&o->refs, 1); }
static inline void kobj_put(struct kobj *o)
{
    if (o && atomic_sub(&o->refs, 1) == 0 && o->destroy)
        o->destroy(o);
}

struct cap_slot {
    struct kobj *obj;
    u32 rights;
};

#define CSPACE_SLOTS 64

/* One per process. Only the process's own core ever touches it. */
struct cspace {
    struct cap_slot slot[CSPACE_SLOTS];
    u32 used;
};

void  cap_init(void);
cap_t cap_install(struct cspace *cs, struct kobj *obj, u32 rights);        /* takes its own reference */
int   cap_install_at(struct cspace *cs, u32 idx, struct kobj *obj, u32 rights);
void *cap_get(struct cspace *cs, cap_t h, u32 type, u32 rights, int *err); /* borrowed pointer */
int   cap_drop(struct cspace *cs, cap_t h);
void  cspace_clear(struct cspace *cs);
const char *cap_type_name(u32 type);

/* ---- memory objects ---------------------------------------------------- */

/* The right to consume up to `limit` pages. Pools form a tree: a pool carved
 * off another counts against its parent as well. */
struct mempool {
    struct kobj obj;
    u64 limit;
    u64 used;                           /* atomic */
    struct mempool *parent;
};

/* A physically contiguous run of pages, charged to a pool. */
struct frame {
    struct kobj obj;
    u64 pa;
    u64 npages;
    struct mempool *pool;
};

struct mempool *mempool_create(struct mempool *parent, u64 limit);
int  mempool_charge(struct mempool *p, u64 npages);
void mempool_uncharge(struct mempool *p, u64 npages);
struct frame *frame_alloc(struct mempool *pool, u64 npages);                /* zeroed */

/* Objects of which there is exactly one. */
extern struct kobj console_obj, fs_obj, sysinfo_obj, net_obj, cpuset_obj;
extern struct mempool root_pool;

#endif
