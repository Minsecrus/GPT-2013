/*
 * Rime OS kernel link map.
 *
 * The kernel runs in the top 2 GiB of the address space; its physical load
 * address is VMA - 0xFFFFFFFF80000000, i.e. 1 MiB. The linked image is
 * flattened to a raw binary, so everything must stay in one contiguous run
 * with .bss last.
 */
ENTRY(kstart)

SECTIONS
{
    . = 0xFFFFFFFF80100000;
    __kernel_start = .;

    .text : {
        __text_start = .;
        *(.text.boot)
        *(.text) *(.text$*) *(.text.*)
        __text_end = .;
    }

    . = ALIGN(0x1000);
    .rodata : {
        __rodata_start = .;
        *(.rdata) *(.rdata$*) *(.rodata) *(.rodata.*)
        __rodata_end = .;
    }

    . = ALIGN(0x1000);
    .data : {
        __data_start = .;
        *(.data) *(.data$*) *(.data.*)
        __data_end = .;
    }

    . = ALIGN(0x1000);
    .bss : {
        __bss_start = .;
        *(.bss) *(.bss$*) *(COMMON)
        . = ALIGN(16);
        __bss_end = .;
    }

    . = ALIGN(0x1000);
    __kernel_end = .;

    /DISCARD/ : {
        *(.pdata*) *(.xdata*) *(.eh_frame*) *(.drectve) *(.comment) *(.debug*) *(.note*)
    }
}
