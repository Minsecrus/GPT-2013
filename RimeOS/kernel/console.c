/*
 * Rime OS :: kernel log and panic.
 *
 * Two voices. klog() is the detailed log: every line goes to the serial port
 * and into a ring buffer that `dmesg` reads back. kshow() also puts the line
 * on the screen; it is used for the boot summary and for nothing else, so
 * the screen stays readable.
 */
#include "kernel.h"
#include "dev.h"
#include "cpu.h"

#define DMESG_SIZE 65536

static char dmesg_buf[DMESG_SIZE];
static u64 dmesg_total;                 /* bytes ever logged */
static struct spinlock log_lock;
bool panicking;

static void dmesg_append(const char *s, usize n)
{
    for (usize i = 0; i < n; i++)
        dmesg_buf[dmesg_total++ % DMESG_SIZE] = s[i];
}

static void vlog(bool screen, const char *fmt, va_list ap)
{
    char stamp[24], line[384];
    u64 t = ktime_ns();
    int sn = snprintf(stamp, sizeof stamp, "[%5llu.%06llu] ", t / 1000000000ull, t % 1000000000ull / 1000);
    int n = vsnprintf(line, sizeof line, fmt, ap);
    if (n >= (int)sizeof line)
        n = (int)sizeof line - 1;

    u64 f = spin_lock_irqsave(&log_lock);
    serial_write(stamp, (usize)sn);
    serial_write(line, (usize)n);
    dmesg_append(stamp, (usize)sn);
    dmesg_append(line, (usize)n);
    if (screen)
        fbcon_write(line, (usize)n);
    spin_unlock_irqrestore(&log_lock, f);
}

void klog(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vlog(false, fmt, ap);
    va_end(ap);
}

void kshow(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vlog(true, fmt, ap);
    va_end(ap);
}

/* For the paths where the kernel is dying: no lock, no timestamp, no screen
 * bookkeeping that could itself be broken. */
void kemerg(const char *fmt, ...)
{
    char line[256];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    if (n >= (int)sizeof line)
        n = (int)sizeof line - 1;
    serial_write(line, (usize)n);
    dmesg_append(line, (usize)n);
}

/* Output written by user programs through their console capability. */
void console_write(const char *s, usize len)
{
    u64 f = spin_lock_irqsave(&log_lock);
    serial_write(s, len);
    fbcon_write(s, len);
    spin_unlock_irqrestore(&log_lock, f);
}

/* Copies the most recent `len` bytes of the log (or all of it, if shorter). */
usize dmesg_read(char *buf, usize len)
{
    u64 f = spin_lock_irqsave(&log_lock);
    u64 avail = dmesg_total < DMESG_SIZE ? dmesg_total : DMESG_SIZE;
    if (len > avail)
        len = avail;
    u64 start = dmesg_total - len;
    for (usize i = 0; i < len; i++)
        buf[i] = dmesg_buf[(start + i) % DMESG_SIZE];
    spin_unlock_irqrestore(&log_lock, f);
    return len;
}

static void panic_puts(const char *s)
{
    usize n = strlen(s);
    serial_write(s, n);
    dmesg_append(s, n);
    fbcon_write(s, n);
}

NORETURN void panic(const char *fmt, ...)
{
    char msg[320];
    va_list ap;

    irq_disable();
    if (panicking)                      /* a panic inside a panic: just stop */
        for (;;)
            cpu_halt();
    panicking = true;
    smp_stop_others();

    va_start(ap, fmt);
    vsnprintf(msg, sizeof msg, fmt, ap);
    va_end(ap);

    /* The log lock may be held by whoever just died; do not take it. */
    panic_puts("\n*** KERNEL PANIC on core ");
    char num[24];
    snprintf(num, sizeof num, "%u: ", cpu_id_safe());
    panic_puts(num);
    panic_puts(msg);
    panic_puts("\n");

    /* Walk the frame-pointer chain; tools/symbolize.py turns it into names. */
    u64 *fp = __builtin_frame_address(0);
    panic_puts("backtrace:");
    for (int i = 0; i < 16 && (u64)fp >= HHDM_BASE && ((u64)fp & 7) == 0; i++) {
        u64 ret = fp[1];
        if (ret < KERNEL_VMA)
            break;
        snprintf(num, sizeof num, " %llx", ret);
        panic_puts(num);
        fp = (u64 *)fp[0];
    }
    panic_puts("\n");
    for (;;)
        cpu_halt();
}
