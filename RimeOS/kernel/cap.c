/*
 * Rime OS :: capability tables and the memory objects.
 */
#include "kernel.h"
#include "cap.h"
#include "mm.h"

struct kobj console_obj, fs_obj, sysinfo_obj, net_obj, cpuset_obj;
struct mempool root_pool;

/* Slots below this are filled by the parent at spawn time (see abi.h);
 * capabilities acquired later land above them. */
#define CAP_FIRST_DYNAMIC 8

static const char *const type_names[CAP_T_MAX] = {
    [CAP_T_NONE] = "-",         [CAP_T_MEMPOOL] = "mempool",  [CAP_T_FRAME] = "frame",
    [CAP_T_PROC] = "proc",      [CAP_T_RING] = "ring",        [CAP_T_CONSOLE] = "console",
    [CAP_T_FS] = "fs",          [CAP_T_FILE] = "file",        [CAP_T_NET] = "net",
    [CAP_T_UDP] = "udp",        [CAP_T_BPF_PROG] = "bpf-prog", [CAP_T_BPF_MAP] = "bpf-map",
    [CAP_T_SYSINFO] = "sysinfo", [CAP_T_CPUSET] = "cpuset",
};

const char *cap_type_name(u32 type)
{
    return type < CAP_T_MAX && type_names[type] ? type_names[type] : "?";
}

void cap_init(void)
{
    kobj_init(&console_obj, CAP_T_CONSOLE, NULL);
    kobj_init(&fs_obj, CAP_T_FS, NULL);
    kobj_init(&sysinfo_obj, CAP_T_SYSINFO, NULL);
    kobj_init(&net_obj, CAP_T_NET, NULL);
    kobj_init(&cpuset_obj, CAP_T_CPUSET, NULL);
    kobj_init(&root_pool.obj, CAP_T_MEMPOOL, NULL);
    root_pool.limit = pmm_total_pages();
    root_pool.used = 0;
    root_pool.parent = NULL;
}

cap_t cap_install(struct cspace *cs, struct kobj *obj, u32 rights)
{
    for (u32 i = CAP_FIRST_DYNAMIC; i < CSPACE_SLOTS; i++) {
        if (!cs->slot[i].obj) {
            kobj_get(obj);
            cs->slot[i].obj = obj;
            cs->slot[i].rights = rights;
            cs->used++;
            return (cap_t)i;
        }
    }
    return -E_NOSPC;
}

int cap_install_at(struct cspace *cs, u32 idx, struct kobj *obj, u32 rights)
{
    if (idx >= CSPACE_SLOTS)
        return -E_INVAL;
    if (cs->slot[idx].obj)
        return -E_EXIST;
    kobj_get(obj);
    cs->slot[idx].obj = obj;
    cs->slot[idx].rights = rights;
    cs->used++;
    return 0;
}

/*
 * The one gate every use of a capability passes through. `type` 0 accepts
 * any object. The pointer is borrowed: it stays valid until the caller
 * returns to user space, because nothing else can touch this table.
 */
void *cap_get(struct cspace *cs, cap_t h, u32 type, u32 rights, int *err)
{
    if (h < 0 || h >= CSPACE_SLOTS || !cs->slot[h].obj) {
        *err = -E_NOCAP;
        return NULL;
    }
    struct cap_slot *s = &cs->slot[h];
    if (type && s->obj->type != type) {
        *err = -E_NOCAP;
        return NULL;
    }
    if ((s->rights & rights) != rights) {
        *err = -E_PERM;
        return NULL;
    }
    *err = 0;
    return s->obj;
}

int cap_drop(struct cspace *cs, cap_t h)
{
    if (h < 0 || h >= CSPACE_SLOTS || !cs->slot[h].obj)
        return -E_NOCAP;
    struct kobj *obj = cs->slot[h].obj;
    cs->slot[h].obj = NULL;
    cs->slot[h].rights = 0;
    cs->used--;
    kobj_put(obj);
    return 0;
}

void cspace_clear(struct cspace *cs)
{
    for (u32 i = 0; i < CSPACE_SLOTS; i++)
        if (cs->slot[i].obj)
            cap_drop(cs, (cap_t)i);
}

/* ---- memory pools ------------------------------------------------------- */

int mempool_charge(struct mempool *p, u64 npages)
{
    u64 old = atomic_load(&p->used);
    do {
        if (old + npages > p->limit || old + npages < old)
            return -E_NOMEM;
    } while (!atomic_cas(&p->used, &old, old + npages));
    return 0;
}

void mempool_uncharge(struct mempool *p, u64 npages)
{
    atomic_sub(&p->used, npages);
}

static void mempool_destroy(struct kobj *o)
{
    struct mempool *p = container_of(o, struct mempool, obj);
    if (p->parent) {
        mempool_uncharge(p->parent, p->limit);  /* give the whole reservation back */
        kobj_put(&p->parent->obj);
    }
    kfree(p);
}

/* A child pool reserves its whole limit from the parent up front, so an
 * allocation only ever has to check one counter. */
struct mempool *mempool_create(struct mempool *parent, u64 limit)
{
    if (mempool_charge(parent, limit))
        return NULL;
    struct mempool *p = kzalloc(sizeof *p);
    if (!p) {
        mempool_uncharge(parent, limit);
        return NULL;
    }
    kobj_init(&p->obj, CAP_T_MEMPOOL, mempool_destroy);
    p->limit = limit;
    p->parent = parent;
    kobj_get(&parent->obj);
    return p;
}

/* ---- frames ------------------------------------------------------------- */

static void frame_destroy(struct kobj *o)
{
    struct frame *f = container_of(o, struct frame, obj);
    pmm_free_contig(f->pa, f->npages);
    mempool_uncharge(f->pool, f->npages);
    kobj_put(&f->pool->obj);
    kfree(f);
}

struct frame *frame_alloc(struct mempool *pool, u64 npages)
{
    if (npages == 0 || npages > (1u << 18))         /* 1 GiB is plenty for one object */
        return NULL;
    if (mempool_charge(pool, npages))
        return NULL;
    struct frame *f = kzalloc(sizeof *f);
    u64 pa = f ? (npages == 1 ? pmm_alloc_page() : pmm_alloc_contig(npages)) : 0;
    if (!pa) {
        kfree(f);
        mempool_uncharge(pool, npages);
        return NULL;
    }
    memset(phys_to_virt(pa), 0, npages * PAGE_SIZE);
    kobj_init(&f->obj, CAP_T_FRAME, frame_destroy);
    f->pa = pa;
    f->npages = npages;
    f->pool = pool;
    kobj_get(&pool->obj);
    return f;
}
