/*
 * Rime OS :: per-core CPU setup: GDT, TSS, IDT, control registers, MSRs.
 */
#include "kernel.h"
#include "cpu.h"

struct cpu cpus[MAX_CPUS];
u32 ncpus = 1;

bool cpu_has_nx, cpu_has_smep, cpu_has_x2apic, cpu_has_invariant_tsc;
char cpu_brand[49];

struct idt_gate {
    u16 off_lo;
    u16 sel;
    u8  ist;
    u8  type;
    u16 off_mid;
    u32 off_hi;
    u32 rsv;
} PACKED;

struct desc_ptr {
    u16 limit;
    u64 base;
} PACKED;

static struct idt_gate idt[256];
static bool idt_built;

/* Dedicated stacks for the faults that must not trust the current one. */
#define IST_DF  1
#define IST_NMI 2
#define IST_MC  3
static u8 ist_stacks[MAX_CPUS][3][8192] ALIGNED(16);

extern u64 isr_table[256];              /* isr.asm */
extern void syscall_entry(void);        /* syscall.asm */

static void idt_build(void)
{
    for (int v = 0; v < 256; v++) {
        u64 addr = isr_table[v];
        idt[v].off_lo = (u16)addr;
        idt[v].sel = KERNEL_CS;
        idt[v].ist = v == 8 ? IST_DF : v == 2 ? IST_NMI : v == 18 ? IST_MC : 0;
        idt[v].type = 0x8E;             /* present, DPL 0, interrupt gate */
        idt[v].off_mid = (u16)(addr >> 16);
        idt[v].off_hi = (u32)(addr >> 32);
        idt[v].rsv = 0;
    }
}

static void detect_features(void)
{
    u32 a, b, c, d;
    cpuid(1, 0, &a, &b, &c, &d);
    cpu_has_x2apic = (c >> 21) & 1;
    cpuid(7, 0, &a, &b, &c, &d);
    cpu_has_smep = (b >> 7) & 1;
    cpuid(0x80000000, 0, &a, &b, &c, &d);
    u32 max_ext = a;
    if (max_ext >= 0x80000001) {
        cpuid(0x80000001, 0, &a, &b, &c, &d);
        cpu_has_nx = (d >> 20) & 1;
    }
    if (max_ext >= 0x80000007) {
        cpuid(0x80000007, 0, &a, &b, &c, &d);
        cpu_has_invariant_tsc = (d >> 8) & 1;
    }
    if (max_ext >= 0x80000004) {
        u32 *p = (u32 *)cpu_brand;
        for (u32 leaf = 0x80000002; leaf <= 0x80000004; leaf++, p += 4)
            cpuid(leaf, 0, &p[0], &p[1], &p[2], &p[3]);
        cpu_brand[48] = 0;
    }
}

void cpu_init(struct cpu *c)
{
    u32 id = (u32)(c - cpus);

    c->self = c;
    c->id = id;
    list_init(&c->runq);
    list_init(&c->timers);
    list_init(&c->kpoll_rings);
    list_init(&c->procs);

    /* GDT. The order of the user segments is dictated by SYSRET. */
    c->gdt[0] = 0;
    c->gdt[1] = 0x00AF9A000000FFFFull;  /* 0x08 kernel code (64-bit) */
    c->gdt[2] = 0x00CF92000000FFFFull;  /* 0x10 kernel data */
    c->gdt[3] = 0x00CFFA000000FFFFull;  /* 0x18 user code (32-bit, unused) */
    c->gdt[4] = 0x00CFF2000000FFFFull;  /* 0x20 user data */
    c->gdt[5] = 0x00AFFA000000FFFFull;  /* 0x28 user code (64-bit) */
    u64 tss = (u64)&c->tss, lim = sizeof(struct tss) - 1;
    c->gdt[6] = (lim & 0xFFFF) | ((tss & 0xFFFFFF) << 16) | (0x89ull << 40) |
                (((lim >> 16) & 0xF) << 48) | (((tss >> 24) & 0xFF) << 56);
    c->gdt[7] = tss >> 32;

    memset(&c->tss, 0, sizeof c->tss);
    c->tss.ist[IST_DF - 1]  = (u64)ist_stacks[id][0] + sizeof ist_stacks[id][0];
    c->tss.ist[IST_NMI - 1] = (u64)ist_stacks[id][1] + sizeof ist_stacks[id][1];
    c->tss.ist[IST_MC - 1]  = (u64)ist_stacks[id][2] + sizeof ist_stacks[id][2];
    c->tss.iomap = sizeof(struct tss);

    struct desc_ptr gdtr = { sizeof c->gdt - 1, (u64)c->gdt };
    __asm__ volatile(
        "lgdt %0\n"
        "pushq $0x08\n"
        "leaq 1f(%%rip), %%rax\n"
        "pushq %%rax\n"
        "lretq\n"
        "1:\n"
        "movw $0x10, %%ax\n"
        "movw %%ax, %%ds\n"
        "movw %%ax, %%es\n"
        "movw %%ax, %%ss\n"
        "xorl %%eax, %%eax\n"
        "movw %%ax, %%fs\n"
        "movw %%ax, %%gs\n"
        "movw $0x30, %%ax\n"
        "ltr %%ax\n"
        : : "m"(gdtr) : "rax", "memory");

    /* GS base is this core's struct cpu while in the kernel. */
    wrmsr(MSR_GS_BASE, (u64)c);
    wrmsr(MSR_KERNEL_GS_BASE, 0);

    if (!idt_built) {
        idt_build();
        detect_features();
        idt_built = true;
    }
    struct desc_ptr idtr = { sizeof idt - 1, (u64)idt };
    __asm__ volatile("lidt %0" : : "m"(idtr));

    /* CR0: native FPU errors, write protection in ring 0, FPU usable. */
    u64 cr0 = read_cr0();
    cr0 &= ~((1ull << 2) | (1ull << 3));                    /* EM, TS */
    cr0 |= (1ull << 1) | (1ull << 5) | (1ull << 16);        /* MP, NE, WP */
    write_cr0(cr0);
    u64 cr4 = read_cr4();
    cr4 |= (1ull << 7) | (1ull << 9) | (1ull << 10);        /* PGE, OSFXSR, OSXMMEXCPT */
    if (cpu_has_smep)
        cr4 |= 1ull << 20;
    write_cr4(cr4);
    __asm__ volatile("fninit");

    u64 efer = rdmsr(MSR_EFER) | 1;                         /* SCE: enable SYSCALL */
    if (cpu_has_nx)
        efer |= 1ull << 11;
    wrmsr(MSR_EFER, efer);

    /* PAT slot 1 becomes write-combining (for the framebuffer). */
    wrmsr(MSR_PAT, 0x0007040600070106ull);

    /* SYSCALL: kernel CS/SS from STAR[47:32], user CS/SS from STAR[63:48]. */
    wrmsr(MSR_STAR, (0x18ull << 48) | (0x08ull << 32));
    wrmsr(MSR_LSTAR, (u64)syscall_entry);
    wrmsr(MSR_SFMASK, 0x47700);                             /* clear IF, TF, DF, IOPL, NT, AC */
}

/* For the panic path: GS may not point anywhere sane yet. */
u32 cpu_id_safe(void)
{
    u64 gs = rdmsr(MSR_GS_BASE);
    if (gs >= (u64)&cpus[0] && gs < (u64)&cpus[MAX_CPUS])
        return (u32)((gs - (u64)&cpus[0]) / sizeof(struct cpu));
    return 0;
}
