/*
 * Rime OS :: eBPF to x86-64.
 *
 * A verified program is translated instruction by instruction into native
 * code. The register assignment makes helper calls free: eBPF's argument
 * registers R1-R5 are exactly the System V argument registers, its return
 * register is RAX, and its callee-saved R6-R9 live in callee-saved x86
 * registers, so a CALL is just "mov rax, address; call rax".
 *
 *     R0  rax     R3  rdx     R6  rbx     R9   r15
 *     R1  rdi     R4  rcx     R7  r13     R10  rbp   (frame pointer)
 *     R2  rsi     R5  r8      R8  r14     scratch: r11
 *
 * Every jump is emitted with a 32-bit displacement, so the size of each
 * translated instruction does not depend on where its target ends up. That
 * lets the translation run exactly twice: once to learn the addresses, once
 * to emit the code.
 *
 * The code is written through the direct map and executed through a second,
 * read+execute mapping of the same pages: no page is ever writable and
 * executable at the same address.
 */
#include "kernel.h"
#include "kbpf.h"
#include "mm.h"

enum { RAX, RCX, RDX, RBX, RSP, RBP, RSI, RDI, R8, R9, R10, R11, R12, R13, R14, R15 };

static const u8 reg_map[BPF_REG_MAX] = {
    [BPF_REG_0] = RAX, [BPF_REG_1] = RDI, [BPF_REG_2] = RSI, [BPF_REG_3] = RDX,
    [BPF_REG_4] = RCX, [BPF_REG_5] = R8,  [BPF_REG_6] = RBX, [BPF_REG_7] = R13,
    [BPF_REG_8] = R14, [BPF_REG_9] = R15, [BPF_REG_10] = RBP,
};
#define AUX R11

struct jit {
    u8 *buf;                /* NULL on the sizing pass */
    u32 len;
    u32 cap;
};

static void e8(struct jit *j, u8 b)
{
    if (j->buf && j->len < j->cap)
        j->buf[j->len] = b;
    j->len++;
}
static void e16(struct jit *j, u16 v) { e8(j, (u8)v); e8(j, (u8)(v >> 8)); }
static void e32(struct jit *j, u32 v) { e16(j, (u16)v); e16(j, (u16)(v >> 16)); }
static void e64(struct jit *j, u64 v) { e32(j, (u32)v); e32(j, (u32)(v >> 32)); }

/* REX prefix for an instruction whose ModRM.reg is `reg` and ModRM.rm (or
 * base register) is `rm`. `force` emits it even when all bits are clear,
 * which is what selects sil/dil/bpl as byte registers. */
static void rex(struct jit *j, bool w, u8 reg, u8 rm, bool force)
{
    u8 b = 0x40 | (w ? 8 : 0) | ((reg >> 3) << 2) | (rm >> 3);
    if (b != 0x40 || force)
        e8(j, b);
}

/* op r/m, reg  with a register operand as r/m */
static void op_rr(struct jit *j, bool w, u8 opcode, u8 rm, u8 reg)
{
    rex(j, w, reg, rm, false);
    e8(j, opcode);
    e8(j, 0xC0 | ((reg & 7) << 3) | (rm & 7));
}

/* op [base + disp32], reg   (none of our base registers needs a SIB byte) */
static void modrm_mem(struct jit *j, u8 reg, u8 base, s32 disp)
{
    e8(j, 0x80 | ((reg & 7) << 3) | (base & 7));
    e32(j, (u32)disp);
}

/* group-1 arithmetic with a 32-bit immediate: 81 /ext id */
static void op_ri(struct jit *j, bool w, u8 ext, u8 rm, s32 imm)
{
    rex(j, w, 0, rm, false);
    e8(j, 0x81);
    e8(j, 0xC0 | (ext << 3) | (rm & 7));
    e32(j, (u32)imm);
}

static void mov_rr(struct jit *j, bool w, u8 dst, u8 src)
{
    op_rr(j, w, 0x89, dst, src);
}

static void mov_ri32(struct jit *j, bool w, u8 dst, s32 imm)
{
    if (w) {                            /* sign-extended into 64 bits */
        rex(j, true, 0, dst, false);
        e8(j, 0xC7);
        e8(j, 0xC0 | (dst & 7));
    } else {                            /* zero-extends: the 32-bit semantics eBPF wants */
        rex(j, false, 0, dst, false);
        e8(j, 0xB8 | (dst & 7));
    }
    e32(j, (u32)imm);
}

static void mov_ri64(struct jit *j, u8 dst, u64 imm)
{
    rex(j, true, 0, dst, false);
    e8(j, 0xB8 | (dst & 7));
    e64(j, imm);
}

static void push(struct jit *j, u8 r)
{
    rex(j, false, 0, r, false);
    e8(j, 0x50 | (r & 7));
}

static void pop(struct jit *j, u8 r)
{
    rex(j, false, 0, r, false);
    e8(j, 0x58 | (r & 7));
}

static void jmp_rel(struct jit *j, u32 target)
{
    e8(j, 0xE9);
    e32(j, target - (j->len + 4));
}

static void jcc_rel(struct jit *j, u8 cc, u32 target)
{
    e8(j, 0x0F);
    e8(j, cc);
    e32(j, target - (j->len + 4));
}

/* dst = dst / src or dst % src, unsigned. x86 wants the dividend in rdx:rax. */
static void emit_divmod(struct jit *j, bool w, bool mod, u8 dst)
{
    push(j, RAX);
    push(j, RDX);
    if (dst != RAX)
        mov_rr(j, w, RAX, dst);         /* rax and rdx still hold their own values here */
    op_rr(j, false, 0x31, RDX, RDX);    /* xor edx, edx */
    rex(j, w, 0, AUX, false);           /* div r11 */
    e8(j, 0xF7);
    e8(j, 0xC0 | (6 << 3) | (AUX & 7));
    mov_rr(j, w, AUX, mod ? RDX : RAX);
    pop(j, RDX);
    pop(j, RAX);
    mov_rr(j, w, dst, AUX);             /* a 32-bit move also clears the upper half */
}

/* dst = dst <op> cl. The count must be in rcx, which may itself be dst or
 * hold a live eBPF register (R4). */
static void emit_shift_reg(struct jit *j, bool w, u8 ext, u8 dst, u8 src)
{
    u8 target = dst;
    if (dst == RCX) {
        mov_rr(j, true, AUX, RCX);
        target = AUX;
    }
    if (src != RCX) {
        push(j, RCX);
        mov_rr(j, true, RCX, src);
    }
    rex(j, w, 0, target, false);
    e8(j, 0xD3);
    e8(j, 0xC0 | (ext << 3) | (target & 7));
    if (src != RCX)
        pop(j, RCX);
    if (dst == RCX)
        mov_rr(j, w, RCX, AUX);
}

static u8 jcc_for(u8 op)
{
    switch (op) {
    case BPF_JEQ:  return 0x84;         /* je  */
    case BPF_JNE:  return 0x85;         /* jne */
    case BPF_JGT:  return 0x87;         /* ja  */
    case BPF_JGE:  return 0x83;         /* jae */
    case BPF_JSGT: return 0x8F;         /* jg  */
    case BPF_JSGE: return 0x8D;         /* jge */
    default:       return 0x85;         /* JSET: jne after test */
    }
}

/* One pass over the program. `addr[i]` is where instruction i starts; on
 * the sizing pass the jump targets are not known yet and are left as zero. */
static void translate(struct jit *j, const struct bpf_prog *prog, u32 *addr, u32 div_zero, u32 epilogue,
                      bool sizing)
{
    const struct bpf_insn *insns = prog->insns;

    /* prologue: frame pointer = top of the 512-byte eBPF stack */
    push(j, RBP);
    mov_rr(j, true, RBP, RSP);
    rex(j, true, 0, RSP, false);
    e8(j, 0x81);
    e8(j, 0xC0 | (5 << 3) | RSP);       /* sub rsp, 512 */
    e32(j, BPF_STACK_SIZE);
    push(j, RBX);
    push(j, R13);
    push(j, R14);
    push(j, R15);

    for (u32 i = 0; i < prog->len; i++) {
        const struct bpf_insn *in = &insns[i];
        u8 cls = BPF_CLASS(in->code), op = BPF_OP(in->code);
        u8 dst = reg_map[in->dst_reg], src = reg_map[in->src_reg];
        bool use_reg = BPF_SRC(in->code) == BPF_X;
        #define TARGET(t) (sizing ? 0 : addr[t])

        if (sizing)
            addr[i] = j->len;

        switch (cls) {
        case BPF_ALU:
        case BPF_ALU64: {
            bool w = cls == BPF_ALU64;
            switch (op) {
            case BPF_ADD:
            case BPF_SUB:
            case BPF_OR:
            case BPF_AND:
            case BPF_XOR: {
                static const u8 rr[] = { [BPF_ADD >> 4] = 0x01, [BPF_SUB >> 4] = 0x29, [BPF_OR >> 4] = 0x09,
                                         [BPF_AND >> 4] = 0x21, [BPF_XOR >> 4] = 0x31 };
                static const u8 ext[] = { [BPF_ADD >> 4] = 0, [BPF_SUB >> 4] = 5, [BPF_OR >> 4] = 1,
                                          [BPF_AND >> 4] = 4, [BPF_XOR >> 4] = 6 };
                if (use_reg)
                    op_rr(j, w, rr[op >> 4], dst, src);
                else
                    op_ri(j, w, ext[op >> 4], dst, in->imm);
                break;
            }
            case BPF_MOV:
                if (use_reg)
                    mov_rr(j, w, dst, src);
                else
                    mov_ri32(j, w, dst, in->imm);
                break;
            case BPF_MUL:
                if (use_reg) {              /* imul dst, src */
                    rex(j, w, dst, src, false);
                    e8(j, 0x0F);
                    e8(j, 0xAF);
                    e8(j, 0xC0 | ((dst & 7) << 3) | (src & 7));
                } else {                    /* imul dst, dst, imm32 */
                    rex(j, w, dst, dst, false);
                    e8(j, 0x69);
                    e8(j, 0xC0 | ((dst & 7) << 3) | (dst & 7));
                    e32(j, (u32)in->imm);
                }
                break;
            case BPF_DIV:
            case BPF_MOD:
                if (use_reg) {
                    mov_rr(j, w, AUX, src);
                    op_rr(j, w, 0x85, AUX, AUX);        /* test r11, r11 */
                    jcc_rel(j, 0x84, div_zero);         /* dividing by zero ends the program */
                } else {
                    mov_ri32(j, w, AUX, in->imm);
                }
                emit_divmod(j, w, op == BPF_MOD, dst);
                break;
            case BPF_LSH:
            case BPF_RSH:
            case BPF_ARSH: {
                u8 ext = op == BPF_LSH ? 4 : op == BPF_RSH ? 5 : 7;
                if (use_reg) {
                    emit_shift_reg(j, w, ext, dst, src);
                } else {
                    rex(j, w, 0, dst, false);
                    e8(j, 0xC1);
                    e8(j, 0xC0 | (ext << 3) | (dst & 7));
                    e8(j, (u8)in->imm);
                }
                break;
            }
            case BPF_NEG:
                rex(j, w, 0, dst, false);
                e8(j, 0xF7);
                e8(j, 0xC0 | (3 << 3) | (dst & 7));
                break;
            case BPF_END:
                if (BPF_SRC(in->code) == BPF_TO_BE) {
                    if (in->imm == 16) {                /* rol r16, 8 */
                        e8(j, 0x66);
                        rex(j, false, 0, dst, false);
                        e8(j, 0xC1);
                        e8(j, 0xC0 | (dst & 7));
                        e8(j, 8);
                    } else {                            /* bswap r32 / r64 */
                        rex(j, in->imm == 64, 0, dst, false);
                        e8(j, 0x0F);
                        e8(j, 0xC8 | (dst & 7));
                    }
                }
                if (in->imm == 16) {                    /* movzx r32, r16 */
                    rex(j, false, dst, dst, false);
                    e8(j, 0x0F);
                    e8(j, 0xB7);
                    e8(j, 0xC0 | ((dst & 7) << 3) | (dst & 7));
                } else if (in->imm == 32 && BPF_SRC(in->code) == BPF_TO_LE) {
                    mov_rr(j, false, dst, dst);         /* clear the upper half */
                }
                break;
            }
            break;
        }

        case BPF_LDX:                       /* dst = *(size *)(src + off) */
            switch (BPF_SIZE(in->code)) {
            case BPF_B:
                rex(j, false, dst, src, false);
                e8(j, 0x0F);
                e8(j, 0xB6);
                break;
            case BPF_H:
                rex(j, false, dst, src, false);
                e8(j, 0x0F);
                e8(j, 0xB7);
                break;
            case BPF_W:
                rex(j, false, dst, src, false);
                e8(j, 0x8B);
                break;
            default:
                rex(j, true, dst, src, false);
                e8(j, 0x8B);
                break;
            }
            modrm_mem(j, dst, src, in->off);
            break;

        case BPF_STX:                       /* *(size *)(dst + off) = src */
            switch (BPF_SIZE(in->code)) {
            case BPF_B:
                rex(j, false, src, dst, true);
                e8(j, 0x88);
                break;
            case BPF_H:
                e8(j, 0x66);
                rex(j, false, src, dst, false);
                e8(j, 0x89);
                break;
            case BPF_W:
                rex(j, false, src, dst, false);
                e8(j, 0x89);
                break;
            default:
                rex(j, true, src, dst, false);
                e8(j, 0x89);
                break;
            }
            modrm_mem(j, src, dst, in->off);
            break;

        case BPF_ST:                        /* *(size *)(dst + off) = imm */
            switch (BPF_SIZE(in->code)) {
            case BPF_B:
                rex(j, false, 0, dst, false);
                e8(j, 0xC6);
                modrm_mem(j, 0, dst, in->off);
                e8(j, (u8)in->imm);
                break;
            case BPF_H:
                e8(j, 0x66);
                rex(j, false, 0, dst, false);
                e8(j, 0xC7);
                modrm_mem(j, 0, dst, in->off);
                e16(j, (u16)in->imm);
                break;
            case BPF_W:
                rex(j, false, 0, dst, false);
                e8(j, 0xC7);
                modrm_mem(j, 0, dst, in->off);
                e32(j, (u32)in->imm);
                break;
            default:
                rex(j, true, 0, dst, false);
                e8(j, 0xC7);
                modrm_mem(j, 0, dst, in->off);
                e32(j, (u32)in->imm);
                break;
            }
            break;

        case BPF_LD: {                      /* 64-bit immediate; the next slot holds the top half */
            u64 imm = (u32)in->imm | (u64)(u32)insns[i + 1].imm << 32;
            if (in->src_reg == BPF_PSEUDO_MAP)
                imm = (u64)prog->maps[in->imm];
            mov_ri64(j, dst, imm);
            i++;
            if (sizing)
                addr[i] = j->len;
            break;
        }

        case BPF_JMP:
            if (op == BPF_CALL) {
                mov_ri64(j, RAX, (u64)bpf_helpers[in->imm]);
                e8(j, 0xFF);                /* call rax */
                e8(j, 0xD0);
            } else if (op == BPF_EXIT) {
                jmp_rel(j, epilogue);
            } else if (op == BPF_JA) {
                jmp_rel(j, TARGET(i + 1 + in->off));
            } else {
                if (op == BPF_JSET) {
                    if (use_reg) {
                        op_rr(j, true, 0x85, dst, src);         /* test dst, src */
                    } else {
                        rex(j, true, 0, dst, false);            /* test dst, imm32 */
                        e8(j, 0xF7);
                        e8(j, 0xC0 | (dst & 7));
                        e32(j, (u32)in->imm);
                    }
                } else if (use_reg) {
                    op_rr(j, true, 0x39, dst, src);             /* cmp dst, src */
                } else {
                    op_ri(j, true, 7, dst, in->imm);            /* cmp dst, imm32 */
                }
                jcc_rel(j, jcc_for(op), TARGET(i + 1 + in->off));
            }
            break;
        }
        #undef TARGET
    }

    /* A division by zero lands here: the program ends with a zero verdict. */
    if (sizing)
        addr[prog->len] = j->len;
    op_rr(j, false, 0x31, RAX, RAX);        /* xor eax, eax */
    if (sizing)
        addr[prog->len + 1] = j->len;
    pop(j, R15);
    pop(j, R14);
    pop(j, R13);
    pop(j, RBX);
    e8(j, 0xC9);                            /* leave */
    e8(j, 0xC3);                            /* ret */
}

int bpf_jit_compile(struct bpf_prog *prog)
{
    u64 addr_pages = ALIGN_UP(((u64)prog->len + 2) * sizeof(u32), PAGE_SIZE) / PAGE_SIZE;
    u32 *addr = kmalloc_pages(addr_pages);
    if (!addr)
        return -E_NOMEM;

    struct jit j = { NULL, 0, 0 };
    translate(&j, prog, addr, 0, 0, true);
    u32 size = j.len;
    u32 npages = (u32)(ALIGN_UP(size, PAGE_SIZE) / PAGE_SIZE);
    u8 *image = kmalloc_pages(npages);
    if (!image) {
        kfree_pages(addr, addr_pages);
        return -E_NOMEM;
    }
    memset(image, 0xCC, (u64)npages * PAGE_SIZE);       /* int3 around the code */
    j = (struct jit){ image, 0, size };
    translate(&j, prog, addr, addr[prog->len], addr[prog->len + 1], false);
    kfree_pages(addr, addr_pages);
    if (j.len != size) {                                /* the two passes must agree to the byte */
        kfree_pages(image, npages);
        return -E_IO;
    }
    prog->jit_image = image;
    prog->jit_pages = npages;
    prog->jit_bytes = size;
    prog->jit = (u64 (*)(void *))vmm_map_exec(virt_to_phys(image), npages);
    return 0;
}
