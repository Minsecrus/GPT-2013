/*
 * init: the first process. It holds a capability for everything, hands the
 * shell what a shell needs, and starts it again if it ever exits.
 */
#include "rime.h"

int main(int argc, char **argv)
{
    static const cap_t caps[CAP_SPAWN_SLOTS] = {
        [CAP_CONSOLE] = CAP_CONSOLE, [CAP_FS] = CAP_FS,   [CAP_MEM] = CAP_MEM,
        [CAP_SYSINFO] = CAP_SYSINFO, [CAP_NET] = CAP_NET, [CAP_CPUSET] = CAP_CPUSET,
    };

    for (;;) {
        cap_t sh = rime_spawn("bin/sh", "sh", caps, CAP_SPAWN_SLOTS, CAP_NULL, 0);
        if (sh < 0) {
            printf("init: cannot start the shell: %s\n", rime_strerror(sh));
            return 1;
        }
        s32 code = rime_wait(sh);
        sys_cap_drop(sh);
        if (code != 0)
            printf("init: shell exited with %d, restarting\n", code);
    }
}
