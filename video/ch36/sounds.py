# 本章音效：门外的金色（grid gold cheer anvil）、门里的水声（water）、晚八点（redup shout slam slap hitr lockd redrise pop）、408（wallup breaker slash settle）、楼梯间（tear lampon horn）、槐花夜路（step warm）
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _hits(t, L):                              # L = [(时刻, 频率, 衰减, 响度), …]
    return sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, f, k, a in L)
def _sweep(t, f0, f1, d): return np.sin(2 * np.pi * (f0 * t + (f1 - f0) * t * t / (2 * d)))
# ---- 门外 ----
def grid(g, d=1.6):                           # 六百四十格金光一圈圈亮起来
    t = tm(d); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 6) * a, 0) for o, f, a in zip(np.linspace(0, 1.0, 14), 523 * 2 ** (np.arange(14) / 7), np.linspace(.5, .2, 14))) * _env(t, d, .02, .4)
def whoosh(g, d=1.1):
    t = tm(d); return g * _nz(d, 200, 1800)[:len(t)] * np.sin(np.pi * t / d) ** 2
def gold(g, d=2.6):                           # 亮相：一组暖的泛音
    t = tm(d); return g * sum(np.sin(2 * np.pi * f * t + .3 * np.sin(2 * np.pi * 4.6 * t)) * a for f, a in ((196, .5), (294, .4), (392, .35), (587, .2), (784, .12))) * np.minimum(1, t / .05) * np.exp(-t * 1.3)
def cheer(g, d=3.4):                          # 远处一大片人声：没有字，只有起伏
    t = tm(d); return g * (_nz(d, 380, 1700)[:len(t)] * (.6 + .4 * np.interp(t, np.linspace(0, d, 24), rng.random(24))) + _nz(d, 1800, 4200)[:len(t)] * .3) * _env(t, d, .5, 1.5)
def anvil(g):
    t = tm(1.3); return g * (_hits(t, [(0, 1180, 5, .5), (0, 2140, 8, .35), (0, 3370, 12, .2)]) + _nz(1.3, 800, 6000)[:len(t)] * np.exp(-t * 80) * .5)
# ---- 厂房、门里 ----
def belt(g, d=2.6):
    t = tm(d); return g * _nz(d, 90, 520)[:len(t)] * (.7 + .3 * np.sin(2 * np.pi * 6.2 * t)) * _env(t, d, .4, .7)
def ratch(g):
    t = tm(.3); return g * sum(np.where(t > o, _hits(t - o, [(0, 2000, 130, .6), (0, 800, 90, .5)]), 0) for o in (0, .06, .12, .18))
def whistle(g, d=1.0):                        # 拉长了调子的口哨
    t = tm(d); f = 1500 + 620 * np.sin(np.pi * np.clip(t / .85, 0, 1)) - 260 * t; return g * (np.sin(2 * np.pi * np.cumsum(f) / SR) + _nz(d, 1400, 2600)[:len(t)] * .12) * _env(t, d, .06, .2)
def tap(g):
    t = tm(.14); return g * (np.sin(2 * np.pi * 330 * t) * np.exp(-t * 60) + _nz(.14, 600, 2600)[:len(t)] * np.exp(-t * 120) * .5)
def gasp(g):
    t = tm(.55); return g * _nz(.55, 1500, 6000)[:len(t)] * np.sin(np.pi * t / .55) ** 1.4
def card(g):
    t = tm(.4); return g * _hits(t, [(0, 1568, 16, .6), (.12, 2093, 16, .6)])
def gate(g):
    t = tm(1.0); return g * (_nz(1.0, 120, 700)[:len(t)] * np.sin(np.pi * np.clip(t / .85, 0, 1)) ** 2 * .6 + _hits(t, [(0, 900, 60, .3), (.8, 85, 22, .7)]))
def thud(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (78 * t - 30 * t * t)) * np.exp(-t * 13) + _nz(.5, 100, 900)[:len(t)] * np.exp(-t * 32) * .5)
def water(g, d=4.6):                          # 水在管里走，很轻
    t = tm(d); return g * (_nz(d, 260, 900)[:len(t)] * (.7 + .3 * np.sin(2 * np.pi * 1.9 * t + 1.7 * np.sin(2 * np.pi * .6 * t))) + .35 * np.sin(2 * np.pi * 73 * t)) * _env(t, d, 1.2, 1.6)
def slide(g, d=1.6):
    t = tm(d); return g * _nz(d, 1200, 4200)[:len(t)] * (.5 + .5 * (np.sin(2 * np.pi * 7 * t) > .4)) * _env(t, d, .3, .5)
def slash(g):
    t = tm(.6); return g * (_nz(.6, 2200, 9000)[:len(t)] * np.exp(-np.abs(t - .06) * 26) + _hits(t, [(.05, 2637, 9, .3), (.05, 3951, 12, .2)]))
def surf(g, d=4.6):
    t = tm(d); return g * (_nz(d, 60, 420)[:len(t)] + _nz(d, 700, 3000)[:len(t)] * .35 * np.clip(t / d, 0, 1)) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.6
def click(g):
    t = tm(.2); return g * _hits(t, [(0, 1500, 70, .7), (.05, 980, 60, .7)])
# ---- 一舍 ----
def glitch(g):
    t = tm(.35); return g * np.sign(np.sin(2 * np.pi * 90 * t)) * np.repeat(rng.random(len(t) // 600 + 1) > .4, 600)[:len(t)] * np.exp(-t * 6)
def tock(g):                                  # 秒针
    t = tm(.3); return g * (_hits(t, [(0, 1250, 46, .6), (0, 620, 30, .5)]))
def burst(g, d=1.5):
    t = tm(d); return g * (np.sin(2 * np.pi * (62 * t - 9 * t * t)) * np.exp(-t * 4) + _nz(d, 150, 2400)[:len(t)] * np.exp(-t * 7) * .6)
def zipr(g, d=.6):
    t = tm(d); return g * _nz(d, 1600, 6500)[:len(t)] * (np.sin(2 * np.pi * (60 + 60 * t) * t) > 0) * _env(t, d, .05, .15)
def shield(g, d=1.4):
    t = tm(d); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 4), 0) * a for o, f, a in ((0, 392, .5), (.1, 523, .4), (.2, 784, .3)))
def latch(g):
    t = tm(.35); return g * (_hits(t, [(0, 1400, 60, .5), (.05, 180, 30, .8)]) + _nz(.35, 500, 3000)[:len(t)] * np.exp(-t * 90) * .4)
def unplug(g):
    t = tm(.2); return g * (_hits(t, [(0, 2300, 90, .6), (.03, 700, 60, .6)]) + _nz(.2, 1200, 5000)[:len(t)] * np.exp(-t * 90) * .4)
def send(g):
    t = tm(.4); return g * _sweep(t, 700, 1500, .4) * np.sin(np.pi * t / .4) ** 2
def msg(g):
    t = tm(.4); return g * _hits(t, [(0, 988, 18, 1), (.09, 1319, 18, .8)])
# ---- 晚八点 ----
def redup(g, d=1.3):                          # 一扇窗红了：低频嗡的一下，带一点电流声
    t = tm(d); return g * (np.tanh(2.5 * np.sin(2 * np.pi * 55 * t)) * .6 + np.sin(2 * np.pi * 116.5 * t) * .4 + _nz(d, 900, 3600)[:len(t)] * np.exp(-t * 14) * .6) * np.minimum(1, t / .01) * np.exp(-t * 2.6)
def shout(g, d=1.1):                          # 走廊尽头的一声：隔着墙，听不清字
    t = tm(d); f = 330 + 170 * np.sin(np.pi * np.clip(t / .7, 0, 1)) + 24 * np.sin(2 * np.pi * 7 * t); p = 2 * np.pi * np.cumsum(f) / SR
    x = sum(np.sin(k * p) * a for k, a in ((1, .5), (2, .45), (3, .3), (4, .12))) + _nz(d, 500, 2200)[:len(t)] * .2; y = np.zeros(len(t)); e = int(.11 * SR); x = x * _env(t, d, .05, .5); y[:] = x; y[e:] += .45 * x[:-e]; y[2 * e:] += .25 * x[:-2 * e]; return g * y
def slam(g):
    t = tm(.6); return g * (np.sin(2 * np.pi * (95 * t - 50 * t * t)) * np.exp(-t * 16) + _nz(.6, 200, 2600)[:len(t)] * np.exp(-t * 34) * .8)
def slap(g):                                  # 塑料拖鞋拍在水磨石上
    t = tm(.16); return g * (_nz(.16, 700, 4200)[:len(t)] * np.exp(-t * 62) + np.sin(2 * np.pi * 240 * t) * np.exp(-t * 60) * .4)
def hitr(g, d=1.3):
    t = tm(d); return g * (np.sin(2 * np.pi * (52 * t - 6 * t * t)) * np.exp(-t * 3.6) + np.tanh(2 * np.sin(2 * np.pi * 104 * t)) * np.exp(-t * 7) * .3)
def lockd(g):
    t = tm(.3); return g * (_hits(t, [(0, 230, 30, .9), (0, 1650, 70, .4), (.04, 150, 26, .7)]))
def redrise(g, d=3.0):                        # 整栋楼红起来
    t = tm(d); return g * (np.tanh(1.6 * np.sin(2 * np.pi * (44 * t + 7 * t * t))) * .6 + np.sin(2 * np.pi * (66 * t + 11 * t * t)) * .35 + _nz(d, 80, 600)[:len(t)] * .3) * np.minimum(1, t / 1.6) * np.clip((d - t) / .7, 0, 1)
def pop(g):
    t = tm(.18); return g * (_hits(t, [(0, 420, 40, .7), (0, 1100, 60, .4)]))
def stool(g):
    t = tm(.6); return g * (_hits(t, [(0, 310, 20, .7), (.13, 280, 22, .6), (.25, 330, 26, .4)]) + _nz(.6, 300, 2400)[:len(t)] * np.exp(-t * 30) * .4)
def radi(g, d=.9):                            # 暖气片跟着响
    t = tm(d); return g * _hits(t, [(0, 392, 5, .4), (0, 640, 7, .3), (0, 1870, 14, .15)]) * (.7 + .3 * np.sin(2 * np.pi * 34 * t))
def ring(g, d=1.3):
    t = tm(d); return g * (np.sin(2 * np.pi * 1320 * t) * .5 + np.sin(2 * np.pi * 1660 * t) * .4) * (np.sin(2 * np.pi * 11 * t) > -.2) * _env(t, d, .01, .12) * ((t % .65) < .48)
def alarmf(g, d=3.2):                         # 机房的蜂鸣，隔着听筒
    t = tm(d); return g * np.sin(2 * np.pi * 2350 * t) * ((t % .5) < .17) * _env(t, d, .2, .6)
def knock(g):
    t = tm(.2); return g * (np.sin(2 * np.pi * 210 * t) * np.exp(-t * 44) + _nz(.2, 300, 1800)[:len(t)] * np.exp(-t * 80) * .5)
def runs(g, d=3.0):
    t = tm(d); x = np.zeros(len(t)); s = _nz(.12, 200, 1800) * np.exp(-tm(.12) * 40)
    for o in np.cumsum(rng.uniform(.1, .24, 30)):
        i = int(o * SR)
        if i + len(s) < len(x): x[i:i + len(s)] += s * rng.uniform(.4, 1)
    return g * x * _env(t, d, .4, .8)
# ---- 408 ----
def wallup(g, d=2.8):                         # 红墙拔起来
    t = tm(d); return g * (np.sin(2 * np.pi * (48 * t - 3 * t * t)) * np.exp(-t * 1.5) + np.tanh(2 * np.sin(2 * np.pi * (70 * t + 260 * np.minimum(t, .3) ** 2))) * np.exp(-t * 3.4) * .5 + _nz(d, 100, 1500)[:len(t)] * np.exp(-t * 5) * .5) * np.minimum(1, t / .01)
def breaker(g):                               # 合闸
    t = tm(.6); return g * (_hits(t, [(0, 110, 18, 1), (0, 860, 60, .4), (.035, 82, 16, .8)]) + _nz(.6, 500, 4000)[:len(t)] * np.exp(-t * 90) * .6)
def clink(g):
    t = tm(.7); return g * _hits(t, [(0, 2480, 12, .5), (0, 3720, 18, .3), (0, 5150, 26, .16)])
def drop(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * (190 * t - 120 * t * t)) * np.exp(-t * 26) + _nz(.3, 300, 1500)[:len(t)] * np.exp(-t * 70) * .4)
def bow(g):
    t = tm(1.0); return g * _hits(t, [(0, 146, 5, .6), (0, 293, 7, .35), (0, 587, 11, .2)]) * (1 + .3 * np.sin(2 * np.pi * 23 * t))
def settle(g, d=3.6):                         # 落回基线：越来越低，越来越轻
    t = tm(d); return g * (np.sin(2 * np.pi * (165 * t - 17 * t * t)) * .5 + np.sin(2 * np.pi * (247 * t - 25 * t * t)) * .3) * np.minimum(1, t / .4) * np.clip((d - t) / 2.4, 0, 1)
# ---- 楼梯间、沙箱 ----
def horn(g, d=3.6):                           # 远处的广播：只有音调，没有字
    t = tm(d); f = np.repeat(np.array([392, 440, 392, 330, 349, 392, 330, 294, 330])[: int(np.ceil(d / .4))], int(.4 * SR))[:len(t)]; p = 2 * np.pi * np.cumsum(f) / SR; return g * np.tanh(1.5 * (np.sin(p) + .5 * np.sin(2 * p) + .3 * np.sin(3 * p))) * (.5 + .5 * ((t % .4) < .3)) * _env(t, d, .6, 1.1)
def pat(g):
    t = tm(.16); return g * (np.sin(2 * np.pi * 150 * t) * np.exp(-t * 42) + _nz(.16, 200, 1100)[:len(t)] * np.exp(-t * 60) * .5)
def tear(g):                                  # 一滴，砸在塑料上
    t = tm(.4); return g * (_hits(t, [(0, 880, 40, .8), (.02, 1480, 60, .4), (.06, 1240, 70, .2)]) + np.sin(2 * np.pi * (600 * t + 1400 * t * t)) * np.exp(-t * 30) * .3)
def lampon(g):
    t = tm(1.1); return g * (_hits(t, [(0, 1900, 70, .6), (.05, 1300, 60, .4)]) + np.sin(2 * np.pi * 100 * t) * np.exp(-t * 3) * .25 + np.sin(2 * np.pi * 523 * t) * np.minimum(1, t / .1) * np.exp(-t * 4) * .25)
def ping(g):
    t = tm(1.2); return g * _hits(t, [(0, 1175, 5, .5), (.02, 1760, 6, .3), (.02, 2349, 9, .15)])
def stampp(g):
    t = tm(.35); return g * (np.sin(2 * np.pi * (140 * t - 90 * t * t)) * np.exp(-t * 20) + _nz(.35, 200, 1800)[:len(t)] * np.exp(-t * 60))
def brake(g, d=.9):
    t = tm(d); return g * (_sweep(t, 1500, 520, d) * .35 + _nz(d, 900, 3600)[:len(t)] * .5) * np.minimum(1, t / .02) * np.exp(-t * 4.4)
def warm(g, d=2.0):                           # 亮起一盏灯
    t = tm(d); return g * sum(np.sin(2 * np.pi * f * t) * a for f, a in ((262, .5), (330, .35), (392, .3), (523, .15))) * np.minimum(1, t / .12) * np.exp(-t * 2.1)
# ---- 后半夜 ----
def crack(g):
    t = tm(.12); return g * (_nz(.12, 900, 5200)[:len(t)] * np.exp(-t * 110) + np.sin(2 * np.pi * 900 * t) * np.exp(-t * 90) * .5)
def pour(g, d=2.0):
    t = tm(d); return g * _nz(d, 700, 2900)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * (9 + 3 * t) * t)) * _env(t, d, .2, .4)
def chi(g):                                   # 嗤
    t = tm(.35); return g * _nz(.35, 2600, 9000)[:len(t)] * np.minimum(1, t / .01) * np.exp(-t * 13)
def step(g):
    t = tm(.2); return g * (_nz(.2, 180, 1300)[:len(t)] * np.exp(-((t - .05) / .035) ** 2) + np.sin(2 * np.pi * 92 * t) * np.exp(-t * 40) * .4)
def thund(g, d=3.4):
    t = tm(d); return g * (_nz(d, 30, 240)[:len(t)] * np.exp(-t * 1.5) + _nz(d, 200, 2600)[:len(t)] * np.exp(-t * 9) * .6) * np.minimum(1, t / .01)
for _k, _g in dict(grid=.05, whoosh=.05, gold=.055, cheer=.045, anvil=.05, belt=.045, ratch=.06, whistle=.035, tap=.13, gasp=.05, card=.05, gate=.09, thud=.13, water=.05, slide=.035, slash=.06, surf=.08, click=.08, glitch=.05, tock=.09, burst=.1, zipr=.05, shield=.05, latch=.09, unplug=.09, send=.045, msg=.05, redup=.1, shout=.05, slam=.12, slap=.1, hitr=.12, lockd=.09, redrise=.12, pop=.07, stool=.09, radi=.06, ring=.035, alarmf=.018, knock=.11, runs=.07, wallup=.14, breaker=.12, clink=.045, drop=.1, bow=.08, settle=.07, horn=.018, pat=.09, tear=.11, lampon=.08, ping=.05, stampp=.12, brake=.06, warm=.05, crack=.09, pour=.04, chi=.07, step=.07, thund=.12).items():
    K[_k] = (lambda f=globals()[_k], g=_g: f(g))

K['key'] = lambda: key(.11)                    # 六下连敲叠在人声上会冲过峰值，轻一点
