; Rime OS :: SYSCALL entry and the context switch
;
; SYSCALL leaves us in ring 0 on the *user* stack with the user GS, the
; return address in RCX and the user RFLAGS in R11. Interrupts are masked by
; SFMASK, so the three instructions it takes to get onto the kernel stack
; cannot be interrupted (NMIs use their own stack and check GS themselves).

        bits 64
        default rel

        extern  syscall_dispatch
        extern  sched_finish_switch
        extern  task_exit_self
        extern  trap_return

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

        global  syscall_entry
syscall_entry:
        swapgs
        mov     [gs:8], rsp             ; cpu->user_rsp
        mov     rsp, [gs:16]            ; cpu->kernel_rsp
        push    qword 0x23              ; build the same frame an interrupt would
        push    qword [gs:8]
        push    r11
        push    qword 0x2B
        push    rcx
        push    qword 0                 ; error
        push    qword 0x100             ; vector: VEC_SYSCALL
        PUSH_REGS
        cld
        mov     rdi, rsp
        call    syscall_dispatch
        cli
        POP_REGS
        add     rsp, 16
        ; rsp -> rip, cs, rflags, rsp, ss
        mov     rcx, [rsp]
        mov     r11, rcx                ; SYSRET to a non-canonical RIP faults in
        shl     r11, 16                 ; ring 0 on the user stack: take the slow
        sar     r11, 16                 ; way out if the address looks wrong
        cmp     r11, rcx
        jne     .via_iret
        mov     r11, [rsp + 16]
        mov     rsp, [rsp + 24]
        swapgs
        o64 sysret
.via_iret:
        swapgs
        iretq

; void context_switch(struct task *prev, struct task *next)
; task->rsp is the first field of struct task.
        global  context_switch
context_switch:
        push    rbp
        push    rbx
        push    r12
        push    r13
        push    r14
        push    r15
        mov     [rdi], rsp
        mov     rsp, [rsi]
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        pop     rbx
        pop     rbp
        ret

; First instructions of a new kernel thread: r12 = entry, r13 = argument.
        global  task_bootstrap
task_bootstrap:
        call    sched_finish_switch
        mov     rdi, r13
        call    r12
        call    task_exit_self
        ud2

; First instructions of a new user process: a trapframe sits on the stack.
        global  task_bootstrap_user
task_bootstrap_user:
        call    sched_finish_switch
        jmp     trap_return
