/*
 * Rime OS :: console input.
 *
 * The keyboard and the serial port both interrupt core 0, so the input
 * queue and the list of readers belong to core 0. A reader on another core
 * is parked here through a mailbox and gets its bytes back the same way.
 */
#include "kernel.h"
#include "cpu.h"
#include "dev.h"
#include "kring.h"

#define TTY_BUF 256

static char inbuf[TTY_BUF];
static u32 in_head, in_tail;
static struct list readers = { &readers, &readers };

/* Core 0, interrupts off: hand queued input to the readers in order. */
static void tty_serve(void)
{
    while (in_head != in_tail && !list_empty(&readers)) {
        struct ring_op *op = list_entry(readers.next, struct ring_op, wait_link);
        char tmp[64];
        u32 n = 0;
        list_del(&op->wait_link);
        while (n < op->len && n < sizeof tmp && in_head != in_tail)
            tmp[n++] = inbuf[in_head++ % TTY_BUF];
        ring_op_complete(op, (s32)n, 0, 0, tmp, n);
    }
}

static void read_msg(u64 opp, u64 unused)
{
    struct ring_op *op = (struct ring_op *)opp;
    list_add_tail(&readers, &op->wait_link);
    tty_serve();
}

static void cancel_msg(u64 opp, u64 unused)
{
    struct ring_op *op = (struct ring_op *)opp;
    if (!list_empty(&op->wait_link)) {
        list_del(&op->wait_link);
        ring_op_complete(op, -E_CANCELED, 0, 0, NULL, 0);
    }
}

static void cancel_local(struct ring_op *op)
{
    if (!list_empty(&op->wait_link))
        list_del(&op->wait_link);
}

static void cancel_remote(struct ring_op *op)
{
    cpu_send(0, cancel_msg, (u64)op, 0);
}

void tty_read(struct ring_op *op)
{
    if (op->len == 0) {
        ring_op_complete(op, 0, 0, 0, NULL, 0);
        return;
    }
    if (this_cpu()->id == 0) {
        op->cancel = cancel_local;
        read_msg((u64)op, 0);
    } else {
        op->remote = true;
        op->cancel = cancel_remote;
        cpu_send(0, read_msg, (u64)op, 0);
    }
}

/* From the keyboard and serial interrupt handlers, on core 0. */
void console_input(char c)
{
    if (in_tail - in_head < TTY_BUF)
        inbuf[in_tail++ % TTY_BUF] = c;
    tty_serve();
}

void tty_init(void)
{
    list_init(&readers);
}
