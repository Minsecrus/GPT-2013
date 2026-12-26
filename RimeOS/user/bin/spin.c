/*
 * spin: burn CPU for a while, to watch per-core load and preemption.
 *
 *     spin [seconds]
 *     on 2 spin 5        -- loads core 2 and nothing else
 */
#include "rime.h"

int main(int argc, char **argv)
{
    u64 seconds = argc > 1 ? strtou64(argv[1], NULL, 10) : 3;
    u64 end = sys_clock() + seconds * 1000000000ull;
    volatile u64 work = 0;

    printf("spin: busy for %llu s\n", seconds);
    while (sys_clock() < end)
        for (int i = 0; i < 200000; i++)
            work += (u64)i * 2654435761u;
    printf("spin: done (%llu)\n", work & 0xFFFF);
    return 0;
}
