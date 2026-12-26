/*
 * Rime OS :: eBPF programs: loading, helpers, the interpreter, self-tests.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"
#include "sched.h"
#include "net.h"
#include "kbpf.h"

/* ---- helpers --------------------------------------------------------------
 * Called from programs with the System V convention, which is also how the
 * JIT lays out eBPF's R1-R5. The verifier has already checked every pointer.
 */
static u64 h_map_lookup(u64 map, u64 key, u64 r3, u64 r4, u64 r5)
{
    return (u64)bpf_map_lookup((struct bpf_map *)map, (const void *)key);
}

static u64 h_map_update(u64 map, u64 key, u64 value, u64 flags, u64 r5)
{
    return (u64)(s64)bpf_map_update((struct bpf_map *)map, (const void *)key, (const void *)value);
}

static u64 h_map_delete(u64 map, u64 key, u64 r3, u64 r4, u64 r5)
{
    return (u64)(s64)bpf_map_delete((struct bpf_map *)map, (const void *)key);
}

static u64 h_ktime(u64 r1, u64 r2, u64 r3, u64 r4, u64 r5)
{
    return ktime_ns();
}

static u64 h_get_cpu(u64 r1, u64 r2, u64 r3, u64 r4, u64 r5)
{
    return this_cpu()->id;
}

static u64 h_trace(u64 a, u64 b, u64 r3, u64 r4, u64 r5)
{
    static u64 quota_start;
    static u32 quota;
    u64 now = ktime_ns();                   /* at most 20 lines a second, whoever asks */
    if (now - quota_start > 1000000000ull) {
        quota_start = now;
        quota = 0;
    }
    if (atomic_fetch_add(&quota, 1) < 20)
        klog("bpf: trace %llu %llu (0x%llx 0x%llx) on core %u\n", a, b, a, b, this_cpu()->id);
    return 0;
}

const bpf_helper_fn bpf_helpers[BPF_FN_MAX] = {
    [BPF_FN_map_lookup_elem] = h_map_lookup,
    [BPF_FN_map_update_elem] = h_map_update,
    [BPF_FN_map_delete_elem] = h_map_delete,
    [BPF_FN_ktime_get_ns]    = h_ktime,
    [BPF_FN_get_cpu]         = h_get_cpu,
    [BPF_FN_trace]           = h_trace,
};

/* ---- interpreter ----------------------------------------------------------
 * The reference semantics. The JIT is tested against it instruction class by
 * instruction class at every boot, and it takes over if the JIT ever fails.
 */
u64 bpf_interp_run(const struct bpf_prog *prog, void *ctx)
{
    u64 reg[BPF_REG_MAX] = { 0 };
    u8 stack[BPF_STACK_SIZE];
    const struct bpf_insn *insns = prog->insns;

    reg[BPF_REG_1] = (u64)ctx;
    reg[BPF_REG_FP] = (u64)(stack + sizeof stack);

    for (u32 pc = 0;; pc++) {
        const struct bpf_insn *in = &insns[pc];
        u8 cls = BPF_CLASS(in->code), op = BPF_OP(in->code);
        u64 *dst = &reg[in->dst_reg];
        u64 src = BPF_SRC(in->code) == BPF_X ? reg[in->src_reg] : (u64)(s64)in->imm;

        switch (cls) {
        case BPF_ALU64:
            switch (op) {
            case BPF_ADD:  *dst += src; break;
            case BPF_SUB:  *dst -= src; break;
            case BPF_MUL:  *dst *= src; break;
            case BPF_DIV:  if (!src) return 0; *dst /= src; break;
            case BPF_MOD:  if (!src) return 0; *dst %= src; break;
            case BPF_OR:   *dst |= src; break;
            case BPF_AND:  *dst &= src; break;
            case BPF_XOR:  *dst ^= src; break;
            case BPF_LSH:  *dst <<= src & 63; break;
            case BPF_RSH:  *dst >>= src & 63; break;
            case BPF_ARSH: *dst = (u64)((s64)*dst >> (src & 63)); break;
            case BPF_NEG:  *dst = 0 - *dst; break;
            case BPF_MOV:  *dst = src; break;
            }
            break;

        case BPF_ALU: {
            u32 d = (u32)*dst, s = (u32)src;
            switch (op) {
            case BPF_ADD:  d += s; break;
            case BPF_SUB:  d -= s; break;
            case BPF_MUL:  d *= s; break;
            case BPF_DIV:  if (!s) return 0; d /= s; break;
            case BPF_MOD:  if (!s) return 0; d %= s; break;
            case BPF_OR:   d |= s; break;
            case BPF_AND:  d &= s; break;
            case BPF_XOR:  d ^= s; break;
            case BPF_LSH:  d <<= s & 31; break;
            case BPF_RSH:  d >>= s & 31; break;
            case BPF_ARSH: d = (u32)((s32)d >> (s & 31)); break;
            case BPF_NEG:  d = 0 - d; break;
            case BPF_MOV:  d = s; break;
            case BPF_END:
                if (BPF_SRC(in->code) == BPF_TO_BE)
                    *dst = in->imm == 16 ? bswap16((u16)*dst) : in->imm == 32 ? bswap32((u32)*dst)
                                                                               : bswap64(*dst);
                else
                    *dst = in->imm == 16 ? (u16)*dst : in->imm == 32 ? (u32)*dst : *dst;
                continue;
            }
            *dst = d;
            break;
        }

        case BPF_LDX: {
            const u8 *p = (const u8 *)(reg[in->src_reg] + (s64)in->off);
            switch (BPF_SIZE(in->code)) {
            case BPF_B:  *dst = *p; break;
            case BPF_H:  { u16 v; memcpy(&v, p, 2); *dst = v; break; }
            case BPF_W:  { u32 v; memcpy(&v, p, 4); *dst = v; break; }
            default:     { u64 v; memcpy(&v, p, 8); *dst = v; break; }
            }
            break;
        }

        case BPF_STX:
        case BPF_ST: {
            u8 *p = (u8 *)(*dst + (s64)in->off);
            u64 v = cls == BPF_STX ? reg[in->src_reg] : (u64)(s64)in->imm;
            switch (BPF_SIZE(in->code)) {
            case BPF_B:  *p = (u8)v; break;
            case BPF_H:  { u16 t = (u16)v; memcpy(p, &t, 2); break; }
            case BPF_W:  { u32 t = (u32)v; memcpy(p, &t, 4); break; }
            default:     memcpy(p, &v, 8); break;
            }
            break;
        }

        case BPF_LD:                        /* 64-bit immediate */
            if (in->src_reg == BPF_PSEUDO_MAP)
                *dst = (u64)prog->maps[in->imm];
            else
                *dst = (u32)in->imm | (u64)(u32)insns[pc + 1].imm << 32;
            pc++;
            break;

        case BPF_JMP: {
            bool take;
            switch (op) {
            case BPF_CALL:
                reg[0] = bpf_helpers[in->imm](reg[1], reg[2], reg[3], reg[4], reg[5]);
                continue;
            case BPF_EXIT:
                return reg[0];
            case BPF_JA:   take = true; break;
            case BPF_JEQ:  take = *dst == src; break;
            case BPF_JNE:  take = *dst != src; break;
            case BPF_JGT:  take = *dst > src; break;
            case BPF_JGE:  take = *dst >= src; break;
            case BPF_JSGT: take = (s64)*dst > (s64)src; break;
            case BPF_JSGE: take = (s64)*dst >= (s64)src; break;
            default:       take = (*dst & src) != 0; break;     /* JSET */
            }
            if (take)
                pc = (u32)((s64)pc + in->off);
            break;
        }
        }
    }
}

/* ---- program objects -------------------------------------------------------- */

static void prog_destroy(struct kobj *o)
{
    struct bpf_prog *prog = container_of(o, struct bpf_prog, obj);
    for (u32 i = 0; i < prog->nmaps; i++)
        kobj_put(&prog->maps[i]->obj);
    /* Nothing can be running the program: the last reference is dropped
     * only after every core has passed a point where it could not have been
     * inside it. Remove the executable alias first, then free the pages. */
    if (prog->jit)
        vmm_unmap_exec((void *)prog->jit, prog->jit_pages);
    kfree_pages(prog->jit_image, prog->jit_pages);
    kfree_pages(prog->insns, ALIGN_UP((u64)prog->len * sizeof(struct bpf_insn), PAGE_SIZE) / PAGE_SIZE);
    kfree(prog);
}

int bpf_prog_load(const struct bpf_insn *insns, u32 len, struct bpf_map **maps, u32 nmaps,
                  const char *name, char *log, u32 log_size, struct bpf_prog **out)
{
    if (len == 0 || len > BPF_MAXINSNS || nmaps > BPF_MAX_MAPS)
        return -E_INVAL;
    struct bpf_prog *prog = kzalloc(sizeof *prog);
    if (!prog)
        return -E_NOMEM;
    kobj_init(&prog->obj, CAP_T_BPF_PROG, prog_destroy);
    strlcpy(prog->name, name ? name : "prog", sizeof prog->name);
    prog->insns = kmalloc_pages(ALIGN_UP((u64)len * sizeof(struct bpf_insn), PAGE_SIZE) / PAGE_SIZE);
    if (!prog->insns) {
        kfree(prog);
        return -E_NOMEM;
    }
    memcpy(prog->insns, insns, (u64)len * sizeof(struct bpf_insn));
    prog->len = len;
    for (u32 i = 0; i < nmaps; i++) {
        prog->maps[i] = maps[i];
        kobj_get(&maps[i]->obj);
    }
    prog->nmaps = nmaps;

    int err = bpf_verify(prog, log, log_size);
    if (err) {
        kobj_put(&prog->obj);
        return err;
    }
    if (bpf_jit_compile(prog) != 0)
        klog("bpf: %s: JIT failed, running interpreted\n", prog->name);
    *out = prog;
    return 0;
}

int bpf_prog_load_user(struct proc *p, const struct rime_bpf_load *req, struct bpf_prog **out)
{
    struct bpf_map *maps[BPF_MAX_MAPS];
    cap_t caps[BPF_MAX_MAPS];
    char name[16];
    int err;

    if (req->insn_cnt == 0 || req->insn_cnt > BPF_MAXINSNS || req->map_cnt > BPF_MAX_MAPS)
        return -E_INVAL;
    if (req->map_cnt && copy_from_user(p, caps, req->maps, req->map_cnt * sizeof(cap_t)))
        return -E_FAULT;
    for (u32 i = 0; i < req->map_cnt; i++) {
        maps[i] = cap_get(&p->cs, caps[i], CAP_T_BPF_MAP, CAP_R_READ | CAP_R_WRITE, &err);
        if (!maps[i])
            return err;
    }
    u64 ipages = ALIGN_UP((u64)req->insn_cnt * sizeof(struct bpf_insn), PAGE_SIZE) / PAGE_SIZE;
    struct bpf_insn *insns = kmalloc_pages(ipages);
    char *log = kmalloc_pages(1);
    if (!insns || !log) {
        err = -E_NOMEM;
        goto out;
    }
    if (copy_from_user(p, insns, req->insns, (u64)req->insn_cnt * sizeof(struct bpf_insn))) {
        err = -E_FAULT;
        goto out;
    }
    memcpy(name, req->name, sizeof name);
    name[sizeof name - 1] = 0;
    err = bpf_prog_load(insns, req->insn_cnt, maps, req->map_cnt, name, log, PAGE_SIZE, out);
    if (req->log && req->log_size) {
        u32 n = (u32)strlen(log) + 1;
        if (n > req->log_size) {
            n = req->log_size;
            log[n - 1] = 0;
        }
        copy_to_user(p, req->log, log, n);  /* the explanation is best-effort */
    }
out:
    kfree_pages(log, 1);
    kfree_pages(insns, ipages);
    return err;
}

/* ---- self-tests -------------------------------------------------------------
 * Run at every boot. Each case is a small program together with what must
 * happen to it: either the verifier refuses it, or the interpreter and the
 * JIT both return a given value for a fixed test frame.
 */
#define REJECTED 0xDEAD0000DEADull

struct selftest {
    const char *name;
    u64 expect;                             /* a return value, or REJECTED */
    u32 len;
    struct bpf_insn insns[28];
};

#define R0 BPF_REG_0
#define R1 BPF_REG_1
#define R2 BPF_REG_2
#define R3 BPF_REG_3
#define R4 BPF_REG_4
#define R5 BPF_REG_5
#define R6 BPF_REG_6
#define R7 BPF_REG_7
#define R8 BPF_REG_8
#define R9 BPF_REG_9
#define FP BPF_REG_FP
#define T(name_, expect_, ...) \
    { name_, expect_, sizeof((struct bpf_insn[]){ __VA_ARGS__ }) / sizeof(struct bpf_insn), { __VA_ARGS__ } }

/* The test frame is 64 bytes: byte i holds the value i. */
static const struct selftest selftests[] = {
    T("return constant", 7,
      BPF_MOV64_IMM(R0, 7), BPF_EXIT_INSN()),
    T("64-bit arithmetic", (10 + 5) * 3 - 4,
      BPF_MOV64_IMM(R0, 10), BPF_ALU64_IMM(BPF_ADD, R0, 5), BPF_MOV64_IMM(R2, 3),
      BPF_ALU64_REG(BPF_MUL, R0, R2), BPF_ALU64_IMM(BPF_SUB, R0, 4), BPF_EXIT_INSN()),
    T("32-bit wrap and zero extension", 0xFFFFFFFFull,
      BPF_MOV64_IMM(R0, 0), BPF_ALU32_IMM(BPF_SUB, R0, 1), BPF_EXIT_INSN()),
    T("sign-extended immediate", 0xFFFFFFFFFFFFFFFEull,
      BPF_MOV64_IMM(R0, -2), BPF_EXIT_INSN()),
    T("64-bit immediate", 0x1122334455667788ull,
      BPF_LD_IMM64(R0, 0x1122334455667788ull), BPF_EXIT_INSN()),
    T("divide and modulo", (1000 / 7) * 100 + 1000 % 7,
      BPF_MOV64_IMM(R0, 1000), BPF_MOV64_IMM(R3, 7), BPF_MOV64_REG(R6, R0),
      BPF_ALU64_REG(BPF_DIV, R0, R3), BPF_ALU64_REG(BPF_MOD, R6, R3), BPF_ALU64_IMM(BPF_MUL, R0, 100),
      BPF_ALU64_REG(BPF_ADD, R0, R6), BPF_EXIT_INSN()),
    T("divide rdx by rax", 200 / 8,
      BPF_MOV64_IMM(R3, 200), BPF_MOV64_IMM(R0, 8), BPF_ALU64_REG(BPF_DIV, R3, R0),
      BPF_MOV64_REG(R0, R3), BPF_EXIT_INSN()),
    T("division by zero ends the program", 0,
      BPF_MOV64_IMM(R0, 5), BPF_LDX_MEM(BPF_W, R2, R1, 20),         /* ctx->queue == 0 */
      BPF_ALU64_REG(BPF_DIV, R0, R2), BPF_MOV64_IMM(R0, 9), BPF_EXIT_INSN()),
    T("shifts by register, count in rcx", ((0x10ull << 4) >> 2) + (0xF0 >> 4),
      BPF_MOV64_IMM(R0, 0x10), BPF_MOV64_IMM(R4, 4), BPF_ALU64_REG(BPF_LSH, R0, R4),
      BPF_MOV64_IMM(R2, 2), BPF_ALU64_REG(BPF_RSH, R0, R2), BPF_MOV64_IMM(R4, 0xF0),
      BPF_MOV64_IMM(R3, 4), BPF_ALU64_REG(BPF_RSH, R4, R3), BPF_ALU64_REG(BPF_ADD, R0, R4),
      BPF_EXIT_INSN()),
    T("arithmetic shift keeps the sign", 0xFFFFFFFFFFFFFFF8ull,
      BPF_MOV64_IMM(R0, -64), BPF_ALU64_IMM(BPF_ARSH, R0, 3), BPF_EXIT_INSN()),
    T("byte swap", 0x1234 + 0x3412,
      BPF_MOV64_IMM(R0, 0x1234), BPF_MOV64_IMM(R6, 0x1234), BPF_ENDIAN(BPF_TO_BE, R6, 16),
      BPF_ALU64_REG(BPF_ADD, R0, R6), BPF_EXIT_INSN()),
    T("stack store and load, all widths", 0x11 + 0x2222 + 0x33333333 + 0x44,
      BPF_ST_MEM(BPF_B, FP, -1, 0x11), BPF_ST_MEM(BPF_H, FP, -4, 0x2222),
      BPF_ST_MEM(BPF_W, FP, -8, 0x33333333), BPF_ST_MEM(BPF_DW, FP, -16, 0x44),
      BPF_LDX_MEM(BPF_B, R0, FP, -1), BPF_LDX_MEM(BPF_H, R2, FP, -4), BPF_ALU64_REG(BPF_ADD, R0, R2),
      BPF_LDX_MEM(BPF_W, R2, FP, -8), BPF_ALU64_REG(BPF_ADD, R0, R2), BPF_LDX_MEM(BPF_DW, R2, FP, -16),
      BPF_ALU64_REG(BPF_ADD, R0, R2), BPF_EXIT_INSN()),
    T("byte store from rsi, rdi", 0xAB + 0xCD,
      BPF_MOV64_IMM(R2, 0x1AB), BPF_MOV64_IMM(R1, 0x2CD), BPF_STX_MEM(BPF_B, FP, R2, -1),
      BPF_STX_MEM(BPF_B, FP, R1, -2), BPF_LDX_MEM(BPF_B, R0, FP, -1), BPF_LDX_MEM(BPF_B, R6, FP, -2),
      BPF_ALU64_REG(BPF_ADD, R0, R6), BPF_EXIT_INSN()),
    T("signed and unsigned compares", 1 + 2 + 4,
      BPF_MOV64_IMM(R0, 0), BPF_MOV64_IMM(R2, -1),
      BPF_JMP_IMM(BPF_JGT, R2, 5, 1), BPF_JMP_A(1), BPF_ALU64_IMM(BPF_ADD, R0, 1),      /* unsigned: huge > 5 */
      BPF_JMP_IMM(BPF_JSGT, R2, 5, 1), BPF_ALU64_IMM(BPF_ADD, R0, 2),                   /* signed: -1 < 5 */
      BPF_JMP_IMM(BPF_JSET, R2, 8, 1), BPF_JMP_A(1), BPF_ALU64_IMM(BPF_ADD, R0, 4),
      BPF_EXIT_INSN()),
    T("packet read after bounds check", 13 * 256 + 12,                  /* bytes 12, 13 as big endian */
      BPF_LDX_MEM(BPF_DW, R2, R1, 0), BPF_LDX_MEM(BPF_DW, R3, R1, 8), BPF_MOV64_REG(R4, R2),
      BPF_ALU64_IMM(BPF_ADD, R4, 14), BPF_JMP_REG(BPF_JGT, R4, R3, 2),
      BPF_LDX_MEM(BPF_H, R0, R2, 12), BPF_EXIT_INSN(),
      BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("packet read at a variable offset", 23,
      BPF_LDX_MEM(BPF_DW, R2, R1, 0), BPF_LDX_MEM(BPF_DW, R3, R1, 8), BPF_MOV64_REG(R4, R2),
      BPF_ALU64_IMM(BPF_ADD, R4, 4), BPF_JMP_REG(BPF_JGT, R4, R3, 8),
      BPF_LDX_MEM(BPF_B, R5, R2, 3), BPF_ALU64_IMM(BPF_AND, R5, 0x0F),  /* byte 3 = 3 */
      BPF_ALU64_REG(BPF_ADD, R2, R5), BPF_MOV64_REG(R4, R2), BPF_ALU64_IMM(BPF_ADD, R4, 21),
      BPF_JMP_REG(BPF_JGT, R4, R3, 2), BPF_LDX_MEM(BPF_B, R0, R2, 20), BPF_EXIT_INSN(),
      BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("context fields", 64,
      BPF_LDX_MEM(BPF_W, R0, R1, 16), BPF_EXIT_INSN()),
    T("pointer saved to the stack and restored", 5,
      BPF_LDX_MEM(BPF_DW, R2, R1, 0), BPF_LDX_MEM(BPF_DW, R3, R1, 8), BPF_STX_MEM(BPF_DW, FP, R2, -8),
      BPF_MOV64_REG(R4, R2), BPF_ALU64_IMM(BPF_ADD, R4, 8), BPF_JMP_REG(BPF_JGT, R4, R3, 3),
      BPF_LDX_MEM(BPF_DW, R6, FP, -8), BPF_LDX_MEM(BPF_B, R0, R6, 5), BPF_EXIT_INSN(),
      BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("helper call", 0,
      BPF_CALL_HELPER(BPF_FN_get_cpu), BPF_ALU64_IMM(BPF_AND, R0, 0), BPF_EXIT_INSN()),
    T("callee-saved registers survive a call", 6 + 7 + 8 + 9,
      BPF_MOV64_IMM(R6, 6), BPF_MOV64_IMM(R7, 7), BPF_MOV64_IMM(R8, 8), BPF_MOV64_IMM(R9, 9),
      BPF_CALL_HELPER(BPF_FN_ktime_get_ns), BPF_MOV64_REG(R0, R6), BPF_ALU64_REG(BPF_ADD, R0, R7),
      BPF_ALU64_REG(BPF_ADD, R0, R8), BPF_ALU64_REG(BPF_ADD, R0, R9), BPF_EXIT_INSN()),

    /* ---- programs the verifier must refuse ---- */
    T("reject: uninitialised register", REJECTED,
      BPF_MOV64_REG(R0, R3), BPF_EXIT_INSN()),
    T("reject: no verdict in R0", REJECTED,
      BPF_EXIT_INSN()),
    T("reject: loop", REJECTED,
      BPF_MOV64_IMM(R0, 0), BPF_ALU64_IMM(BPF_ADD, R0, 1), BPF_JMP_IMM(BPF_JNE, R0, 10, -2),
      BPF_EXIT_INSN()),
    T("reject: unreachable code", REJECTED,
      BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN(), BPF_MOV64_IMM(R0, 1), BPF_EXIT_INSN()),
    T("reject: falls off the end", REJECTED,
      BPF_MOV64_IMM(R0, 0)),
    T("reject: stack out of bounds", REJECTED,
      BPF_ST_MEM(BPF_DW, FP, -520, 0), BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("reject: read of uninitialised stack", REJECTED,
      BPF_LDX_MEM(BPF_DW, R0, FP, -8), BPF_EXIT_INSN()),
    T("reject: packet read without bounds check", REJECTED,
      BPF_LDX_MEM(BPF_DW, R2, R1, 0), BPF_LDX_MEM(BPF_B, R0, R2, 0), BPF_EXIT_INSN()),
    T("reject: packet read beyond the checked range", REJECTED,
      BPF_LDX_MEM(BPF_DW, R2, R1, 0), BPF_LDX_MEM(BPF_DW, R3, R1, 8), BPF_MOV64_REG(R4, R2),
      BPF_ALU64_IMM(BPF_ADD, R4, 14), BPF_JMP_REG(BPF_JGT, R4, R3, 2),
      BPF_LDX_MEM(BPF_W, R0, R2, 12), BPF_EXIT_INSN(),
      BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("reject: unbounded variable packet offset", REJECTED,
      BPF_LDX_MEM(BPF_DW, R2, R1, 0), BPF_LDX_MEM(BPF_W, R5, R1, 16), BPF_ALU64_REG(BPF_ADD, R2, R5),
      BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("reject: write to the context", REJECTED,
      BPF_ST_MEM(BPF_W, R1, 16, 0), BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("reject: returning a pointer", REJECTED,
      BPF_MOV64_REG(R0, FP), BPF_EXIT_INSN()),
    T("reject: pointer written into the packet", REJECTED,
      BPF_LDX_MEM(BPF_DW, R2, R1, 0), BPF_LDX_MEM(BPF_DW, R3, R1, 8), BPF_MOV64_REG(R4, R2),
      BPF_ALU64_IMM(BPF_ADD, R4, 8), BPF_JMP_REG(BPF_JGT, R4, R3, 1),
      BPF_STX_MEM(BPF_DW, R2, FP, 0), BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("reject: constant division by zero", REJECTED,
      BPF_MOV64_IMM(R0, 1), BPF_ALU64_IMM(BPF_DIV, R0, 0), BPF_EXIT_INSN()),
    T("reject: unknown helper", REJECTED,
      BPF_CALL_HELPER(7), BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("reject: arithmetic on the context pointer", REJECTED,
      BPF_ALU64_IMM(BPF_ADD, R1, 8), BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("reject: jump out of the program", REJECTED,
      BPF_MOV64_IMM(R0, 0), BPF_JMP_A(5), BPF_EXIT_INSN()),
    T("reject: writing the frame pointer", REJECTED,
      BPF_MOV64_IMM(FP, 0), BPF_MOV64_IMM(R0, 0), BPF_EXIT_INSN()),
    T("reject: partial read of a saved pointer", REJECTED,
      BPF_STX_MEM(BPF_DW, FP, R1, -8), BPF_LDX_MEM(BPF_W, R0, FP, -8), BPF_EXIT_INSN()),
};

/* Map behaviour needs maps, so these are written out rather than tabulated. */
static bool selftest_maps(char *log)
{
    struct rime_bpf_map_attr aattr = { RIME_BPF_MAP_ARRAY, 4, 8, 4 };
    struct rime_bpf_map_attr hattr = { RIME_BPF_MAP_HASH, 8, 16, 16 };
    struct bpf_map *maps[2] = { NULL, NULL };
    struct bpf_prog *prog = NULL;
    bool ok = false;
    u8 frame[64];
    struct rime_pkt_ctx ctx = { (u64)frame, (u64)frame + sizeof frame, sizeof frame, 0, 0, 0 };

    for (u32 i = 0; i < sizeof frame; i++)
        frame[i] = (u8)i;
    if (bpf_map_create(&aattr, &maps[0]) || bpf_map_create(&hattr, &maps[1]))
        goto out;

    /* array[2] += 5 each run; hash[frame bytes 0..7] = { count, len }; returns array[2] */
    const struct bpf_insn good[] = {
        BPF_MOV64_REG(R6, R1),
        BPF_ST_MEM(BPF_W, FP, -4, 2),
        BPF_LD_MAP(R1, 0),
        BPF_MOV64_REG(R2, FP),
        BPF_ALU64_IMM(BPF_ADD, R2, -4),
        BPF_CALL_HELPER(BPF_FN_map_lookup_elem),
        BPF_JMP_IMM(BPF_JNE, R0, 0, 2),
        BPF_MOV64_IMM(R0, 0),
        BPF_EXIT_INSN(),
        BPF_LDX_MEM(BPF_DW, R7, R0, 0),
        BPF_ALU64_IMM(BPF_ADD, R7, 5),
        BPF_STX_MEM(BPF_DW, R0, R7, 0),
        /* key = first 8 packet bytes, copied to the stack */
        BPF_LDX_MEM(BPF_DW, R2, R6, 0),
        BPF_LDX_MEM(BPF_DW, R3, R6, 8),
        BPF_MOV64_REG(R4, R2),
        BPF_ALU64_IMM(BPF_ADD, R4, 8),
        BPF_JMP_REG(BPF_JGT, R4, R3, 13),
        BPF_LDX_MEM(BPF_DW, R4, R2, 0),
        BPF_STX_MEM(BPF_DW, FP, R4, -16),
        BPF_STX_MEM(BPF_DW, FP, R7, -32),          /* value = { count, len } */
        BPF_LDX_MEM(BPF_W, R4, R6, 16),
        BPF_STX_MEM(BPF_DW, FP, R4, -24),
        BPF_LD_MAP(R1, 1),
        BPF_MOV64_REG(R2, FP),
        BPF_ALU64_IMM(BPF_ADD, R2, -16),
        BPF_MOV64_REG(R3, FP),
        BPF_ALU64_IMM(BPF_ADD, R3, -32),
        BPF_MOV64_IMM(R4, 0),
        BPF_CALL_HELPER(BPF_FN_map_update_elem),
        BPF_MOV64_REG(R0, R7),
        BPF_EXIT_INSN(),
    };
    if (bpf_prog_load(good, ARRAY_SIZE(good), maps, 2, "selftest-maps", log, 1024, &prog)) {
        klog("bpf: selftest: map program rejected: %s", log);
        goto out;
    }
    u64 a = bpf_interp_run(prog, &ctx);
    u64 b = prog->jit ? prog->jit(&ctx) : 10;
    u64 key;
    memcpy(&key, frame, 8);
    u64 *hv = bpf_map_lookup(maps[1], &key);
    u32 idx = 2;
    u64 *av = bpf_map_lookup(maps[0], &idx);
    ok = a == 5 && b == 10 && av && *av == 10 && hv && hv[0] == 10 && hv[1] == 64;
    if (!ok)
        klog("bpf: selftest: maps: interp %llu jit %llu array %llu hash %llu/%llu\n", a, b, av ? *av : 0,
             hv ? hv[0] : 0, hv ? hv[1] : 0);
    kobj_put(&prog->obj);
    prog = NULL;

    /* Using a lookup result without checking it for NULL must be refused. */
    const struct bpf_insn bad[] = {
        BPF_ST_MEM(BPF_W, FP, -4, 0),
        BPF_LD_MAP(R1, 0),
        BPF_MOV64_REG(R2, FP),
        BPF_ALU64_IMM(BPF_ADD, R2, -4),
        BPF_CALL_HELPER(BPF_FN_map_lookup_elem),
        BPF_LDX_MEM(BPF_DW, R0, R0, 0),
        BPF_EXIT_INSN(),
    };
    if (bpf_prog_load(bad, ARRAY_SIZE(bad), maps, 2, "selftest-null", log, 1024, &prog) != -E_VERIFY) {
        klog("bpf: selftest: unchecked map value was accepted\n");
        ok = false;
        if (prog)
            kobj_put(&prog->obj);
    }
    /* ... and so must reading past the end of the value. */
    const struct bpf_insn bad2[] = {
        BPF_ST_MEM(BPF_W, FP, -4, 0),
        BPF_LD_MAP(R1, 0),
        BPF_MOV64_REG(R2, FP),
        BPF_ALU64_IMM(BPF_ADD, R2, -4),
        BPF_CALL_HELPER(BPF_FN_map_lookup_elem),
        BPF_JMP_IMM(BPF_JEQ, R0, 0, 1),
        BPF_LDX_MEM(BPF_DW, R0, R0, 4),
        BPF_MOV64_IMM(R0, 0),
        BPF_EXIT_INSN(),
    };
    prog = NULL;
    if (bpf_prog_load(bad2, ARRAY_SIZE(bad2), maps, 2, "selftest-oob", log, 1024, &prog) != -E_VERIFY) {
        klog("bpf: selftest: out-of-bounds map value access was accepted\n");
        ok = false;
        if (prog)
            kobj_put(&prog->obj);
    }
out:
    for (int i = 0; i < 2; i++)
        if (maps[i])
            kobj_put(&maps[i]->obj);
    return ok;
}

void bpf_selftest(void)
{
    char *log = kmalloc_pages(1);
    u8 frame[64];
    struct rime_pkt_ctx ctx = { (u64)frame, (u64)frame + sizeof frame, sizeof frame, 0, 0, 0 };
    u32 passed = 0, total = ARRAY_SIZE(selftests) + 1;
    u64 f = irq_save();                     /* programs run with interrupts off; so do the tests */

    if (!log) {
        irq_restore(f);
        return;
    }
    for (u32 i = 0; i < sizeof frame; i++)
        frame[i] = (u8)i;
    for (u32 i = 0; i < ARRAY_SIZE(selftests); i++) {
        const struct selftest *t = &selftests[i];
        struct bpf_prog *prog = NULL;
        int err = bpf_prog_load(t->insns, t->len, NULL, 0, "selftest", log, PAGE_SIZE, &prog);
        if (t->expect == REJECTED) {
            if (err == -E_VERIFY)
                passed++;
            else
                klog("bpf: selftest FAILED: \"%s\" was accepted (error %d)\n", t->name, err);
        } else if (err) {
            klog("bpf: selftest FAILED: \"%s\" was refused: %s", t->name, log);
        } else {
            u64 a = bpf_interp_run(prog, &ctx);
            u64 b = prog->jit ? prog->jit(&ctx) : a;
            if (a == t->expect && b == t->expect)
                passed++;
            else
                klog("bpf: selftest FAILED: \"%s\": expected %llx, interpreter %llx, JIT %llx\n", t->name,
                     t->expect, a, b);
        }
        if (prog)
            kobj_put(&prog->obj);
    }
    if (selftest_maps(log))
        passed++;
    irq_restore(f);
    kfree_pages(log, 1);
    klog("bpf: self-test %u/%u passed (verifier, interpreter and x86-64 JIT)\n", passed, total);
    if (passed != total)
        klog("bpf: WARNING: do not trust packet programs on this build\n");
}

/* ---- the program attached at boot ---------------------------------------------
 * Counts frames by kind into a per-core array and lets everything through.
 * It is here so that the receive path always exercises the whole chain
 * (verifier, JIT, per-core map), and so `net` has something to show.
 */
static struct bpf_map *boot_map;

void bpf_init(void)
{
    struct rime_bpf_map_attr attr = { RIME_BPF_MAP_ARRAY, 4, 8, 4 };
    struct bpf_prog *prog;
    char log[256];

    bpf_selftest();

    /* index 1: IPv4, 2: ARP, 3: anything else (0 stays free for the total) */
    const struct bpf_insn insns[] = {
        BPF_LDX_MEM(BPF_DW, R2, R1, 0),             /* r2 = data */
        BPF_LDX_MEM(BPF_DW, R3, R1, 8),             /* r3 = data_end */
        BPF_MOV64_REG(R4, R2),
        BPF_ALU64_IMM(BPF_ADD, R4, 14),
        BPF_JMP_REG(BPF_JGT, R4, R3, 16),           /* shorter than an Ethernet header: pass */
        BPF_LDX_MEM(BPF_H, R5, R2, 12),             /* EtherType, still in network order */
        BPF_MOV64_IMM(R6, 3),
        BPF_JMP_IMM(BPF_JNE, R5, 0x0008, 1),        /* 0x0800 as the bytes sit in memory */
        BPF_MOV64_IMM(R6, 1),
        BPF_JMP_IMM(BPF_JNE, R5, 0x0608, 1),        /* 0x0806 */
        BPF_MOV64_IMM(R6, 2),
        BPF_STX_MEM(BPF_W, FP, R6, -4),
        BPF_LD_MAP(R1, 0),
        BPF_MOV64_REG(R2, FP),
        BPF_ALU64_IMM(BPF_ADD, R2, -4),
        BPF_CALL_HELPER(BPF_FN_map_lookup_elem),
        BPF_JMP_IMM(BPF_JEQ, R0, 0, 3),
        BPF_LDX_MEM(BPF_DW, R1, R0, 0),
        BPF_ALU64_IMM(BPF_ADD, R1, 1),
        BPF_STX_MEM(BPF_DW, R0, R1, 0),
        BPF_MOV64_IMM(R0, RIME_PKT_PASS),
        BPF_EXIT_INSN(),
    };
    if (bpf_map_create(&attr, &boot_map)) {
        klog("bpf: no memory for the boot map\n");
        return;
    }
    int err = bpf_prog_load(insns, ARRAY_SIZE(insns), &boot_map, 1, "count-ethertype", log, sizeof log, &prog);
    if (err) {
        klog("bpf: boot program refused: %s", log);
        return;
    }
    klog("bpf: boot hook \"%s\": %u instructions -> %u bytes of x86-64\n", prog->name, prog->len,
         prog->jit_bytes);
    net_attach_hook(prog);
    kobj_put(&prog->obj);
}
