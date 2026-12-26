/*
 * Rime OS :: the network stack.
 *
 * Small on purpose: Ethernet, ARP, IPv4 without fragments, ICMP echo, UDP.
 * It runs to completion in the receive interrupt of whichever core's queue
 * the frame arrived on.
 *
 * Ownership: a UDP socket belongs to the core of the process that bound it;
 * an echo request in flight belongs to the core that sent it. A frame that
 * lands on a different core's queue is passed along through that core's
 * mailbox. The only state shared by all cores is the ARP table and the
 * table of bound ports, both written rarely and under a lock.
 */
#include "kernel.h"
#include "cpu.h"
#include "mm.h"
#include "sched.h"
#include "kring.h"
#include "net.h"
#include "kbpf.h"
#include "boot.h"

struct nic *net_nic;

static u32 my_ip, my_mask, my_gw;               /* network byte order */
static struct net_cpu net_cpus[MAX_CPUS];
static struct bpf_prog *hook;                   /* read on every frame; swapped atomically */

static const u8 bcast_mac[ETH_ALEN] = { 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF };

/* ---- checksums ---------------------------------------------------------- */

u16 ip_checksum(const void *data, usize len, u32 sum)
{
    const u8 *p = data;
    for (; len > 1; len -= 2, p += 2)
        sum += (u32)p[0] << 8 | p[1];
    if (len)
        sum += (u32)p[0] << 8;
    while (sum >> 16)
        sum = (sum & 0xFFFF) + (sum >> 16);
    return htons((u16)~sum);
}

/* ---- ARP ----------------------------------------------------------------- */

#define ARP_SLOTS 32

static struct {
    u32 ip;
    u8  mac[ETH_ALEN];
    bool valid;
} arp_table[ARP_SLOTS];
static u32 arp_next;
static struct spinlock arp_lock;        /* writers only */
static u32 arp_seq;                     /* odd while a writer is in the table */

/* Every transmitted packet comes through here, so readers take no lock:
 * they read the table and then check that no writer was active meanwhile. */
static bool arp_lookup(u32 ip, u8 *mac)
{
    for (;;) {
        u32 seq = atomic_load_acquire(&arp_seq);
        if (seq & 1) {
            cpu_relax();
            continue;
        }
        bool found = false;
        for (u32 i = 0; i < ARP_SLOTS; i++) {
            if (arp_table[i].valid && arp_table[i].ip == ip) {
                memcpy(mac, arp_table[i].mac, ETH_ALEN);
                found = true;
                break;
            }
        }
        if (atomic_load_acquire(&arp_seq) == seq)
            return found;
    }
}

static void arp_learn(u32 ip, const u8 *mac)
{
    u8 known[ETH_ALEN];
    if (!ip || (ip & my_mask) != (my_ip & my_mask))
        return;
    /* Called for every received packet: the common case, "I know this one
     * already", must not touch the lock. */
    if (arp_lookup(ip, known) && memcmp(known, mac, ETH_ALEN) == 0)
        return;
    u64 f = spin_lock_irqsave(&arp_lock);
    u32 slot = ARP_SLOTS;
    for (u32 i = 0; i < ARP_SLOTS; i++) {
        if (arp_table[i].valid && arp_table[i].ip == ip) {
            slot = i;
            break;
        }
    }
    if (slot == ARP_SLOTS)
        slot = arp_next++ % ARP_SLOTS;
    if (arp_table[slot].valid && arp_table[slot].ip == ip && memcmp(arp_table[slot].mac, mac, ETH_ALEN) == 0) {
        spin_unlock_irqrestore(&arp_lock, f);       /* nothing new: do not disturb the readers */
        return;
    }
    atomic_add(&arp_seq, 1);
    arp_table[slot].ip = ip;
    memcpy(arp_table[slot].mac, mac, ETH_ALEN);
    arp_table[slot].valid = true;
    atomic_add(&arp_seq, 1);
    spin_unlock_irqrestore(&arp_lock, f);
}

static void xmit(const void *frame, u32 len)
{
    struct net_cpu *n = this_cpu()->net;
    if (net_nic && net_nic->xmit(net_nic, frame, len) == 0) {
        n->tx_packets++;
        n->tx_bytes += len;
    }
}

static void arp_send(u16 oper, const u8 *dst_mac, const u8 *tha, u32 tpa)
{
    u8 frame[ETH_HLEN + sizeof(struct arp_pkt)];
    struct eth_hdr *eth = (struct eth_hdr *)frame;
    struct arp_pkt *arp = (struct arp_pkt *)(frame + ETH_HLEN);

    memcpy(eth->dst, dst_mac, ETH_ALEN);
    memcpy(eth->src, net_nic->mac, ETH_ALEN);
    eth->type = htons(ETH_P_ARP);
    arp->htype = htons(1);
    arp->ptype = htons(ETH_P_IP);
    arp->hlen = ETH_ALEN;
    arp->plen = 4;
    arp->oper = htons(oper);
    memcpy(arp->sha, net_nic->mac, ETH_ALEN);
    arp->spa = my_ip;
    memcpy(arp->tha, tha, ETH_ALEN);
    arp->tpa = tpa;
    xmit(frame, sizeof frame);
}

static void arp_rx(const u8 *frame, u32 len)
{
    if (len < ETH_HLEN + sizeof(struct arp_pkt))
        return;
    const struct arp_pkt *arp = (const struct arp_pkt *)(frame + ETH_HLEN);
    if (arp->htype != htons(1) || arp->ptype != htons(ETH_P_IP) || arp->hlen != ETH_ALEN || arp->plen != 4)
        return;
    arp_learn(arp->spa, arp->sha);
    if (arp->oper == htons(1) && arp->tpa == my_ip)
        arp_send(2, arp->sha, arp->sha, arp->spa);
}

/* Next hop for `ip`: itself if on our subnet, otherwise the gateway.
 * Returns false (after asking the network) when its MAC is not known yet. */
static bool resolve(u32 ip, u8 *mac)
{
    if (ip == 0xFFFFFFFF || ip == (my_ip | ~my_mask)) {
        memcpy(mac, bcast_mac, ETH_ALEN);
        return true;
    }
    u32 hop = (ip & my_mask) == (my_ip & my_mask) ? ip : my_gw;
    if (!hop)
        return false;
    if (arp_lookup(hop, mac))
        return true;
    static const u8 zero[ETH_ALEN];
    arp_send(1, bcast_mac, zero, hop);
    return false;
}

/* ---- IPv4 output --------------------------------------------------------- */

/* Builds Ethernet + IP headers around `payload` and transmits. */
static s32 ip_send(u32 dst, u8 proto, const void *payload, u32 plen, const u8 *dst_mac)
{
    u8 frame[ETH_FRAME_MAX];
    struct eth_hdr *eth = (struct eth_hdr *)frame;
    struct ip_hdr *ip = (struct ip_hdr *)(frame + ETH_HLEN);
    struct net_cpu *n = this_cpu()->net;

    if (!net_nic || !net_nic->link_up)
        return -E_IO;
    if (plen > ETH_FRAME_MAX - ETH_HLEN - sizeof *ip)
        return -E_TOOBIG;
    memcpy(eth->dst, dst_mac, ETH_ALEN);
    memcpy(eth->src, net_nic->mac, ETH_ALEN);
    eth->type = htons(ETH_P_IP);
    ip->ver_ihl = 0x45;
    ip->tos = 0;
    ip->total_len = htons((u16)(sizeof *ip + plen));
    ip->id = htons(n->ip_id++);
    ip->frag_off = htons(0x4000);       /* don't fragment */
    ip->ttl = 64;
    ip->proto = proto;
    ip->csum = 0;
    ip->src = my_ip;
    ip->dst = dst;
    ip->csum = ip_checksum(ip, sizeof *ip, 0);
    memcpy(ip + 1, payload, plen);
    xmit(frame, ETH_HLEN + sizeof *ip + plen);
    return 0;
}

/* ---- ICMP echo ----------------------------------------------------------- */

#define PING_PAYLOAD 56
#define PING_ARP_TRIES 20

static void ping_cancel(struct ring_op *op)
{
    if (!list_empty(&op->wait_link))
        list_del(&op->wait_link);
}

/* op->off = target address, op->arg = sequence, op->len reused as the ICMP id,
 * op->addr as the number of ARP attempts so far. */
static void ping_try(void *arg)
{
    struct ring_op *op = arg;
    u8 mac[ETH_ALEN];
    u8 pkt[sizeof(struct icmp_hdr) + PING_PAYLOAD];
    struct icmp_hdr *icmp = (struct icmp_hdr *)pkt;

    if (!resolve((u32)op->off, mac)) {
        if (++op->addr > PING_ARP_TRIES) {
            ring_op_complete(op, -E_UNREACH, 0, 0, NULL, 0);
            return;
        }
        timer_arm(&op->timer, ktime_ns() + 50000000ull, ping_try, op);
        return;
    }
    icmp->type = 8;
    icmp->code = 0;
    icmp->csum = 0;
    icmp->id = htons((u16)op->len);
    icmp->seq = htons((u16)op->arg);
    for (u32 i = 0; i < PING_PAYLOAD; i++)
        pkt[sizeof *icmp + i] = (u8)('a' + i % 26);
    icmp->csum = ip_checksum(pkt, sizeof pkt, 0);
    op->t0 = ktime_ns();
    s32 r = ip_send((u32)op->off, IPPROTO_ICMP, pkt, sizeof pkt, mac);
    if (r)
        ring_op_complete(op, r, 0, 0, NULL, 0);
}

void net_ping(struct ring_op *op, u32 ip, u32 seq)
{
    static u16 next_id;
    struct cpu *c = this_cpu();

    if (!net_nic || !ip) {
        ring_op_complete(op, net_nic ? -E_INVAL : -E_IO, 0, 0, NULL, 0);
        return;
    }
    /* The id carries our core number, so whichever core receives the reply
     * knows where to send it. */
    op->len = (c->id << 12) | (atomic_fetch_add(&next_id, 1) & 0xFFF);
    op->addr = 0;
    op->cancel = ping_cancel;
    list_add_tail(&c->net->pings, &op->wait_link);
    ping_try(op);
}

/* On the core that sent the request. a = id << 16 | seq, b = ttl << 56 | rx time. */
static void ping_reply_msg(u64 a, u64 b)
{
    struct net_cpu *n = this_cpu()->net;
    u16 id = (u16)(a >> 16), seq = (u16)a;
    u64 rx_ns = b & 0x00FFFFFFFFFFFFFFull;

    list_for_each(pos, &n->pings) {
        struct ring_op *op = list_entry(pos, struct ring_op, wait_link);
        if ((u16)op->len == id && (u16)op->arg == seq && op->t0) {
            u64 rtt = rx_ns > op->t0 ? rx_ns - op->t0 : 0;
            list_del(&op->wait_link);
            ring_op_complete(op, (s32)(b >> 56), 0, rtt, NULL, 0);     /* res = TTL, aux2 = RTT in ns */
            return;
        }
    }
}

static void icmp_rx(const u8 *frame, const struct ip_hdr *ip, const u8 *data, u32 len)
{
    if (len < sizeof(struct icmp_hdr) || ip_checksum(data, len, 0) != 0)
        return;
    const struct icmp_hdr *icmp = (const struct icmp_hdr *)data;

    if (icmp->type == 8 && icmp->code == 0) {       /* echo request: answer in place */
        u8 reply[ETH_FRAME_MAX];
        if (len > sizeof reply)
            return;
        memcpy(reply, data, len);
        struct icmp_hdr *r = (struct icmp_hdr *)reply;
        r->type = 0;
        r->csum = 0;
        r->csum = ip_checksum(reply, len, 0);
        ip_send(ip->src, IPPROTO_ICMP, reply, len, ((const struct eth_hdr *)frame)->src);
    } else if (icmp->type == 0) {                   /* echo reply: someone here is waiting */
        u16 id = ntohs(icmp->id);
        u32 cpu = id >> 12;
        if (cpu < ncpus)
            cpu_send(cpu, ping_reply_msg, (u64)id << 16 | ntohs(icmp->seq),
                     (u64)ip->ttl << 56 | (ktime_ns() & 0x00FFFFFFFFFFFFFFull));
    }
}

/* ---- UDP ----------------------------------------------------------------- */

#define UDP_QUEUE_MAX   64
#define UDP_PORTS       32

struct udp_dgram {
    struct list link;
    u32 src_ip;
    u16 src_port;
    u16 len;
    u8  data[];
};

struct udp_sock {
    struct kobj obj;                    /* CAP_T_UDP */
    struct list link;                   /* on the owner core's list */
    struct list rxq;                    /* datagrams nobody has asked for yet */
    struct list waiters;                /* receive operations with nothing to receive */
    u32 rxq_len;
    u32 cpu;
    u16 port;
    u64 rx_dropped;
};

/* Which core owns which port. Written under the lock at bind and close;
 * read without it on the receive path, one aligned word at a time. */
static struct {
    u32 port;                           /* 0 = free; otherwise port | owner core << 16 | 1 << 31 */
} udp_ports[UDP_PORTS];
static struct spinlock udp_lock;

static struct udp_sock *udp_find(struct net_cpu *n, u16 port)
{
    list_for_each(pos, &n->udp_socks) {
        struct udp_sock *s = list_entry(pos, struct udp_sock, link);
        if (s->port == port)
            return s;
    }
    return NULL;
}

/* Owner core, interrupts off: pair queued datagrams with waiting readers. */
static void udp_serve(struct udp_sock *s)
{
    while (!list_empty(&s->rxq) && !list_empty(&s->waiters)) {
        struct udp_dgram *d = list_entry(s->rxq.next, struct udp_dgram, link);
        struct ring_op *op = list_entry(s->waiters.next, struct ring_op, wait_link);
        list_del(&d->link);
        list_del(&op->wait_link);
        s->rxq_len--;
        if (d->len)
            ring_op_complete(op, d->len, d->src_port, d->src_ip, d->data, d->len);
        else
            ring_op_complete(op, 0, d->src_port, d->src_ip, NULL, 0);
        kfree(d);
    }
}

/* Owner core. Takes ownership of `d`. */
static void udp_deliver(u16 port, struct udp_dgram *d)
{
    struct net_cpu *n = this_cpu()->net;
    struct udp_sock *s = udp_find(n, port);
    if (!s || s->rxq_len >= UDP_QUEUE_MAX) {
        if (s)
            s->rx_dropped++;
        n->rx_dropped++;
        kfree(d);
        return;
    }
    list_add_tail(&s->rxq, &d->link);
    s->rxq_len++;
    udp_serve(s);
}

static void udp_deliver_msg(u64 port, u64 dgram)
{
    udp_deliver((u16)port, (struct udp_dgram *)dgram);
}

static void udp_rx(const struct ip_hdr *ip, const u8 *data, u32 len)
{
    struct net_cpu *n = this_cpu()->net;
    if (len < sizeof(struct udp_hdr))
        return;
    const struct udp_hdr *udp = (const struct udp_hdr *)data;
    u32 ulen = ntohs(udp->len);
    if (ulen < sizeof *udp || ulen > len)
        return;
    if (udp->csum) {                    /* zero means the sender did not compute one */
        u32 pseudo = (ntohl(ip->src) >> 16) + (ntohl(ip->src) & 0xFFFF) + (ntohl(ip->dst) >> 16) +
                     (ntohl(ip->dst) & 0xFFFF) + IPPROTO_UDP + ulen;
        if (ip_checksum(data, ulen, pseudo) != 0) {
            n->rx_dropped++;
            return;
        }
    }
    u16 port = ntohs(udp->dport);
    u32 plen = ulen - sizeof *udp;

    /* Who has this port? */
    u32 owner = MAX_CPUS;
    for (u32 i = 0; i < UDP_PORTS; i++) {
        u32 v = atomic_load_acquire(&udp_ports[i].port);
        if ((v & 0x80000000u) && (u16)v == port) {
            owner = (v >> 16) & 0xFF;
            break;
        }
    }
    if (owner >= ncpus || plen > UDP_MAX_PAYLOAD) {
        n->rx_dropped++;
        return;
    }
    struct udp_dgram *d = kmalloc(sizeof *d + plen);
    if (!d) {
        n->rx_dropped++;
        return;
    }
    d->src_ip = ip->src;
    d->src_port = ntohs(udp->sport);
    d->len = (u16)plen;
    memcpy(d->data, udp + 1, plen);
    if (owner == this_cpu()->id)
        udp_deliver(port, d);
    else
        cpu_send(owner, udp_deliver_msg, port, (u64)d);    /* the frame hashed to another core's queue */
}

/* A socket can change cores (udp_move). A message addressed to its old core
 * is simply passed on. */
static bool udp_chase(struct udp_sock *s, void (*fn)(u64, u64), u64 a, u64 b)
{
    u32 cpu = atomic_load_acquire(&s->cpu);
    if (cpu == this_cpu()->id)
        return false;
    cpu_send(cpu, fn, a, b);
    return true;
}

static void udp_close_msg(u64 sock, u64 unused)
{
    struct udp_sock *s = (struct udp_sock *)sock;
    if (udp_chase(s, udp_close_msg, sock, unused))
        return;
    if (!list_empty(&s->link))
        list_del(&s->link);
    list_for_each_safe(pos, tmp, &s->rxq) {
        list_del(pos);
        kfree(list_entry(pos, struct udp_dgram, link));
    }
    list_for_each_safe(pos, tmp, &s->waiters) {
        struct ring_op *op = list_entry(pos, struct ring_op, wait_link);
        list_del(&op->wait_link);
        ring_op_complete(op, -E_CANCELED, 0, 0, NULL, 0);
    }
    kfree(s);
}

/* The last capability went away, possibly on another core. */
static void udp_destroy(struct kobj *o)
{
    struct udp_sock *s = container_of(o, struct udp_sock, obj);
    u64 f = spin_lock_irqsave(&udp_lock);
    for (u32 i = 0; i < UDP_PORTS; i++)
        if ((udp_ports[i].port & 0x80000000u) && (u16)udp_ports[i].port == s->port)
            atomic_store_release(&udp_ports[i].port, 0);
    spin_unlock_irqrestore(&udp_lock, f);
    cpu_send(atomic_load_acquire(&s->cpu), udp_close_msg, (u64)s, 0);
}

int udp_bind(u16 port, struct kobj **out)
{
    struct cpu *c = this_cpu();
    if (!port)
        return -E_INVAL;
    struct udp_sock *s = kzalloc(sizeof *s);
    if (!s)
        return -E_NOMEM;

    int err = -E_NOSPC;
    u64 f = spin_lock_irqsave(&udp_lock);
    u32 free_slot = UDP_PORTS;
    for (u32 i = 0; i < UDP_PORTS; i++) {
        u32 v = udp_ports[i].port;
        if (!(v & 0x80000000u)) {
            if (free_slot == UDP_PORTS)
                free_slot = i;
        } else if ((u16)v == port) {
            err = -E_EXIST;
            free_slot = UDP_PORTS;
            break;
        }
    }
    if (free_slot != UDP_PORTS) {
        atomic_store_release(&udp_ports[free_slot].port, 0x80000000u | (c->id << 16) | port);
        err = 0;
    }
    spin_unlock_irqrestore(&udp_lock, f);
    if (err) {
        kfree(s);
        return err;
    }
    kobj_init(&s->obj, CAP_T_UDP, udp_destroy);
    list_init(&s->rxq);
    list_init(&s->waiters);
    s->port = port;
    s->cpu = c->id;
    list_add_tail(&c->net->udp_socks, &s->link);
    *out = &s->obj;
    return 0;
}

u16 udp_port_of(struct kobj *sock)
{
    return container_of(sock, struct udp_sock, obj)->port;
}

static void udp_cancel_local(struct ring_op *op)
{
    if (!list_empty(&op->wait_link))
        list_del(&op->wait_link);
}

static void udp_cancel_msg(u64 opp, u64 unused)
{
    struct ring_op *op = (struct ring_op *)opp;
    if (udp_chase(container_of(op->obj, struct udp_sock, obj), udp_cancel_msg, opp, unused))
        return;
    if (!list_empty(&op->wait_link)) {
        list_del(&op->wait_link);
        ring_op_complete(op, -E_CANCELED, 0, 0, NULL, 0);
    }
}

static void udp_cancel_remote(struct ring_op *op)
{
    struct udp_sock *s = container_of(op->obj, struct udp_sock, obj);
    cpu_send(atomic_load_acquire(&s->cpu), udp_cancel_msg, (u64)op, 0);
}

static void udp_recv_msg(u64 sock, u64 opp)
{
    struct udp_sock *s = (struct udp_sock *)sock;
    struct ring_op *op = (struct ring_op *)opp;
    if (udp_chase(s, udp_recv_msg, sock, opp))
        return;
    list_add_tail(&s->waiters, &op->wait_link);
    udp_serve(s);
}

static void udp_adopt_msg(u64 sock, u64 unused)
{
    struct udp_sock *s = (struct udp_sock *)sock;
    list_add_tail(&this_cpu()->net->udp_socks, &s->link);
    udp_serve(s);
    kobj_put(&s->obj);
}

static void udp_move_msg(u64 sock, u64 to)
{
    struct udp_sock *s = (struct udp_sock *)sock;
    if (udp_chase(s, udp_move_msg, sock, to))
        return;
    if (to == this_cpu()->id) {
        kobj_put(&s->obj);
        return;
    }
    list_del(&s->link);
    u64 f = spin_lock_irqsave(&udp_lock);
    for (u32 i = 0; i < UDP_PORTS; i++)
        if ((udp_ports[i].port & 0x80000000u) && (u16)udp_ports[i].port == s->port)
            atomic_store_release(&udp_ports[i].port, 0x80000000u | ((u32)to << 16) | s->port);
    spin_unlock_irqrestore(&udp_lock, f);
    atomic_store_release(&s->cpu, (u32)to);
    cpu_send((u32)to, udp_adopt_msg, sock, 0);
}

/* Hand the socket to another core: from now on its datagrams are queued,
 * and its readers parked, there. Anything in transit to the old core while
 * the move is under way is dropped, as UDP is allowed to. */
void udp_move(struct kobj *sock, u32 cpu)
{
    struct udp_sock *s = container_of(sock, struct udp_sock, obj);
    kobj_get(sock);
    cpu_send(atomic_load_acquire(&s->cpu), udp_move_msg, (u64)s, cpu);
}

/* Park a receive operation on the socket. The caller's ring may live on a
 * different core than the socket if the capability was passed along. */
void udp_recv(struct kobj *sock, struct ring_op *op)
{
    struct udp_sock *s = container_of(sock, struct udp_sock, obj);
    u32 cpu = atomic_load_acquire(&s->cpu);
    if (cpu == this_cpu()->id) {
        op->cancel = udp_cancel_local;
        udp_recv_msg((u64)s, (u64)op);
    } else {
        op->remote = true;
        op->cancel = udp_cancel_remote;
        cpu_send(cpu, udp_recv_msg, (u64)s, (u64)op);
    }
}

/* Send one datagram from this socket, on the calling core's transmit queue. */
s32 udp_send(struct kobj *sock, const void *data, u32 len, u32 ip, u16 port)
{
    struct udp_sock *s = container_of(sock, struct udp_sock, obj);
    u8 pkt[sizeof(struct udp_hdr) + UDP_MAX_PAYLOAD];
    struct udp_hdr *udp = (struct udp_hdr *)pkt;
    u8 mac[ETH_ALEN];

    if (len > UDP_MAX_PAYLOAD)
        return -E_TOOBIG;
    if (!ip || !port)
        return -E_INVAL;
    if (!resolve(ip, mac))
        return -E_AGAIN;                /* an ARP request is on its way: try again shortly */
    memcpy(udp + 1, data, len);
    udp->sport = htons(s->port);
    udp->dport = htons(port);
    udp->len = htons((u16)(sizeof *udp + len));
    udp->csum = 0;
    u32 pseudo = (ntohl(my_ip) >> 16) + (ntohl(my_ip) & 0xFFFF) + (ntohl(ip) >> 16) + (ntohl(ip) & 0xFFFF) +
                 IPPROTO_UDP + (u32)(sizeof *udp + len);
    udp->csum = ip_checksum(pkt, sizeof *udp + len, pseudo);
    if (udp->csum == 0)
        udp->csum = 0xFFFF;
    s32 r = ip_send(ip, IPPROTO_UDP, pkt, (u32)(sizeof *udp + len), mac);
    return r ? r : (s32)len;
}

/* ---- receive ------------------------------------------------------------- */

static void ip_rx(const u8 *frame, u32 len)
{
    struct net_cpu *n = this_cpu()->net;
    if (len < ETH_HLEN + sizeof(struct ip_hdr))
        goto drop;
    const struct ip_hdr *ip = (const struct ip_hdr *)(frame + ETH_HLEN);
    u32 hlen = (ip->ver_ihl & 0xF) * 4, total = ntohs(ip->total_len);
    if ((ip->ver_ihl >> 4) != 4 || hlen < sizeof *ip || total < hlen || total > len - ETH_HLEN ||
        ip_checksum(ip, hlen, 0) != 0 || (ntohs(ip->frag_off) & 0x3FFF))
        goto drop;
    if (ip->dst != my_ip && ip->dst != 0xFFFFFFFF && ip->dst != (my_ip | ~my_mask))
        goto drop;
    arp_learn(ip->src, ((const struct eth_hdr *)frame)->src);

    const u8 *data = (const u8 *)ip + hlen;
    if (ip->proto == IPPROTO_ICMP)
        icmp_rx(frame, ip, data, total - hlen);
    else if (ip->proto == IPPROTO_UDP)
        udp_rx(ip, data, total - hlen);
    else
        goto drop;
    return;
drop:
    n->rx_dropped++;
}

void net_rx(struct nic *nic, u32 queue, u8 *frame, u32 len)
{
    struct cpu *c = this_cpu();
    struct net_cpu *n = c->net;

    n->rx_packets++;
    n->rx_bytes += len;

    /* The hook: a verified program gets the first look at every frame. */
    struct bpf_prog *prog = atomic_load_acquire(&hook);
    if (prog) {
        struct rime_pkt_ctx ctx = {
            .data = (u64)frame, .data_end = (u64)frame + len, .len = len, .queue = queue, .cpu = c->id,
        };
        u64 t0 = rdtsc();
        u64 verdict = bpf_prog_run(prog, &ctx);
        n->hook_ns += rdtsc() - t0;     /* TSC ticks; converted when read */
        if (verdict == RIME_PKT_TX) {
            n->hook_tx++;
            xmit(frame, len);
            return;
        }
        if (verdict != RIME_PKT_PASS) {
            n->hook_drop++;
            return;
        }
        n->hook_pass++;
    }

    switch (ntohs(((struct eth_hdr *)frame)->type)) {
    case ETH_P_ARP:
        arp_rx(frame, len);
        break;
    case ETH_P_IP:
        ip_rx(frame, len);
        break;
    default:
        n->rx_dropped++;
    }
}

/* ---- hook management ----------------------------------------------------- */

struct hook_retire {
    struct bpf_prog *prog;
    u32 pending;
};

static void hook_retire_msg(u64 rp, u64 unused)
{
    struct hook_retire *r = (struct hook_retire *)rp;
    if (atomic_sub(&r->pending, 1) == 0) {
        kobj_put(&r->prog->obj);
        kfree(r);
    }
}

/*
 * Replace the receive hook. The old program may be running on other cores
 * at this very moment, so it is released only after every core has taken a
 * mailbox message, which it can only do between two frames.
 */
int net_attach_hook(struct bpf_prog *prog)
{
    if (prog)
        kobj_get(&prog->obj);
    struct bpf_prog *old = atomic_xchg(&hook, prog);
    if (!old)
        return 0;
    struct hook_retire *r = kmalloc(sizeof *r);
    if (!r)
        return 0;                       /* leak one program rather than risk freeing it early */
    r->prog = old;
    r->pending = ncpus;
    for (u32 i = 0; i < ncpus; i++)
        cpu_send(i, hook_retire_msg, (u64)r, 0);
    return 0;
}

bool net_hook_attached(void)
{
    return atomic_load_relaxed(&hook) != NULL;
}

/* ---- configuration and statistics ---------------------------------------- */

void net_configure(u32 ip, u32 netmask, u32 gateway)
{
    my_ip = ip;
    my_mask = netmask ? netmask : htonl(0xFFFFFF00);
    my_gw = gateway;
    u64 f = spin_lock_irqsave(&arp_lock);
    atomic_add(&arp_seq, 1);
    memset(arp_table, 0, sizeof arp_table);
    atomic_add(&arp_seq, 1);
    spin_unlock_irqrestore(&arp_lock, f);
    if (net_nic && net_nic->link_up) {  /* gratuitous ARP: tell the segment where we are */
        u64 g = irq_save();
        arp_send(1, bcast_mac, bcast_mac, my_ip);
        irq_restore(g);
    }
}

void net_stats(struct rime_sys_net *out)
{
    memset(out, 0, sizeof *out);
    if (net_nic) {
        memcpy(out->mac, net_nic->mac, ETH_ALEN);
        out->link_up = net_nic->link_up;
        out->nqueues = net_nic->nqueues;
        out->speed_mbps = net_nic->speed_mbps;
    }
    out->hook_attached = net_hook_attached();
    out->ip = my_ip;
    out->netmask = my_mask;
    out->gateway = my_gw;
    u64 hook_ticks = 0;
    for (u32 i = 0; i < ncpus; i++) {
        struct net_cpu *n = &net_cpus[i];
        out->rx_packets += n->rx_packets;
        out->rx_bytes += n->rx_bytes;
        out->tx_packets += n->tx_packets;
        out->tx_bytes += n->tx_bytes;
        out->rx_dropped += n->rx_dropped;
        out->hook_pass += n->hook_pass;
        out->hook_drop += n->hook_drop;
        out->hook_tx += n->hook_tx;
        hook_ticks += n->hook_ns;
        if (i < 8)
            out->per_queue_rx[i] = n->rx_packets;   /* queue i is drained by core i and nobody else */
    }
    out->hook_ns = tsc_to_ns(hook_ticks);
}

void net_init(void)
{
    char buf[32];

    for (u32 i = 0; i < MAX_CPUS; i++) {
        list_init(&net_cpus[i].udp_socks);
        list_init(&net_cpus[i].pings);
        cpus[i].net = &net_cpus[i];
    }
    u32 ip = cmdline_get("ip", buf, sizeof buf) ? parse_ipv4(buf, NULL) : 0;
    u32 mask = cmdline_get("mask", buf, sizeof buf) ? parse_ipv4(buf, NULL) : 0;
    u32 gw = cmdline_get("gw", buf, sizeof buf) ? parse_ipv4(buf, NULL) : 0;
    if (!ip)
        ip = htonl(0xC0A82808);         /* 192.168.40.8 */
    if (!gw)
        gw = htonl(0xC0A82802);         /* 192.168.40.2 */
    net_configure(ip, mask, gw);
}
