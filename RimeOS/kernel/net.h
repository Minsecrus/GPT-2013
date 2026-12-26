/*
 * Rime OS :: networking.
 *
 * One interface, IPv4, and just enough protocols to be useful on a lab
 * bench: ARP, ICMP echo, UDP. Receive and transmit queues are per core.
 */
#ifndef RIME_NET_H
#define RIME_NET_H

#include "kernel.h"
#include "cap.h"

struct proc;
struct cpu;
struct ring_op;
struct bpf_prog;

#define ETH_ALEN      6
#define ETH_HLEN      14
#define ETH_P_IP      0x0800
#define ETH_P_ARP     0x0806
#define ETH_FRAME_MAX 1514
#define IPPROTO_ICMP  1
#define IPPROTO_UDP   17
#define UDP_MAX_PAYLOAD 1472

struct eth_hdr {
    u8  dst[ETH_ALEN];
    u8  src[ETH_ALEN];
    u16 type;
} PACKED;

struct arp_pkt {
    u16 htype, ptype;
    u8  hlen, plen;
    u16 oper;
    u8  sha[ETH_ALEN];
    u32 spa;
    u8  tha[ETH_ALEN];
    u32 tpa;
} PACKED;

struct ip_hdr {
    u8  ver_ihl;
    u8  tos;
    u16 total_len;
    u16 id;
    u16 frag_off;
    u8  ttl;
    u8  proto;
    u16 csum;
    u32 src;
    u32 dst;
} PACKED;

struct icmp_hdr {
    u8  type;
    u8  code;
    u16 csum;
    u16 id;
    u16 seq;
} PACKED;

struct udp_hdr {
    u16 sport;
    u16 dport;
    u16 len;
    u16 csum;
} PACKED;

/* ---- the driver's side (igb.c) ----------------------------------------- */
struct nic {
    const char *name;
    u8  mac[ETH_ALEN];
    bool link_up;
    u32 speed_mbps;
    u32 nqueues;
    /* Queue a frame on this core's transmit queue. Interrupts off. */
    int (*xmit)(struct nic *nic, const void *frame, u32 len);
};
extern struct nic *net_nic;

bool igb_init(void);
void igb_poll(struct cpu *c);

/* Called by the driver for every received frame, on the core that owns the
 * queue, with interrupts off. The buffer is only valid during the call. */
void net_rx(struct nic *nic, u32 queue, u8 *frame, u32 len);

/* ---- net.c -------------------------------------------------------------- */
void net_init(void);
void net_stats(struct rime_sys_net *out);
void net_configure(u32 ip, u32 netmask, u32 gateway);
int  net_attach_hook(struct bpf_prog *prog);
bool net_hook_attached(void);
u16  ip_checksum(const void *data, usize len, u32 seed);

int  udp_bind(u16 port, struct kobj **out);
u16  udp_port_of(struct kobj *sock);
s32  udp_send(struct kobj *sock, const void *data, u32 len, u32 ip, u16 port);
void udp_recv(struct kobj *sock, struct ring_op *op);
void udp_move(struct kobj *sock, u32 cpu);
void net_ping(struct ring_op *op, u32 ip, u32 seq);

/* Per-core network state, on cache lines of its own. */
struct net_cpu {
    u64 rx_packets, rx_bytes, tx_packets, tx_bytes, rx_dropped;
    u64 hook_pass, hook_drop, hook_tx, hook_ns;
    struct list udp_socks;          /* sockets owned by this core */
    struct list pings;              /* echo requests awaiting their reply */
    u16 ip_id;
} ALIGNED(CACHE_LINE);

#endif
