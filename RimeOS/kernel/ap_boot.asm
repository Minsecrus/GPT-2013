; Rime OS :: application-processor trampoline
;
; An AP wakes up in real mode at the page named by the STARTUP IPI. This blob
; is copied to physical 0x8000 and takes the processor from there to long
; mode and into ap_main(). It is position-dependent on purpose: every
; address below is an absolute address inside the copy.
;
; smp.c fills in the parameter block at the end before each wake-up.

        bits 16
        default rel

AP_BASE equ 0x8000
%define AT(sym) (AP_BASE + ((sym) - ap_tramp_start))

        section .rdata

        global  ap_tramp_start
        global  ap_tramp_end
        global  ap_tramp_cr3
        global  ap_tramp_efer
        global  ap_tramp_stack
        global  ap_tramp_cpu
        global  ap_tramp_entry

ap_tramp_start:
        cli
        cld
        xor     ax, ax
        mov     ds, ax
        lgdt    [AT(ap_gdt_ptr)]
        mov     eax, cr0
        or      eax, 1
        mov     cr0, eax
        jmp     dword 0x08:AT(ap_pm)

        bits 32
ap_pm:
        mov     ax, 0x10
        mov     ds, ax
        mov     es, ax
        mov     ss, ax
        mov     eax, cr4
        or      eax, (1 << 5) | (1 << 7)        ; PAE | PGE
        mov     cr4, eax
        mov     eax, [AT(ap_tramp_cr3)]
        mov     cr3, eax
        mov     ecx, 0xC0000080                 ; EFER: LME, plus NXE if the BSP has it
        rdmsr
        or      eax, [AT(ap_tramp_efer)]
        wrmsr
        mov     eax, cr0
        or      eax, 0x80010000                 ; PG | WP
        mov     cr0, eax
        jmp     0x18:AT(ap_lm)

        bits 64
ap_lm:
        mov     ax, 0x20
        mov     ds, ax
        mov     es, ax
        mov     ss, ax
        xor     eax, eax
        mov     fs, ax
        mov     gs, ax
        mov     rsp, [abs AT(ap_tramp_stack)]
        mov     rdi, [abs AT(ap_tramp_cpu)]
        mov     rax, [abs AT(ap_tramp_entry)]
        xor     ebp, ebp
        call    rax                             ; ap_main(struct cpu *), never returns
.hang:
        hlt
        jmp     .hang

        align 8
ap_gdt:
        dq      0
        dq      0x00CF9A000000FFFF              ; 0x08  32-bit code
        dq      0x00CF92000000FFFF              ; 0x10  32-bit data
        dq      0x00AF9A000000FFFF              ; 0x18  64-bit code
        dq      0x00CF92000000FFFF              ; 0x20  64-bit data
ap_gdt_ptr:
        dw      5 * 8 - 1
        dd      AT(ap_gdt)

        align 8
ap_tramp_cr3:   dd 0
ap_tramp_efer:  dd 0
ap_tramp_stack: dq 0
ap_tramp_cpu:   dq 0
ap_tramp_entry: dq 0
ap_tramp_end:
