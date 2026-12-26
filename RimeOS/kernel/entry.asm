; Rime OS :: kernel entry
;
; Stage 2 jumps here in long mode with paging on (identity map of the first
; 4 GiB plus the higher-half kernel mapping), interrupts off, and
;   RDI = physical address of struct boot_info.

        bits 64
        default rel

        extern  kmain
        extern  __bss_start
        extern  __bss_end
        extern  __kernel_end

        section .text.boot code align=16
        global  kstart
kstart:
        jmp     near .entry
        align   8
        db      "RIMEKRNL"              ; +8: checked by the loader
        dq      __kernel_end

.entry:
        cli
        cld
        mov     r12, rdi                ; keep boot_info across the bss clear
        lea     rdi, [__bss_start]
        lea     rcx, [__bss_end]
        sub     rcx, rdi
        xor     eax, eax
        rep stosb
        lea     rsp, [boot_stack_top]
        xor     ebp, ebp
        mov     rdi, r12
        call    kmain
.hang:
        cli
        hlt
        jmp     .hang

        section .bss
        align   16
        global  boot_stack_top
boot_stack:
        resb    16384
boot_stack_top:
