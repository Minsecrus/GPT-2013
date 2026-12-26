/*
 * Rime OS :: hand-off from the stage 2 loader.
 * The layout is fixed by boot/stage2.asm; keep the two in step.
 */
#ifndef RIME_BOOT_H
#define RIME_BOOT_H

#include <rime/types.h>

#define BOOT_MAGIC 0x544F4F42454D4952ull   /* "RIMEBOOT" */

struct boot_info {
    u64 magic;
    u64 e820_addr;          /* struct e820_entry[], physical */
    u32 e820_count;
    u32 boot_drive;
    u64 kernel_phys;
    u64 kernel_memsz;       /* image + bss */
    u64 initrd_phys;
    u64 initrd_size;
    u64 fb_addr;            /* 0 when no linear framebuffer could be set */
    u32 fb_width;
    u32 fb_height;
    u32 fb_pitch;
    u32 fb_bpp;
    u8  fb_rpos, fb_rsize, fb_gpos, fb_gsize, fb_bpos, fb_bsize, _pad[2];
    u64 font_addr;          /* 256 glyphs, 8x16, one byte per row */
    u64 cmdline_addr;
};
_Static_assert(sizeof(struct boot_info) == 104, "boot_info layout");

#define E820_USABLE   1
#define E820_RESERVED 2
#define E820_ACPI     3
#define E820_NVS      4
#define E820_BAD      5

struct e820_entry {
    u64 base;
    u64 len;
    u32 type;
    u32 attr;
} PACKED;
_Static_assert(sizeof(struct e820_entry) == 24, "e820 layout");

extern struct boot_info boot;       /* kernel's own copy */
extern char boot_cmdline[128];

/* "key=value" lookup in the kernel command line; returns NULL if absent. */
const char *cmdline_get(const char *key, char *buf, usize buflen);

#endif
