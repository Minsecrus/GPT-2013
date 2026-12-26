/*
 * Packet programs you can attach from the shell.
 *
 * In 2015 there is no compiler from C to this bytecode worth depending on,
 * so the programs below are written the way kernel samples are: as arrays
 * of instructions built with macros. A few lines of helper code resolve
 * jump labels, which is all the assembler one needs at this size.
 *
 *     bpf                       what is attached, and its counters
 *     bpf pass                  let everything through
 *     bpf drop-icmp             drop ICMP echo requests (nobody can ping us)
 *     bpf drop-udp <port>       drop UDP datagrams to one port
 *     bpf count-src             count packets and bytes per source address
 *     bpf bounce <port>         answer UDP to <port> inside the driver: swap
 *                               addresses and send the frame straight back
 *     bpf off                   detach
 *     bpf try <case>            show the verifier refusing an unsafe program:
 *                               no-bounds | loop | null | leak | uninit
 */
#include "rime.h"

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
#define I(x) ((struct bpf_insn)x)

/* frame offsets: Ethernet header 14 bytes, IPv4 header without options 20 */
#define OFF_ETHERTYPE 12
#define OFF_IP_VHL    14
#define OFF_IP_PROTO  23
#define OFF_IP_SRC    26
#define OFF_IP_DST    30
#define OFF_L4        34
#define ETHERTYPE_IP_LE 0x0008      /* 0x0800 as a little-endian load sees it */

enum { L_PASS, L_NEW, L_COUNTED, L_MAX };

struct asmb {
    struct bpf_insn insn[96];
    int n;
    int label[L_MAX];
    struct { int at, label; } fix[32];
    int nfix;
};

static void A(struct asmb *a, struct bpf_insn i) { a->insn[a->n++] = i; }
static void J(struct asmb *a, struct bpf_insn i, int label)
{
    a->fix[a->nfix].at = a->n;
    a->fix[a->nfix++].label = label;
    A(a, i);
}
static void L(struct asmb *a, int label) { a->label[label] = a->n; }
static void MAP(struct asmb *a, int reg, int index)
{
    A(a, I(BPF_INSN(BPF_LD | BPF_DW | BPF_IMM, reg, BPF_PSEUDO_MAP, 0, index)));
    A(a, I(BPF_INSN(0, 0, 0, 0, 0)));
}
static void link_labels(struct asmb *a)
{
    for (int i = 0; i < a->nfix; i++)
        a->insn[a->fix[i].at].off = (s16)(a->label[a->fix[i].label] - a->fix[i].at - 1);
}

/* r6 = ctx, r2 = data, r3 = data_end; anything that is not IPv4 with at
 * least `need` bytes goes to L_PASS. */
static void ipv4_prelude(struct asmb *a, int need)
{
    A(a, I(BPF_MOV64_REG(R6, R1)));
    A(a, I(BPF_LDX_MEM(BPF_DW, R2, R1, 0)));
    A(a, I(BPF_LDX_MEM(BPF_DW, R3, R1, 8)));
    A(a, I(BPF_MOV64_REG(R4, R2)));
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R4, need)));
    J(a, I(BPF_JMP_REG(BPF_JGT, R4, R3, 0)), L_PASS);
    A(a, I(BPF_LDX_MEM(BPF_H, R5, R2, OFF_ETHERTYPE)));
    J(a, I(BPF_JMP_IMM(BPF_JNE, R5, ETHERTYPE_IP_LE, 0)), L_PASS);
    A(a, I(BPF_LDX_MEM(BPF_B, R5, R2, OFF_IP_VHL)));
    J(a, I(BPF_JMP_IMM(BPF_JNE, R5, 0x45, 0)), L_PASS);
}

/* map[0]++ in this core's copy, then return `verdict`; L_PASS follows. */
static void count_and_finish(struct asmb *a, int verdict)
{
    A(a, I(BPF_ST_MEM(BPF_W, FP, -4, 0)));
    MAP(a, R1, 0);
    A(a, I(BPF_MOV64_REG(R2, FP)));
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R2, -4)));
    A(a, I(BPF_CALL_HELPER(BPF_FN_map_lookup_elem)));
    J(a, I(BPF_JMP_IMM(BPF_JEQ, R0, 0, 0)), L_COUNTED);
    A(a, I(BPF_LDX_MEM(BPF_DW, R1, R0, 0)));
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R1, 1)));
    A(a, I(BPF_STX_MEM(BPF_DW, R0, R1, 0)));
    L(a, L_COUNTED);
    A(a, I(BPF_MOV64_IMM(R0, verdict)));
    A(a, I(BPF_EXIT_INSN()));
    L(a, L_PASS);
    A(a, I(BPF_MOV64_IMM(R0, RIME_PKT_PASS)));
    A(a, I(BPF_EXIT_INSN()));
}

static void build_pass(struct asmb *a, u16 arg)
{
    A(a, I(BPF_MOV64_IMM(R0, RIME_PKT_PASS)));
    A(a, I(BPF_EXIT_INSN()));
}

static void build_drop_icmp(struct asmb *a, u16 arg)
{
    ipv4_prelude(a, OFF_L4 + 1);
    A(a, I(BPF_LDX_MEM(BPF_B, R5, R2, OFF_IP_PROTO)));
    J(a, I(BPF_JMP_IMM(BPF_JNE, R5, 1, 0)), L_PASS);                /* ICMP */
    A(a, I(BPF_LDX_MEM(BPF_B, R5, R2, OFF_L4)));
    J(a, I(BPF_JMP_IMM(BPF_JNE, R5, 8, 0)), L_PASS);                /* echo request */
    count_and_finish(a, RIME_PKT_DROP);
}

static void build_drop_udp(struct asmb *a, u16 port)
{
    ipv4_prelude(a, OFF_L4 + 8);
    A(a, I(BPF_LDX_MEM(BPF_B, R5, R2, OFF_IP_PROTO)));
    J(a, I(BPF_JMP_IMM(BPF_JNE, R5, 17, 0)), L_PASS);               /* UDP */
    A(a, I(BPF_LDX_MEM(BPF_H, R5, R2, OFF_L4 + 2)));
    J(a, I(BPF_JMP_IMM(BPF_JNE, R5, htons(port), 0)), L_PASS);
    count_and_finish(a, RIME_PKT_DROP);
}

/* hash[source address] = { packets, bytes } */
static void build_count_src(struct asmb *a, u16 arg)
{
    ipv4_prelude(a, OFF_L4);
    A(a, I(BPF_LDX_MEM(BPF_W, R5, R2, OFF_IP_SRC)));
    A(a, I(BPF_STX_MEM(BPF_W, FP, R5, -4)));
    MAP(a, R1, 0);
    A(a, I(BPF_MOV64_REG(R2, FP)));
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R2, -4)));
    A(a, I(BPF_CALL_HELPER(BPF_FN_map_lookup_elem)));
    J(a, I(BPF_JMP_IMM(BPF_JEQ, R0, 0, 0)), L_NEW);
    A(a, I(BPF_LDX_MEM(BPF_DW, R1, R0, 0)));                        /* seen before: bump both */
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R1, 1)));
    A(a, I(BPF_STX_MEM(BPF_DW, R0, R1, 0)));
    A(a, I(BPF_LDX_MEM(BPF_DW, R1, R0, 8)));
    A(a, I(BPF_LDX_MEM(BPF_W, R2, R6, 16)));
    A(a, I(BPF_ALU64_REG(BPF_ADD, R1, R2)));
    A(a, I(BPF_STX_MEM(BPF_DW, R0, R1, 8)));
    J(a, I(BPF_JMP_A(0)), L_PASS);
    L(a, L_NEW);                                                     /* first packet from this address */
    A(a, I(BPF_ST_MEM(BPF_DW, FP, -24, 1)));
    A(a, I(BPF_LDX_MEM(BPF_W, R2, R6, 16)));
    A(a, I(BPF_STX_MEM(BPF_DW, FP, R2, -16)));
    MAP(a, R1, 0);
    A(a, I(BPF_MOV64_REG(R2, FP)));
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R2, -4)));
    A(a, I(BPF_MOV64_REG(R3, FP)));
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R3, -24)));
    A(a, I(BPF_MOV64_IMM(R4, 0)));
    A(a, I(BPF_CALL_HELPER(BPF_FN_map_update_elem)));
    L(a, L_PASS);
    A(a, I(BPF_MOV64_IMM(R0, RIME_PKT_PASS)));
    A(a, I(BPF_EXIT_INSN()));
}

/* A UDP echo server that never leaves the driver: swap the two MAC
 * addresses, the two IP addresses and the two ports, send the frame back.
 * Both checksums are sums of the same words in a different order, so they
 * stay valid. */
static void build_bounce(struct asmb *a, u16 port)
{
    ipv4_prelude(a, OFF_L4 + 8);
    A(a, I(BPF_LDX_MEM(BPF_B, R5, R2, OFF_IP_PROTO)));
    J(a, I(BPF_JMP_IMM(BPF_JNE, R5, 17, 0)), L_PASS);
    A(a, I(BPF_LDX_MEM(BPF_H, R5, R2, OFF_L4 + 2)));
    J(a, I(BPF_JMP_IMM(BPF_JNE, R5, htons(port), 0)), L_PASS);
    A(a, I(BPF_LDX_MEM(BPF_W, R5, R2, 0)));                         /* MACs */
    A(a, I(BPF_LDX_MEM(BPF_H, R7, R2, 4)));
    A(a, I(BPF_LDX_MEM(BPF_W, R8, R2, 6)));
    A(a, I(BPF_LDX_MEM(BPF_H, R9, R2, 10)));
    A(a, I(BPF_STX_MEM(BPF_W, R2, R8, 0)));
    A(a, I(BPF_STX_MEM(BPF_H, R2, R9, 4)));
    A(a, I(BPF_STX_MEM(BPF_W, R2, R5, 6)));
    A(a, I(BPF_STX_MEM(BPF_H, R2, R7, 10)));
    A(a, I(BPF_LDX_MEM(BPF_W, R5, R2, OFF_IP_SRC)));                /* addresses */
    A(a, I(BPF_LDX_MEM(BPF_W, R7, R2, OFF_IP_DST)));
    A(a, I(BPF_STX_MEM(BPF_W, R2, R7, OFF_IP_SRC)));
    A(a, I(BPF_STX_MEM(BPF_W, R2, R5, OFF_IP_DST)));
    A(a, I(BPF_LDX_MEM(BPF_H, R5, R2, OFF_L4)));                    /* ports */
    A(a, I(BPF_LDX_MEM(BPF_H, R7, R2, OFF_L4 + 2)));
    A(a, I(BPF_STX_MEM(BPF_H, R2, R7, OFF_L4)));
    A(a, I(BPF_STX_MEM(BPF_H, R2, R5, OFF_L4 + 2)));
    count_and_finish(a, RIME_PKT_TX);
}

/* ---- programs the verifier must refuse ---------------------------------- */

static void bad_no_bounds(struct asmb *a, u16 arg)
{
    A(a, I(BPF_LDX_MEM(BPF_DW, R2, R1, 0)));
    A(a, I(BPF_LDX_MEM(BPF_H, R0, R2, OFF_ETHERTYPE)));             /* never compared with data_end */
    A(a, I(BPF_EXIT_INSN()));
}

static void bad_loop(struct asmb *a, u16 arg)
{
    A(a, I(BPF_MOV64_IMM(R0, 0)));
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R0, 1)));
    A(a, I(BPF_JMP_IMM(BPF_JNE, R0, 1000000, -2)));
    A(a, I(BPF_EXIT_INSN()));
}

static void bad_null(struct asmb *a, u16 arg)
{
    A(a, I(BPF_ST_MEM(BPF_W, FP, -4, 0)));
    MAP(a, R1, 0);
    A(a, I(BPF_MOV64_REG(R2, FP)));
    A(a, I(BPF_ALU64_IMM(BPF_ADD, R2, -4)));
    A(a, I(BPF_CALL_HELPER(BPF_FN_map_lookup_elem)));
    A(a, I(BPF_LDX_MEM(BPF_DW, R0, R0, 0)));                        /* the entry may not exist */
    A(a, I(BPF_EXIT_INSN()));
}

static void bad_leak(struct asmb *a, u16 arg)
{
    A(a, I(BPF_MOV64_REG(R0, FP)));                                 /* a kernel stack address as the verdict */
    A(a, I(BPF_EXIT_INSN()));
}

static void bad_uninit(struct asmb *a, u16 arg)
{
    A(a, I(BPF_MOV64_REG(R0, R7)));                                 /* R7 was never written */
    A(a, I(BPF_EXIT_INSN()));
}

enum { MAP_NONE, MAP_COUNTER, MAP_SOURCES };

static const struct demo {
    const char *name;
    void (*build)(struct asmb *a, u16 arg);
    int map;
    bool needs_port;
    const char *what;
} demos[] = {
    { "pass",      build_pass,      MAP_NONE,    false, "passing everything" },
    { "drop-icmp", build_drop_icmp, MAP_COUNTER, false, "dropping ICMP echo requests" },
    { "drop-udp",  build_drop_udp,  MAP_COUNTER, true,  "dropping UDP to one port" },
    { "count-src", build_count_src, MAP_SOURCES, false, "counting packets per source address" },
    { "bounce",    build_bounce,    MAP_COUNTER, true,  "echoing UDP from inside the driver" },
}, bad_demos[] = {
    { "no-bounds", bad_no_bounds, MAP_NONE,    false, NULL },
    { "loop",      bad_loop,      MAP_NONE,    false, NULL },
    { "null",      bad_null,      MAP_COUNTER, false, NULL },
    { "leak",      bad_leak,      MAP_NONE,    false, NULL },
    { "uninit",    bad_uninit,    MAP_NONE,    false, NULL },
};

/* What the shell has attached; the capabilities live in the shell process. */
static cap_t cur_prog = CAP_NULL, cur_map = CAP_NULL;
static const struct demo *cur;
static u16 cur_port;

static cap_t make_map(int kind)
{
    struct rime_bpf_map_attr attr = { RIME_BPF_MAP_ARRAY, 4, 8, 1 };
    if (kind == MAP_SOURCES)
        attr = (struct rime_bpf_map_attr){ RIME_BPF_MAP_HASH, 4, 16, 256 };
    return sys_bpf_map_create(CAP_NET, &attr);
}

static cap_t load(const struct demo *d, u16 arg, cap_t map, char *log, u32 log_size)
{
    static struct asmb a;
    memset(&a, 0, sizeof a);
    d->build(&a, arg);
    link_labels(&a);
    struct rime_bpf_load req = {
        .insns = (u64)a.insn, .insn_cnt = (u32)a.n, .map_cnt = map >= 0 ? 1 : 0, .maps = (u64)&map,
        .log = (u64)log, .log_size = log_size,
    };
    strlcpy(req.name, d->name, sizeof req.name);
    return sys_bpf_prog_load(CAP_NET, &req);
}

static void detach(void)
{
    sys_net_attach(CAP_NET, CAP_NULL);
    if (cur_prog >= 0)
        sys_cap_drop(cur_prog);
    if (cur_map >= 0)
        sys_cap_drop(cur_map);
    cur_prog = cur_map = CAP_NULL;
    cur = NULL;
}

static void show(void)
{
    if (!cur) {
        print("bpf: nothing attached from this shell (see \"net\" for the hook's counters)\n");
        return;
    }
    printf("bpf: %s", cur->what);
    if (cur->needs_port)
        printf(" (port %u)", cur_port);
    print("\n");
    if (cur->map == MAP_COUNTER) {
        u32 key = 0;
        u64 total = 0;
        sys_bpf_map_op(cur_map, RIME_BPF_MAP_LOOKUP, &key, &total, RIME_BPF_CPU_SUM);
        printf("     %llu packets so far, per core:", total);
        for (u32 c = 0; c < 8; c++) {
            u64 v;
            if (sys_bpf_map_op(cur_map, RIME_BPF_MAP_LOOKUP, &key, &v, c) != 0)
                break;
            printf(" %llu", v);
        }
        print("\n");
    } else if (cur->map == MAP_SOURCES) {
        /* Each core has its own table: walk them all, and for every address
         * not printed yet ask for the sum across cores. */
        static u32 seen[256];
        u32 nseen = 0;
        print(ANSI_DIM "     SOURCE            PACKETS       BYTES\n" ANSI_RESET);
        for (u32 c = 0; c < 8; c++) {
            u32 key, next;
            bool first = true;
            for (;;) {
                s64 r = sys_bpf_map_op(cur_map, RIME_BPF_MAP_NEXT_KEY, first ? NULL : &key, &next, c);
                if (r != 0)
                    break;
                key = next;
                first = false;
                bool dup = false;
                for (u32 i = 0; i < nseen; i++)
                    dup |= seen[i] == key;
                if (dup || nseen == ARRAY_SIZE(seen))
                    continue;
                seen[nseen++] = key;
                u64 v[2] = { 0, 0 };
                char ip[16];
                sys_bpf_map_op(cur_map, RIME_BPF_MAP_LOOKUP, &key, v, RIME_BPF_CPU_SUM);
                printf("     %-15s %9llu %11llu\n", format_ip(ip, sizeof ip, key), v[0], v[1]);
            }
        }
        if (!nseen)
            print("     (no IPv4 packets seen yet)\n");
    }
}

/* Entry point for the shell's `bpf` command. */
void bpf_command(int argc, char **argv)
{
    static char log[1024];

    if (argc < 2 || !strcmp(argv[1], "stats")) {
        show();
        return;
    }
    if (!strcmp(argv[1], "off")) {
        detach();
        print("bpf: detached, frames go straight to the stack\n");
        return;
    }
    if (!strcmp(argv[1], "try")) {
        for (u32 i = 0; i < ARRAY_SIZE(bad_demos); i++) {
            if (argc > 2 && !strcmp(argv[2], bad_demos[i].name)) {
                cap_t map = bad_demos[i].map ? make_map(bad_demos[i].map) : CAP_NULL;
                cap_t prog = load(&bad_demos[i], 0, map, log, sizeof log);
                if (prog >= 0) {
                    print("bpf: the verifier ACCEPTED an unsafe program. That is a bug.\n");
                    sys_cap_drop(prog);
                } else {
                    printf("bpf: refused (%s)\n     %s", rime_strerror(prog), log);
                }
                if (map >= 0)
                    sys_cap_drop(map);
                return;
            }
        }
        print("usage: bpf try no-bounds|loop|null|leak|uninit\n");
        return;
    }
    for (u32 i = 0; i < ARRAY_SIZE(demos); i++) {
        const struct demo *d = &demos[i];
        if (strcmp(argv[1], d->name))
            continue;
        u16 port = argc > 2 ? (u16)strtou64(argv[2], NULL, 10) : 0;
        if (d->needs_port && !port) {
            printf("usage: bpf %s <port>\n", d->name);
            return;
        }
        cap_t map = d->map ? make_map(d->map) : CAP_NULL;
        if (d->map && map < 0) {
            printf("bpf: cannot create the map: %s\n", rime_strerror(map));
            return;
        }
        cap_t prog = load(d, port, map, log, sizeof log);
        if (prog < 0) {
            printf("bpf: %s: %s\n     %s", d->name, rime_strerror(prog), log);
            if (map >= 0)
                sys_cap_drop(map);
            return;
        }
        s64 r = sys_net_attach(CAP_NET, prog);
        if (r < 0) {
            printf("bpf: attach: %s\n", rime_strerror(r));
            sys_cap_drop(prog);
            if (map >= 0)
                sys_cap_drop(map);
            return;
        }
        if (cur_prog >= 0)
            sys_cap_drop(cur_prog);     /* the kernel retires the old program once no core can be in it */
        if (cur_map >= 0)
            sys_cap_drop(cur_map);
        cur_prog = prog;
        cur_map = map;
        cur = d;
        cur_port = port;
        printf("bpf: %s     attached: %s\n", log, d->what);
        return;
    }
    print("usage: bpf [pass | drop-icmp | drop-udp <port> | count-src | bounce <port> | off | stats | try <case>]\n");
}
