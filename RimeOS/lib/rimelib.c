/*
 * Rime OS :: the little bit of libc nobody can do without.
 * Compiled twice: once into the kernel, once into the user library.
 */
#include <rime/lib.h>

void *memcpy(void *dst, const void *src, usize n)
{
    void *ret = dst;
    __asm__ volatile("rep movsb" : "+D"(dst), "+S"(src), "+c"(n) : : "memory");
    return ret;
}

void *memmove(void *dst, const void *src, usize n)
{
    u8 *d = dst;
    const u8 *s = src;
    if (d == s || n == 0)
        return dst;
    if (d < s || d >= s + n)
        return memcpy(dst, src, n);
    d += n;
    s += n;
    while (n--)
        *--d = *--s;
    return dst;
}

void *memset(void *dst, int c, usize n)
{
    void *ret = dst;
    __asm__ volatile("rep stosb" : "+D"(dst), "+c"(n) : "a"(c) : "memory");
    return ret;
}

int memcmp(const void *a, const void *b, usize n)
{
    const u8 *x = a, *y = b;
    for (; n; n--, x++, y++)
        if (*x != *y)
            return (int)*x - (int)*y;
    return 0;
}

usize strlen(const char *s)
{
    usize n = 0;
    while (s[n])
        n++;
    return n;
}

usize strnlen(const char *s, usize max)
{
    usize n = 0;
    while (n < max && s[n])
        n++;
    return n;
}

int strcmp(const char *a, const char *b)
{
    while (*a && *a == *b)
        a++, b++;
    return (int)(u8)*a - (int)(u8)*b;
}

int strncmp(const char *a, const char *b, usize n)
{
    for (; n; n--, a++, b++) {
        if (*a != *b)
            return (int)(u8)*a - (int)(u8)*b;
        if (!*a)
            break;
    }
    return 0;
}

/* Copies at most size-1 bytes and always terminates. Returns strlen(src). */
usize strlcpy(char *dst, const char *src, usize size)
{
    usize len = strlen(src);
    if (size) {
        usize n = len < size - 1 ? len : size - 1;
        memcpy(dst, src, n);
        dst[n] = 0;
    }
    return len;
}

char *strchr(const char *s, int c)
{
    for (; *s; s++)
        if (*s == (char)c)
            return (char *)s;
    return c == 0 ? (char *)s : NULL;
}

u64 strtou64(const char *s, const char **end, int base)
{
    u64 v = 0;
    if (base == 0) {
        base = 10;
        if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) {
            base = 16;
            s += 2;
        }
    }
    for (;; s++) {
        int d;
        if (*s >= '0' && *s <= '9')
            d = *s - '0';
        else if (*s >= 'a' && *s <= 'f')
            d = *s - 'a' + 10;
        else if (*s >= 'A' && *s <= 'F')
            d = *s - 'A' + 10;
        else
            break;
        if (d >= base)
            break;
        v = v * (u64)base + (u64)d;
    }
    if (end)
        *end = s;
    return v;
}

/* "a.b.c.d" -> network byte order. Returns 0 (and leaves *end alone) on error. */
u32 parse_ipv4(const char *s, const char **end)
{
    u32 ip = 0;
    for (int i = 0; i < 4; i++) {
        const char *e;
        u64 v = strtou64(s, &e, 10);
        if (e == s || v > 255)
            return 0;
        ip |= (u32)v << (8 * i);
        s = e;
        if (i < 3) {
            if (*s != '.')
                return 0;
            s++;
        }
    }
    if (end)
        *end = s;
    return ip;
}

/* ---- formatted output --------------------------------------------------
 * Supports %d %i %u %x %X %p %s %c %%, the flags '-', '0' and '+', a width and a
 * precision (either may be '*'), and the length modifiers l, ll and z.
 */
struct fmt_out {
    char *buf;
    usize size;
    usize pos;
};

static void emit(struct fmt_out *o, char c)
{
    if (o->pos + 1 < o->size)
        o->buf[o->pos] = c;
    o->pos++;
}

static void emit_padded(struct fmt_out *o, const char *s, int len, int width, bool left, char pad)
{
    if (!left)
        for (int i = len; i < width; i++)
            emit(o, pad);
    for (int i = 0; i < len; i++)
        emit(o, s[i]);
    if (left)
        for (int i = len; i < width; i++)
            emit(o, ' ');
}

int vsnprintf(char *buf, usize size, const char *fmt, va_list ap)
{
    struct fmt_out o = { buf, size, 0 };

    for (; *fmt; fmt++) {
        if (*fmt != '%') {
            emit(&o, *fmt);
            continue;
        }
        fmt++;

        bool left = false, zero = false, plus = false;
        for (;; fmt++) {
            if (*fmt == '-')
                left = true;
            else if (*fmt == '0')
                zero = true;
            else if (*fmt == '+')
                plus = true;
            else
                break;
        }
        int width = 0;
        if (*fmt == '*') {
            width = va_arg(ap, int);
            fmt++;
            if (width < 0) {
                left = true;
                width = -width;
            }
        } else {
            while (*fmt >= '0' && *fmt <= '9')
                width = width * 10 + (*fmt++ - '0');
        }
        int prec = -1;
        if (*fmt == '.') {
            fmt++;
            prec = 0;
            if (*fmt == '*') {
                prec = va_arg(ap, int);
                fmt++;
            } else {
                while (*fmt >= '0' && *fmt <= '9')
                    prec = prec * 10 + (*fmt++ - '0');
            }
        }
        int lmod = 0;
        while (*fmt == 'l') {
            lmod++;
            fmt++;
        }
        if (*fmt == 'z') {
            lmod = 2;
            fmt++;
        }

        char tmp[32];
        int n = 0;
        switch (*fmt) {
        case 'd':
        case 'i': {
            s64 v = lmod >= 2 ? va_arg(ap, s64) : lmod == 1 ? (s64)va_arg(ap, long) : (s64)va_arg(ap, int);
            u64 u = v < 0 ? 0 - (u64)v : (u64)v;
            do {
                tmp[n++] = (char)('0' + u % 10);
                u /= 10;
            } while (u);
            char sign = v < 0 ? '-' : plus ? '+' : 0;
            if (sign) {
                if (zero && !left) {            /* sign goes before the zero padding */
                    emit(&o, sign);
                    if (width)
                        width--;
                } else {
                    tmp[n++] = sign;
                }
            }
            break;
        }
        case 'u':
        case 'x':
        case 'X':
        case 'p': {
            u64 u;
            unsigned base = *fmt == 'u' ? 10 : 16;
            const char *digits = *fmt == 'X' ? "0123456789ABCDEF" : "0123456789abcdef";
            if (*fmt == 'p') {
                u = (u64)va_arg(ap, void *);
                zero = true;
                left = false;
                width = 16;
            } else {
                u = lmod >= 2 ? va_arg(ap, u64) : lmod == 1 ? (u64)va_arg(ap, unsigned long)
                                                            : (u64)va_arg(ap, unsigned int);
            }
            do {
                tmp[n++] = digits[u % base];
                u /= base;
            } while (u);
            break;
        }
        case 's': {
            const char *s = va_arg(ap, const char *);
            if (!s)
                s = "(null)";
            int len = (int)(prec >= 0 ? strnlen(s, (usize)prec) : strlen(s));
            emit_padded(&o, s, len, width, left, ' ');
            continue;
        }
        case 'c':
            tmp[0] = (char)va_arg(ap, int);
            emit_padded(&o, tmp, 1, width, left, ' ');
            continue;
        case '%':
            emit(&o, '%');
            continue;
        case 0:
            fmt--;                              /* stray '%' at the end */
            continue;
        default:
            emit(&o, '%');
            emit(&o, *fmt);
            continue;
        }

        /* numbers were produced least significant digit first */
        for (int i = 0; i < n / 2; i++) {
            char t = tmp[i];
            tmp[i] = tmp[n - 1 - i];
            tmp[n - 1 - i] = t;
        }
        emit_padded(&o, tmp, n, width, left, zero && !left ? '0' : ' ');
    }

    if (size)
        buf[o.pos < size ? o.pos : size - 1] = 0;
    return (int)o.pos;
}

int snprintf(char *buf, usize size, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, size, fmt, ap);
    va_end(ap);
    return n;
}
