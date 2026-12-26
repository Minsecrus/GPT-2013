/*
 * Rime OS :: user-space library.
 */
#include "rime.h"

NORETURN void sys_exit(s32 code)
{
    for (;;)
        SC1(SYS_exit, code);
}

/* MinGW's GCC emits a call to this from main(); other compilers do not. */
void __main(void)
{
}

/* ---- rime_ring --------------------------------------------------------- */

int uring_init(struct uring *r, u32 entries, u32 flags)
{
    struct rime_ring_info info;
    cap_t cap = sys_ring_setup(entries, flags, &info);
    if (cap < 0)
        return cap;
    r->cap = cap;
    r->hdr = (struct rime_ring_hdr *)info.addr;
    r->sqes = (struct rime_sqe *)(info.addr + r->hdr->sqe_off);
    r->cqes = (struct rime_cqe *)(info.addr + r->hdr->cqe_off);
    r->sq_mask = info.sq_entries - 1;
    r->cq_mask = info.cq_entries - 1;
    r->sq_tail = 0;
    r->unsubmitted = 0;
    r->service_cpu = info.service_cpu;
    return 0;
}

struct rime_sqe *uring_sqe(struct uring *r)
{
    u32 head = atomic_load_acquire(&r->hdr->sq_head);
    if (r->sq_tail - head > r->sq_mask)
        return NULL;
    struct rime_sqe *s = &r->sqes[r->sq_tail++ & r->sq_mask];
    memset(s, 0, sizeof *s);
    r->unsubmitted++;
    return s;
}

/*
 * Make the filled entries visible to the kernel.
 *
 * The tail is published with a release store: the entries were written
 * first, so whoever sees the new tail sees whole entries. Then a full
 * barrier, then the look at NEED_ENTER. Without the barrier our store could
 * still be in the store buffer while we read a stale "kernel is polling",
 * at the very moment the kernel reads a stale tail and decides to stop
 * polling: both would then wait for the other.
 */
int uring_submit(struct uring *r)
{
    u32 n = r->unsubmitted;
    r->unsubmitted = 0;
    atomic_store_release(&r->hdr->sq_tail, r->sq_tail);
    smp_mb();
    if (atomic_load_relaxed(&r->hdr->flags) & RIME_RING_NEED_ENTER)
        return (int)sys_ring_enter(r->cap, n, 0, 0);
    return (int)n;
}

int uring_wait(struct uring *r, u32 n, u64 timeout_ns)
{
    u32 submit = r->unsubmitted;
    r->unsubmitted = 0;
    atomic_store_release(&r->hdr->sq_tail, r->sq_tail);
    return (int)sys_ring_enter(r->cap, submit, n, timeout_ns);
}

u32 uring_ready(struct uring *r)
{
    return atomic_load_acquire(&r->hdr->cq_tail) - r->hdr->cq_head;
}

bool uring_peek(struct uring *r, struct rime_cqe *out)
{
    u32 head = r->hdr->cq_head;
    if (head == atomic_load_acquire(&r->hdr->cq_tail))
        return false;
    *out = r->cqes[head & r->cq_mask];
    atomic_store_release(&r->hdr->cq_head, head + 1);
    return true;
}

/* ---- blocking wrappers ------------------------------------------------- */

static struct uring sync_ring;
static u64 sync_seq;

static s32 sync_op(const struct rime_sqe *tmpl, u64 timeout_ns, struct rime_cqe *out)
{
    struct rime_cqe c;
    struct rime_sqe *s = uring_sqe(&sync_ring);
    if (!s)
        return -E_AGAIN;
    *s = *tmpl;
    s->user_data = ++sync_seq;
    uring_wait(&sync_ring, 1, timeout_ns);
    if (!uring_peek(&sync_ring, &c)) {
        /* Timed out: cancel, then collect both completions. The operation
         * may have finished just as we gave up; if so, keep its result. */
        struct rime_sqe *x = uring_sqe(&sync_ring);
        x->op = RIME_OP_CANCEL;
        x->addr = sync_seq;
        x->user_data = 0;
        uring_wait(&sync_ring, 2, 0);
        s32 res = -E_TIMEDOUT;
        struct rime_cqe t;
        while (uring_peek(&sync_ring, &t)) {
            if (t.user_data == sync_seq && t.res != -E_CANCELED) {
                res = t.res;
                c = t;
            }
        }
        if (res == -E_TIMEDOUT)
            return res;
    }
    if (out)
        *out = c;
    return c.res;
}

s32 rime_read(cap_t cap, void *buf, u32 len, u64 off)
{
    struct rime_sqe s = { .op = RIME_OP_READ, .cap = cap, .addr = (u64)buf, .len = len, .off = off };
    return sync_op(&s, 0, NULL);
}

s32 rime_write(cap_t cap, const void *buf, u32 len)
{
    struct rime_sqe s = { .op = RIME_OP_WRITE, .cap = cap, .addr = (u64)buf, .len = len };
    return sync_op(&s, 0, NULL);
}

s32 rime_sleep_ns(u64 ns)
{
    struct rime_sqe s = { .op = RIME_OP_TIMEOUT, .off = ns };
    return sync_op(&s, 0, NULL);
}

s32 rime_wait(cap_t proc)
{
    struct rime_sqe s = { .op = RIME_OP_WAIT, .cap = proc };
    return sync_op(&s, 0, NULL);
}

s32 rime_ping(cap_t net, u32 ip, u32 seq, u64 timeout_ns, u64 *rtt_ns)
{
    struct rime_sqe s = { .op = RIME_OP_PING, .cap = net, .off = ip, .arg = seq };
    struct rime_cqe c;
    s32 r = sync_op(&s, timeout_ns, &c);
    if (r >= 0 && rtt_ns)
        *rtt_ns = c.aux2;
    return r;
}

s32 rime_udp_send(cap_t sock, u32 ip, u16 port, const void *buf, u32 len)
{
    struct rime_sqe s = { .op = RIME_OP_WRITE, .cap = sock, .addr = (u64)buf, .len = len, .off = ip,
                          .arg = port };
    return sync_op(&s, 0, NULL);
}

s32 rime_udp_recv(cap_t sock, void *buf, u32 len, u32 *ip, u16 *port, u64 timeout_ns)
{
    struct rime_sqe s = { .op = RIME_OP_READ, .cap = sock, .addr = (u64)buf, .len = len };
    struct rime_cqe c;
    s32 r = sync_op(&s, timeout_ns, &c);
    if (r >= 0) {
        if (ip)
            *ip = (u32)c.aux2;
        if (port)
            *port = (u16)c.aux;
    }
    return r;
}

/* ---- console ----------------------------------------------------------- */

void print(const char *s)
{
    rime_write(CAP_CONSOLE, s, (u32)strlen(s));
}

int printf(const char *fmt, ...)
{
    char buf[1024];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    if (n >= (int)sizeof buf)
        n = (int)sizeof buf - 1;
    rime_write(CAP_CONSOLE, buf, (u32)n);
    return n;
}

int getchar(void)
{
    char c;
    s32 r = rime_read(CAP_CONSOLE, &c, 1, 0);
    return r == 1 ? (u8)c : -1;
}

int readline(char *buf, int size)
{
    int n = 0;
    for (;;) {
        int c = getchar();
        if (c < 0)
            return -1;
        if (c == '\n') {
            print("\n");
            buf[n] = 0;
            return n;
        }
        if (c == '\b' || c == 0x7F) {
            if (n) {
                n--;
                print("\b \b");
            }
            continue;
        }
        if (c == 3) {                   /* Ctrl-C: drop the line */
            print("^C\n");
            buf[0] = 0;
            return 0;
        }
        if (c == 4 && n == 0)           /* Ctrl-D on an empty line */
            return -1;
        if (c < 0x20 || n >= size - 1)
            continue;
        buf[n++] = (char)c;
        char echo[2] = { (char)c, 0 };
        print(echo);
    }
}

/* ---- heap --------------------------------------------------------------
 * First fit over a free list, fed by frames taken from the memory pool this
 * process was given. Small and slow, which is fine for what runs here.
 */
struct chunk {
    usize size;                 /* whole chunk, header included */
    struct chunk *next;         /* when free */
};

#define HEAP_GROW_PAGES 16
static struct chunk *free_list;

static bool heap_grow(usize need)
{
    u64 npages = (need + sizeof(struct chunk) + PAGE_SIZE - 1) / PAGE_SIZE;
    if (npages < HEAP_GROW_PAGES)
        npages = HEAP_GROW_PAGES;
    cap_t frame = sys_frame_alloc(CAP_MEM, npages);
    if (frame < 0)
        return false;
    s64 va = sys_vm_map(frame, 0, 0, npages, VM_R | VM_W);
    sys_cap_drop(frame);                /* the mapping keeps the frame alive */
    if (va < 0)
        return false;
    struct chunk *c = (struct chunk *)va;
    c->size = npages * PAGE_SIZE;
    c->next = free_list;
    free_list = c;
    return true;
}

void *malloc(usize n)
{
    n = ALIGN_UP(n + sizeof(struct chunk), 16);
    for (int attempt = 0; attempt < 2; attempt++) {
        for (struct chunk **pp = &free_list; *pp; pp = &(*pp)->next) {
            struct chunk *c = *pp;
            if (c->size < n)
                continue;
            if (c->size - n >= 64) {            /* split: hand out the front */
                struct chunk *rest = (struct chunk *)((u8 *)c + n);
                rest->size = c->size - n;
                rest->next = c->next;
                *pp = rest;
                c->size = n;
            } else {
                *pp = c->next;
            }
            return c + 1;
        }
        if (!heap_grow(n))
            return NULL;
    }
    return NULL;
}

void *calloc(usize n, usize size)
{
    void *p = malloc(n * size);
    if (p)
        memset(p, 0, n * size);
    return p;
}

void free(void *p)
{
    if (!p)
        return;
    struct chunk *c = (struct chunk *)p - 1;
    c->next = free_list;
    free_list = c;
}

/* ---- odds and ends ----------------------------------------------------- */

const char *rime_strerror(s64 err)
{
    static const char *const names[] = {
        "ok", "invalid argument", "out of memory", "no such capability", "permission denied",
        "not found", "bad address", "busy", "try again", "timed out", "not implemented",
        "too big", "already exists", "I/O error", "no space", "not an executable",
        "rejected by the verifier", "cancelled", "unreachable",
    };
    if (err < 0)
        err = -err;
    return err < (s64)ARRAY_SIZE(names) ? names[err] : "unknown error";
}

const char *rime_cap_type_name(u32 type)
{
    static const char *const names[CAP_T_MAX] = {
        "-", "mempool", "frame", "proc", "ring", "console", "fs", "file", "net", "udp",
        "bpf-prog", "bpf-map", "sysinfo", "cpuset",
    };
    return type < CAP_T_MAX ? names[type] : "?";
}

char *format_ip(char *buf, usize size, u32 ip)
{
    snprintf(buf, size, "%u.%u.%u.%u", ip & 0xFF, (ip >> 8) & 0xFF, (ip >> 16) & 0xFF, ip >> 24);
    return buf;
}

/* Start a program from the boot file system. `caps` lists which of our
 * capabilities the child gets, by child slot. Returns its PROC capability. */
cap_t rime_spawn(const char *path, const char *args, const cap_t *caps, u32 ncaps, cap_t cpuset, u32 cpu)
{
    cap_t file = sys_open(CAP_FS, path);
    if (file < 0)
        return file;
    struct rime_spawn req = {
        .file = file, .cpuset = cpuset, .cpu = cpu, .ncaps = ncaps, .caps = (u64)caps,
        .args = (u64)args, .args_len = args ? (u32)strlen(args) : 0,
    };
    const char *base = path;
    for (const char *p = path; *p; p++)
        if (*p == '/')
            base = p + 1;
    strlcpy(req.name, base, sizeof req.name);
    cap_t proc = sys_spawn(&req);
    sys_cap_drop(file);
    return proc;
}

/* ---- start-up ---------------------------------------------------------- */

#define MAX_ARGS 24

void rime_start(char *args, u64 args_len)
{
    static char *argv[MAX_ARGS + 1];
    int argc = 0;

    if (uring_init(&sync_ring, 32, 0) < 0)
        sys_exit(-E_NOMEM);

    /* The kernel put the command line on our stack; split it in place. */
    char *p = args, *end = args + args_len;
    while (p < end && argc < MAX_ARGS) {
        while (p < end && *p == ' ')
            *p++ = 0;
        if (p >= end)
            break;
        argv[argc++] = p;
        while (p < end && *p != ' ')
            p++;
    }
    if (p < end)
        *p = 0;
    argv[argc] = NULL;
    sys_exit(main(argc, argv));
}
