/*
 * Rime OS :: basic types, shared by the kernel and user space.
 *
 * Nothing here depends on a C library or on the host's data model: `long`
 * is never used (it is 32 bits on some x86-64 toolchains, 64 on others).
 */
#ifndef RIME_TYPES_H
#define RIME_TYPES_H

typedef unsigned char      u8;
typedef unsigned short     u16;
typedef unsigned int       u32;
typedef unsigned long long u64;
typedef signed char        s8;
typedef short              s16;
typedef int                s32;
typedef long long          s64;

typedef u64 usize;
typedef s64 ssize;
typedef u64 uptr;

typedef _Bool bool;
#define true  1
#define false 0
#define NULL  ((void *)0)

typedef __builtin_va_list va_list;
#define va_start(ap, last) __builtin_va_start(ap, last)
#define va_arg(ap, type)   __builtin_va_arg(ap, type)
#define va_end(ap)         __builtin_va_end(ap)

_Static_assert(sizeof(u8) == 1 && sizeof(u16) == 2 && sizeof(u32) == 4 && sizeof(u64) == 8, "integer widths");
_Static_assert(sizeof(void *) == 8, "Rime OS is 64-bit only");

#define U32_MAX 0xFFFFFFFFu
#define U64_MAX 0xFFFFFFFFFFFFFFFFull
#define S32_MAX 0x7FFFFFFF
#define S32_MIN (-S32_MAX - 1)
#define S64_MAX 0x7FFFFFFFFFFFFFFFll
#define S64_MIN (-S64_MAX - 1)

#define offsetof(type, member) __builtin_offsetof(type, member)
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))

#define ALIGN_UP(x, a)   ((((u64)(x)) + ((u64)(a) - 1)) & ~((u64)(a) - 1))
#define ALIGN_DOWN(x, a) (((u64)(x)) & ~((u64)(a) - 1))
#define IS_POW2(x)       ((x) != 0 && (((x) & ((x) - 1)) == 0))
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))

#define likely(x)   __builtin_expect(!!(x), 1)
#define unlikely(x) __builtin_expect(!!(x), 0)

#define PACKED        __attribute__((packed))
#define ALIGNED(n)    __attribute__((aligned(n)))
#define UNUSED        __attribute__((unused))
#define NOINLINE      __attribute__((noinline))
#define ALWAYS_INLINE inline __attribute__((always_inline))
#define NORETURN      _Noreturn
#define PRINTF_LIKE(f, a) __attribute__((format(gnu_printf, f, a)))

#define CACHE_LINE 64
#define PAGE_SIZE  4096ull
#define PAGE_SHIFT 12

/* Network byte order. */
static inline u16 bswap16(u16 v) { return __builtin_bswap16(v); }
static inline u32 bswap32(u32 v) { return __builtin_bswap32(v); }
static inline u64 bswap64(u64 v) { return __builtin_bswap64(v); }
#define htons(v) bswap16(v)
#define ntohs(v) bswap16(v)
#define htonl(v) bswap32(v)
#define ntohl(v) bswap32(v)

/*
 * Atomics. These are the GCC __atomic builtins with the ordering spelled out
 * at every use, because the ordering is the whole point of rime_ring.
 */
#define atomic_load(p)             __atomic_load_n((p), __ATOMIC_SEQ_CST)
#define atomic_load_acquire(p)     __atomic_load_n((p), __ATOMIC_ACQUIRE)
#define atomic_load_relaxed(p)     __atomic_load_n((p), __ATOMIC_RELAXED)
#define atomic_store(p, v)         __atomic_store_n((p), (v), __ATOMIC_SEQ_CST)
#define atomic_store_release(p, v) __atomic_store_n((p), (v), __ATOMIC_RELEASE)
#define atomic_store_relaxed(p, v) __atomic_store_n((p), (v), __ATOMIC_RELAXED)
#define atomic_add(p, v)           __atomic_add_fetch((p), (v), __ATOMIC_SEQ_CST)
#define atomic_sub(p, v)           __atomic_sub_fetch((p), (v), __ATOMIC_SEQ_CST)
#define atomic_fetch_add(p, v)     __atomic_fetch_add((p), (v), __ATOMIC_SEQ_CST)
#define atomic_fetch_or(p, v)      __atomic_fetch_or((p), (v), __ATOMIC_SEQ_CST)
#define atomic_fetch_and(p, v)     __atomic_fetch_and((p), (v), __ATOMIC_SEQ_CST)
#define atomic_xchg(p, v)          __atomic_exchange_n((p), (v), __ATOMIC_SEQ_CST)
#define atomic_cas(p, expected, desired) \
    __atomic_compare_exchange_n((p), (expected), (desired), false, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST)

/* Full barrier: orders a preceding store against a following load (x86 TSO
 * allows exactly that one reordering, through the store buffer). */
#define smp_mb()      __asm__ volatile("mfence" ::: "memory")
#define cpu_relax()   __asm__ volatile("pause")
#define barrier()     __asm__ volatile("" ::: "memory")

#endif
