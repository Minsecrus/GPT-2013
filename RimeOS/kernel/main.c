/*
 * Rime OS :: kernel entry in C.
 */
#include "kernel.h"
#include "boot.h"
#include "cpu.h"
#include "dev.h"
#include "mm.h"
#include "sched.h"
#include "kring.h"
#include "fs.h"
#include "net.h"
#include "kbpf.h"

struct boot_info boot;
char boot_cmdline[128];

/* Finds "key=value" in the command line. A bare "key" yields "". */
const char *cmdline_get(const char *key, char *buf, usize buflen)
{
    usize klen = strlen(key);
    const char *p = boot_cmdline;
    while (*p) {
        while (*p == ' ')
            p++;
        const char *tok = p;
        while (*p && *p != ' ')
            p++;
        usize tlen = (usize)(p - tok);
        if (tlen >= klen && memcmp(tok, key, klen) == 0 && (tlen == klen || tok[klen] == '=')) {
            usize vlen = tlen == klen ? 0 : tlen - klen - 1;
            if (vlen >= buflen)
                vlen = buflen - 1;
            if (vlen)
                memcpy(buf, tok + klen + 1, vlen);
            buf[vlen] = 0;
            return buf;
        }
    }
    return NULL;
}

static void timer_irq(struct trapframe *tf)
{
    struct cpu *c = this_cpu();
    sched_tick(tf);
    igb_poll(c);                        /* does nothing when the NIC interrupts by itself */
    if (c->id == 0)
        fb_monitor_tick();
}

static void serial_handler(struct trapframe *tf)
{
    serial_irq();
}

/* The first process gets a capability for everything there is. Whatever any
 * later process can do, it can do because init, or a descendant of init,
 * chose to pass that capability on. */
static void start_init(void)
{
    struct file *f;
    struct proc *p;
    char path[40];

    if (!cmdline_get("init", path, sizeof path) || !path[0])
        strlcpy(path, "bin/init", sizeof path);
    if (ramfs_open(path, &f))
        panic("no %s in the initrd", path);
    int r = proc_create("init", f->data, f->size, &root_pool, NULL, 0, 0, &p);
    if (r)
        panic("cannot load %s: error %d", path, r);
    kobj_put(&f->obj);
    cap_install_at(&p->cs, CAP_CONSOLE, &console_obj, CAP_R_ALL);
    cap_install_at(&p->cs, CAP_FS, &fs_obj, CAP_R_ALL);
    cap_install_at(&p->cs, CAP_MEM, &root_pool.obj, CAP_R_ALL);
    cap_install_at(&p->cs, CAP_SYSINFO, &sysinfo_obj, CAP_R_ALL);
    cap_install_at(&p->cs, CAP_NET, &net_obj, CAP_R_ALL);
    cap_install_at(&p->cs, CAP_CPUSET, &cpuset_obj, CAP_R_ALL);
    proc_start(p);
}

void kmain(struct boot_info *bi)
{
    serial_init();
    boot = *bi;
    if (boot.magic != BOOT_MAGIC)
        panic("bad boot_info magic %llx", boot.magic);
    strlcpy(boot_cmdline, (const char *)boot.cmdline_addr, sizeof boot_cmdline);
    klog("Rime OS v%s, command line \"%s\"\n", RIME_VERSION, boot_cmdline);

    cpu_init(&cpus[0]);
    pmm_init();
    vmm_init();
    fb_init(&boot);
    kshow("[Rime OS v%s | x86_64 Bare-Metal]\n", RIME_VERSION);
    klog("cpu: %s\n", cpu_brand);

    acpi_init();
    lapic_init();
    ioapic_init();
    time_init();
    lapic_timer_calibrate();
    sched_init_cpu(&cpus[0]);
    irq_register(VEC_TIMER, timer_irq);
    kshow("[MMU] 4-level paging online | %llu MB physical RAM mapped\n",
          ALIGN_UP(pmm_ram_bytes(), 64ull << 20) >> 20);

    smp_init();
    if (ncpus > 1)
        kshow("[SMP] %u physical CPU cores awakened (BSP + %u APs)\n", ncpus, ncpus - 1);
    else
        kshow("[SMP] 1 physical CPU core (BSP only)\n");
    lapic_timer_start();

    cap_init();
    proc_init();
    kshow("[CAP] Capability object table initialized\n");

    ring_init();
    kshow("[RING] rime_ring lockless SQ/CQ ready per-core\n");

    ramfs_init();
    tty_init();
    kbd_init();
    irq_register(VEC_SERIAL, serial_handler);
    ioapic_route_isa(4, VEC_SERIAL, cpus[0].apic_id);
    serial_enable_irq();

    net_init();
    bpf_init();
    pci_init();
    if (igb_init())
        kshow("[NIC] Intel 82576 Gigabit PHY %s | eBPF-RX hook %s\n", net_nic->link_up ? "up" : "down",
              net_hook_attached() ? "attached" : "not attached");
    else
        kshow("[NIC] no Intel 82576 found | network disabled\n");

    klog("mem: %llu MiB usable, %llu MiB free\n", pmm_total_pages() >> 8, pmm_free_pages() >> 8);
    start_init();
    sched_idle();
}
