/*
 * Rime OS :: eBPF, kernel side.
 */
#ifndef RIME_KBPF_H
#define RIME_KBPF_H

#include "kernel.h"
#include "cap.h"
#include <rime/bpf.h>

struct proc;

struct bpf_map {
    struct kobj obj;                /* CAP_T_BPF_MAP */
    u32 type;
    u32 key_size;
    u32 value_size;
    u32 max_entries;
    u32 slot_size;                  /* hash: bytes per slot */
    u32 nslots;                     /* hash: slots per core, power of two */
    u64 npages;                     /* per-core storage size */
    void *percpu[MAX_CPUS];
};

struct bpf_prog {
    struct kobj obj;                /* CAP_T_BPF_PROG */
    char name[16];
    struct bpf_insn *insns;
    u32 len;
    u32 nmaps;
    struct bpf_map *maps[BPF_MAX_MAPS];
    u64 (*jit)(void *ctx);          /* native code, NULL if only interpreted */
    void *jit_image;                /* writable alias of the code pages */
    u32 jit_pages;
    u32 jit_bytes;
};

void bpf_init(void);
int  bpf_map_create(const struct rime_bpf_map_attr *attr, struct bpf_map **out);
void *bpf_map_lookup(struct bpf_map *m, const void *key);           /* this core's copy */
int  bpf_map_update(struct bpf_map *m, const void *key, const void *value);
int  bpf_map_delete(struct bpf_map *m, const void *key);
s64  bpf_map_user_op(struct proc *p, struct bpf_map *m, u32 op, u64 ukey, u64 uvalue, u32 cpu);

int  bpf_prog_load(const struct bpf_insn *insns, u32 len, struct bpf_map **maps, u32 nmaps,
                   const char *name, char *log, u32 log_size, struct bpf_prog **out);
int  bpf_prog_load_user(struct proc *p, const struct rime_bpf_load *req, struct bpf_prog **out);
int  bpf_verify(const struct bpf_prog *prog, char *log, u32 log_size);
int  bpf_jit_compile(struct bpf_prog *prog);
u64  bpf_interp_run(const struct bpf_prog *prog, void *ctx);
void bpf_selftest(void);

/* Helper table shared by the interpreter and the JIT. */
typedef u64 (*bpf_helper_fn)(u64 r1, u64 r2, u64 r3, u64 r4, u64 r5);
extern const bpf_helper_fn bpf_helpers[BPF_FN_MAX];

static inline u64 bpf_prog_run(const struct bpf_prog *prog, void *ctx)
{
    return prog->jit ? prog->jit(ctx) : bpf_interp_run(prog, ctx);
}

#endif
