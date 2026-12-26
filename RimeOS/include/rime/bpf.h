/*
 * Rime OS :: packet programs (eBPF).
 *
 * The instruction encoding is the 64-bit "extended BPF" one: eleven 64-bit
 * registers, a 512-byte stack, fixed 8-byte instructions. A program is
 * loaded through the NET capability, checked by the in-kernel verifier,
 * compiled to x86-64 and can then be attached to the receive path, where it
 * runs on every frame before the network stack sees it.
 */
#ifndef RIME_BPF_H
#define RIME_BPF_H

#include <rime/types.h>

struct bpf_insn {
    u8  code;
    u8  dst_reg : 4;
    u8  src_reg : 4;
    s16 off;
    s32 imm;
};
_Static_assert(sizeof(struct bpf_insn) == 8, "bpf_insn layout");

#define BPF_MAXINSNS   4096
#define BPF_STACK_SIZE 512
#define BPF_MAX_MAPS   8

/* instruction classes */
#define BPF_LD    0x00
#define BPF_LDX   0x01
#define BPF_ST    0x02
#define BPF_STX   0x03
#define BPF_ALU   0x04
#define BPF_JMP   0x05
#define BPF_ALU64 0x07
#define BPF_CLASS(code) ((code) & 0x07)

/* operand size of loads and stores */
#define BPF_W  0x00
#define BPF_H  0x08
#define BPF_B  0x10
#define BPF_DW 0x18
#define BPF_SIZE(code) ((code) & 0x18)

/* addressing mode */
#define BPF_IMM 0x00
#define BPF_MEM 0x60
#define BPF_MODE(code) ((code) & 0xE0)

/* arithmetic */
#define BPF_ADD  0x00
#define BPF_SUB  0x10
#define BPF_MUL  0x20
#define BPF_DIV  0x30
#define BPF_OR   0x40
#define BPF_AND  0x50
#define BPF_LSH  0x60
#define BPF_RSH  0x70
#define BPF_NEG  0x80
#define BPF_MOD  0x90
#define BPF_XOR  0xA0
#define BPF_MOV  0xB0
#define BPF_ARSH 0xC0
#define BPF_END  0xD0
#define BPF_OP(code) ((code) & 0xF0)

/* jumps */
#define BPF_JA   0x00
#define BPF_JEQ  0x10
#define BPF_JGT  0x20
#define BPF_JGE  0x30
#define BPF_JSET 0x40
#define BPF_JNE  0x50
#define BPF_JSGT 0x60
#define BPF_JSGE 0x70
#define BPF_CALL 0x80
#define BPF_EXIT 0x90

/* source operand */
#define BPF_K 0x00
#define BPF_X 0x08
#define BPF_SRC(code) ((code) & 0x08)

/* byte-swap direction for BPF_END */
#define BPF_TO_LE 0x00
#define BPF_TO_BE 0x08

enum {
    BPF_REG_0, BPF_REG_1, BPF_REG_2, BPF_REG_3, BPF_REG_4, BPF_REG_5,
    BPF_REG_6, BPF_REG_7, BPF_REG_8, BPF_REG_9, BPF_REG_10, BPF_REG_MAX
};
#define BPF_REG_FP BPF_REG_10

/* src_reg of a 64-bit immediate load: `imm` is an index into the list of
 * maps passed at load time, and the register receives that map. */
#define BPF_PSEUDO_MAP 1

/* ---- helpers a program may call ---------------------------------------- */
enum {
    BPF_FN_map_lookup_elem = 1,     /* (map, key *) -> value * or NULL */
    BPF_FN_map_update_elem = 2,     /* (map, key *, value *, flags) -> 0 or -E_* */
    BPF_FN_map_delete_elem = 3,     /* (map, key *) -> 0 or -E_NOENT */
    BPF_FN_ktime_get_ns    = 5,     /* () -> nanoseconds since boot */
    BPF_FN_get_cpu         = 8,     /* () -> index of the core running the program */
    BPF_FN_trace           = 6,     /* (a, b) -> 0; writes one line to the kernel log */
    BPF_FN_MAX             = 9
};

/* ---- what a packet program sees ---------------------------------------- */
struct rime_pkt_ctx {
    u64 data;           /* first byte of the Ethernet frame */
    u64 data_end;       /* one past its last byte */
    u32 len;
    u32 queue;          /* receive queue the frame arrived on */
    u32 cpu;
    u32 _rsv;
};

/* The program's return value decides the frame's fate. Anything else is
 * treated as DROP. */
#define RIME_PKT_DROP 0
#define RIME_PKT_PASS 1     /* hand it to the network stack */
#define RIME_PKT_TX   2     /* send it straight back out of the same port */

/* ---- maps -------------------------------------------------------------- */
/* Every map is per-core: each core has its own copy and a program only ever
 * touches the copy of the core it runs on. No locks, no shared cache lines. */
#define RIME_BPF_MAP_ARRAY 1    /* key: u32 index */
#define RIME_BPF_MAP_HASH  2

struct rime_bpf_map_attr {
    u32 type;
    u32 key_size;
    u32 value_size;
    u32 max_entries;
};

/* bpf_map_op(map, op, key, value, cpu) */
#define RIME_BPF_MAP_LOOKUP   1
#define RIME_BPF_MAP_UPDATE   2
#define RIME_BPF_MAP_DELETE   3
#define RIME_BPF_MAP_NEXT_KEY 4     /* value = buffer for the key after `key` (NULL key: first) */
#define RIME_BPF_CPU_SUM 0xFFFFFFFFu    /* LOOKUP: add the value up across all cores, as u64 words */

struct rime_bpf_load {
    u64  insns;         /* struct bpf_insn[insn_cnt] */
    u32  insn_cnt;
    u32  map_cnt;
    u64  maps;          /* cap_t[map_cnt] */
    u64  log;           /* buffer for the verifier's explanation, may be 0 */
    u32  log_size;
    u32  flags;
    char name[16];
};

/* ---- instruction builders, for programs written by hand ---------------- */
/* Each macro expands to a brace-enclosed initializer, so they are meant to be
 * listed inside the initializer of a struct bpf_insn array. */
#define BPF_INSN(c, d, s, o, i) \
    { .code = (c), .dst_reg = (d), .src_reg = (s), .off = (o), .imm = (i) }

#define BPF_ALU64_REG(op, dst, src) BPF_INSN(BPF_ALU64 | (op) | BPF_X, dst, src, 0, 0)
#define BPF_ALU64_IMM(op, dst, imm) BPF_INSN(BPF_ALU64 | (op) | BPF_K, dst, 0, 0, imm)
#define BPF_ALU32_REG(op, dst, src) BPF_INSN(BPF_ALU | (op) | BPF_X, dst, src, 0, 0)
#define BPF_ALU32_IMM(op, dst, imm) BPF_INSN(BPF_ALU | (op) | BPF_K, dst, 0, 0, imm)
#define BPF_MOV64_REG(dst, src)     BPF_ALU64_REG(BPF_MOV, dst, src)
#define BPF_MOV64_IMM(dst, imm)     BPF_ALU64_IMM(BPF_MOV, dst, imm)
#define BPF_MOV32_IMM(dst, imm)     BPF_ALU32_IMM(BPF_MOV, dst, imm)
#define BPF_ENDIAN(dir, dst, bits)  BPF_INSN(BPF_ALU | BPF_END | (dir), dst, 0, 0, bits)
/* dst = *(size *)(src + off) */
#define BPF_LDX_MEM(size, dst, src, off) BPF_INSN(BPF_LDX | (size) | BPF_MEM, dst, src, off, 0)
/* *(size *)(dst + off) = src */
#define BPF_STX_MEM(size, dst, src, off) BPF_INSN(BPF_STX | (size) | BPF_MEM, dst, src, off, 0)
/* *(size *)(dst + off) = imm */
#define BPF_ST_MEM(size, dst, off, imm)  BPF_INSN(BPF_ST | (size) | BPF_MEM, dst, 0, off, imm)
/* 64-bit immediate: two instruction slots */
#define BPF_LD_IMM64_RAW(dst, src, imm) \
    BPF_INSN(BPF_LD | BPF_DW | BPF_IMM, dst, src, 0, (s32)(u32)(imm)), \
    BPF_INSN(0, 0, 0, 0, (s32)((u64)(imm) >> 32))
#define BPF_LD_IMM64(dst, imm)      BPF_LD_IMM64_RAW(dst, 0, imm)
#define BPF_LD_MAP(dst, map_index)  BPF_LD_IMM64_RAW(dst, BPF_PSEUDO_MAP, map_index)
/* if (dst op src) goto pc + 1 + off */
#define BPF_JMP_REG(op, dst, src, off) BPF_INSN(BPF_JMP | (op) | BPF_X, dst, src, off, 0)
#define BPF_JMP_IMM(op, dst, imm, off) BPF_INSN(BPF_JMP | (op) | BPF_K, dst, 0, off, imm)
#define BPF_JMP_A(off)              BPF_INSN(BPF_JMP | BPF_JA, 0, 0, off, 0)
#define BPF_CALL_HELPER(fn)         BPF_INSN(BPF_JMP | BPF_CALL, 0, 0, 0, fn)
#define BPF_EXIT_INSN()             BPF_INSN(BPF_JMP | BPF_EXIT, 0, 0, 0, 0)

#endif
