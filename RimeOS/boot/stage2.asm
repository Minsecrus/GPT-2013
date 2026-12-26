; Rime OS :: stage 2 loader
;
; Runs in real mode at 0000:7E00. Its whole job is to do everything that
; needs the BIOS, once, and then never come back:
;
;   1. make sure the CPU has long mode
;   2. open the A20 gate
;   3. read the E820 memory map
;   4. copy the 8x16 ROM font (the kernel draws its own console with it)
;   5. load the kernel and the initrd above 1 MiB (unreal mode + INT 13h)
;   6. switch to a VBE linear framebuffer
;   7. build boot page tables, enter long mode, jump into the kernel
;
; The kernel is entered at its higher-half address with RDI pointing at a
; struct boot_info (see kernel/boot.h).
;
;   nasm -f bin stage2.asm -o stage2.bin

        bits 16
        org 0x7E00

KERNEL_PHYS     equ 0x00100000
KERNEL_VMA      equ 0xFFFFFFFF80000000

; Low memory used while booting. Everything here is below 1 MiB and is never
; handed to the kernel's page allocator.
BOUNCE_SEG      equ 0x1000              ; 0x10000..0x1FFFF  disk bounce buffer
BOUNCE_ADDR     equ 0x00010000
BOUNCE_SECTORS  equ 64                  ; 32 KiB per BIOS call
PT_BASE         equ 0x00020000          ; 7 pages of boot page tables
BOOTINFO        equ 0x00028000          ; struct boot_info
E820_BUF        equ 0x00029000          ; up to 128 entries of 24 bytes
E820_MAX        equ 128
FONT_BUF        equ 0x0002A000          ; 256 glyphs * 16 bytes
VBE_INFO        equ 0x0002B000          ; VBE controller info block
VBE_MODE        equ 0x0002B200          ; VBE mode info block (chosen mode)

COM1            equ 0x3F8

s2_start:
        jmp     near s2_main
        db      0
        db      "RIME"                  ; +4   checked by stage 1

; ---- manifest, patched by build.py ---------------------------------------
man_kernel_lba:     dd 0                ; +8
man_kernel_sectors: dd 0                ; +12
man_kernel_memsz:   dd 0                ; +16  image + bss, in bytes
man_initrd_lba:     dd 0                ; +20
man_initrd_sectors: dd 0                ; +24
man_initrd_bytes:   dd 0                ; +28
man_want_w:         dw 1024             ; +32  preferred resolution
man_want_h:         dw 768              ; +34
man_cmdline:        times 128 db 0      ; +36  kernel command line
; ---------------------------------------------------------------------------

s2_main:
        cli
        xor     ax, ax
        mov     ds, ax
        mov     es, ax
        mov     ss, ax
        mov     sp, 0x7C00
        sti
        cld
        mov     [boot_drive], dl

        call    serial_init
        mov     si, msg_banner
        call    puts

        call    check_long_mode
        call    enable_a20
        call    read_e820
        call    grab_font
        call    load_images
        mov     si, msg_video
        call    puts
        call    setup_video

        ; ---- leave real mode for good ----
        cli
        lgdt    [gdt_ptr]
        mov     eax, cr0
        or      eax, 1
        mov     cr0, eax
        jmp     0x08:pm_entry

; ---------------------------------------------------------------------------
; Console helpers (BIOS teletype + COM1 at 115200 8N1)
; ---------------------------------------------------------------------------

serial_init:
        mov     dx, COM1 + 1
        xor     al, al
        out     dx, al                  ; no interrupts
        mov     dx, COM1 + 3
        mov     al, 0x80
        out     dx, al                  ; DLAB on
        mov     dx, COM1
        mov     al, 1
        out     dx, al                  ; divisor 1 -> 115200 baud
        mov     dx, COM1 + 1
        xor     al, al
        out     dx, al
        mov     dx, COM1 + 3
        mov     al, 0x03
        out     dx, al                  ; 8N1, DLAB off
        mov     dx, COM1 + 2
        mov     al, 0xC7
        out     dx, al                  ; FIFO on, cleared
        mov     dx, COM1 + 4
        mov     al, 0x0B
        out     dx, al                  ; DTR | RTS | OUT2
        ret

; al = character
serial_putc:
        push    dx
        push    cx
        push    ax
        mov     cx, 0x4000              ; bounded: no UART must not hang us
        mov     dx, COM1 + 5
.wait:
        in      al, dx
        test    al, 0x20
        jnz     .go
        loop    .wait
.go:
        pop     ax
        mov     dx, COM1
        out     dx, al
        pop     cx
        pop     dx
        ret

; al = character
putc:
        call    serial_putc
        cmp     byte [have_fb], 0       ; BIOS text is gone once VBE is set
        jne     .ret
        push    ax
        push    bx
        mov     ah, 0x0E
        mov     bx, 0x0007
        int     0x10
        pop     bx
        pop     ax
.ret:
        ret

; si -> NUL-terminated string ("\n" is expanded to CR LF)
puts:
        push    ax
.next:
        lodsb
        test    al, al
        jz      .done
        cmp     al, 10
        jne     .raw
        mov     al, 13
        call    putc
        mov     al, 10
.raw:
        call    putc
        jmp     .next
.done:
        pop     ax
        ret

; si -> message. Never returns.
fail:
        call    puts
        mov     si, msg_halt
        call    puts
.halt:
        hlt
        jmp     .halt

; ---------------------------------------------------------------------------
; 1. CPU check
; ---------------------------------------------------------------------------

check_long_mode:
        pushfd
        pop     eax
        mov     ecx, eax
        xor     eax, 1 << 21            ; can we flip EFLAGS.ID?
        push    eax
        popfd
        pushfd
        pop     eax
        push    ecx
        popfd
        xor     eax, ecx
        jz      .no
        mov     eax, 0x80000000
        cpuid
        cmp     eax, 0x80000001
        jb      .no
        mov     eax, 0x80000001
        cpuid
        test    edx, 1 << 29            ; long mode
        jz      .no
        test    edx, 1 << 20            ; NX: turn it on along with LME
        jz      .ok
        or      dword [efer_bits], 1 << 11
.ok:
        ret
.no:
        mov     si, msg_no64
        jmp     fail

; ---------------------------------------------------------------------------
; 2. A20
; ---------------------------------------------------------------------------

enable_a20:
        call    a20_check
        jnz     .done
        mov     ax, 0x2401              ; ask the BIOS
        int     0x15
        call    a20_check
        jnz     .done
        in      al, 0x92                ; fast A20 gate
        or      al, 2
        and     al, 0xFE                ; never touch the reset bit
        out     0x92, al
        call    a20_check
        jnz     .done
        call    kbc_wait                ; keyboard controller, the old way
        mov     al, 0xD1
        out     0x64, al
        call    kbc_wait
        mov     al, 0xDF
        out     0x60, al
        call    kbc_wait
        call    a20_check
        jnz     .done
        mov     si, msg_a20
        jmp     fail
.done:
        ret

kbc_wait:
        mov     cx, 0xFFFF
.loop:
        in      al, 0x64
        test    al, 2
        jz      .ok
        loop    .loop
.ok:
        ret

; ZF clear if A20 is open: 0000:0500 and FFFF:0510 are the same byte only
; while address line 20 is forced low.
a20_check:
        push    ds
        push    es
        push    si
        push    di
        xor     ax, ax
        mov     ds, ax
        not     ax
        mov     es, ax
        mov     si, 0x0500
        mov     di, 0x0510
        mov     al, [ds:si]
        mov     ah, [es:di]
        push    ax
        mov     byte [ds:si], 0x00
        mov     byte [es:di], 0xFF
        cmp     byte [ds:si], 0xFF      ; ZF set -> wrapped -> A20 closed
        pop     ax
        mov     [es:di], ah             ; mov and pop leave the flags alone
        mov     [ds:si], al
        pop     di
        pop     si
        pop     es
        pop     ds
        jz      .closed
        or      al, 1                   ; ZF = 0
        ret
.closed:
        xor     al, al                  ; ZF = 1
        ret

; ---------------------------------------------------------------------------
; 3. E820 memory map
; ---------------------------------------------------------------------------

read_e820:
        push    es
        mov     ax, E820_BUF >> 4
        mov     es, ax
        xor     di, di
        xor     ebx, ebx
        xor     bp, bp                  ; entries stored so far
.next:
        mov     dword [es:di + 20], 1   ; ACPI 3 attribute: "entry valid"
        mov     eax, 0xE820
        mov     edx, 0x534D4150         ; "SMAP"
        mov     ecx, 24
        int     0x15
        jc      .done
        cmp     eax, 0x534D4150
        jne     .done
        mov     eax, [es:di + 8]        ; ignore zero-length entries
        or      eax, [es:di + 12]
        jz      .skip
        inc     bp
        add     di, 24
        cmp     bp, E820_MAX
        jae     .done
.skip:
        test    ebx, ebx
        jnz     .next
.done:
        pop     es
        mov     [e820_count], bp
        test    bp, bp
        jnz     .ok
        mov     si, msg_e820
        jmp     fail
.ok:
        ret

; ---------------------------------------------------------------------------
; 4. ROM font
; ---------------------------------------------------------------------------

grab_font:
        push    ds
        push    es
        push    bp
        mov     ax, 0x1130
        mov     bh, 0x06                ; 8x16 ROM font -> ES:BP
        int     0x10
        push    es
        pop     ds
        mov     si, bp
        mov     ax, FONT_BUF >> 4
        mov     es, ax
        xor     di, di
        mov     cx, 4096
        rep movsb
        pop     bp
        pop     es
        pop     ds
        ret

; ---------------------------------------------------------------------------
; 5. Kernel + initrd
; ---------------------------------------------------------------------------

load_images:
        mov     si, msg_load
        call    puts
        mov     eax, [man_kernel_lba]
        mov     ecx, [man_kernel_sectors]
        mov     edi, KERNEL_PHYS
        call    load_range

        ; the initrd goes page-aligned right behind the kernel's bss
        mov     edi, [man_kernel_memsz]
        add     edi, KERNEL_PHYS + 0xFFF
        and     edi, 0xFFFFF000
        mov     [initrd_phys], edi
        mov     eax, [man_initrd_lba]
        mov     ecx, [man_initrd_sectors]
        call    load_range
        mov     si, msg_ok
        call    puts
        ret

; Read ECX sectors starting at LBA EAX to physical address EDI.
; The BIOS reads into a bounce buffer below 1 MiB; the data is then copied
; up with 32-bit addressing in unreal mode.
load_range:
.loop:
        test    ecx, ecx
        jz      .done
        mov     ebx, BOUNCE_SECTORS
        cmp     ecx, ebx
        jae     .sized
        mov     ebx, ecx
.sized:
        mov     [dap_count], bx
        mov     [dap_lba], eax
        push    eax
        push    ecx
        push    edi
        push    ebx
        mov     si, dap
        mov     ah, 0x42
        mov     dl, [boot_drive]
        int     0x13
        jc      .err
        call    unreal                  ; the BIOS may have reset the limits
        pop     ebx
        pop     edi
        pop     ecx
        pop     eax
        push    ecx
        mov     esi, BOUNCE_ADDR
        mov     ecx, ebx
        shl     ecx, 9
        a32 rep movsb                   ; flat DS:ESI -> ES:EDI
        pop     ecx
        sti
        add     eax, ebx
        sub     ecx, ebx
        push    ax
        mov     al, '.'
        call    putc
        pop     ax
        jmp     .loop
.done:
        ret
.err:
        mov     si, msg_disk
        jmp     fail

; Enter unreal mode: real mode with 4 GiB segment limits cached in DS and ES.
; Returns with interrupts off; the caller turns them back on after copying.
unreal:
        cli
        push    ds
        push    es
        lgdt    [gdt_ptr]
        mov     eax, cr0
        or      al, 1
        mov     cr0, eax
        jmp     short .pm
.pm:
        mov     bx, 0x10
        mov     ds, bx
        mov     es, bx
        and     al, 0xFE
        mov     cr0, eax
        jmp     short .rm
.rm:
        pop     es                      ; base reloaded, limit stays at 4 GiB
        pop     ds
        ret

; ---------------------------------------------------------------------------
; 6. VBE linear framebuffer
; ---------------------------------------------------------------------------

setup_video:
        push    es
        mov     ax, VBE_INFO >> 4
        mov     es, ax
        xor     di, di
        mov     dword [es:di], 0x32454256       ; "VBE2"
        mov     ax, 0x4F00
        int     0x10
        cmp     ax, 0x004F
        jne     .none

        mov     si, [es:14]             ; far pointer to the mode list
        mov     ax, [es:16]
        mov     fs, ax
        mov     word [best_mode], 0xFFFF
        mov     dword [best_score], 0
.scan:
        mov     cx, [fs:si]
        add     si, 2
        cmp     cx, 0xFFFF
        je      .pick
        push    si
        push    cx
        mov     di, 0x200               ; mode info lands at VBE_MODE
        mov     ax, 0x4F01
        int     0x10
        pop     cx
        pop     si
        cmp     ax, 0x004F
        jne     .scan
        mov     ax, [es:0x200]
        and     ax, 0x0091              ; supported | graphics | linear fb
        cmp     ax, 0x0091
        jne     .scan
        cmp     byte [es:0x200 + 25], 32
        jne     .scan
        cmp     byte [es:0x200 + 27], 6 ; direct colour
        je      .model_ok
        cmp     byte [es:0x200 + 27], 4 ; some BIOSes say "packed pixel"
        jne     .scan
.model_ok:
        movzx   eax, word [es:0x200 + 18]
        movzx   edx, word [es:0x200 + 20]
        cmp     ax, [man_want_w]
        jne     .not_wanted
        cmp     dx, [man_want_h]
        jne     .not_wanted
        mov     eax, 0xFFFFFFFF         ; exactly what was asked for
        jmp     .scored
.not_wanted:
        cmp     eax, 1024
        jne     .by_area
        cmp     edx, 768
        jne     .by_area
        mov     eax, 0xFFFFFFFE         ; the universal fallback
        jmp     .scored
.by_area:
        cmp     eax, 1280               ; otherwise: largest mode up to 1280 wide
        ja      .scan
        imul    eax, edx
.scored:
        cmp     eax, [best_score]
        jbe     .scan
        mov     [best_score], eax
        mov     [best_mode], cx
        jmp     .scan

.pick:
        mov     cx, [best_mode]
        cmp     cx, 0xFFFF
        je      .none
        mov     di, 0x200               ; re-read the winner for the kernel
        mov     ax, 0x4F01
        int     0x10
        cmp     ax, 0x004F
        jne     .none
        mov     bx, [best_mode]
        or      bx, 0x4000              ; linear framebuffer
        mov     ax, 0x4F02
        int     0x10
        cmp     ax, 0x004F
        jne     .none
        mov     byte [have_fb], 1
.none:
        pop     es
        ret

; ---------------------------------------------------------------------------
; Data
; ---------------------------------------------------------------------------

msg_banner:     db 13, 10, "Rime OS loader", 10, 0
msg_load:       db "loading kernel ", 0
msg_ok:         db " ok", 10, 0
msg_video:      db "entering long mode", 10, 0
msg_no64:       db "this CPU has no 64-bit long mode", 10, 0
msg_a20:        db "cannot open the A20 gate", 10, 0
msg_e820:       db "BIOS gave no E820 memory map", 10, 0
msg_disk:       db 10, "disk read error", 10, 0
msg_halt:       db "boot halted", 10, 0
msg_badk:       db "kernel image is corrupt", 13, 10, 0

boot_drive:     db 0
have_fb:        db 0
e820_count:     dw 0
best_mode:      dw 0xFFFF
        align 4
best_score:     dd 0
initrd_phys:    dd 0
efer_bits:      dd 1 << 8               ; LME, plus NXE when available

dap:
        db      0x10, 0
dap_count:
        dw      0
        dw      0x0000                  ; buffer offset
        dw      BOUNCE_SEG              ; buffer segment
dap_lba:
        dq      0

        align 8
gdt:
        dq      0
        dq      0x00CF9A000000FFFF      ; 0x08  32-bit code
        dq      0x00CF92000000FFFF      ; 0x10  32-bit data, 4 GiB
        dq      0x00AF9A000000FFFF      ; 0x18  64-bit code
        dq      0x00CF92000000FFFF      ; 0x20  64-bit data
gdt_end:
gdt_ptr:
        dw      gdt_end - gdt - 1
        dd      gdt

; ---------------------------------------------------------------------------
; 7. Protected mode: page tables, boot_info, long mode
; ---------------------------------------------------------------------------

        bits 32
pm_entry:
        mov     ax, 0x10
        mov     ds, ax
        mov     es, ax
        mov     ss, ax
        mov     fs, ax
        mov     gs, ax
        mov     esp, 0x7C00

        cmp     dword [KERNEL_PHYS + 8], 0x454D4952     ; "RIME"
        jne     .bad_kernel
        cmp     dword [KERNEL_PHYS + 12], 0x4C4E524B    ; "KRNL"
        je      .kernel_ok
.bad_kernel:
        mov     esi, msg_badk
.bad_loop:
        lodsb
        test    al, al
        jz      .bad_halt
        mov     dx, COM1
        out     dx, al
        jmp     .bad_loop
.bad_halt:
        hlt
        jmp     .bad_halt

.kernel_ok:
        ; ---- boot page tables: 7 pages at PT_BASE -------------------------
        ;   PML4[0]   -> PDPT_LO       identity map of the first 4 GiB
        ;   PML4[256] -> PDPT_LO       same memory at 0xFFFF800000000000
        ;   PML4[511] -> PDPT_HI       kernel at 0xFFFFFFFF80000000
        mov     edi, PT_BASE
        xor     eax, eax
        mov     ecx, (7 * 4096) / 4
        rep stosd

        mov     dword [PT_BASE + 0 * 8],            PT_BASE + 0x1000 + 3
        mov     dword [PT_BASE + 256 * 8],          PT_BASE + 0x1000 + 3
        mov     dword [PT_BASE + 511 * 8],          PT_BASE + 0x2000 + 3
        mov     dword [PT_BASE + 0x1000 + 0 * 8],   PT_BASE + 0x3000 + 3
        mov     dword [PT_BASE + 0x1000 + 1 * 8],   PT_BASE + 0x4000 + 3
        mov     dword [PT_BASE + 0x1000 + 2 * 8],   PT_BASE + 0x5000 + 3
        mov     dword [PT_BASE + 0x1000 + 3 * 8],   PT_BASE + 0x6000 + 3
        mov     dword [PT_BASE + 0x2000 + 510 * 8], PT_BASE + 0x3000 + 3

        mov     edi, PT_BASE + 0x3000   ; 2048 PD entries, 2 MiB pages
        xor     ecx, ecx
.pd:
        mov     eax, ecx
        shl     eax, 21
        or      eax, 0x83               ; present | writable | 2 MiB
        mov     [edi + ecx * 8], eax
        mov     eax, ecx
        shr     eax, 11
        mov     [edi + ecx * 8 + 4], eax
        inc     ecx
        cmp     ecx, 2048
        jb      .pd

        ; ---- struct boot_info ----------------------------------------------
        mov     edi, BOOTINFO
        xor     eax, eax
        mov     ecx, 4096 / 4
        rep stosd
        mov     edi, BOOTINFO
        mov     dword [edi + 0], 0x454D4952         ; "RIME"
        mov     dword [edi + 4], 0x544F4F42         ; "BOOT"
        mov     dword [edi + 8], E820_BUF
        movzx   eax, word [e820_count]
        mov     [edi + 16], eax
        movzx   eax, byte [boot_drive]
        mov     [edi + 20], eax
        mov     dword [edi + 24], KERNEL_PHYS
        mov     eax, [man_kernel_memsz]
        mov     [edi + 32], eax
        mov     eax, [initrd_phys]
        mov     [edi + 40], eax
        mov     eax, [man_initrd_bytes]
        mov     [edi + 48], eax
        cmp     byte [have_fb], 0
        je      .no_fb
        mov     eax, [VBE_MODE + 40]                ; PhysBasePtr
        mov     [edi + 56], eax
        movzx   eax, word [VBE_MODE + 18]
        mov     [edi + 64], eax
        movzx   eax, word [VBE_MODE + 20]
        mov     [edi + 68], eax
        movzx   eax, word [VBE_MODE + 16]           ; BytesPerScanLine
        cmp     word [VBE_INFO + 4], 0x0300
        jb      .pitch_ok
        movzx   edx, word [VBE_MODE + 50]           ; LinBytesPerScanLine
        test    edx, edx
        jz      .pitch_ok
        mov     eax, edx
.pitch_ok:
        mov     [edi + 72], eax
        movzx   eax, byte [VBE_MODE + 25]
        mov     [edi + 76], eax
        mov     al, [VBE_MODE + 32]                 ; red position / size
        mov     [edi + 80], al
        mov     al, [VBE_MODE + 31]
        mov     [edi + 81], al
        mov     al, [VBE_MODE + 34]                 ; green
        mov     [edi + 82], al
        mov     al, [VBE_MODE + 33]
        mov     [edi + 83], al
        mov     al, [VBE_MODE + 36]                 ; blue
        mov     [edi + 84], al
        mov     al, [VBE_MODE + 35]
        mov     [edi + 85], al
.no_fb:
        mov     dword [edi + 88], FONT_BUF
        mov     dword [edi + 96], man_cmdline

        ; ---- long mode -----------------------------------------------------
        mov     eax, cr4
        or      eax, 1 << 5             ; PAE
        mov     cr4, eax
        mov     eax, PT_BASE
        mov     cr3, eax
        mov     ecx, 0xC0000080         ; EFER
        rdmsr
        or      eax, [efer_bits]
        wrmsr
        mov     eax, cr0
        or      eax, 0x80010000         ; PG | WP
        mov     cr0, eax
        jmp     0x18:lm_entry

        bits 64
lm_entry:
        mov     ax, 0x20
        mov     ds, ax
        mov     es, ax
        mov     ss, ax
        xor     eax, eax
        mov     fs, ax
        mov     gs, ax
        mov     edi, BOOTINFO
        mov     rax, KERNEL_VMA + KERNEL_PHYS
        jmp     rax

        times (63 * 512) - ($ - $$) db 0
