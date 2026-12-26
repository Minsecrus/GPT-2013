/*
 * Rime OS :: PS/2 keyboard.
 *
 * Scan code set 1, US layout. There is no USB stack in this kernel; a USB
 * keyboard is only usable where the firmware emulates a PS/2 one, which it
 * normally does until an operating system takes over the USB controller.
 */
#include "kernel.h"
#include "cpu.h"
#include "dev.h"

static const char plain[128] = {
    0, 27, '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '-', '=', '\b',
    '\t', 'q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p', '[', ']', '\n',
    0, 'a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', ';', '\'', '`',
    0, '\\', 'z', 'x', 'c', 'v', 'b', 'n', 'm', ',', '.', '/', 0,
    '*', 0, ' ',
};

static const char shifted[128] = {
    0, 27, '!', '@', '#', '$', '%', '^', '&', '*', '(', ')', '_', '+', '\b',
    '\t', 'Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P', '{', '}', '\n',
    0, 'A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', ':', '"', '~',
    0, '|', 'Z', 'X', 'C', 'V', 'B', 'N', 'M', '<', '>', '?', 0,
    '*', 0, ' ',
};

static bool shift, ctrl, caps, extended;
static bool monitor_shown;

static void kbd_handle(struct trapframe *tf)
{
    while (inb(0x64) & 0x01) {
        u8 sc = inb(0x60);
        if (sc == 0xE0) {
            extended = true;
            continue;
        }
        bool release = sc & 0x80;
        u8 code = sc & 0x7F;
        if (extended) {                 /* arrows, right ctrl, ...: only ctrl matters here */
            extended = false;
            if (code == 0x1D)
                ctrl = !release;
            continue;
        }
        switch (code) {
        case 0x2A:
        case 0x36:
            shift = !release;
            continue;
        case 0x1D:
            ctrl = !release;
            continue;
        case 0x3A:
            if (!release)
                caps = !caps;
            continue;
        case 0x3B:                      /* F1: Kernel Monitor on/off */
            if (!release) {
                monitor_shown = !monitor_shown;
                fb_monitor_enable(monitor_shown);
            }
            continue;
        }
        if (release)
            continue;
        char c = shift ? shifted[code] : plain[code];
        if (!c)
            continue;
        if (caps && c >= 'a' && c <= 'z')
            c -= 32;
        else if (caps && c >= 'A' && c <= 'Z')
            c += 32;
        if (ctrl && ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')))
            c &= 0x1F;                  /* Ctrl-C is 3, Ctrl-D is 4, ... */
        console_input(c);
    }
}

static void kbc_wait_write(void)
{
    for (int i = 0; i < 100000 && (inb(0x64) & 0x02); i++)
        cpu_relax();
}

void kbd_init(void)
{
    while (inb(0x64) & 0x01)            /* drop whatever the firmware left behind */
        inb(0x60);
    kbc_wait_write();
    outb(0x64, 0xAE);                   /* enable the keyboard port */
    kbc_wait_write();
    outb(0x64, 0x20);                   /* read the configuration byte */
    u8 cfg = 0x45;
    for (int i = 0; i < 100000; i++) {
        if (inb(0x64) & 0x01) {
            cfg = inb(0x60);
            break;
        }
        cpu_relax();
    }
    cfg |= 0x41;                        /* IRQ 1 on, translate to scan code set 1 */
    kbc_wait_write();
    outb(0x64, 0x60);
    kbc_wait_write();
    outb(0x60, cfg);

    irq_register(VEC_KBD, kbd_handle);
    ioapic_route_isa(1, VEC_KBD, cpus[0].apic_id);
}
