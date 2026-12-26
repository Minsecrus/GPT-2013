/*
 * Rime OS :: devices.
 */
#ifndef RIME_DEV_H
#define RIME_DEV_H

#include "kernel.h"

/* ---- fb.c: linear framebuffer and the text console drawn on it --------- */
struct boot_info;
void fb_init(const struct boot_info *bi);       /* needs the MMIO mapper */
bool fb_available(void);
void fbcon_write(const char *s, usize len);     /* interprets \n \r \b \t and \f (clear) */
void fbcon_cursor(bool on);
void fb_monitor_tick(void);                     /* redraw the Kernel Monitor strip, core 0 */
void fb_monitor_enable(bool on);

/* ---- console input (serial and keyboard feed the same queue) ----------- */
void console_input(char c);                     /* interrupt context, core 0 */

/* ---- kbd.c: PS/2 keyboard ---------------------------------------------- */
void kbd_init(void);
void kbd_irq(void);

/* ---- pci.c ------------------------------------------------------------- */
struct pci_dev {
    u8  bus, dev, fn;
    u16 vendor, device;
    u8  class, subclass, prog_if, irq_line;
    u64 bar[6];             /* decoded base addresses (0 if absent) */
    u64 bar_size[6];
    bool bar_io[6];
    u8  msix_cap;           /* config-space offset of the MSI-X capability, 0 if none */
    volatile u32 *msix_table;
    u32 msix_count;
};

void pci_init(void);
u32  pci_read32(const struct pci_dev *d, u8 off);
u16  pci_read16(const struct pci_dev *d, u8 off);
u8   pci_read8(const struct pci_dev *d, u8 off);
void pci_write32(const struct pci_dev *d, u8 off, u32 v);
void pci_write16(const struct pci_dev *d, u8 off, u16 v);
struct pci_dev *pci_find(u16 vendor, u16 device);
struct pci_dev *pci_find_class(u8 class, u8 subclass, int nth);
void pci_enable(struct pci_dev *d);             /* memory space + bus mastering */
/* Point MSI-X table entry `entry` at (cpu, vector) and unmask it. */
int  pci_msix_enable(struct pci_dev *d);
void pci_msix_route(struct pci_dev *d, u32 entry, u32 apic_id, u8 vector);
int  pci_count(void);
struct pci_dev *pci_get(int i);

#endif
