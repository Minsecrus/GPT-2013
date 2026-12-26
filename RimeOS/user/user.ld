/*
 * Rime OS user programs: one static image at 4 MiB.
 * build.py links this as PE and repackages it as a plain ELF64 executable,
 * one PT_LOAD segment per section, so the permissions below are the ones
 * the kernel maps: text R-X, rodata R--, data and bss RW-.
 */
ENTRY(_start)

SECTIONS
{
    . = 0x401000;
    .text : {
        *(.text.start)
        *(.text) *(.text$*) *(.text.*)
    }

    . = ALIGN(0x1000);
    .rodata : {
        *(.rdata) *(.rdata$*) *(.rodata) *(.rodata.*)
    }

    . = ALIGN(0x1000);
    .data : {
        *(.data) *(.data$*) *(.data.*)
    }

    . = ALIGN(0x1000);
    .bss : {
        *(.bss) *(.bss$*) *(COMMON)
    }

    /DISCARD/ : {
        *(.pdata*) *(.xdata*) *(.eh_frame*) *(.drectve) *(.comment) *(.debug*) *(.note*)
    }
}
