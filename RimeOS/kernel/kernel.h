/*
 * Rime OS :: the header every kernel file starts with.
 */
#ifndef RIME_KERNEL_H
#define RIME_KERNEL_H

#include <rime/types.h>
#include <rime/abi.h>
#include <rime/lib.h>

#ifndef RIME_VERSION
#define RIME_VERSION "0.2"
#endif

#define MAX_CPUS 8

/* ---- virtual address space ---------------------------------------------- *
 * 0x0000000000000000 .. 0x00007FFFFFFFFFFF   user
 * 0xFFFF800000000000                         direct map of all physical memory
 * 0xFFFFC00000000000                         device MMIO (uncached)
 * 0xFFFFD00000000000                         kernel stacks, with guard pages
 * 0xFFFFE00000000000                         JIT-compiled eBPF programs (R-X)
 * 0xFFFFFFFF80000000                         kernel image
 */
#define KERNEL_VMA  0xFFFFFFFF80000000ull
#define HHDM_BASE   0xFFFF800000000000ull
#define MMIO_BASE   0xFFFFC00000000000ull
#define KSTACK_BASE 0xFFFFD00000000000ull
#define JIT_BASE    0xFFFFE00000000000ull
#define USER_TOP    0x0000800000000000ull

static inline void *phys_to_virt(u64 pa) { return (void *)(pa + HHDM_BASE); }
static inline u64 virt_to_phys(const void *va)
{
    u64 v = (u64)va;
    return v >= KERNEL_VMA ? v - KERNEL_VMA : v - HHDM_BASE;
}

/* ---- console.c ----------------------------------------------------------
 * klog:  kernel log (serial port + in-memory ring, `dmesg`).
 * kshow: the same, and also on the screen. The screen carries only the
 *        handful of lines a person at the machine wants to see.
 */
void klog(const char *fmt, ...) PRINTF_LIKE(1, 2);
void kshow(const char *fmt, ...) PRINTF_LIKE(1, 2);
void kemerg(const char *fmt, ...) PRINTF_LIKE(1, 2);     /* lock-free, for fatal paths */
NORETURN void panic(const char *fmt, ...) PRINTF_LIKE(1, 2);
usize dmesg_read(char *buf, usize len);
void console_write(const char *s, usize len);           /* user console output */
extern bool panicking;

#define kassert(c) \
    do { if (unlikely(!(c))) panic("assertion failed: %s (%s:%d)", #c, __FILE__, __LINE__); } while (0)

/* ---- serial.c ---------------------------------------------------------- */
void serial_init(void);
void serial_putc(char c);
void serial_write(const char *s, usize len);
void serial_enable_irq(void);
void serial_irq(void);

/* ---- x86 --------------------------------------------------------------- */
static inline void outb(u16 port, u8 v)  { __asm__ volatile("outb %0, %1" : : "a"(v), "Nd"(port)); }
static inline void outw(u16 port, u16 v) { __asm__ volatile("outw %0, %1" : : "a"(v), "Nd"(port)); }
static inline void outl(u16 port, u32 v) { __asm__ volatile("outl %0, %1" : : "a"(v), "Nd"(port)); }
static inline u8  inb(u16 port) { u8 v;  __asm__ volatile("inb %1, %0" : "=a"(v) : "Nd"(port)); return v; }
static inline u16 inw(u16 port) { u16 v; __asm__ volatile("inw %1, %0" : "=a"(v) : "Nd"(port)); return v; }
static inline u32 inl(u16 port) { u32 v; __asm__ volatile("inl %1, %0" : "=a"(v) : "Nd"(port)); return v; }
static inline void io_wait(void) { outb(0x80, 0); }

static inline u64 rdmsr(u32 msr)
{
    u32 lo, hi;
    __asm__ volatile("rdmsr" : "=a"(lo), "=d"(hi) : "c"(msr));
    return ((u64)hi << 32) | lo;
}
static inline void wrmsr(u32 msr, u64 v)
{
    __asm__ volatile("wrmsr" : : "c"(msr), "a"((u32)v), "d"((u32)(v >> 32)));
}
static inline u64 rdtsc(void)
{
    u32 lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((u64)hi << 32) | lo;
}
static inline void cpuid(u32 leaf, u32 sub, u32 *a, u32 *b, u32 *c, u32 *d)
{
    __asm__ volatile("cpuid" : "=a"(*a), "=b"(*b), "=c"(*c), "=d"(*d) : "a"(leaf), "c"(sub));
}
static inline u64 read_cr0(void) { u64 v; __asm__ volatile("mov %%cr0, %0" : "=r"(v)); return v; }
static inline u64 read_cr2(void) { u64 v; __asm__ volatile("mov %%cr2, %0" : "=r"(v)); return v; }
static inline u64 read_cr3(void) { u64 v; __asm__ volatile("mov %%cr3, %0" : "=r"(v)); return v; }
static inline u64 read_cr4(void) { u64 v; __asm__ volatile("mov %%cr4, %0" : "=r"(v)); return v; }
static inline void write_cr0(u64 v) { __asm__ volatile("mov %0, %%cr0" : : "r"(v)); }
static inline void write_cr3(u64 v) { __asm__ volatile("mov %0, %%cr3" : : "r"(v) : "memory"); }
static inline void write_cr4(u64 v) { __asm__ volatile("mov %0, %%cr4" : : "r"(v)); }
static inline void invlpg(u64 va) { __asm__ volatile("invlpg (%0)" : : "r"(va) : "memory"); }
static inline void cpu_halt(void) { __asm__ volatile("hlt"); }

static inline void irq_disable(void) { __asm__ volatile("cli"); }
static inline void irq_enable(void)  { __asm__ volatile("sti"); }
static inline u64 irq_save(void)
{
    u64 f;
    __asm__ volatile("pushfq; popq %0; cli" : "=r"(f) : : "memory");
    return f;
}
static inline void irq_restore(u64 f)
{
    if (f & 0x200)
        irq_enable();
}
static inline bool irqs_enabled(void)
{
    u64 f;
    __asm__ volatile("pushfq; popq %0" : "=r"(f) : : "memory");
    return (f & 0x200) != 0;
}

#define MSR_APIC_BASE      0x0000001B
#define MSR_PAT            0x00000277
#define MSR_EFER           0xC0000080
#define MSR_STAR           0xC0000081
#define MSR_LSTAR          0xC0000082
#define MSR_SFMASK         0xC0000084
#define MSR_FS_BASE        0xC0000100
#define MSR_GS_BASE        0xC0000101
#define MSR_KERNEL_GS_BASE 0xC0000102

/* ---- spinlock -----------------------------------------------------------
 * There are very few of these. A lock here means "global, slow path": the
 * shared page pool, the log, the ARP table. Everything on a hot path is
 * owned by one core and needs none.
 */
struct spinlock { u32 locked; };

static inline void spin_lock(struct spinlock *l)
{
    while (atomic_xchg(&l->locked, 1))
        while (atomic_load_relaxed(&l->locked))
            cpu_relax();
}
static inline void spin_unlock(struct spinlock *l) { atomic_store_release(&l->locked, 0); }
static inline u64 spin_lock_irqsave(struct spinlock *l)
{
    u64 f = irq_save();
    spin_lock(l);
    return f;
}
static inline void spin_unlock_irqrestore(struct spinlock *l, u64 f)
{
    spin_unlock(l);
    irq_restore(f);
}

/* ---- intrusive list ---------------------------------------------------- */
struct list { struct list *prev, *next; };

static inline void list_init(struct list *h) { h->prev = h->next = h; }
static inline bool list_empty(const struct list *h) { return h->next == h; }
static inline void list_add(struct list *h, struct list *n)        /* at the front */
{
    n->next = h->next; n->prev = h; h->next->prev = n; h->next = n;
}
static inline void list_add_tail(struct list *h, struct list *n)
{
    n->prev = h->prev; n->next = h; h->prev->next = n; h->prev = n;
}
static inline void list_del(struct list *n)
{
    n->prev->next = n->next; n->next->prev = n->prev; n->prev = n->next = n;
}
#define list_entry(p, type, member) container_of(p, type, member)
#define list_for_each(pos, head) \
    for (struct list *pos = (head)->next; pos != (head); pos = pos->next)
#define list_for_each_safe(pos, tmp, head) \
    for (struct list *pos = (head)->next, *tmp = pos->next; pos != (head); pos = tmp, tmp = pos->next)

#endif
