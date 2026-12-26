/*
 * ringbench: what a kernel entry costs, and what a ring saves.
 *
 * The same number of no-op operations is pushed through a rime_ring three
 * ways:
 *
 *   one by one   submit one, enter the kernel, collect one: the shape of a
 *                classic read()/write() loop
 *   batched      fill the submission queue, enter the kernel once for the
 *                whole batch, collect the completions from shared memory
 *   polled       a ring set up with RIME_SETUP_KPOLL: another core runs the
 *                kernel's half of the ring, so this program only ever
 *                writes to and reads from shared memory. No kernel entries
 *                at all, and the two cores are on the ring at the same time
 *
 *     ringbench [operations]
 */
#include "rime.h"

static u64 run_single(struct uring *r, u64 ops)
{
    struct rime_cqe c;
    u64 t0 = sys_clock();
    for (u64 i = 0; i < ops; i++) {
        struct rime_sqe *s = uring_sqe(r);
        s->op = RIME_OP_NOP;
        s->user_data = i;
        uring_wait(r, 1, 0);
        while (!uring_peek(r, &c))
            ;
    }
    return sys_clock() - t0;
}

static u64 run_batched(struct uring *r, u64 ops, u32 batch)
{
    struct rime_cqe c;
    u64 t0 = sys_clock();
    for (u64 done = 0; done < ops;) {
        u32 n = 0;
        while (n < batch && done + n < ops) {
            struct rime_sqe *s = uring_sqe(r);
            if (!s)
                break;
            s->op = RIME_OP_NOP;
            s->user_data = done + n;
            n++;
        }
        uring_wait(r, n, 0);
        for (u32 got = 0; got < n;)
            if (uring_peek(r, &c))
                got++;
        done += n;
    }
    return sys_clock() - t0;
}

static u64 run_polled(struct uring *r, u64 ops, u32 batch)
{
    struct rime_cqe c;
    u64 t0 = sys_clock();
    for (u64 done = 0; done < ops;) {
        u32 n = 0;
        while (n < batch && done + n < ops) {
            struct rime_sqe *s = uring_sqe(r);
            if (!s)
                break;
            s->op = RIME_OP_NOP;
            s->user_data = done + n;
            n++;
        }
        uring_submit(r);                    /* a store and a barrier; a kick only if the poller sleeps */
        for (u32 got = 0; got < n;) {
            if (uring_peek(r, &c))
                got++;
            else
                cpu_relax();                /* spin in user space; the kernel comes to us */
        }
        done += n;
    }
    return sys_clock() - t0;
}

static void report(const char *name, u64 ns, u64 ops, u64 entries)
{
    printf("  %-11s %8llu ns/op  %10llu ops/s  %8llu kernel entries\n", name, ns / ops,
           ns ? ops * 1000000000ull / ns : 0, entries);
}

int main(int argc, char **argv)
{
    u64 ops = argc > 1 ? strtou64(argv[1], NULL, 10) : 20000;
    struct uring ring, polled;
    struct rime_sys_cpu before[16], after[16];
    u32 me = 0;

    if (ops < 64)
        ops = 64;
    if (uring_init(&ring, 64, 0) < 0 || uring_init(&polled, 64, RIME_SETUP_KPOLL) < 0) {
        print("ringbench: cannot create rings\n");
        return 1;
    }
    printf("ringbench: %llu no-op operations each way\n", ops);

    /* Count this core's system calls across each run to show the entries. */
    #define SNAP(a) sys_sysinfo(CAP_SYSINFO, SYSINFO_CPUS, a, sizeof a)
    #define ENTRIES() (SNAP(after), after[me].syscalls - before[me].syscalls - 1)
    s64 got = SNAP(before);
    bool have_stats = got > 0;
    if (have_stats) {                       /* find our core: the one whose counter moved */
        SNAP(after);
        for (u32 i = 0; i < (u32)got / sizeof before[0]; i++)
            if (after[i].syscalls != before[i].syscalls)
                me = i;
    }

    if (have_stats)
        SNAP(before);
    u64 ns = run_single(&ring, ops);
    report("one by one", ns, ops, have_stats ? ENTRIES() : ops);

    if (have_stats)
        SNAP(before);
    ns = run_batched(&ring, ops, 64);
    report("batched", ns, ops, have_stats ? ENTRIES() : ops / 64);

    if (have_stats)
        SNAP(before);
    ns = run_polled(&polled, ops, 64);
    report("polled", ns, ops, have_stats ? ENTRIES() : 0);
    if (polled.service_cpu != me)
        printf("  (the polled ring was serviced by core %u while this program ran on core %u)\n",
               polled.service_cpu, me);
    else
        print("  (only one core: the polled ring was drained from this core's own tick)\n");
    return 0;
}
