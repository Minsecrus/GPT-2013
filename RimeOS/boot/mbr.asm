; Rime OS :: stage 1 (MBR boot sector)
;
; The BIOS loads this sector to 0000:7C00 and jumps to it with the boot
; drive number in DL. All it does is pull the 63 sectors that follow (stage 2)
; to 0000:7E00 through the INT 13h extensions and jump there.
;
;   nasm -f bin mbr.asm -o mbr.bin

        bits 16
        org 0x7C00

STAGE2_ADDR     equ 0x7E00
STAGE2_SECTORS  equ 63
STAGE2_MAGIC    equ 0x454D4952          ; "RIME", at stage 2 offset 4

start:
        cli
        xor     ax, ax
        mov     ds, ax
        mov     es, ax
        mov     ss, ax
        mov     sp, start               ; stack grows down from 0x7C00
        sti
        cld
        mov     [boot_drive], dl

        mov     si, msg_boot
        call    puts

        mov     ah, 0x41                ; INT 13h extensions present?
        mov     bx, 0x55AA
        int     0x13
        jc      err_lba
        cmp     bx, 0xAA55
        jne     err_lba

        mov     di, 3                   ; a few BIOSes want a retry or two
.read:
        mov     si, dap
        mov     ah, 0x42
        mov     dl, [boot_drive]
        int     0x13
        jnc     .loaded
        xor     ah, ah                  ; reset the disk system, try again
        mov     dl, [boot_drive]
        int     0x13
        dec     di
        jnz     .read
        jmp     err_disk

.loaded:
        cmp     dword [STAGE2_ADDR + 4], STAGE2_MAGIC
        jne     err_sig
        mov     dl, [boot_drive]
        jmp     0x0000:STAGE2_ADDR

err_lba:
        mov     si, msg_lba
        jmp     fail
err_disk:
        mov     si, msg_disk
        jmp     fail
err_sig:
        mov     si, msg_sig
fail:
        call    puts
.halt:
        hlt
        jmp     .halt

; si -> NUL-terminated string, printed through the BIOS teletype.
puts:
        lodsb
        test    al, al
        jz      .done
        mov     ah, 0x0E
        mov     bx, 0x0007
        int     0x10
        jmp     puts
.done:
        ret

msg_boot:       db "Rime", 0
msg_lba:        db " no LBA", 0
msg_disk:       db " disk error", 0
msg_sig:        db " bad stage2", 0

boot_drive:     db 0

        align 4
dap:
        db      0x10, 0                 ; packet size, reserved
        dw      STAGE2_SECTORS
        dw      STAGE2_ADDR             ; buffer offset
        dw      0x0000                  ; buffer segment
        dq      1                       ; first LBA

        times 440 - ($ - $$) db 0
        dd      0x454D4952              ; disk signature
        dw      0

        ; One partition spanning the image, so BIOSes that insist on a valid
        ; table before treating a USB stick as a hard disk are happy.
        ; The sector count (offset 0x1CA) is patched by build.py.
        db      0x80                    ; active
        db      0x00, 0x02, 0x00        ; CHS of first sector
        db      0x7F                    ; type: reserved for local use
        db      0xFE, 0xFF, 0xFF        ; CHS of last sector (LBA marker)
        dd      1                       ; first LBA
        dd      0                       ; sector count
        times 3 * 16 db 0

        dw      0xAA55
