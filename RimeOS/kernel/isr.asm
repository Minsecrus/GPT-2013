; Rime OS :: interrupt and exception entry
;
; Every vector gets a small stub that makes the stack look the same (the CPU
; pushes an error code only for some exceptions), then joins one of two
; common paths. The saved state is a struct trapframe (cpu.h).

        bits 64
        default rel

        extern  trap_dispatch

%macro PUSH_REGS 0
        push    rax
        push    rbx
        push    rcx
        push    rdx
        push    rsi
        push    rdi
        push    rbp
        push    r8
        push    r9
        push    r10
        push    r11
        push    r12
        push    r13
        push    r14
        push    r15
%endmacro

%macro POP_REGS 0
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        pop     r11
        pop     r10
        pop     r9
        pop     r8
        pop     rbp
        pop     rdi
        pop     rsi
        pop     rdx
        pop     rcx
        pop     rbx
        pop     rax
%endmacro

        section .text

; Vectors that arrive with an error code already on the stack.
%define HAS_ERR(v) ((v) = 8 || ((v) >= 10 && (v) <= 14) || (v) = 17 || (v) = 21 || (v) = 29 || (v) = 30)
; Vectors that can interrupt the kernel anywhere, including the few
; instructions around SWAPGS: NMI, double fault, machine check.
%define PARANOID(v) ((v) = 2 || (v) = 8 || (v) = 18)

%assign v 0
%rep 256
isr_stub_ %+ v:
  %if !HAS_ERR(v)
        push    qword 0
  %endif
        push    qword v
  %if PARANOID(v)
        jmp     isr_paranoid
  %else
        jmp     isr_common
  %endif
  %assign v v + 1
%endrep

; Stack on entry: vector, error, rip, cs, rflags, rsp, ss.
isr_common:
        test    qword [rsp + 24], 3     ; came from user mode?
        jz      .in_kernel
        swapgs
.in_kernel:
        PUSH_REGS
        cld
        mov     rdi, rsp
        call    trap_dispatch
        ; fall through

; Resume whatever the trapframe at RSP describes. New user tasks start here.
        global  trap_return
trap_return:
        POP_REGS
        test    qword [rsp + 24], 3
        jz      .to_kernel
        swapgs
.to_kernel:
        add     rsp, 16                 ; vector, error
        iretq

; CS on the stack does not tell us which GS is live (an NMI can land between
; SYSCALL and SWAPGS), so look at the GS base itself: kernel addresses have
; the top bit set.
isr_paranoid:
        PUSH_REGS
        cld
        mov     ecx, 0xC0000101         ; MSR_GS_BASE
        rdmsr
        xor     ebx, ebx
        test    edx, edx
        js      .have_kernel_gs
        swapgs
        mov     ebx, 1
.have_kernel_gs:
        mov     rdi, rsp
        call    trap_dispatch
        test    ebx, ebx
        jz      .no_swap
        swapgs
.no_swap:
        POP_REGS
        add     rsp, 16
        iretq

        section .rdata
        global  isr_table
isr_table:
%assign v 0
%rep 256
        dq      isr_stub_ %+ v
  %assign v v + 1
%endrep
