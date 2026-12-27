# 本章音效：sweep 铜排滑过，flow 水流进管，frame 窗框合拢，leafs 落叶，rise 墙长起来，scrape 铲墙皮，brick 砌砖，cable 拉电缆，slip 手滑，clang 扳手落地
# breaker 断路器合闸，ratchet 棘轮，arc 电焊，drill 电镐，snap 卡进去，ice 冷光一亮，lathe 车床，pump 水泵，valve 拨阀，fill 灌水，altar 低沉的一声，snip 剪彩，gate 推门，gong 零点
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _hits(t, L):                              # L = [(时刻, 频率, 衰减, 响度), …]
    return sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, f, k, a in L)
def sweep(g, d=1.7):                          # 金属滑过：一条慢慢升高的泛音
    t = tm(d); return g * (sum(np.sin(2 * np.pi * (f * t + f * .06 * t * t)) * a for f, a in ((220, .5), (331, .35), (554, .2), (881, .1))) * .6 + _nz(d, 900, 3000)[:len(t)] * .2) * _env(t, d, .7, .7)
def flow(g, d=2.2):
    t = tm(d); return g * _nz(d, 250, 1300)[:len(t)] * (.7 + .3 * np.sin(2 * np.pi * 5.3 * t + 2 * np.sin(2 * np.pi * 1.1 * t))) * _env(t, d, .4, .9)
def frame(g):
    t = tm(.6); return g * (_hits(t, [(0, 190, 22, .8), (.09, 260, 26, .6), (0, 1240, 46, .25)]) + _nz(.6, 400, 2400)[:len(t)] * np.exp(-t * 60) * .3)
def coin(g):
    t = tm(.5); return g * _hits(t, [(0, 2093, 14, .5), (0, 3136, 18, .35), (.09, 2637, 14, .5), (.09, 3951, 20, .3)])
def car(g, d=2.2):
    t = tm(d); return g * (np.tanh(2 * np.sin(2 * np.pi * (58 * t + 6 * t * t))) * .5 + _nz(d, 60, 500)[:len(t)] * .6) * _env(t, d, .5, 1.1)
def roll(g, d=1.4):                           # 卷帘门哗啦啦往上卷
    t = tm(d); return g * _nz(d, 500, 3600)[:len(t)] * (.35 + .65 * (np.sin(2 * np.pi * 21 * t) > .2)) * _env(t, d, .1, .3)
def rain(g, d=7.0):
    t = tm(d); return g * _nz(d, 700, 7000)[:len(t)] * _env(t, d, .8, 2.4)
def leafs(g, d=1.8):
    t = tm(d); return g * _nz(d, 1800, 7000)[:len(t)] * np.sin(np.pi * t / d) ** 2 * (.5 + .5 * np.repeat(rng.random(len(t) // 1600 + 1), 1600)[:len(t)])
def rise(g, d=2.6):                           # 墙长起来：一组往上叠的低音
    t = tm(d); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.minimum(1, np.maximum(t - o, 0) / .35), 0) * a for f, o, a in ((98, 0, .5), (147, .3, .4), (196, .6, .35), (294, .95, .25), (392, 1.3, .16))) * np.clip((d - t) / 1.1, 0, 1)
def scrape(g, d=1.1):
    t = tm(d); return g * _nz(d, 900, 5200)[:len(t)] * np.abs(np.sin(2 * np.pi * 1.4 * t)) ** .6 * _env(t, d, .05, .3)
def brick(g):
    t = tm(.18); return g * (np.sin(2 * np.pi * 210 * t) * np.exp(-t * 48) + _nz(.18, 500, 2600)[:len(t)] * np.exp(-t * 80) * .6)
def stamp(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * (140 * t - 90 * t * t)) * np.exp(-t * 24) + _nz(.3, 200, 1800)[:len(t)] * np.exp(-t * 70))
def cable(g, d=1.4):
    t = tm(d); return g * _nz(d, 200, 1400)[:len(t)] * (.4 + .6 * np.abs(np.sin(2 * np.pi * 2.1 * t))) * _env(t, d, .1, .4)
def slip(g):
    t = tm(.35); return g * np.sin(2 * np.pi * (900 * t - 900 * t * t)) * np.sin(np.pi * t / .35) ** 2
def clang(g):
    t = tm(1.0); return g * (_hits(t, [(0, 740, 9, .5), (0, 1190, 11, .4), (0, 2310, 15, .25), (.17, 690, 14, .22), (.27, 720, 18, .12)]) + _nz(1.0, 300, 3000)[:len(t)] * np.exp(-t * 70) * .4)
def msg(g):
    t = tm(.3); return g * _hits(t, [(0, 988, 24, 1), (.08, 1319, 24, .8)])
def bead(g):
    t = tm(.1); return g * (_hits(t, [(0, 1750, 70, .7), (.03, 1430, 80, .5)]))
def paper(g):
    t = tm(.5); return g * _nz(.5, 1400, 7000)[:len(t)] * np.sin(np.pi * t / .5) ** 2 * (.5 + .5 * np.repeat(rng.random(len(t) // 500 + 1), 500)[:len(t)])
def thud(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (78 * t - 30 * t * t)) * np.exp(-t * 13) + _nz(.5, 100, 900)[:len(t)] * np.exp(-t * 32) * .5)
def zap(g):
    t = tm(.6); return g * (np.tanh(4 * np.sin(2 * np.pi * 100 * t)) * .5 + _nz(.6, 1200, 6000)[:len(t)] * .5) * np.exp(-t * 6) * (.6 + .4 * np.sign(np.sin(2 * np.pi * 31 * t)))
def bubble(g, d=1.3):
    t = tm(d); return g * sum(np.where((t > o) & (t < o + .09), np.sin(2 * np.pi * (f * (t - o) + 2600 * (t - o) ** 2)) * np.sin(np.pi * np.clip((t - o) / .09, 0, 1)), 0) for o, f in zip(np.sort(rng.uniform(0, d - .1, 14)), rng.uniform(300, 720, 14)))
def copper(g):                                # 铜排落位：一声厚的金属音
    t = tm(1.5); return g * _hits(t, [(0, 311, 3.4, .5), (0, 622, 4.6, .3), (0, 1046, 7, .16), (0, 155, 5, .4)]) * np.minimum(1, t / .004)
def breaker(g):
    t = tm(.4); return g * (_hits(t, [(0, 120, 26, 1), (0, 860, 60, .4), (.035, 95, 24, .8)]) + _nz(.4, 500, 4000)[:len(t)] * np.exp(-t * 90) * .6)
def ratchet(g):
    t = tm(.4); return g * sum(np.where(t > o, _hits(t - o, [(0, 2100, 130, .6), (0, 820, 90, .5)]), 0) for o in (0, .07, .14, .21, .28))
def arc(g, d=2.4):                            # 电焊：嗞啦作响
    t = tm(d); k = np.repeat(rng.random(len(t) // 900 + 1) > .28, 900)[:len(t)]; k = np.convolve(k, np.ones(240) / 240, 'same'); return g * (_nz(d, 1500, 9000)[:len(t)] * k + np.tanh(3 * np.sin(2 * np.pi * 100 * t)) * k * .25) * _env(t, d, .02, .3)
def drill(g, d=1.4):
    t = tm(d); return g * (_nz(d, 200, 3000)[:len(t)] * (.3 + .7 * (np.sin(2 * np.pi * 27 * t) > 0)) + np.sin(2 * np.pi * 62 * t) * .4) * _env(t, d, .04, .2)
def snap(g):
    t = tm(.25); return g * (_hits(t, [(0, 1500, 70, .6), (.045, 980, 60, .8), (.045, 2900, 90, .3)]))
def ice(g):
    t = tm(1.1); return g * sum(np.sin(2 * np.pi * f * t) * a for f, a in ((784, .4), (1175, .3), (1760, .15))) * np.minimum(1, t / .05) * np.exp(-t * 3.4)
def lathe(g, d=3.4):
    t = tm(d); return g * (np.sin(2 * np.pi * 240 * t + 2 * np.sin(2 * np.pi * 8 * t)) * .3 + _nz(d, 1800, 6000)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * 8 * t)) * .7) * _env(t, d, .4, .6)
def grow(g, d=1.9):
    t = tm(d); return g * (_nz(d, 300, 1500)[:len(t)] * .5 + np.sin(2 * np.pi * (170 * t + 60 * t * t)) * .35) * _env(t, d, .5, .6)
def valve(g):
    t = tm(.8); return g * (_nz(.8, 700, 2600)[:len(t)] * np.sin(np.pi * np.clip(t / .45, 0, 1)) ** 2 * .4 + _hits(t, [(.45, 330, 22, .8), (.45, 1100, 40, .3)]))
def fill(g, d=2.6):
    t = tm(d); return g * _nz(d, 180, 900)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * (3 * t + 1.6 * t * t))) * _env(t, d, .3, .6)
def pump(g, d=5.0):
    t = tm(d); return g * (np.sin(2 * np.pi * 73 * t) * .5 + np.sin(2 * np.pi * 146 * t) * .25 + _nz(d, 200, 1100)[:len(t)] * .3) * (.85 + .15 * np.sin(2 * np.pi * 1.3 * t)) * _env(t, d, .9, 1.4)
def splash(g):
    t = tm(.9); return g * _nz(.9, 400, 5000)[:len(t)] * np.minimum(1, t / .02) * np.exp(-t * 5)
def chime(g):                                 # 配对成功
    t = tm(1.2); return g * _hits(t, [(0, 1047, 5, .4), (.12, 1568, 5, .4), (.24, 2093, 5, .3)])
def altar(g):                                 # 空机柜立定：很低的一声，慢慢散
    t = tm(4.6); return g * (sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * k) for f, a, k in ((55, .8, .7), (82.5, .5, .9), (110, .35, 1.1), (165, .18, 1.5), (330, .06, 2.4)))) * np.minimum(1, t / .5)
def snip(g):
    t = tm(.35); return g * (_nz(.35, 2400, 8000)[:len(t)] * np.exp(-np.abs(t - .07) * 45) + _hits(t, [(.12, 2600, 60, .5)]))
def crackers(g, d=2.6):
    n = int(d * SR); x = np.zeros(n + 9000)
    for o in np.cumsum(rng.uniform(.03, .12, 40)):
        if o < d - .1: i = int(o * SR); m = 4200; u = np.arange(m) / SR; x[i:i + m] += rng.standard_normal(m) * np.exp(-u * 130) * rng.uniform(.4, 1)
    x = x[:n]; t = np.arange(n) / SR; return g * x / np.abs(x).max() * np.clip((d - t) / .8, 0, 1)
def gate(g):
    t = tm(1.0); return g * (_nz(1.0, 120, 700)[:len(t)] * np.sin(np.pi * np.clip(t / .85, 0, 1)) ** 2 * .6 + _hits(t, [(0, 900, 60, .4), (.8, 85, 22, .8)]))
def lock(g):
    t = tm(.5); return g * _hits(t, [(0, 1500, 60, .6), (.12, 900, 60, .6), (.14, 160, 30, .8)])
def gong(g):
    t = tm(3.0); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((196, .6, 1.5), (392, .35, 2.1), (523, .2, 2.8), (988, .1, 5))) * np.minimum(1, t / .008)
for _k, _g in dict(sweep=.05, flow=.05, frame=.12, coin=.05, car=.06, roll=.05, rain=.035, leafs=.035, rise=.07, scrape=.06, brick=.14, stamp=.15, cable=.06, slip=.05, clang=.09, msg=.05, bead=.07, paper=.06, thud=.13, zap=.06, bubble=.06, copper=.09, breaker=.11, ratchet=.07, arc=.035, drill=.05, snap=.1, ice=.045, lathe=.035, grow=.05, valve=.09, fill=.05, pump=.05, splash=.06, chime=.045, altar=.11, snip=.08, crackers=.055, gate=.1, lock=.12, gong=.11).items():
    K[_k] = (lambda f=globals()[_k], g=_g: f(g))
