/*
 * Rime OS :: eBPF maps.
 *
 * Every map exists once per core. A program touches only the copy belonging
 * to the core it is running on, with interrupts off, so a lookup or an
 * update is plain memory access: no lock, no atomic, no cache line bouncing
 * between cores. User space reads any core's copy (or the sum over all of
 * them); when it writes, the write is delivered to each core through its
 * mailbox and applied there, so the owner is still the only writer.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"
#include "sched.h"
#include "kbpf.h"

#define MAP_MAX_KEY     64
#define MAP_MAX_VALUE   256
#define MAP_MAX_ENTRIES 65536
#define MAP_MAX_BYTES   (4u << 20)      /* per core */

enum { SLOT_EMPTY, SLOT_USED, SLOT_DELETED };

struct hash_hdr {                       /* at the start of each core's hash table */
    u32 count;
    u32 _pad[15];
};

static u32 hash_bytes(const u8 *p, u32 n)
{
    u32 h = 2166136261u;                /* FNV-1a */
    for (u32 i = 0; i < n; i++)
        h = (h ^ p[i]) * 16777619u;
    return h ^ (h >> 15);
}

static inline u8 *hash_slot(const struct bpf_map *m, void *base, u32 i)
{
    return (u8 *)base + sizeof(struct hash_hdr) + (u64)i * m->slot_size;
}
static inline u8 *slot_key(u8 *slot) { return slot + 8; }
static inline u8 *slot_value(const struct bpf_map *m, u8 *slot) { return slot + 8 + ALIGN_UP(m->key_size, 8); }

static void *lookup_in(struct bpf_map *m, void *base, const void *key)
{
    if (m->type == RIME_BPF_MAP_ARRAY) {
        u32 idx;
        memcpy(&idx, key, 4);
        return idx < m->max_entries ? (u8 *)base + (u64)idx * ALIGN_UP(m->value_size, 8) : NULL;
    }
    u32 mask = m->nslots - 1;
    for (u32 i = hash_bytes(key, m->key_size) & mask, n = 0; n < m->nslots; i = (i + 1) & mask, n++) {
        u8 *s = hash_slot(m, base, i);
        if (s[0] == SLOT_EMPTY)
            return NULL;
        if (s[0] == SLOT_USED && memcmp(slot_key(s), key, m->key_size) == 0)
            return slot_value(m, s);
    }
    return NULL;
}

static int update_in(struct bpf_map *m, void *base, const void *key, const void *value)
{
    void *v = lookup_in(m, base, key);
    if (v) {
        memcpy(v, value, m->value_size);
        return 0;
    }
    if (m->type == RIME_BPF_MAP_ARRAY)
        return -E_INVAL;                /* index out of range */
    struct hash_hdr *h = base;
    if (h->count >= m->max_entries)
        return -E_NOSPC;
    u32 mask = m->nslots - 1;
    for (u32 i = hash_bytes(key, m->key_size) & mask, n = 0; n < m->nslots; i = (i + 1) & mask, n++) {
        u8 *s = hash_slot(m, base, i);
        if (s[0] != SLOT_USED) {
            memcpy(slot_key(s), key, m->key_size);
            memcpy(slot_value(m, s), value, m->value_size);
            s[0] = SLOT_USED;           /* last: a reader on another core sees a whole entry or none */
            h->count++;
            return 0;
        }
    }
    return -E_NOSPC;
}

static int delete_in(struct bpf_map *m, void *base, const void *key)
{
    if (m->type == RIME_BPF_MAP_ARRAY) {
        void *v = lookup_in(m, base, key);
        if (!v)
            return -E_NOENT;
        memset(v, 0, m->value_size);
        return 0;
    }
    u8 *v = lookup_in(m, base, key);
    if (!v)
        return -E_NOENT;
    u8 *s = v - 8 - ALIGN_UP(m->key_size, 8);
    s[0] = SLOT_DELETED;
    ((struct hash_hdr *)base)->count--;
    return 0;
}

/* The three operations as programs see them: this core's copy. */
void *bpf_map_lookup(struct bpf_map *m, const void *key)
{
    return lookup_in(m, m->percpu[this_cpu()->id], key);
}

int bpf_map_update(struct bpf_map *m, const void *key, const void *value)
{
    return update_in(m, m->percpu[this_cpu()->id], key, value);
}

int bpf_map_delete(struct bpf_map *m, const void *key)
{
    return delete_in(m, m->percpu[this_cpu()->id], key);
}

static void map_destroy(struct kobj *o)
{
    struct bpf_map *m = container_of(o, struct bpf_map, obj);
    for (u32 i = 0; i < MAX_CPUS; i++)
        kfree_pages(m->percpu[i], m->npages);
    kfree(m);
}

int bpf_map_create(const struct rime_bpf_map_attr *attr, struct bpf_map **out)
{
    if ((attr->type != RIME_BPF_MAP_ARRAY && attr->type != RIME_BPF_MAP_HASH) || attr->value_size == 0 ||
        attr->value_size > MAP_MAX_VALUE || attr->max_entries == 0 || attr->max_entries > MAP_MAX_ENTRIES)
        return -E_INVAL;
    if (attr->type == RIME_BPF_MAP_ARRAY ? attr->key_size != 4
                                         : (attr->key_size == 0 || attr->key_size > MAP_MAX_KEY))
        return -E_INVAL;

    struct bpf_map *m = kzalloc(sizeof *m);
    if (!m)
        return -E_NOMEM;
    kobj_init(&m->obj, CAP_T_BPF_MAP, map_destroy);
    m->type = attr->type;
    m->key_size = attr->key_size;
    m->value_size = attr->value_size;
    m->max_entries = attr->max_entries;

    u64 bytes;
    if (m->type == RIME_BPF_MAP_ARRAY) {
        bytes = (u64)m->max_entries * ALIGN_UP(m->value_size, 8);
    } else {
        m->nslots = 8;
        while (m->nslots < m->max_entries * 2)      /* at most half full: short probe runs */
            m->nslots <<= 1;
        m->slot_size = (u32)(8 + ALIGN_UP(m->key_size, 8) + ALIGN_UP(m->value_size, 8));
        bytes = sizeof(struct hash_hdr) + (u64)m->nslots * m->slot_size;
    }
    if (bytes > MAP_MAX_BYTES) {
        kfree(m);
        return -E_TOOBIG;
    }
    m->npages = ALIGN_UP(bytes, PAGE_SIZE) / PAGE_SIZE;
    for (u32 i = 0; i < ncpus; i++) {
        m->percpu[i] = kmalloc_pages(m->npages);
        if (!m->percpu[i]) {
            kobj_put(&m->obj);
            return -E_NOMEM;
        }
    }
    *out = m;
    return 0;
}

/* ---- user-space access --------------------------------------------------- */

struct map_write {
    struct bpf_map *map;
    u32 op;
    u8  key[MAP_MAX_KEY];
    u8  value[MAP_MAX_VALUE];
};

/* On the core whose copy is being changed. */
static void map_write_msg(u64 wp, u64 last)
{
    struct map_write *w = (struct map_write *)wp;
    if (w->op == RIME_BPF_MAP_UPDATE)
        bpf_map_update(w->map, w->key, w->value);
    else
        bpf_map_delete(w->map, w->key);
    if (last) {
        kobj_put(&w->map->obj);
        kfree(w);
    }
}

s64 bpf_map_user_op(struct proc *p, struct bpf_map *m, u32 op, u64 ukey, u64 uvalue, u32 cpu)
{
    u8 key[MAP_MAX_KEY], value[MAP_MAX_VALUE];
    bool all = cpu == RIME_BPF_CPU_SUM;

    if (!all && cpu >= ncpus)
        return -E_INVAL;
    bool have_key = ukey != 0;
    if (have_key && copy_from_user(p, key, ukey, m->key_size))
        return -E_FAULT;

    switch (op) {
    case RIME_BPF_MAP_LOOKUP: {
        if (!have_key)
            return -E_INVAL;
        if (!all) {
            void *v = lookup_in(m, m->percpu[cpu], key);
            if (!v)
                return -E_NOENT;
            memcpy(value, v, m->value_size);            /* may race with the owner: a statistic */
        } else {
            /* Sum over all cores, treating the value as an array of u64. */
            bool found = false;
            memset(value, 0, sizeof value);
            for (u32 c = 0; c < ncpus; c++) {
                u8 *v = lookup_in(m, m->percpu[c], key);
                if (!v)
                    continue;
                found = true;
                for (u32 off = 0; off + 8 <= m->value_size; off += 8) {
                    u64 a, b;
                    memcpy(&a, value + off, 8);
                    memcpy(&b, v + off, 8);
                    a += b;
                    memcpy(value + off, &a, 8);
                }
                if (m->value_size < 8)
                    memcpy(value, v, m->value_size);
            }
            if (!found)
                return -E_NOENT;
        }
        return copy_to_user(p, uvalue, value, m->value_size);
    }
    case RIME_BPF_MAP_UPDATE:
    case RIME_BPF_MAP_DELETE: {
        if (!have_key)
            return -E_INVAL;
        if (op == RIME_BPF_MAP_UPDATE && copy_from_user(p, value, uvalue, m->value_size))
            return -E_FAULT;
        /* One message per target core; the last one frees the request.
         * Messages from one sender to one receiver arrive in order. */
        u32 first = all ? 0 : cpu, last = all ? ncpus - 1 : cpu;
        for (u32 c = first; c <= last; c++) {
            struct map_write *w = kmalloc(sizeof *w);
            if (!w)
                return -E_NOMEM;
            w->map = m;
            w->op = op;
            memcpy(w->key, key, m->key_size);
            memcpy(w->value, value, m->value_size);
            kobj_get(&m->obj);
            cpu_send(c, map_write_msg, (u64)w, 1);
        }
        return 0;
    }
    case RIME_BPF_MAP_NEXT_KEY: {
        /* Walk one core's hash table: the key after `key`, or the first. */
        if (m->type != RIME_BPF_MAP_HASH || all)
            return -E_INVAL;
        void *base = m->percpu[cpu];
        u32 start = 0;
        if (have_key) {
            u8 *v = lookup_in(m, base, key);
            if (!v)
                return -E_NOENT;
            u8 *s = v - 8 - ALIGN_UP(m->key_size, 8);
            start = (u32)((s - hash_slot(m, base, 0)) / m->slot_size) + 1;
        }
        for (u32 i = start; i < m->nslots; i++) {
            u8 *s = hash_slot(m, base, i);
            if (s[0] == SLOT_USED)
                return copy_to_user(p, uvalue, slot_key(s), m->key_size);
        }
        return -E_NOENT;
    }
    }
    return -E_INVAL;
}
