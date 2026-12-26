/*
 * memstress: take memory from the pool until it refuses, checking every
 * page on the way, then give it all back.
 *
 *     memstress [MiB]           stop after that much (default 64)
 *     limit 8 memstress         watch the pool's limit bite at 8 MiB
 *
 * Each block is a frame capability mapped into the address space; freeing
 * it is unmapping it and dropping the capability.
 */
#include "rime.h"

#define BLOCK_PAGES 256             /* 1 MiB */
#define MAX_BLOCKS  1024

static struct {
    cap_t frame;
    u64 va;
} blocks[MAX_BLOCKS];

static u64 pattern(u64 block, u64 page)
{
    u64 x = (block << 20) ^ (page * 0x9E3779B97F4A7C15ull) ^ 0x52494D45ull;
    x ^= x >> 29;
    return x * 0xBF58476D1CE4E5B9ull;
}

int main(int argc, char **argv)
{
    u64 want = argc > 1 ? strtou64(argv[1], NULL, 10) : 64;
    u64 n = 0, bad = 0;
    s64 err = 0;
    u64 t0 = sys_clock();

    if (want > MAX_BLOCKS)
        want = MAX_BLOCKS;
    for (; n < want; n++) {
        cap_t f = sys_frame_alloc(CAP_MEM, BLOCK_PAGES);
        if (f < 0) {
            err = f;
            break;
        }
        s64 va = sys_vm_map(f, 0, 0, BLOCK_PAGES, VM_R | VM_W);
        if (va < 0) {
            sys_cap_drop(f);
            err = va;
            break;
        }
        blocks[n].frame = f;
        blocks[n].va = (u64)va;
        for (u64 p = 0; p < BLOCK_PAGES; p++) {
            u64 *q = (u64 *)(va + p * PAGE_SIZE);
            if (q[0] | q[511])              /* fresh memory must arrive zeroed */
                bad++;
            q[0] = pattern(n, p);
            q[511] = ~pattern(n, p);
        }
    }
    printf("memstress: got %llu MiB", n);
    if (err)
        printf(", then the pool said: %s", rime_strerror(err));
    print("\n");

    for (u64 i = 0; i < n; i++) {
        for (u64 p = 0; p < BLOCK_PAGES; p++) {
            u64 *q = (u64 *)(blocks[i].va + p * PAGE_SIZE);
            if (q[0] != pattern(i, p) || q[511] != ~pattern(i, p))
                bad++;
        }
        sys_vm_unmap(blocks[i].va, BLOCK_PAGES);
        sys_cap_drop(blocks[i].frame);
    }
    printf("memstress: verified and released %llu pages in %llu ms, %llu errors\n", n * BLOCK_PAGES,
           (sys_clock() - t0) / 1000000, bad);
    return bad ? 1 : 0;
}
