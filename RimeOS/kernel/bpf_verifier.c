/*
 * Rime OS :: the eBPF verifier.
 *
 * A packet program runs in ring 0, inside the receive interrupt, as native
 * code. Nothing checks it at run time, so everything has to be proven
 * before it is allowed to run even once:
 *
 *   - it terminates: the control-flow graph has no back-edges and every
 *     instruction is reachable, so each path is a finite straight line;
 *   - it reads no register or stack byte it has not written;
 *   - every memory access goes through a pointer whose provenance is known
 *     (context, stack, packet, map value) and stays inside that object;
 *   - packet bytes are touched only after a comparison against data_end has
 *     shown them to exist;
 *   - a map lookup result is used only after it was compared against NULL;
 *   - no kernel address can leave the program: pointers are never stored to
 *     maps or packets, passed where a number is expected, or returned.
 *
 * The method is symbolic execution. Each register carries a type and, for
 * numbers, what is known about the value; the verifier walks every path
 * through the program, forking at each conditional jump, and rejects the
 * program at the first instruction it cannot prove safe, with a message
 * naming that instruction.
 */
#include "kernel.h"
#include "kbpf.h"
#include "mm.h"

enum {
    T_NONE,                 /* never written */
    T_SCALAR,               /* a number */
    T_CTX,                  /* pointer to struct rime_pkt_ctx */
    T_STACK,                /* frame pointer + off */
    T_PKT,                  /* packet base (identified by id) + off */
    T_PKT_END,              /* one past the last packet byte */
    T_MAP,                  /* a map, from BPF_LD_MAP */
    T_MAP_VALUE,            /* pointer into a map value + off */
    T_MAP_VALUE_OR_NULL,    /* result of map_lookup_elem, not yet checked */
};

struct reg {
    u8  type;
    bool known;             /* scalar: `val` is its exact value */
    u16 map;                /* map types: index into the program's map list */
    s32 off;                /* pointer types: constant offset from the base */
    u32 id;                 /* links copies of one packet base or one lookup result */
    u32 range;              /* T_PKT: bytes [base, base + range) are known to be in the packet */
    u64 val;
    u64 umax;               /* scalar: upper bound as an unsigned number */
};

enum { S_UNINIT, S_DATA, S_SPILL };

struct vstate {
    struct reg r[BPF_REG_MAX];
    struct reg spill[BPF_STACK_SIZE / 8];   /* pointers saved to the stack keep their type */
    u8 slot[BPF_STACK_SIZE];                /* per byte: S_* */
};

#define MAX_PENDING 128             /* branches waiting to be explored */
#define MAX_SAVED   192             /* states remembered for pruning */
#define MAX_STEPS   200000          /* instructions examined across all paths */

#define F_VISITING  0x01
#define F_DONE      0x02
#define F_IMM2      0x04            /* second half of a 64-bit immediate */
#define F_PRUNE     0x08            /* worth remembering the state here */

struct pending {
    struct vstate st;
    u32 pc;
};

struct venv {
    const struct bpf_prog *prog;
    char *log;
    u32 log_size, log_len;
    u8  *flags;                     /* per instruction */
    s16 *saved_at;                  /* per instruction: index into saved[], or -1 */
    struct vstate *saved;
    u32 nsaved;
    struct pending *pending;
    u32 npending;
    u32 steps;
    u32 next_id;
    struct vstate cur;
};

static void vlog(struct venv *e, const char *fmt, ...) PRINTF_LIKE(2, 3);
static void vlog(struct venv *e, const char *fmt, ...)
{
    if (!e->log || e->log_len + 1 >= e->log_size)
        return;
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(e->log + e->log_len, e->log_size - e->log_len, fmt, ap);
    va_end(ap);
    e->log_len += (u32)n < e->log_size - e->log_len ? (u32)n : e->log_size - e->log_len - 1;
}

#define REJECT(e, pc, ...) \
    do { vlog(e, "insn %u: ", pc); vlog(e, __VA_ARGS__); vlog(e, "\n"); return -E_VERIFY; } while (0)

static const char *type_name(u8 t)
{
    static const char *const names[] = {
        "uninitialised", "a number", "the context pointer", "a stack pointer", "a packet pointer",
        "the packet end pointer", "a map", "a map value pointer", "a map value pointer that may be NULL",
    };
    return names[t];
}

static bool is_pointer(const struct reg *r)
{
    return r->type != T_NONE && r->type != T_SCALAR;
}

static void set_unknown(struct reg *r, u64 umax)
{
    memset(r, 0, sizeof *r);
    r->type = T_SCALAR;
    r->umax = umax;
}

static void set_known(struct reg *r, u64 val)
{
    memset(r, 0, sizeof *r);
    r->type = T_SCALAR;
    r->known = true;
    r->val = val;
    r->umax = val;
}

static u64 umax_of(const struct reg *r)
{
    return r->known ? r->val : r->umax;
}

static u64 size_max(u32 bytes)
{
    return bytes >= 8 ? U64_MAX : (1ull << (bytes * 8)) - 1;
}

static u32 size_bytes(u8 code)
{
    switch (BPF_SIZE(code)) {
    case BPF_B:  return 1;
    case BPF_H:  return 2;
    case BPF_W:  return 4;
    default:     return 8;
    }
}

/* ---- pass 1: shape of the program ---------------------------------------- */

static bool valid_opcode(const struct bpf_insn *in)
{
    u8 cls = BPF_CLASS(in->code), op = BPF_OP(in->code);
    switch (cls) {
    case BPF_ALU:
    case BPF_ALU64:
        return op <= BPF_END && (op != BPF_END || cls == BPF_ALU);
    case BPF_LDX:
    case BPF_STX:
    case BPF_ST:
        return BPF_MODE(in->code) == BPF_MEM;
    case BPF_LD:
        return in->code == (BPF_LD | BPF_DW | BPF_IMM);
    case BPF_JMP:
        if (op == BPF_CALL || op == BPF_EXIT || op == BPF_JA)
            return BPF_SRC(in->code) == BPF_K;
        return op <= BPF_JSGE;
    }
    return false;
}

static int check_shape(struct venv *e)
{
    const struct bpf_insn *insns = e->prog->insns;
    u32 n = e->prog->len;

    for (u32 pc = 0; pc < n; pc++) {
        const struct bpf_insn *in = &insns[pc];
        if (!valid_opcode(in))
            REJECT(e, pc, "unknown opcode 0x%02x", in->code);
        if (in->dst_reg >= BPF_REG_MAX || in->src_reg >= BPF_REG_MAX)
            REJECT(e, pc, "register number out of range");
        if (in->code == (BPF_LD | BPF_DW | BPF_IMM)) {
            if (pc + 1 >= n || insns[pc + 1].code || insns[pc + 1].dst_reg || insns[pc + 1].src_reg ||
                insns[pc + 1].off)
                REJECT(e, pc, "64-bit immediate needs a second, empty instruction slot");
            e->flags[pc + 1] |= F_IMM2;
            pc++;
        }
    }
    for (u32 pc = 0; pc < n; pc++) {
        const struct bpf_insn *in = &insns[pc];
        if ((e->flags[pc] & F_IMM2) || BPF_CLASS(in->code) != BPF_JMP)
            continue;
        u8 op = BPF_OP(in->code);
        if (op == BPF_CALL || op == BPF_EXIT)
            continue;
        s64 target = (s64)pc + 1 + in->off;
        if (target < 0 || target >= n || (e->flags[target] & F_IMM2))
            REJECT(e, pc, "jump to %lld is outside the program", target);
        e->flags[target] |= F_PRUNE;
        if (op != BPF_JA && pc + 1 < n)
            e->flags[pc + 1] |= F_PRUNE;
    }

    /* Depth-first walk of the control-flow graph. An edge back into a node
     * still on the walk stack is a loop; a node never reached is dead code.
     * Both are refused: without loops, every path is finite. */
    u32 *stack = kmalloc_pages(ALIGN_UP((u64)n * sizeof(u32), PAGE_SIZE) / PAGE_SIZE);
    if (!stack)
        return -E_NOMEM;
    int err = 0;
    u32 sp = 0;
    stack[sp++] = 0;
    e->flags[0] |= F_VISITING;
    while (sp && !err) {
        u32 pc = stack[sp - 1];
        const struct bpf_insn *in = &insns[pc];
        u8 cls = BPF_CLASS(in->code), op = BPF_OP(in->code);
        u32 next[2], nn = 0;
        bool is_jmp = cls == BPF_JMP;
        if (!(is_jmp && (op == BPF_EXIT || op == BPF_JA)))
            next[nn++] = pc + (in->code == (BPF_LD | BPF_DW | BPF_IMM) ? 2 : 1);
        if (is_jmp && op != BPF_EXIT && op != BPF_CALL)
            next[nn++] = (u32)((s64)pc + 1 + in->off);
        bool pushed = false;
        for (u32 i = 0; i < nn && !err; i++) {
            u32 t = next[i];
            if (t >= n) {
                vlog(e, "insn %u: execution can run off the end of the program\n", pc);
                err = -E_VERIFY;
            } else if (e->flags[t] & F_VISITING) {
                vlog(e, "insn %u: jump back to %u forms a loop\n", pc, t);
                err = -E_VERIFY;
            } else if (!(e->flags[t] & F_DONE)) {
                e->flags[t] |= F_VISITING;
                stack[sp++] = t;
                pushed = true;
                break;
            }
        }
        if (!pushed && !err) {
            e->flags[pc] = (e->flags[pc] & ~F_VISITING) | F_DONE;
            sp--;
        }
    }
    kfree_pages(stack, ALIGN_UP((u64)n * sizeof(u32), PAGE_SIZE) / PAGE_SIZE);
    if (err)
        return err;
    for (u32 pc = 0; pc < n; pc++)
        if (!(e->flags[pc] & (F_DONE | F_IMM2)))
            REJECT(e, pc, "unreachable instruction");
    return 0;
}

/* ---- state pruning -------------------------------------------------------- */

/* Would everything proven safe starting from `old` also be safe from `cur`?
 * True when `cur` knows at least as much as `old` did about every register
 * and stack byte that `old` had a use for. */
static bool reg_covers(const struct reg *old, const struct reg *cur)
{
    if (old->type == T_NONE)
        return true;                /* the old path never read it */
    if (old->type != cur->type)
        return false;
    switch (old->type) {
    case T_SCALAR:
        if (old->known)
            return cur->known && cur->val == old->val;
        return umax_of(cur) <= old->umax;
    case T_STACK:
        return old->off == cur->off;
    case T_PKT:
        return old->id == cur->id && old->off == cur->off && cur->range >= old->range;
    case T_MAP:
        return old->map == cur->map;
    case T_MAP_VALUE:
        return old->map == cur->map && old->off == cur->off;
    case T_MAP_VALUE_OR_NULL:
        return old->map == cur->map && old->id == cur->id;
    }
    return true;                    /* T_CTX, T_PKT_END: there is only one of each */
}

static bool state_covers(const struct vstate *old, const struct vstate *cur)
{
    for (int i = 0; i < BPF_REG_MAX; i++)
        if (!reg_covers(&old->r[i], &cur->r[i]))
            return false;
    for (int i = 0; i < BPF_STACK_SIZE; i++) {
        if (old->slot[i] == S_UNINIT)
            continue;
        if (old->slot[i] != cur->slot[i])
            return false;
        if (old->slot[i] == S_SPILL && (i % 8) == 0 && !reg_covers(&old->spill[i / 8], &cur->spill[i / 8]))
            return false;
    }
    return true;
}

/* ---- memory access --------------------------------------------------------- */

static int stack_index(struct venv *e, u32 pc, s64 off, u32 size)
{
    if (off < -BPF_STACK_SIZE || off + size > 0)
        REJECT(e, pc, "stack access at fp%+lld, size %u, is outside the %d-byte frame", off, size,
               BPF_STACK_SIZE);
    return (int)(off + BPF_STACK_SIZE);
}

/* A region [reg + off, +size) that a helper will read: key or value. */
static int check_readable(struct venv *e, u32 pc, const struct vstate *s, const struct reg *r, u32 size,
                          const char *what)
{
    switch (r->type) {
    case T_STACK: {
        int idx = stack_index(e, pc, r->off, size);
        if (idx < 0)
            return idx;
        for (u32 i = 0; i < size; i++)
            if (s->slot[idx + i] != S_DATA)
                REJECT(e, pc, "%s at fp%+d: byte %u was never written (or holds a pointer)", what, r->off, i);
        return 0;
    }
    case T_PKT:
        if (r->off < 0 || (u64)r->off + size > r->range)
            REJECT(e, pc, "%s: packet bytes %d..%u are beyond the %u bytes checked against data_end", what,
                   r->off, r->off + size - 1, r->range);
        return 0;
    case T_MAP_VALUE:
        if (r->off < 0 || (u64)r->off + size > e->prog->maps[r->map]->value_size)
            REJECT(e, pc, "%s: runs past the end of the map value", what);
        return 0;
    }
    REJECT(e, pc, "%s must point to the stack, the packet or a map value, not be %s", what,
           type_name(r->type));
}

static int check_load(struct venv *e, u32 pc, struct vstate *s, const struct bpf_insn *in)
{
    struct reg *base = &s->r[in->src_reg];
    u32 size = size_bytes(in->code);
    s64 off = (s64)base->off + in->off;
    struct reg out;

    if (in->dst_reg == BPF_REG_FP)
        REJECT(e, pc, "the frame pointer is read-only");
    set_unknown(&out, size_max(size));
    switch (base->type) {
    case T_CTX:
        if (in->off == offsetof(struct rime_pkt_ctx, data) && size == 8) {
            memset(&out, 0, sizeof out);
            out.type = T_PKT;
        } else if (in->off == offsetof(struct rime_pkt_ctx, data_end) && size == 8) {
            memset(&out, 0, sizeof out);
            out.type = T_PKT_END;
        } else if (!((in->off == offsetof(struct rime_pkt_ctx, len) ||
                      in->off == offsetof(struct rime_pkt_ctx, queue) ||
                      in->off == offsetof(struct rime_pkt_ctx, cpu)) && size == 4)) {
            REJECT(e, pc, "no context field at offset %d with size %u", in->off, size);
        }
        break;
    case T_STACK: {
        int idx = stack_index(e, pc, off, size);
        if (idx < 0)
            return idx;
        if (size == 8 && idx % 8 == 0 && s->slot[idx] == S_SPILL) {
            out = s->spill[idx / 8];
            break;
        }
        for (u32 i = 0; i < size; i++) {
            if (s->slot[idx + i] == S_UNINIT)
                REJECT(e, pc, "read of stack byte fp%+lld, which was never written", off + i);
            if (s->slot[idx + i] == S_SPILL)
                REJECT(e, pc, "partial read of a pointer saved at fp%+lld", off - (off & 7));
        }
        break;
    }
    case T_PKT:
        if (off < 0 || (u64)off + size > base->range)
            REJECT(e, pc, "packet bytes %lld..%lld are beyond the %u bytes checked against data_end",
                   off, off + size - 1, base->range);
        break;
    case T_MAP_VALUE:
        if (off < 0 || (u64)off + size > e->prog->maps[base->map]->value_size)
            REJECT(e, pc, "read at offset %lld, size %u, runs past the %u-byte map value", off, size,
                   e->prog->maps[base->map]->value_size);
        break;
    case T_MAP_VALUE_OR_NULL:
        REJECT(e, pc, "R%d may be NULL: compare it with 0 before using it", in->src_reg);
    default:
        REJECT(e, pc, "R%d is %s; cannot read through it", in->src_reg, type_name(base->type));
    }
    s->r[in->dst_reg] = out;
    return 0;
}

/* `val` is the register being stored, or NULL for an immediate. */
static int check_store(struct venv *e, u32 pc, struct vstate *s, const struct bpf_insn *in,
                       const struct reg *val)
{
    struct reg *base = &s->r[in->dst_reg];
    u32 size = size_bytes(in->code);
    s64 off = (s64)base->off + in->off;
    bool ptr = val && is_pointer(val);

    switch (base->type) {
    case T_STACK: {
        int idx = stack_index(e, pc, off, size);
        if (idx < 0)
            return idx;
        if (ptr) {
            if (size != 8 || idx % 8)
                REJECT(e, pc, "a pointer can only be saved whole, to an 8-byte aligned stack slot");
            memset(&s->slot[idx], S_SPILL, 8);
            s->spill[idx / 8] = *val;
            return 0;
        }
        /* Overwriting part of a saved pointer destroys it: the rest of that
         * slot becomes unreadable rather than a few bytes of kernel address. */
        for (int a = idx & ~7; a < (int)(idx + size); a += 8)
            if (s->slot[a] == S_SPILL)
                memset(&s->slot[a], S_UNINIT, 8);
        memset(&s->slot[idx], S_DATA, size);
        return 0;
    }
    case T_PKT:
        if (ptr)
            REJECT(e, pc, "storing %s into the packet would leak a kernel address", type_name(val->type));
        if (off < 0 || (u64)off + size > base->range)
            REJECT(e, pc, "packet bytes %lld..%lld are beyond the %u bytes checked against data_end",
                   off, off + size - 1, base->range);
        return 0;
    case T_MAP_VALUE:
        if (ptr)
            REJECT(e, pc, "storing %s into a map would leak a kernel address", type_name(val->type));
        if (off < 0 || (u64)off + size > e->prog->maps[base->map]->value_size)
            REJECT(e, pc, "write at offset %lld, size %u, runs past the %u-byte map value", off, size,
                   e->prog->maps[base->map]->value_size);
        return 0;
    case T_CTX:
        REJECT(e, pc, "the context is read-only");
    case T_MAP_VALUE_OR_NULL:
        REJECT(e, pc, "R%d may be NULL: compare it with 0 before using it", in->dst_reg);
    }
    REJECT(e, pc, "R%d is %s; cannot write through it", in->dst_reg, type_name(base->type));
}

/* ---- arithmetic ------------------------------------------------------------ */

static u64 fold(u8 op, u64 a, u64 b, bool is64)
{
    u32 a32 = (u32)a, b32 = (u32)b;
    switch (op) {
    case BPF_ADD:  return is64 ? a + b : (u32)(a32 + b32);
    case BPF_SUB:  return is64 ? a - b : (u32)(a32 - b32);
    case BPF_MUL:  return is64 ? a * b : (u32)(a32 * b32);
    case BPF_DIV:  return is64 ? a / b : (u32)(a32 / b32);
    case BPF_MOD:  return is64 ? a % b : (u32)(a32 % b32);
    case BPF_OR:   return is64 ? a | b : (u32)(a32 | b32);
    case BPF_AND:  return is64 ? a & b : (u32)(a32 & b32);
    case BPF_XOR:  return is64 ? a ^ b : (u32)(a32 ^ b32);
    case BPF_LSH:  return is64 ? a << (b & 63) : (u32)(a32 << (b & 31));
    case BPF_RSH:  return is64 ? a >> (b & 63) : (u32)(a32 >> (b & 31));
    case BPF_ARSH: return is64 ? (u64)((s64)a >> (b & 63)) : (u32)((s32)a32 >> (b & 31));
    }
    return 0;
}

/* Upper bound of `a op b` when all we know is an upper bound of each. */
static u64 bound(u8 op, const struct reg *a, const struct reg *b, bool is64)
{
    u64 x = umax_of(a), y = umax_of(b), r = U64_MAX;
    switch (op) {
    case BPF_AND:
        r = x < y ? x : y;
        break;
    case BPF_OR:
    case BPF_XOR: {
        u64 m = x > y ? x : y;
        r = 1;
        while (r <= m && r != 0)
            r <<= 1;
        r = r ? r - 1 : U64_MAX;
        break;
    }
    case BPF_ADD:
        r = x + y >= x ? x + y : U64_MAX;
        break;
    case BPF_MUL:
        r = x == 0 || y <= U64_MAX / x ? x * y : U64_MAX;
        break;
    case BPF_RSH:
        if (b->known)
            r = x >> (b->val & (is64 ? 63 : 31));
        break;
    case BPF_LSH:
        if (b->known && x <= (U64_MAX >> (b->val & 63)))
            r = x << (b->val & 63);
        break;
    case BPF_DIV:
        r = b->known && b->val ? x / b->val : x;
        break;
    case BPF_MOD:
        if (b->known && b->val)
            r = b->val - 1;
        break;
    }
    if (!is64 && r > U32_MAX)
        r = U32_MAX;
    return r;
}

static int check_alu(struct venv *e, u32 pc, struct vstate *s, const struct bpf_insn *in)
{
    u8 op = BPF_OP(in->code);
    bool is64 = BPF_CLASS(in->code) == BPF_ALU64;
    bool use_reg = BPF_SRC(in->code) == BPF_X;
    struct reg *d = &s->r[in->dst_reg];
    struct reg src;

    if (in->dst_reg == BPF_REG_FP)
        REJECT(e, pc, "the frame pointer is read-only");

    if (op == BPF_END) {
        if (in->imm != 16 && in->imm != 32 && in->imm != 64)
            REJECT(e, pc, "byte swap width must be 16, 32 or 64");
        if (d->type != T_SCALAR)
            REJECT(e, pc, "R%d is %s; only numbers can be byte-swapped", in->dst_reg, type_name(d->type));
        set_unknown(d, size_max((u32)in->imm / 8));
        return 0;
    }
    if (op == BPF_NEG) {
        if (d->type != T_SCALAR)
            REJECT(e, pc, "R%d is %s; only numbers can be negated", in->dst_reg, type_name(d->type));
        if (d->known)
            set_known(d, is64 ? 0 - d->val : (u32)(0 - (u32)d->val));
        else
            set_unknown(d, is64 ? U64_MAX : U32_MAX);
        return 0;
    }

    if (use_reg) {
        src = s->r[in->src_reg];
        if (src.type == T_NONE)
            REJECT(e, pc, "R%d is read before it was written", in->src_reg);
    } else {
        set_known(&src, is64 ? (u64)(s64)in->imm : (u32)in->imm);
    }

    if (op == BPF_MOV) {
        if (!is64 && is_pointer(&src))
            REJECT(e, pc, "a 32-bit move would cut %s in half", type_name(src.type));
        if (is64)
            *d = src;
        else if (src.known)
            set_known(d, (u32)src.val);
        else
            set_unknown(d, src.umax < U32_MAX ? src.umax : U32_MAX);
        return 0;
    }

    if (d->type == T_NONE)
        REJECT(e, pc, "R%d is read before it was written", in->dst_reg);

    /* ---- pointer arithmetic ---- */
    if (is_pointer(d) || is_pointer(&src)) {
        if (!is64)
            REJECT(e, pc, "32-bit arithmetic on a pointer");
        bool d_pkt = d->type == T_PKT || d->type == T_PKT_END;
        bool s_pkt = src.type == T_PKT || src.type == T_PKT_END;
        if (op == BPF_SUB && d_pkt && s_pkt) {          /* a length */
            set_unknown(d, U64_MAX);
            return 0;
        }
        struct reg ptr = *d, num = src;
        if (op == BPF_ADD && d->type == T_SCALAR) {     /* number + pointer */
            ptr = src;
            num = *d;
        } else if (is_pointer(&src) || (op != BPF_ADD && op != BPF_SUB)) {
            REJECT(e, pc, "only adding a number to a pointer, or subtracting one from it, is allowed");
        }
        if (ptr.type != T_STACK && ptr.type != T_PKT && ptr.type != T_MAP_VALUE)
            REJECT(e, pc, "arithmetic on %s is not allowed", type_name(ptr.type));
        if (num.known) {
            s64 v = (s64)num.val;
            if (v < -(1 << 20) || v > (1 << 20))
                REJECT(e, pc, "pointer offset %lld is out of any reasonable range", v);
            s64 off = (s64)ptr.off + (op == BPF_SUB ? -v : v);
            if (off < -(1 << 20) || off > (1 << 20))
                REJECT(e, pc, "pointer offset %lld is out of any reasonable range", off);
            ptr.off = (s32)off;
        } else {
            /* A variable offset into the packet (an IP header length, say):
             * the result is a new base, about which nothing is proven until
             * it is compared against data_end again. */
            if (ptr.type != T_PKT || op != BPF_ADD)
                REJECT(e, pc, "a variable offset is only allowed when added to a packet pointer");
            if (num.umax > 0xFFFF)
                REJECT(e, pc, "the number added to the packet pointer is not bounded (max %llu); "
                       "mask it or compare it first", num.umax);
            ptr.off = 0;
            ptr.range = 0;
            ptr.id = ++e->next_id;
        }
        *d = ptr;
        return 0;
    }

    /* ---- numbers ---- */
    if ((op == BPF_DIV || op == BPF_MOD) && src.known && (is64 ? src.val : (u32)src.val) == 0)
        REJECT(e, pc, "division by zero");
    if ((op == BPF_LSH || op == BPF_RSH || op == BPF_ARSH) && !use_reg &&
        (in->imm < 0 || in->imm >= (is64 ? 64 : 32)))
        REJECT(e, pc, "shift by %d is out of range", in->imm);
    if (d->known && src.known)
        set_known(d, fold(op, d->val, src.val, is64));
    else
        set_unknown(d, bound(op, d, &src, is64));
    return 0;
}

/* ---- helper calls ---------------------------------------------------------- */

enum { A_END, A_NUM, A_MAP, A_KEY, A_VALUE };
enum { RET_NUM = 1, RET_MAP_VALUE_OR_NULL };

static const struct helper_proto {
    u8 ret;                         /* 0: no such helper */
    u8 arg[5];
} protos[BPF_FN_MAX] = {
    [BPF_FN_map_lookup_elem] = { RET_MAP_VALUE_OR_NULL, { A_MAP, A_KEY } },
    [BPF_FN_map_update_elem] = { RET_NUM, { A_MAP, A_KEY, A_VALUE, A_NUM } },
    [BPF_FN_map_delete_elem] = { RET_NUM, { A_MAP, A_KEY } },
    [BPF_FN_ktime_get_ns]    = { RET_NUM, { A_END } },
    [BPF_FN_get_cpu]         = { RET_NUM, { A_END } },
    [BPF_FN_trace]           = { RET_NUM, { A_NUM, A_NUM } },
};

static int check_call(struct venv *e, u32 pc, struct vstate *s, const struct bpf_insn *in)
{
    if (in->imm < 0 || in->imm >= BPF_FN_MAX || !protos[in->imm].ret)
        REJECT(e, pc, "no helper function number %d", in->imm);
    const struct helper_proto *p = &protos[in->imm];
    const struct bpf_map *map = NULL;
    u16 map_idx = 0;

    for (int i = 0; i < 5 && p->arg[i] != A_END; i++) {
        const struct reg *r = &s->r[BPF_REG_1 + i];
        int err;
        if (r->type == T_NONE)
            REJECT(e, pc, "argument %d (R%d) was never written", i + 1, i + 1);
        switch (p->arg[i]) {
        case A_NUM:
            if (r->type != T_SCALAR)
                REJECT(e, pc, "argument %d must be a number, not %s", i + 1, type_name(r->type));
            break;
        case A_MAP:
            if (r->type != T_MAP)
                REJECT(e, pc, "argument %d must be a map, not %s", i + 1, type_name(r->type));
            map = e->prog->maps[r->map];
            map_idx = r->map;
            break;
        case A_KEY:
            err = check_readable(e, pc, s, r, map->key_size, "map key");
            if (err)
                return err;
            break;
        case A_VALUE:
            err = check_readable(e, pc, s, r, map->value_size, "map value");
            if (err)
                return err;
            break;
        }
    }
    for (int i = BPF_REG_1; i <= BPF_REG_5; i++)        /* caller-saved: gone after the call */
        memset(&s->r[i], 0, sizeof s->r[i]);
    if (p->ret == RET_MAP_VALUE_OR_NULL) {
        memset(&s->r[BPF_REG_0], 0, sizeof s->r[0]);
        s->r[BPF_REG_0].type = T_MAP_VALUE_OR_NULL;
        s->r[BPF_REG_0].map = map_idx;
        s->r[BPF_REG_0].id = ++e->next_id;
    } else {
        set_unknown(&s->r[BPF_REG_0], U64_MAX);
    }
    return 0;
}

/* ---- conditional jumps ----------------------------------------------------- */

/* Every copy of the lookup result `id`, in registers and on the stack,
 * learns the outcome of the NULL test at once. */
static void mark_null_checked(struct vstate *s, u32 id, bool is_null)
{
    for (int i = 0; i < BPF_REG_MAX + BPF_STACK_SIZE / 8; i++) {
        struct reg *r = i < BPF_REG_MAX ? &s->r[i] : &s->spill[i - BPF_REG_MAX];
        if (i >= BPF_REG_MAX && s->slot[(i - BPF_REG_MAX) * 8] != S_SPILL)
            continue;
        if (r->type != T_MAP_VALUE_OR_NULL || r->id != id)
            continue;
        if (is_null) {
            set_known(r, 0);
        } else {
            r->type = T_MAP_VALUE;
            r->id = 0;
        }
    }
}

/* Every packet pointer derived from base `id` learns that `bytes` bytes
 * starting at that base lie inside the packet. */
static void mark_pkt_range(struct vstate *s, u32 id, u32 bytes)
{
    for (int i = 0; i < BPF_REG_MAX + BPF_STACK_SIZE / 8; i++) {
        struct reg *r = i < BPF_REG_MAX ? &s->r[i] : &s->spill[i - BPF_REG_MAX];
        if (i >= BPF_REG_MAX && s->slot[(i - BPF_REG_MAX) * 8] != S_SPILL)
            continue;
        if (r->type == T_PKT && r->id == id && r->range < bytes)
            r->range = bytes;
    }
}

static bool eval_cond(u8 op, u64 a, u64 b)
{
    switch (op) {
    case BPF_JEQ:  return a == b;
    case BPF_JNE:  return a != b;
    case BPF_JGT:  return a > b;
    case BPF_JGE:  return a >= b;
    case BPF_JSGT: return (s64)a > (s64)b;
    case BPF_JSGE: return (s64)a >= (s64)b;
    case BPF_JSET: return (a & b) != 0;
    }
    return false;
}

/* Returns 0 with *taken / *fall telling which successors are possible; the
 * states `t` (jump taken) and `f` (fall through) are refined in place. */
static int check_cond(struct venv *e, u32 pc, const struct bpf_insn *in, struct vstate *t, struct vstate *f,
                      bool *taken, bool *fall)
{
    u8 op = BPF_OP(in->code);
    bool use_reg = BPF_SRC(in->code) == BPF_X;
    struct reg *d = &f->r[in->dst_reg];
    struct reg src;

    *taken = *fall = true;
    if (d->type == T_NONE)
        REJECT(e, pc, "R%d is read before it was written", in->dst_reg);
    if (use_reg) {
        src = f->r[in->src_reg];
        if (src.type == T_NONE)
            REJECT(e, pc, "R%d is read before it was written", in->src_reg);
    } else {
        set_known(&src, (u64)(s64)in->imm);
    }

    /* if (lookup_result == NULL) / != NULL */
    if (d->type == T_MAP_VALUE_OR_NULL && !use_reg && in->imm == 0 && (op == BPF_JEQ || op == BPF_JNE)) {
        u32 id = d->id;
        mark_null_checked(t, id, op == BPF_JEQ);
        mark_null_checked(f, id, op != BPF_JEQ);
        return 0;
    }

    /* if (pkt + N > data_end) ... : the branch on which it is NOT beyond the
     * end has N readable bytes. */
    bool d_pkt = d->type == T_PKT && src.type == T_PKT_END;
    bool s_pkt = d->type == T_PKT_END && src.type == T_PKT;
    if ((d_pkt || s_pkt) && (op == BPF_JGT || op == BPF_JGE)) {
        const struct reg *p = d_pkt ? d : &src;
        if (p->off < 0)
            REJECT(e, pc, "packet pointer with a negative offset in a bounds check");
        /* pkt >  end: fall through means pkt <= end.  pkt >= end: fall means pkt < end.
         * end >  pkt: taken means pkt <  end.         end >= pkt: taken means pkt <= end. */
        mark_pkt_range(d_pkt ? f : t, p->id, (u32)p->off);
        return 0;
    }

    if (is_pointer(d) || is_pointer(&src))
        REJECT(e, pc, "comparing %s with %s is not allowed", type_name(d->type), type_name(src.type));

    if (d->known && src.known) {            /* decided at verification time */
        bool yes = eval_cond(op, d->val, src.val);
        *taken = yes;
        *fall = !yes;
        return 0;
    }

    /* Learn what the comparison says about an unknown number. */
    if (src.known && !d->known) {
        struct reg *dt = &t->r[in->dst_reg], *df = &f->r[in->dst_reg];
        u64 k = src.val;
        switch (op) {
        case BPF_JEQ:
            set_known(dt, k);
            break;
        case BPF_JNE:
            set_known(df, k);
            break;
        case BPF_JGT:                       /* fall through: d <= k */
            if (k < df->umax)
                df->umax = k;
            break;
        case BPF_JGE:                       /* fall through: d < k */
            if (k == 0)
                *fall = false;
            else if (k - 1 < df->umax)
                df->umax = k - 1;
            break;
        }
    }
    return 0;
}

/* ---- pass 2: walk every path ------------------------------------------------ */

static int do_check(struct venv *e)
{
    const struct bpf_insn *insns = e->prog->insns;
    u32 n = e->prog->len;
    struct vstate *s = &e->cur;
    u32 pc = 0;
    int err;

    memset(s, 0, sizeof *s);
    s->r[BPF_REG_1].type = T_CTX;
    s->r[BPF_REG_FP].type = T_STACK;

    for (;;) {
        if (pc >= n)
            REJECT(e, n - 1, "execution runs off the end of the program");
        if (++e->steps > MAX_STEPS)
            REJECT(e, pc, "the program has too many paths to check (%u instructions examined)", e->steps);

        if (e->flags[pc] & F_PRUNE) {
            s16 si = e->saved_at[pc];
            if (si >= 0 && state_covers(&e->saved[si], s))
                goto next_path;             /* already proven from a weaker state */
            if (si < 0 && e->nsaved < MAX_SAVED)
                si = e->saved_at[pc] = (s16)e->nsaved++;
            if (si >= 0)
                e->saved[si] = *s;
        }

        const struct bpf_insn *in = &insns[pc];
        switch (BPF_CLASS(in->code)) {
        case BPF_ALU:
        case BPF_ALU64:
            err = check_alu(e, pc, s, in);
            if (err)
                return err;
            pc++;
            break;

        case BPF_LDX:
            if (s->r[in->src_reg].type == T_NONE)
                REJECT(e, pc, "R%d is read before it was written", in->src_reg);
            err = check_load(e, pc, s, in);
            if (err)
                return err;
            pc++;
            break;

        case BPF_STX:
            if (s->r[in->src_reg].type == T_NONE)
                REJECT(e, pc, "R%d is read before it was written", in->src_reg);
            err = check_store(e, pc, s, in, &s->r[in->src_reg]);
            if (err)
                return err;
            pc++;
            break;

        case BPF_ST:
            err = check_store(e, pc, s, in, NULL);
            if (err)
                return err;
            pc++;
            break;

        case BPF_LD:                        /* 64-bit immediate, two slots */
            if (in->dst_reg == BPF_REG_FP)
                REJECT(e, pc, "the frame pointer is read-only");
            if (in->src_reg == BPF_PSEUDO_MAP) {
                if (in->imm < 0 || (u32)in->imm >= e->prog->nmaps || insns[pc + 1].imm != 0)
                    REJECT(e, pc, "map index %d, but the program was loaded with %u map(s)", in->imm,
                           e->prog->nmaps);
                memset(&s->r[in->dst_reg], 0, sizeof s->r[0]);
                s->r[in->dst_reg].type = T_MAP;
                s->r[in->dst_reg].map = (u16)in->imm;
            } else if (in->src_reg == 0) {
                set_known(&s->r[in->dst_reg], (u32)in->imm | (u64)(u32)insns[pc + 1].imm << 32);
            } else {
                REJECT(e, pc, "unknown kind of 64-bit immediate");
            }
            pc += 2;
            break;

        case BPF_JMP: {
            u8 op = BPF_OP(in->code);
            if (op == BPF_CALL) {
                err = check_call(e, pc, s, in);
                if (err)
                    return err;
                pc++;
                break;
            }
            if (op == BPF_EXIT) {
                if (s->r[BPF_REG_0].type != T_SCALAR)
                    REJECT(e, pc, "R0 must hold the verdict when the program exits, but it is %s",
                           type_name(s->r[BPF_REG_0].type));
                goto next_path;
            }
            if (op == BPF_JA) {
                pc = (u32)((s64)pc + 1 + in->off);
                break;
            }
            if (e->npending == MAX_PENDING)
                REJECT(e, pc, "branches nest too deeply to check");
            struct pending *p = &e->pending[e->npending];
            bool taken, fall;
            p->st = *s;
            p->pc = (u32)((s64)pc + 1 + in->off);
            err = check_cond(e, pc, in, &p->st, s, &taken, &fall);
            if (err)
                return err;
            if (taken && fall) {
                e->npending++;              /* come back for the taken branch later */
                pc++;
            } else if (taken) {
                *s = p->st;
                pc = p->pc;
            } else {
                pc++;
            }
            break;
        }
        }
        continue;

next_path:
        if (e->npending == 0)
            return 0;                       /* every path checked */
        e->npending--;
        *s = e->pending[e->npending].st;
        pc = e->pending[e->npending].pc;
    }
}

int bpf_verify(const struct bpf_prog *prog, char *log, u32 log_size)
{
    struct venv *e;
    u32 n = prog->len;
    int err = -E_NOMEM;

    if (log && log_size)
        log[0] = 0;
    if (n == 0 || n > BPF_MAXINSNS)
        return -E_INVAL;

    u64 env_pages = ALIGN_UP(sizeof *e, PAGE_SIZE) / PAGE_SIZE;
    u64 pend_pages = ALIGN_UP(sizeof(struct pending) * MAX_PENDING, PAGE_SIZE) / PAGE_SIZE;
    u64 save_pages = ALIGN_UP(sizeof(struct vstate) * MAX_SAVED, PAGE_SIZE) / PAGE_SIZE;
    u64 meta_pages = ALIGN_UP((u64)n * 3, PAGE_SIZE) / PAGE_SIZE;
    e = kmalloc_pages(env_pages);
    if (!e)
        return -E_NOMEM;
    e->prog = prog;
    e->log = log;
    e->log_size = log_size;
    e->pending = kmalloc_pages(pend_pages);
    e->saved = kmalloc_pages(save_pages);
    u8 *meta = kmalloc_pages(meta_pages);
    if (!e->pending || !e->saved || !meta)
        goto out;
    e->flags = meta;
    e->saved_at = (s16 *)(meta + ALIGN_UP(n, 2));
    for (u32 i = 0; i < n; i++)
        e->saved_at[i] = -1;

    err = check_shape(e);
    if (!err)
        err = do_check(e);
    if (!err)
        vlog(e, "verified: %u instructions, %u examined along all paths\n", n, e->steps);
out:
    kfree_pages(meta, meta_pages);
    kfree_pages(e->saved, save_pages);
    kfree_pages(e->pending, pend_pages);
    kfree_pages(e, env_pages);
    return err;
}
