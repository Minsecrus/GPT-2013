; Rime OS :: user program entry
;
; The kernel starts a process with RDI = command line, RSI = its length and
; a stack whose top holds that string.

        bits 64
        default rel

        extern  rime_start

        section .text.start code align=16
        global  _start
_start:
        and     rsp, -16
        xor     ebp, ebp
        call    rime_start              ; rime_start(args, args_len), does not return
        ud2
