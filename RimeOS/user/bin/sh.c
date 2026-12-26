/*
 * sh: the Rime OS shell.
 *
 * Built-ins look at the system through the capabilities the shell holds;
 * anything else is looked up in /bin and started as a new process. Three
 * prefixes decide how a program is started:
 *
 *     on <core> prog ...            run it on another core
 *     without <cap>[,<cap>] prog    do not hand it those capabilities
 *     limit <MiB> prog ...          give it its own memory pool of that size
 */
#include "rime.h"

#define PROMPT "rime@neu-408:/# "

static struct uring ring;               /* the shell's own ring, for waiting on two things at once */
static char typeahead[128];
static int typeahead_len;

/* ---- helpers ------------------------------------------------------------ */

static const char *const cap_slot_names[CAP_SPAWN_SLOTS] = {
    [CAP_CONSOLE] = "console", [CAP_FS] = "fs",   [CAP_MEM] = "mem",
    [CAP_SYSINFO] = "sysinfo", [CAP_NET] = "net", [CAP_CPUSET] = "cpuset",
};

static void rights_string(u32 r, char *out)
{
    out[0] = r & CAP_R_READ ? 'r' : '-';
    out[1] = r & CAP_R_WRITE ? 'w' : '-';
    out[2] = r & CAP_R_EXEC ? 'x' : '-';
    out[3] = r & CAP_R_GRANT ? 'g' : '-';
    out[4] = r & CAP_R_MANAGE ? 'm' : '-';
    out[5] = 0;
}

/* ---- built-ins ---------------------------------------------------------- */

static void cmd_help(void)
{
    print("built-in commands\n"
          "  help              this text\n"
          "  ps                processes, and the core each one lives on\n"
          "  cores             per-core load and counters\n"
          "  mem               physical memory\n"
          "  caps              this shell's capability table\n"
          "  ls, cat <file>    the boot file system\n"
          "  dmesg             kernel log\n"
          "  net               interface status and counters\n"
          "  ifconfig <ip> [<netmask> [<gateway>]]\n"
          "  ping <ip> [<count>]\n"
          "  bpf ...           packet programs on the receive path (\"bpf help\")\n"
          "  monitor on|off    Kernel Monitor strip (also F1)\n"
          "  uptime, clear, echo, exit\n"
          "programs (everything under bin/, see ls)\n"
          "  hello  spin [s]  memstress [MiB]  crash <how>  ringbench [ops]  udpecho [-p] [port]\n"
          "starting programs\n"
          "  <prog> [args]                 run it and wait; Ctrl-C kills it\n"
          "  on <core> <prog> ...          run it on another core\n"
          "  without <cap>[,..] <prog> ..  withhold capabilities: console fs sysinfo net cpuset\n"
          "  limit <MiB> <prog> ...        give it a memory pool of its own\n");
}

static void cmd_ps(void)
{
    static struct rime_sys_proc procs[MAX(1, 64)];
    s64 n = sys_sysinfo(CAP_SYSINFO, SYSINFO_PROCS, procs, sizeof procs);
    if (n < 0) {
        printf("ps: %s\n", rime_strerror(n));
        return;
    }
    print(ANSI_DIM "  PID CORE  STATE     MEM KiB   CPU ms  SYSCALLS  CAPS  NAME\n" ANSI_RESET);
    for (u32 i = 0; i < n / sizeof procs[0]; i++) {
        struct rime_sys_proc *p = &procs[i];
        printf("%5u %4u  %-8s %8llu %8llu %9llu %5u  %s\n", p->pid, p->cpu,
               p->state == RIME_PROC_RUNNING ? "ready" : "sleeping", p->pages * 4, p->cpu_ns / 1000000,
               p->syscalls, p->ncaps, p->name);
    }
}

static void cmd_cores(void)
{
    struct rime_sys_cpu a[16], b[16];
    s64 n = sys_sysinfo(CAP_SYSINFO, SYSINFO_CPUS, a, sizeof a);
    if (n < 0) {
        printf("cores: %s\n", rime_strerror(n));
        return;
    }
    rime_sleep_ns(200000000);
    sys_sysinfo(CAP_SYSINFO, SYSINFO_CPUS, b, sizeof b);
    print(ANSI_DIM " CORE APIC  LOAD  SWITCHES      IRQS  SYSCALLS  RING OPS  MSGS IN  PAGE CACHE\n" ANSI_RESET);
    for (u32 i = 0; i < n / sizeof a[0]; i++) {
        u64 busy = b[i].busy_ns - a[i].busy_ns, idle = b[i].idle_ns - a[i].idle_ns;
        u64 load = busy + idle ? busy * 100 / (busy + idle) : 0;
        printf("%5u %4u %4llu%% %9llu %9llu %9llu %9llu %8llu %11llu\n", b[i].id, b[i].apic_id, load,
               b[i].switches, b[i].irqs, b[i].syscalls, b[i].ring_ops, b[i].msgs_in, b[i].page_cache);
    }
}

static void cmd_mem(void)
{
    struct rime_sys_system s;
    struct cap_info pool;
    if (sys_sysinfo(CAP_SYSINFO, SYSINFO_SYSTEM, &s, sizeof s) < 0) {
        print("mem: no sysinfo capability\n");
        return;
    }
    printf("physical  %llu MiB total, %llu MiB free\n", s.total_pages >> 8, s.free_pages >> 8);
    if (sys_cap_info(CAP_MEM, &pool) == 0)
        printf("my pool   %llu MiB limit, %llu KiB charged\n", pool.a >> 8, pool.b * 4);
}

static void cmd_caps(void)
{
    print(ANSI_DIM " SLOT  TYPE      RIGHTS  DETAIL\n" ANSI_RESET);
    for (cap_t c = 0; c < 64; c++) {
        struct cap_info i;
        char r[8];
        if (sys_cap_info(c, &i) != 0)
            continue;
        rights_string(i.rights, r);
        printf("%5d  %-9s %s   ", c, rime_cap_type_name(i.type), r);
        switch (i.type) {
        case CAP_T_MEMPOOL:
            printf("limit %llu MiB, used %llu KiB", i.a >> 8, i.b * 4);
            break;
        case CAP_T_FRAME:
            printf("%llu pages", i.a);
            break;
        case CAP_T_PROC:
            printf("pid %llu%s", i.a, i.b ? ", exited" : "");
            break;
        case CAP_T_FILE:
            printf("%llu bytes", i.a);
            break;
        case CAP_T_RING:
            printf("%llu entries, %llu completions", i.a, i.b);
            break;
        case CAP_T_UDP:
            printf("port %llu", i.a);
            break;
        }
        print("\n");
    }
}

static void cmd_ls(void)
{
    struct rime_dirent d;
    for (u32 i = 0; sys_readdir(CAP_FS, i, &d) == 0; i++)
        printf("%8llu  %s\n", d.size, d.name);
}

static void cmd_cat(const char *name)
{
    char buf[512];
    cap_t f = sys_open(CAP_FS, name);
    if (f < 0) {
        printf("cat: %s: %s\n", name, rime_strerror(f));
        return;
    }
    for (u64 off = 0;;) {
        s32 n = rime_read(f, buf, sizeof buf, off);
        if (n <= 0)
            break;
        rime_write(CAP_CONSOLE, buf, (u32)n);
        off += (u64)n;
    }
    sys_cap_drop(f);
}

static void cmd_dmesg(void)
{
    enum { SIZE = 16384 };
    char *buf = malloc(SIZE);
    if (!buf)
        return;
    s64 n = sys_sysinfo(CAP_SYSINFO, SYSINFO_DMESG, buf, SIZE);
    if (n < 0)
        printf("dmesg: %s\n", rime_strerror(n));
    else
        for (s64 off = 0; off < n; off += 512)
            rime_write(CAP_CONSOLE, buf + off, (u32)(n - off < 512 ? n - off : 512));
    free(buf);
}

static void cmd_uptime(void)
{
    u64 s = sys_clock() / 1000000000ull;
    printf("up %02llu:%02llu:%02llu\n", s / 3600, s / 60 % 60, s % 60);
}

static void cmd_net(void)
{
    struct rime_sys_net n;
    char ip[16], mask[16], gw[16];
    if (sys_sysinfo(CAP_SYSINFO, SYSINFO_NET, &n, sizeof n) < 0) {
        print("net: no sysinfo capability\n");
        return;
    }
    printf("eth0  %02x:%02x:%02x:%02x:%02x:%02x  link %s", n.mac[0], n.mac[1], n.mac[2], n.mac[3],
           n.mac[4], n.mac[5], n.link_up ? "up" : "down");
    if (n.link_up)
        printf(", %u Mb/s", n.speed_mbps);
    printf(", %u queue%s\n", n.nqueues, n.nqueues == 1 ? "" : "s");
    printf("      inet %s  netmask %s  gateway %s\n", format_ip(ip, sizeof ip, n.ip),
           format_ip(mask, sizeof mask, n.netmask), format_ip(gw, sizeof gw, n.gateway));
    printf("      rx %llu packets, %llu bytes   tx %llu packets, %llu bytes   dropped %llu\n", n.rx_packets,
           n.rx_bytes, n.tx_packets, n.tx_bytes, n.rx_dropped);
    printf("      rx per queue:");
    for (u32 i = 0; i < n.nqueues && i < 8; i++)
        printf(" %llu", n.per_queue_rx[i]);
    print("\n");
    if (n.hook_attached) {
        u64 runs = n.hook_pass + n.hook_drop + n.hook_tx;
        printf("      hook: pass %llu, drop %llu, tx %llu", n.hook_pass, n.hook_drop, n.hook_tx);
        if (runs)
            printf(", %llu ns per packet", n.hook_ns / runs);
        print("\n");
    } else {
        print("      hook: none attached\n");
    }
}

static void cmd_ifconfig(int argc, char **argv)
{
    struct rime_net_config cfg = { 0, htonl(0xFFFFFF00), 0 };
    if (argc < 2 || !(cfg.ip = parse_ipv4(argv[1], NULL))) {
        print("usage: ifconfig <ip> [<netmask> [<gateway>]]\n");
        return;
    }
    if (argc > 2)
        cfg.netmask = parse_ipv4(argv[2], NULL);
    if (argc > 3)
        cfg.gateway = parse_ipv4(argv[3], NULL);
    s64 r = sys_net_config(CAP_NET, &cfg);
    if (r < 0)
        printf("ifconfig: %s\n", rime_strerror(r));
}

static void cmd_ping(int argc, char **argv)
{
    char ipstr[16];
    u32 ip = argc > 1 ? parse_ipv4(argv[1], NULL) : 0;
    u32 count = argc > 2 ? (u32)strtou64(argv[2], NULL, 10) : 4;
    u32 ok = 0;
    if (!ip) {
        print("usage: ping <ip> [<count>]\n");
        return;
    }
    format_ip(ipstr, sizeof ipstr, ip);
    for (u32 seq = 1; seq <= count; seq++) {
        u64 rtt = 0;
        s32 r = rime_ping(CAP_NET, ip, seq, 1000000000ull, &rtt);
        if (r >= 0) {
            printf("64 bytes from %s: icmp_seq=%u ttl=%d time=%llu.%03llu ms\n", ipstr, seq, r,
                   rtt / 1000000, rtt / 1000 % 1000);
            ok++;
        } else {
            printf("ping %s: icmp_seq=%u: %s\n", ipstr, seq, rime_strerror(r));
            if (r != -E_TIMEDOUT && r != -E_UNREACH)
                return;
        }
        if (seq < count)
            rime_sleep_ns(r >= 0 ? 300000000 : 0);
    }
    printf("%u sent, %u received\n", count, ok);
}

/* ---- running programs --------------------------------------------------- */

enum { UD_WAIT = 1, UD_KEY = 2, UD_CANCEL = 3 };

/* Wait for the child while also watching the keyboard: Ctrl-C kills it, and
 * anything else typed meanwhile is kept for the next prompt. */
static s32 wait_foreground(cap_t proc)
{
    char key;
    bool key_pending = false, done = false;
    s32 code = 0;
    struct rime_sqe *s = uring_sqe(&ring);
    s->op = RIME_OP_WAIT;
    s->cap = proc;
    s->user_data = UD_WAIT;

    while (!done) {
        if (!key_pending) {
            s = uring_sqe(&ring);
            s->op = RIME_OP_READ;
            s->cap = CAP_CONSOLE;
            s->addr = (u64)&key;
            s->len = 1;
            s->user_data = UD_KEY;
            key_pending = true;
        }
        uring_wait(&ring, 1, 0);
        struct rime_cqe c;
        while (uring_peek(&ring, &c)) {
            if (c.user_data == UD_WAIT) {
                code = c.res;
                done = true;
            } else if (c.user_data == UD_KEY) {
                key_pending = false;
                if (c.res == 1 && key == 3) {
                    print("^C\n");
                    sys_kill(proc);
                } else if (c.res == 1 && typeahead_len < (int)sizeof typeahead) {
                    typeahead[typeahead_len++] = key;
                }
            }
        }
    }
    if (key_pending) {                  /* take our reader off the console again */
        s = uring_sqe(&ring);
        s->op = RIME_OP_CANCEL;
        s->addr = UD_KEY;
        s->user_data = UD_CANCEL;
        uring_wait(&ring, 2, 0);
        struct rime_cqe c;
        while (uring_peek(&ring, &c))
            if (c.user_data == UD_KEY && c.res == 1 && typeahead_len < (int)sizeof typeahead)
                typeahead[typeahead_len++] = key;
    }
    return code;
}

static void run_program(int argc, char **argv)
{
    cap_t caps[CAP_SPAWN_SLOTS] = {
        [CAP_CONSOLE] = CAP_CONSOLE, [CAP_FS] = CAP_FS,   [CAP_MEM] = CAP_MEM,
        [CAP_SYSINFO] = CAP_SYSINFO, [CAP_NET] = CAP_NET, [CAP_CPUSET] = CAP_CPUSET,
    };
    cap_t cpuset = CAP_NULL, pool = CAP_NULL;
    u32 core = 0;

    /* prefixes, in any order */
    for (;;) {
        if (argc >= 3 && strcmp(argv[0], "on") == 0) {
            core = (u32)strtou64(argv[1], NULL, 10);
            cpuset = CAP_CPUSET;
        } else if (argc >= 3 && strcmp(argv[0], "without") == 0) {
            for (const char *p = argv[1]; *p;) {
                usize len = 0;
                while (p[len] && p[len] != ',')
                    len++;
                bool found = false;
                for (u32 i = 0; i < CAP_SPAWN_SLOTS; i++) {
                    if (i != CAP_MEM && strlen(cap_slot_names[i]) == len &&
                        memcmp(cap_slot_names[i], p, len) == 0) {
                        caps[i] = CAP_NULL;
                        found = true;
                    }
                }
                if (!found) {
                    printf("without: unknown capability \"%.*s\"\n", (int)len, p);
                    return;
                }
                p += len + (p[len] == ',');
            }
        } else if (argc >= 3 && strcmp(argv[0], "limit") == 0) {
            u64 mib = strtou64(argv[1], NULL, 10);
            pool = sys_mempool_split(CAP_MEM, mib * 256);
            if (pool < 0) {
                printf("limit: %s\n", rime_strerror(pool));
                return;
            }
            caps[CAP_MEM] = pool;
        } else {
            break;
        }
        argc -= 2;
        argv += 2;
    }

    char path[48], args[512];
    usize n = 0;
    snprintf(path, sizeof path, "bin/%s", argv[0]);
    for (int i = 0; i < argc && n < sizeof args - 1; i++)
        n += (usize)snprintf(args + n, sizeof args - n, i ? " %s" : "%s", argv[i]);

    cap_t proc = rime_spawn(path, args, caps, CAP_SPAWN_SLOTS, cpuset, core);
    if (proc == -E_NOENT)
        printf("%s: no such command (try \"help\")\n", argv[0]);
    else if (proc < 0)
        printf("%s: %s\n", argv[0], rime_strerror(proc));
    else {
        s32 code = wait_foreground(proc);
        if (code != 0)
            printf(ANSI_DIM "[%s exited with %d%s%s]\n" ANSI_RESET, argv[0], code, code < 0 ? ": " : "",
                   code < 0 ? rime_strerror(code) : "");
        sys_cap_drop(proc);
    }
    if (pool >= 0)
        sys_cap_drop(pool);
}

static void execute(char *line)
{
    char *argv[24];
    int argc = 0;
    for (char *p = line; *p && argc < 23;) {
        while (*p == ' ')
            *p++ = 0;
        if (!*p)
            break;
        argv[argc++] = p;
        while (*p && *p != ' ')
            p++;
    }
    argv[argc] = NULL;
    if (argc == 0)
        return;

    const char *c = argv[0];
    if (!strcmp(c, "help"))
        cmd_help();
    else if (!strcmp(c, "ps"))
        cmd_ps();
    else if (!strcmp(c, "cores"))
        cmd_cores();
    else if (!strcmp(c, "mem"))
        cmd_mem();
    else if (!strcmp(c, "caps"))
        cmd_caps();
    else if (!strcmp(c, "ls"))
        cmd_ls();
    else if (!strcmp(c, "cat") && argc > 1)
        cmd_cat(argv[1]);
    else if (!strcmp(c, "dmesg"))
        cmd_dmesg();
    else if (!strcmp(c, "uptime"))
        cmd_uptime();
    else if (!strcmp(c, "net"))
        cmd_net();
    else if (!strcmp(c, "ifconfig"))
        cmd_ifconfig(argc, argv);
    else if (!strcmp(c, "ping"))
        cmd_ping(argc, argv);
    else if (!strcmp(c, "bpf"))
        bpf_command(argc, argv);
    else if (!strcmp(c, "clear"))
        print("\x1b[2J\x1b[H");
    else if (!strcmp(c, "monitor"))
        print(argc > 1 && !strcmp(argv[1], "off") ? "\x1b[?99l" : "\x1b[?99h");
    else if (!strcmp(c, "echo")) {
        for (int i = 1; i < argc; i++)
            printf(i > 1 ? " %s" : "%s", argv[i]);
        print("\n");
    } else if (!strcmp(c, "exit"))
        sys_exit(0);
    else
        run_program(argc, argv);
}

/* readline() with whatever was typed while a program ran already filled in */
static int read_command(char *buf, int size)
{
    int n = 0;
    for (int i = 0; i < typeahead_len; i++) {
        char c = typeahead[i];
        if (c == '\n') {                /* a whole line was typed ahead: run it */
            memmove(typeahead, typeahead + i + 1, (usize)(typeahead_len - i - 1));
            typeahead_len -= i + 1;
            buf[n] = 0;
            printf("%s\n", buf);
            return n;
        }
        if (c >= 0x20 && n < size - 1)
            buf[n++] = c;
    }
    typeahead_len = 0;
    buf[n] = 0;
    print(buf);
    for (;;) {
        int c = getchar();
        if (c < 0)
            return -1;
        if (c == '\n') {
            print("\n");
            buf[n] = 0;
            return n;
        }
        if (c == '\b' || c == 0x7F) {
            if (n) {
                n--;
                print("\b \b");
            }
        } else if (c == 3) {
            print("^C\n");
            return 0;
        } else if (c >= 0x20 && n < size - 1) {
            char echo[2] = { (char)c, 0 };
            buf[n++] = (char)c;
            print(echo);
        }
    }
}

int main(int argc, char **argv)
{
    char line[256];

    if (uring_init(&ring, 8, 0) < 0)
        return 1;
    print("\x1b[?25h");                 /* cursor on */
    for (;;) {
        print(PROMPT);
        int n = read_command(line, sizeof line);
        if (n < 0)
            break;
        if (n > 0)
            execute(line);
    }
    return 0;
}
