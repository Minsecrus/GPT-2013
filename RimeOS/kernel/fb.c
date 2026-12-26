/*
 * Rime OS :: framebuffer console and the Kernel Monitor strip.
 *
 * The loader leaves a linear framebuffer and a copy of the 8x16 ROM font.
 * On top of that this file draws a text console in the house palette (deep
 * indigo, snow-white text, a pale cyan accent) with a little more leading
 * and letter spacing than a VGA console, so a screen of log lines can
 * breathe.
 *
 * "Kernel Monitor" is an optional strip above the console showing per-core
 * load, memory and network counters; F1 or the `monitor` command toggles it.
 */
#include "kernel.h"
#include "dev.h"
#include "mm.h"
#include "boot.h"
#include "cpu.h"
#include "net.h"

/* Palette, 0xRRGGBB. */
#define COL_BG   0x121C44
#define COL_PAN  0x192555
#define COL_LINE 0x33427F
#define COL_FG   0xF3F6FC
#define COL_DIM  0xA9B4D6
#define COL_ACC  0x8FD0DC
#define COL_WARN 0xE3CFA6

enum { C_FG, C_ACC, C_DIM, C_WARN, C_COUNT };

#define MAX_COLS 200
#define MAX_ROWS 80
#define GLYPH_W  8
#define GLYPH_H  16
#define CELL_W   9              /* one spare column of letter spacing */
#define CELL_H   22             /* six rows of leading */
#define MARGIN   40
#define STRIP_H  118            /* height of the Kernel Monitor strip */

struct cell {
    char ch;
    u8 color;
};

static u8 *fb;
static u32 fb_w, fb_h, fb_pitch;
static u8 rpos, gpos, bpos;
static u8 font[256 * GLYPH_H];
static bool fb_ok;
static struct spinlock fb_lock;

static u32 scale = 1;
static u32 cols, rows, top;     /* text grid and its top edge in pixels */
static u32 cur_col, cur_row;
static u8 cur_color = C_FG;
static bool tag_open;           /* colouring a leading "[TAG]" */
static bool cursor_on, cursor_drawn;
static bool monitor_on;
static struct cell grid[MAX_ROWS][MAX_COLS];

/* escape-sequence parser state */
static int esc_state;           /* 0 none, 1 got ESC, 2 inside CSI */
static int esc_arg[4], esc_nargs;
static bool esc_private;

static u32 pal[C_COUNT];
static u32 px_bg, px_pan, px_line;

static u32 rgb(u32 c)
{
    return (((c >> 16) & 0xFF) << rpos) | (((c >> 8) & 0xFF) << gpos) | ((c & 0xFF) << bpos);
}

static inline void put_px(u32 x, u32 y, u32 px)
{
    *(u32 *)(fb + (u64)y * fb_pitch + (u64)x * 4) = px;
}

static void fill(u32 x, u32 y, u32 w, u32 h, u32 px)
{
    if (x >= fb_w || y >= fb_h)
        return;
    if (x + w > fb_w)
        w = fb_w - x;
    if (y + h > fb_h)
        h = fb_h - y;
    for (u32 j = 0; j < h; j++) {
        u32 *row = (u32 *)(fb + (u64)(y + j) * fb_pitch + (u64)x * 4);
        for (u32 i = 0; i < w; i++)
            row[i] = px;
    }
}

/* Glyph at a pixel position, drawn over whatever is there. */
static void glyph(u32 x, u32 y, u8 ch, u32 px, u32 s)
{
    const u8 *g = &font[(u32)ch * GLYPH_H];
    for (u32 r = 0; r < GLYPH_H; r++) {
        u8 bits = g[r];
        for (u32 c = 0; bits; c++, bits <<= 1)
            if (bits & 0x80)
                fill(x + c * s, y + r * s, s, s, px);
    }
}

static void text(u32 x, u32 y, const char *s, u32 px)
{
    for (; *s; s++, x += CELL_W)
        glyph(x, y, (u8)*s, px, 1);
}

static void draw_cell(u32 r, u32 c)
{
    u32 x = MARGIN + c * CELL_W * scale, y = top + r * CELL_H * scale;
    fill(x, y, CELL_W * scale, CELL_H * scale, px_bg);
    struct cell *cl = &grid[r][c];
    if (cl->ch && cl->ch != ' ')
        glyph(x, y + 3 * scale, (u8)cl->ch, pal[cl->color], scale);
}

static void draw_cursor(bool show)
{
    if (cur_row >= rows || cur_col >= cols)
        return;
    if (show) {
        u32 x = MARGIN + cur_col * CELL_W * scale, y = top + cur_row * CELL_H * scale;
        fill(x, y + 2 * scale, GLYPH_W * scale, (GLYPH_H + 2) * scale, pal[C_FG]);
    } else {
        draw_cell(cur_row, cur_col);
    }
    cursor_drawn = show;
}

static void layout(void)
{
    top = MARGIN + (monitor_on ? STRIP_H : 0);
    cols = (fb_w - 2 * MARGIN) / (CELL_W * scale);
    rows = (fb_h - top - MARGIN / 2) / (CELL_H * scale);
    if (cols > MAX_COLS)
        cols = MAX_COLS;
    if (rows > MAX_ROWS)
        rows = MAX_ROWS;
}

static void redraw_all(void)
{
    fill(0, 0, fb_w, fb_h, px_bg);
    for (u32 r = 0; r < rows; r++)
        for (u32 c = 0; c < cols; c++)
            if (grid[r][c].ch && grid[r][c].ch != ' ')
                draw_cell(r, c);
}

static void scroll(void)
{
    for (u32 r = 0; r + 1 < rows; r++) {
        for (u32 c = 0; c < cols; c++) {
            struct cell n = grid[r + 1][c];
            if (n.ch != grid[r][c].ch || n.color != grid[r][c].color) {
                grid[r][c] = n;
                draw_cell(r, c);
            }
        }
    }
    for (u32 c = 0; c < cols; c++) {
        if (grid[rows - 1][c].ch) {
            grid[rows - 1][c].ch = 0;
            draw_cell(rows - 1, c);
        }
    }
}

static void newline(void)
{
    cur_col = 0;
    tag_open = false;
    if (cur_row + 1 < rows)
        cur_row++;
    else
        scroll();
}

static void clear_screen(void)
{
    memset(grid, 0, sizeof grid);
    cur_col = cur_row = 0;
    redraw_all();
}

static void set_monitor(bool on)
{
    if (on == monitor_on)
        return;
    monitor_on = on;
    u32 old_rows = rows;
    layout();
    if (rows < old_rows) {              /* keep the most recent lines */
        u32 drop = cur_row >= rows ? cur_row - rows + 1 : 0;
        if (drop) {
            memmove(grid[0], grid[drop], sizeof grid[0] * (MAX_ROWS - drop));
            memset(grid[MAX_ROWS - drop], 0, sizeof grid[0] * drop);
            cur_row -= drop;
        }
    }
    redraw_all();
}

static void csi_final(char c)
{
    int a0 = esc_nargs > 0 ? esc_arg[0] : 0;
    switch (c) {
    case 'm':
        for (int i = 0; i < (esc_nargs ? esc_nargs : 1); i++) {
            int a = esc_nargs ? esc_arg[i] : 0;
            if (a == 0 || a == 1 || a == 39)
                cur_color = C_FG;
            else if (a == 36 || a == 96 || a == 34)
                cur_color = C_ACC;
            else if (a == 2 || a == 90 || a == 37)
                cur_color = C_DIM;
            else if (a == 33 || a == 31 || a == 93)
                cur_color = C_WARN;
        }
        break;
    case 'J':
        clear_screen();
        break;
    case 'H':
        cur_col = cur_row = 0;
        break;
    case 'h':
    case 'l':
        if (esc_private && a0 == 25)            /* ESC[?25h / ESC[?25l: cursor */
            cursor_on = c == 'h';
        else if (esc_private && a0 == 99)       /* ESC[?99h / ESC[?99l: Kernel Monitor */
            set_monitor(c == 'h');
        break;
    }
}

static void put_char(char c)
{
    if (esc_state == 1) {
        if (c == '[') {
            esc_state = 2;
            esc_nargs = 0;
            esc_private = false;
            memset(esc_arg, 0, sizeof esc_arg);
        } else {
            esc_state = 0;
        }
        return;
    }
    if (esc_state == 2) {
        if (c == '?') {
            esc_private = true;
        } else if (c >= '0' && c <= '9') {
            if (esc_nargs == 0)
                esc_nargs = 1;
            esc_arg[esc_nargs - 1] = esc_arg[esc_nargs - 1] * 10 + (c - '0');
        } else if (c == ';') {
            if (esc_nargs < 4)
                esc_nargs++;
        } else {
            esc_state = 0;
            csi_final(c);
        }
        return;
    }

    switch (c) {
    case 0x1B:
        esc_state = 1;
        return;
    case '\n':
        newline();
        return;
    case '\r':
        cur_col = 0;
        tag_open = false;
        return;
    case '\b':
        if (cur_col) {
            cur_col--;
            grid[cur_row][cur_col].ch = 0;
            draw_cell(cur_row, cur_col);
        }
        return;
    case '\t':
        do {
            put_char(' ');
        } while (cur_col % 8);
        return;
    case '\f':
        clear_screen();
        return;
    }
    if ((u8)c < 0x20)
        return;

    if (cur_col >= cols)
        newline();
    /* A line that opens with an upper-case "[TAG]" gets the tag in the accent
     * colour. Anything else in brackets turns out not to be a tag and is put
     * back in plain white. */
    u8 color = cur_color;
    if (cur_col == 0 && c == '[' && cur_color == C_FG) {
        tag_open = true;
    } else if (tag_open && c != ']' && !((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'))) {
        tag_open = false;
        for (u32 i = 0; i < cur_col; i++) {
            grid[cur_row][i].color = C_FG;
            draw_cell(cur_row, i);
        }
    }
    if (tag_open) {
        color = C_ACC;
        if (c == ']')
            tag_open = false;
    }
    grid[cur_row][cur_col].ch = c;
    grid[cur_row][cur_col].color = color;
    draw_cell(cur_row, cur_col);
    cur_col++;
}

void fbcon_write(const char *s, usize len)
{
    if (!fb_ok)
        return;
    u64 f = spin_lock_irqsave(&fb_lock);
    if (cursor_drawn)
        draw_cursor(false);
    for (usize i = 0; i < len; i++)
        put_char(s[i]);
    if (cursor_on)
        draw_cursor(true);
    spin_unlock_irqrestore(&fb_lock, f);
}

void fbcon_cursor(bool on)
{
    if (!fb_ok)
        return;
    u64 f = spin_lock_irqsave(&fb_lock);
    cursor_on = on;
    draw_cursor(on);
    spin_unlock_irqrestore(&fb_lock, f);
}

bool fb_available(void)
{
    return fb_ok;
}

void fb_monitor_enable(bool on)
{
    if (!fb_ok)
        return;
    u64 f = spin_lock_irqsave(&fb_lock);
    if (cursor_drawn)
        draw_cursor(false);
    set_monitor(on);
    if (cursor_on)
        draw_cursor(true);
    spin_unlock_irqrestore(&fb_lock, f);
}

/* ---- Kernel Monitor strip ---------------------------------------------- */

static u64 last_busy[MAX_CPUS], last_idle[MAX_CPUS];
static u32 load_pct[MAX_CPUS];
static u32 blink;

static void bar(u32 x, u32 y, u32 w, u32 h, u32 pct)
{
    fill(x, y, w, h, px_pan);
    fill(x, y, w, 1, px_line);
    fill(x, y + h - 1, w, 1, px_line);
    fill(x, y, 1, h, px_line);
    fill(x + w - 1, y, 1, h, px_line);
    if (pct > 100)
        pct = 100;
    u32 inner = (w - 4) * pct / 100;
    if (inner)
        fill(x + 2, y + 2, inner, h - 4, pal[C_ACC]);
}

static void monitor_draw(void)
{
    char buf[96];
    u32 x0 = MARGIN, y0 = 22;

    fill(0, 0, fb_w, STRIP_H + MARGIN - 14, px_bg);
    text(x0, y0, "Kernel Monitor v0.1", pal[C_FG]);
    text(x0 + 1, y0, "Kernel Monitor v0.1", pal[C_FG]);     /* a second pass makes it bold */
    u64 up = ktime_ns() / 1000000000ull;
    snprintf(buf, sizeof buf, "Rime OS v%s   up %02llu:%02llu:%02llu", RIME_VERSION, up / 3600,
              up / 60 % 60, up % 60);
    text(fb_w - MARGIN - (u32)strlen(buf) * CELL_W, y0, buf, pal[C_DIM]);
    fill(x0, y0 + 24, fb_w - 2 * MARGIN, 1, px_line);

    /* CPU: one bar per core */
    u32 y = y0 + 38;
    text(x0, y, "CPU", pal[C_DIM]);
    u32 bw = 96;
    for (u32 i = 0; i < ncpus; i++) {
        u32 bx = x0 + 48 + i * (bw + 56);
        if (bx + bw + 48 > fb_w - MARGIN)
            break;
        bar(bx, y + 2, bw, 12, load_pct[i]);
        snprintf(buf, sizeof buf, "%3u%%", load_pct[i]);
        text(bx + bw + 6, y, buf, pal[C_FG]);
    }

    /* MEM and NET share the second row */
    y += 26;
    u64 total = pmm_total_pages(), freep = pmm_free_pages();
    u64 used = total > freep ? total - freep : 0;
    text(x0, y, "MEM", pal[C_DIM]);
    bar(x0 + 48, y + 2, 200, 12, total ? (u32)(used * 100 / total) : 0);
    snprintf(buf, sizeof buf, "%llu / %llu MiB", used >> 8, total >> 8);
    text(x0 + 48 + 200 + 10, y, buf, pal[C_FG]);

    struct rime_sys_net ns;
    net_stats(&ns);
    snprintf(buf, sizeof buf, "rx %llu  tx %llu  hook drop %llu", ns.rx_packets, ns.tx_packets, ns.hook_drop);
    u32 nx = x0 + 48 + 200 + 10 + 22 * CELL_W;
    text(nx, y, "NET", pal[C_DIM]);
    text(nx + 48, y, buf, ns.link_up ? pal[C_FG] : pal[C_DIM]);

    fill(x0, STRIP_H + MARGIN - 24, fb_w - 2 * MARGIN, 1, px_line);
}

/* Called from core 0's tick. Cheap unless something is due. Timed by the
 * clock rather than by counting ticks: an emulator may drop some. */
void fb_monitor_tick(void)
{
    static u64 next_blink, next_stats;
    u64 now = ktime_ns();
    if (!fb_ok)
        return;
    if (now >= next_blink) {
        next_blink = now + 500000000ull;
        u64 f = spin_lock_irqsave(&fb_lock);
        blink ^= 1;
        if (cursor_on)
            draw_cursor(blink);
        spin_unlock_irqrestore(&fb_lock, f);
    }
    if (now < next_stats)
        return;
    next_stats = now + 500000000ull;
    for (u32 i = 0; i < ncpus; i++) {
        u64 b = cpus[i].stat_busy_ns, id = cpus[i].stat_idle_ns;
        u64 db = b - last_busy[i], di = id - last_idle[i];
        last_busy[i] = b;
        last_idle[i] = id;
        load_pct[i] = db + di ? (u32)(db * 100 / (db + di)) : 0;
    }
    if (monitor_on) {
        u64 f = spin_lock_irqsave(&fb_lock);
        monitor_draw();
        spin_unlock_irqrestore(&fb_lock, f);
    }
}

void fb_init(const struct boot_info *bi)
{
    char buf[16];

    if (!bi->fb_addr || bi->fb_bpp != 32 || bi->fb_width < 640 || bi->fb_height < 400) {
        klog("fb: no usable framebuffer, console is serial only\n");
        return;
    }
    fb_w = bi->fb_width;
    fb_h = bi->fb_height;
    fb_pitch = bi->fb_pitch;
    rpos = bi->fb_rsize ? bi->fb_rpos : 16;
    gpos = bi->fb_gsize ? bi->fb_gpos : 8;
    bpos = bi->fb_bsize ? bi->fb_bpos : 0;
    memcpy(font, phys_to_virt(bi->font_addr), sizeof font);
    fb = ioremap(bi->fb_addr, (u64)fb_pitch * fb_h, PTE_WC);

    if (cmdline_get("scale", buf, sizeof buf) && buf[0] == '2')
        scale = 2;
    pal[C_FG] = rgb(COL_FG);
    pal[C_ACC] = rgb(COL_ACC);
    pal[C_DIM] = rgb(COL_DIM);
    pal[C_WARN] = rgb(COL_WARN);
    px_bg = rgb(COL_BG);
    px_pan = rgb(COL_PAN);
    px_line = rgb(COL_LINE);
    layout();
    fb_ok = true;
    clear_screen();
    klog("fb: %ux%u at %llx, console %ux%u cells\n", fb_w, fb_h, bi->fb_addr, cols, rows);
}
