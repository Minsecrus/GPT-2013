/*
 * crash: do something forbidden, on purpose.
 *
 *     crash null     write through a null pointer
 *     crash kernel   read kernel memory
 *     crash priv     execute a privileged instruction
 *     crash exec     jump into the stack (data is not executable)
 *     crash stack    recurse until the stack runs out
 *
 * The kernel should kill this process, say why, and carry on as if nothing
 * had happened.
 */
#include "rime.h"

static volatile int depth;

static int recurse(int n)
{
    volatile char pad[4096];
    pad[0] = (char)n;
    depth = n;
    if (depth < 0)                      /* never true, but the compiler cannot know */
        return 0;
    return recurse(n + 1) + pad[0];
}

int main(int argc, char **argv)
{
    const char *how = argc > 1 ? argv[1] : "null";

    printf("crash: about to try \"%s\"\n", how);
    if (!strcmp(how, "null")) {
        *(volatile int *)0 = 42;
    } else if (!strcmp(how, "kernel")) {
        printf("%d\n", *(volatile int *)0xFFFFFFFF80100000ull);
    } else if (!strcmp(how, "priv")) {
        __asm__ volatile("cli");
    } else if (!strcmp(how, "exec")) {
        u8 code[16] = { 0xC3 };         /* ret */
        ((void (*)(void))code)();
    } else if (!strcmp(how, "stack")) {
        return recurse(0);
    } else {
        print("usage: crash null|kernel|priv|exec|stack\n");
        return 1;
    }
    print("crash: still alive?! the kernel let that through\n");
    return 2;
}
