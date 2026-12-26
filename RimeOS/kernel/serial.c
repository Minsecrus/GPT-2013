/*
 * Rime OS :: 16550 UART on COM1.
 *
 * The serial port is the kernel's log and its console of last resort: it
 * still talks when the framebuffer does not, and it is where the register
 * dump goes when the kernel dies.
 */
#include "kernel.h"
#include "dev.h"

#define COM1 0x3F8

static bool serial_present;

void serial_init(void)
{
    outb(COM1 + 1, 0x00);           /* interrupts off while configuring */
    outb(COM1 + 3, 0x80);           /* DLAB */
    outb(COM1 + 0, 0x01);           /* 115200 baud */
    outb(COM1 + 1, 0x00);
    outb(COM1 + 3, 0x03);           /* 8N1 */
    outb(COM1 + 2, 0xC7);           /* FIFO on, cleared, 14-byte trigger */
    outb(COM1 + 4, 0x0B);           /* DTR | RTS | OUT2 (OUT2 gates the IRQ) */

    /* A floating bus reads 0xFF; a real UART never has every LSR bit set. */
    serial_present = inb(COM1 + 5) != 0xFF;
}

void serial_putc(char c)
{
    if (!serial_present)
        return;
    for (int i = 0; i < 100000; i++) {
        if (inb(COM1 + 5) & 0x20)
            break;
        cpu_relax();
    }
    outb(COM1, (u8)c);
}

void serial_write(const char *s, usize len)
{
    for (usize i = 0; i < len; i++) {
        if (s[i] == '\n')
            serial_putc('\r');
        serial_putc(s[i]);
    }
}

/* Receive interrupts, once the I/O APIC routes IRQ 4 somewhere. */
void serial_enable_irq(void)
{
    if (serial_present)
        outb(COM1 + 1, 0x01);
}

void serial_irq(void)
{
    while (inb(COM1 + 5) & 0x01) {
        u8 c = inb(COM1);
        if (c == '\r')
            c = '\n';
        if (c == 0x7F)
            c = '\b';
        console_input((char)c);
    }
}
