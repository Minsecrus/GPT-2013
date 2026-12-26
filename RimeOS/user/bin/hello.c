/*
 * hello: the smallest useful program. Prints its arguments and a few facts
 * about where it is running.
 */
#include "rime.h"

int main(int argc, char **argv)
{
    struct rime_sys_system sys;

    printf("hello from user space");
    for (int i = 1; i < argc; i++)
        printf(" %s", argv[i]);
    printf("\n");
    if (sys_sysinfo(CAP_SYSINFO, SYSINFO_SYSTEM, &sys, sizeof sys) > 0)
        printf("Rime OS v%s, %u cores, up %llu ms\n", sys.version, sys.ncpus, sys.uptime_ns / 1000000);
    else
        printf("(no sysinfo capability: that is all I can tell you)\n");
    return 0;
}
