/*
 * Rime OS :: Intel 82576 gigabit Ethernet.
 *
 * One receive queue and one transmit queue per core. Receive-side scaling
 * spreads incoming flows over the queues, each queue raises its own MSI-X
 * vector on its own core, and a core only ever transmits on its own queue,
 * so the fast path of this driver shares nothing between cores: no lock,
 * no atomic, not even a shared cache line.
 *
 * Every received frame is handed to net_rx() straight from the descriptor
 * ring, in the interrupt, before any buffer is allocated for it. That is
 * where the attached packet program runs, which is why a frame it drops
 * costs almost nothing.
 *
 * Register names and offsets follow the 82576EB datasheet.
 */
#include "kernel.h"
#include "cpu.h"
#include "dev.h"
#include "mm.h"
#include "net.h"

#define R_CTRL      0x0000
#define R_STATUS    0x0008
#define R_EECD      0x0010
#define R_EERD      0x0014
#define R_CTRL_EXT  0x0018
#define R_MDIC      0x0020
#define R_ICR       0x1500
#define R_IMS       0x1508
#define R_IMC       0x150C
#define R_GPIE      0x1514
#define R_EIMS      0x1524
#define R_EIMC      0x1528
#define R_EIAC      0x152C
#define R_EIAM      0x1530
#define R_EITR(n)   (0x1680 + 4 * (n))
#define R_IVAR(n)   (0x1700 + 4 * (n))
#define R_IVAR_MISC 0x1740
#define R_RCTL      0x0100
#define R_TCTL      0x0400
#define R_RXCSUM    0x5000
#define R_MTA(n)    (0x5200 + 4 * (n))
#define R_RAL0      0x5400
#define R_RAH0      0x5404
#define R_MRQC      0x5818
#define R_RETA(n)   (0x5C00 + 4 * (n))
#define R_RSSRK(n)  (0x5C80 + 4 * (n))
#define R_GPRC      0x4074
#define R_MPC       0x4010

#define R_RDBAL(q)  (0xC000 + 0x40 * (q))
#define R_RDBAH(q)  (0xC004 + 0x40 * (q))
#define R_RDLEN(q)  (0xC008 + 0x40 * (q))
#define R_SRRCTL(q) (0xC00C + 0x40 * (q))
#define R_RDH(q)    (0xC010 + 0x40 * (q))
#define R_RDT(q)    (0xC018 + 0x40 * (q))
#define R_RXDCTL(q) (0xC028 + 0x40 * (q))
#define R_TDBAL(q)  (0xE000 + 0x40 * (q))
#define R_TDBAH(q)  (0xE004 + 0x40 * (q))
#define R_TDLEN(q)  (0xE008 + 0x40 * (q))
#define R_TDH(q)    (0xE010 + 0x40 * (q))
#define R_TDT(q)    (0xE018 + 0x40 * (q))
#define R_TXDCTL(q) (0xE028 + 0x40 * (q))

#define CTRL_FD        (1u << 0)
#define CTRL_ASDE      (1u << 5)
#define CTRL_SLU       (1u << 6)
#define CTRL_FRCSPD    (1u << 11)
#define CTRL_FRCDPX    (1u << 12)
#define CTRL_RST       (1u << 26)
#define CTRL_PHY_RST   (1u << 31)
#define STATUS_FD      (1u << 0)
#define STATUS_LU      (1u << 1)
#define EECD_AUTO_RD   (1u << 9)
#define CTRL_EXT_DRV_LOAD (1u << 28)
#define RCTL_EN        (1u << 1)
#define RCTL_BAM       (1u << 15)
#define RCTL_SECRC     (1u << 26)
#define TCTL_EN        (1u << 1)
#define TCTL_PSP       (1u << 3)
#define TCTL_RTLC      (1u << 24)
#define QDCTL_ENABLE   (1u << 25)
#define SRRCTL_2K_ADV  (2u | (4u << 8) | (1u << 25))   /* 2 KiB buffer, 256 B header, advanced one-buffer */
#define SRRCTL_DROP_EN (1u << 31)
#define GPIE_NSICR     (1u << 0)
#define GPIE_MSIX_MODE (1u << 4)
#define GPIE_EIAME     (1u << 30)
#define GPIE_PBA       (1u << 31)
#define IMS_LSC        (1u << 2)
#define IVAR_VALID     0x80u
#define MRQC_RSS       0x00000002u
#define MRQC_FIELDS    0x00730000u      /* IPv4, IPv4/TCP, IPv4/UDP, IPv6, IPv6/TCP */
#define RXCSUM_PCSD    (1u << 13)
#define MDIC_READY     (1u << 28)
#define MDIC_ERROR     (1u << 30)

#define RXD_DD         (1u << 0)
#define RXD_EOP        (1u << 1)
#define RXD_RXE        (1u << 31)
#define TXD_DTYP_DATA  0x00300000u
#define TXD_DEXT       0x20000000u
#define TXD_IFCS       0x02000000u
#define TXD_EOP        0x01000000u
#define TXD_RS         0x08000000u
#define TXD_STAT_DD    0x00000001u

#define RING_SIZE 256                   /* descriptors per ring: one page */
#define RX_BUF    2048
#define TX_BUF    2048
#define RX_BUDGET 64

struct rx_desc {                        /* advanced receive descriptor */
    u64 pkt_addr;                       /* on write-back: RSS type, packet type, RSS hash */
    u64 hdr_addr;                       /* on write-back: status/error, length, VLAN */
};

struct tx_desc {                        /* advanced transmit data descriptor */
    u64 addr;
    u32 cmd_type_len;
    u32 olinfo_status;
};

struct igb_queue {
    struct rx_desc *rx;
    struct tx_desc *tx;
    u8  *tx_buf;
    u64 tx_buf_phys;
    u32 rx_next;
    u32 tx_tail;
    u64 rx_frames, tx_frames, tx_busy;
    u64 rx_buf_phys[RING_SIZE];
    u8  *rx_buf[RING_SIZE];
    bool tx_used[RING_SIZE];
} ALIGNED(CACHE_LINE);

static struct {
    struct nic nic;
    struct pci_dev *pdev;
    volatile u8 *regs;
    u32 nq;
    bool msix;
    bool ready;                         /* set last: other cores' ticks look at it */
    struct igb_queue q[MAX_CPUS];
} igb;

static inline u32 rd(u32 reg) { return *(volatile u32 *)(igb.regs + reg); }
static inline void wr(u32 reg, u32 v) { *(volatile u32 *)(igb.regs + reg) = v; }

static bool wait_set(u32 reg, u32 bit, u32 ms)
{
    for (u32 i = 0; i < ms * 10; i++) {
        if (rd(reg) & bit)
            return true;
        udelay(100);
    }
    return false;
}

static bool wait_clear(u32 reg, u32 bit, u32 ms)
{
    for (u32 i = 0; i < ms * 10; i++) {
        if (!(rd(reg) & bit))
            return true;
        udelay(100);
    }
    return false;
}

static int phy_write(u32 reg, u16 val)
{
    wr(R_MDIC, val | (reg << 16) | (1u << 21) | (1u << 26));
    for (int i = 0; i < 2000; i++) {
        u32 v = rd(R_MDIC);
        if (v & MDIC_READY)
            return v & MDIC_ERROR ? -E_IO : 0;
        udelay(50);
    }
    return -E_TIMEDOUT;
}

static u16 eeprom_read(u32 word)
{
    wr(R_EERD, (word << 2) | 1);
    for (int i = 0; i < 2000; i++) {
        u32 v = rd(R_EERD);
        if (v & 2)
            return (u16)(v >> 16);
        udelay(50);
    }
    return 0xFFFF;
}

static void update_link(void)
{
    u32 st = rd(R_STATUS);
    bool up = st & STATUS_LU;
    u32 speed = (st >> 6) & 3;
    igb.nic.speed_mbps = speed == 0 ? 10 : speed == 1 ? 100 : 1000;
    if (up != igb.nic.link_up) {
        igb.nic.link_up = up;
        if (up)
            klog("igb: link up, %u Mb/s %s duplex\n", igb.nic.speed_mbps, st & STATUS_FD ? "full" : "half");
        else
            klog("igb: link down\n");
    }
}

/* Drain one receive ring. Runs on the core that owns the queue, interrupts off. */
static void rx_ring(u32 qi)
{
    struct igb_queue *q = &igb.q[qi];

    for (int budget = RX_BUDGET; budget; budget--) {
        u32 i = q->rx_next;
        struct rx_desc *d = &q->rx[i];
        u32 staterr = (u32)d->hdr_addr;
        if (!(staterr & RXD_DD))
            break;
        u32 len = (u32)(d->hdr_addr >> 32) & 0xFFFF;
        q->rx_frames++;
        if ((staterr & RXD_EOP) && !(staterr & RXD_RXE) && len >= ETH_HLEN && len <= RX_BUF)
            net_rx(&igb.nic, qi, q->rx_buf[i], len);

        /* Same buffer, straight back to the hardware: net_rx() copied what
         * it wanted to keep. The tail names the last descriptor we own. */
        d->pkt_addr = q->rx_buf_phys[i];
        d->hdr_addr = 0;
        q->rx_next = (i + 1) % RING_SIZE;
        wr(R_RDT(qi), i);
    }
}

static void rx_irq(struct trapframe *tf)
{
    rx_ring((u32)tf->vector - VEC_NIC_BASE);
}

static void misc_irq(struct trapframe *tf)
{
    rd(R_ICR);                          /* reading acknowledges */
    update_link();
}

/* Fallback when MSI-X is not available: each core polls its ring from its tick. */
void igb_poll(struct cpu *c)
{
    if (atomic_load_acquire(&igb.ready) && !igb.msix && c->id < igb.nq) {
        rx_ring(c->id);
        if (c->id == 0)
            update_link();
    }
}

/* Queue one frame on the calling core's transmit ring. Interrupts off. */
static int igb_xmit(struct nic *nic, const void *frame, u32 len)
{
    u32 qi = this_cpu()->id;            /* always < nq: there is a queue for every core */
    struct igb_queue *q = &igb.q[qi];
    u32 i = q->tx_tail;
    struct tx_desc *d = &q->tx[i];

    if (len > ETH_FRAME_MAX)
        return -E_TOOBIG;
    if (q->tx_used[i] && !(d->olinfo_status & TXD_STAT_DD)) {
        q->tx_busy++;                   /* the ring is full: the wire is slower than we are */
        return -E_BUSY;
    }
    u8 *buf = q->tx_buf + (u64)i * TX_BUF;
    memcpy(buf, frame, len);
    if (len < 60) {                     /* pad runt frames; the MAC appends the CRC */
        memset(buf + len, 0, 60 - len);
        len = 60;
    }
    d->addr = q->tx_buf_phys + (u64)i * TX_BUF;
    d->cmd_type_len = len | TXD_DTYP_DATA | TXD_DEXT | TXD_IFCS | TXD_EOP | TXD_RS;
    d->olinfo_status = len << 14;
    q->tx_used[i] = true;
    q->tx_tail = (i + 1) % RING_SIZE;
    q->tx_frames++;
    wr(R_TDT(qi), q->tx_tail);
    return 0;
}

static bool setup_queue(u32 qi)
{
    struct igb_queue *q = &igb.q[qi];

    q->rx = kmalloc_pages(1);
    q->tx = kmalloc_pages(1);
    q->tx_buf = kmalloc_pages((u64)RING_SIZE * TX_BUF / PAGE_SIZE);
    if (!q->rx || !q->tx || !q->tx_buf)
        return false;
    q->tx_buf_phys = virt_to_phys(q->tx_buf);
    for (u32 i = 0; i < RING_SIZE; i++) {
        u64 pa = pmm_alloc_page();
        if (!pa)
            return false;
        q->rx_buf_phys[i] = pa;
        q->rx_buf[i] = phys_to_virt(pa);
        q->rx[i].pkt_addr = pa;
        q->rx[i].hdr_addr = 0;
    }

    u64 tx_pa = virt_to_phys(q->tx), rx_pa = virt_to_phys(q->rx);
    wr(R_TDBAL(qi), (u32)tx_pa);
    wr(R_TDBAH(qi), (u32)(tx_pa >> 32));
    wr(R_TDLEN(qi), RING_SIZE * sizeof(struct tx_desc));
    wr(R_TDH(qi), 0);
    wr(R_TDT(qi), 0);
    wr(R_TXDCTL(qi), rd(R_TXDCTL(qi)) | QDCTL_ENABLE);

    wr(R_RDBAL(qi), (u32)rx_pa);
    wr(R_RDBAH(qi), (u32)(rx_pa >> 32));
    wr(R_RDLEN(qi), RING_SIZE * sizeof(struct rx_desc));
    wr(R_SRRCTL(qi), SRRCTL_2K_ADV | (igb.nq > 1 ? SRRCTL_DROP_EN : 0));
    wr(R_RDH(qi), 0);
    wr(R_RDT(qi), 0);
    wr(R_RXDCTL(qi), rd(R_RXDCTL(qi)) | QDCTL_ENABLE);
    wait_set(R_RXDCTL(qi), QDCTL_ENABLE, 10);
    wr(R_RDT(qi), RING_SIZE - 1);       /* hand all but one descriptor to the hardware */
    return true;
}

static void setup_rss(void)
{
    /* The key every multi-queue driver seems to start from; any 40 bytes do. */
    static const u8 key[40] = {
        0x6d, 0x5a, 0x56, 0xda, 0x25, 0x5b, 0x0e, 0xc2, 0x41, 0x67, 0x25, 0x3d, 0x43, 0xa3,
        0x8f, 0xb0, 0xd0, 0xca, 0x2b, 0xcb, 0xae, 0x7b, 0x30, 0xb4, 0x77, 0xcb, 0x2d, 0xa3,
        0x80, 0x30, 0xf2, 0x0c, 0x6a, 0x42, 0xb7, 0x3b, 0xbe, 0xac, 0x01, 0xfa,
    };
    for (u32 i = 0; i < 10; i++) {
        u32 w;
        memcpy(&w, key + 4 * i, 4);
        wr(R_RSSRK(i), w);
    }
    for (u32 i = 0; i < 32; i++) {      /* 128 buckets, dealt out round robin */
        u32 w = 0;
        for (u32 b = 0; b < 4; b++)
            w |= ((i * 4 + b) % igb.nq) << (8 * b);
        wr(R_RETA(i), w);
    }
    wr(R_RXCSUM, rd(R_RXCSUM) | RXCSUM_PCSD);
    wr(R_MRQC, MRQC_RSS | MRQC_FIELDS);
}

static void setup_irqs(void)
{
    struct pci_dev *d = igb.pdev;

    /* One vector per receive queue, plus one for link changes. */
    if (pci_msix_enable(d) != 0 || d->msix_count < igb.nq + 1) {
        klog("igb: no MSI-X, polling from the tick instead\n");
        return;
    }
    wr(R_GPIE, GPIE_MSIX_MODE | GPIE_PBA | GPIE_EIAME | GPIE_NSICR);
    u32 mask = 0;
    for (u32 qi = 0; qi < igb.nq; qi++) {
        wr(R_IVAR(qi), (rd(R_IVAR(qi)) & ~0xFFu) | qi | IVAR_VALID);    /* RX queue qi -> vector qi */
        wr(R_EITR(qi), 0);              /* no interrupt moderation: latency over throughput */
        irq_register(VEC_NIC_BASE + qi, rx_irq);
        pci_msix_route(d, qi, cpus[qi].apic_id, (u8)(VEC_NIC_BASE + qi));
        mask |= 1u << qi;
    }
    wr(R_IVAR_MISC, (igb.nq | IVAR_VALID) << 8);
    irq_register(VEC_NIC_MISC, misc_irq);
    pci_msix_route(d, igb.nq, cpus[0].apic_id, VEC_NIC_MISC);
    mask |= 1u << igb.nq;

    wr(R_EIAC, mask);                   /* causes clear themselves when the vector fires */
    wr(R_EIAM, mask);
    wr(R_EIMS, mask);
    wr(R_IMS, IMS_LSC);
    igb.msix = true;
}

bool igb_init(void)
{
    static const u16 ids[] = { 0x10C9, 0x10E6, 0x10E7, 0x10E8, 0x150A, 0x1518, 0x1526 };
    struct pci_dev *d = NULL;
    for (u32 i = 0; i < ARRAY_SIZE(ids) && !d; i++)
        d = pci_find(0x8086, ids[i]);
    if (!d || !d->bar[0] || d->bar_io[0])
        return false;

    igb.pdev = d;
    pci_enable(d);
    igb.regs = ioremap(d->bar[0], d->bar_size[0] ? d->bar_size[0] : 0x20000, 0);
    igb.nq = ncpus < MAX_CPUS ? ncpus : MAX_CPUS;

    /* Quiesce, reset, quiesce again: the reset re-enables nothing, but the
     * interrupt masks are only guaranteed after we write them ourselves. */
    wr(R_IMC, 0xFFFFFFFF);
    wr(R_EIMC, 0xFFFFFFFF);
    wr(R_RCTL, 0);
    wr(R_TCTL, TCTL_PSP);
    rd(R_STATUS);
    udelay(10000);
    wr(R_CTRL, rd(R_CTRL) | CTRL_RST);
    udelay(1000);                       /* the datasheet asks for 1 ms before touching it again */
    if (!wait_clear(R_CTRL, CTRL_RST, 50)) {
        klog("igb: reset did not complete\n");
        return false;
    }
    wr(R_IMC, 0xFFFFFFFF);
    wr(R_EIMC, 0xFFFFFFFF);
    rd(R_ICR);
    wait_set(R_EECD, EECD_AUTO_RD, 50); /* let the NVM reload the MAC address */

    u32 ral = rd(R_RAL0), rah = rd(R_RAH0);
    if (ral == 0 && (rah & 0xFFFF) == 0) {
        u16 w0 = eeprom_read(0), w1 = eeprom_read(1), w2 = eeprom_read(2);
        ral = w0 | ((u32)w1 << 16);
        rah = w2;
    }
    for (int i = 0; i < 4; i++)
        igb.nic.mac[i] = (u8)(ral >> (8 * i));
    igb.nic.mac[4] = (u8)rah;
    igb.nic.mac[5] = (u8)(rah >> 8);
    wr(R_RAL0, ral);
    wr(R_RAH0, (rah & 0xFFFF) | (1u << 31));

    u32 ctrl = rd(R_CTRL);
    ctrl |= CTRL_SLU | CTRL_ASDE | CTRL_FD;
    ctrl &= ~(CTRL_FRCSPD | CTRL_FRCDPX | CTRL_PHY_RST);
    wr(R_CTRL, ctrl);
    wr(R_CTRL_EXT, rd(R_CTRL_EXT) | CTRL_EXT_DRV_LOAD);
    for (u32 i = 0; i < 128; i++)
        wr(R_MTA(i), 0);

    for (u32 qi = 0; qi < igb.nq; qi++) {
        if (!setup_queue(qi)) {
            klog("igb: out of memory for queue %u\n", qi);
            return false;
        }
    }
    if (igb.nq > 1)
        setup_rss();
    wr(R_TCTL, TCTL_EN | TCTL_PSP | TCTL_RTLC | (15u << 4) | (0x40u << 12));
    wr(R_RCTL, RCTL_EN | RCTL_BAM | RCTL_SECRC);

    igb.nic.name = "82576";
    igb.nic.nqueues = igb.nq;
    igb.nic.xmit = igb_xmit;
    setup_irqs();

    /* Auto-negotiation takes a second or two on copper. If the PHY has not
     * started by itself, ask it to. */
    if (!wait_set(R_STATUS, STATUS_LU, 100)) {
        phy_write(0, 0x1340);           /* 1000 Mb/s, auto-negotiate, restart, full duplex */
        wait_set(R_STATUS, STATUS_LU, 3000);
    }
    update_link();
    net_nic = &igb.nic;
    atomic_store_release(&igb.ready, true);
    klog("igb: 82576 at %02x:%02x.%u, MAC %02x:%02x:%02x:%02x:%02x:%02x, %u queue(s), %s\n", d->bus,
         d->dev, d->fn, igb.nic.mac[0], igb.nic.mac[1], igb.nic.mac[2], igb.nic.mac[3], igb.nic.mac[4],
         igb.nic.mac[5], igb.nq, igb.msix ? "MSI-X" : "polled");
    return true;
}
