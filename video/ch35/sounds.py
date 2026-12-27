# 本章音效：thaw 霜化开，drip 滴水，bloom 花开，bird 鸟叫，ratchet 拨阀，flow 水流，train 铁轨，icecr 冰裂，snap 卡进去，step 脚步，creak 门轴，laugh 隔壁的笑声（只有起伏，没有字）
# page 翻纸，stamp 盖章，scrib 笔划，boil 开锅，jet 飞机，coin 到账，tock 节拍，zipd 缩短，glint 擦亮，gate 推门，clap 拍手，fan 风机，pump 水泵，altar 低沉的一声，press 压机，click 点一下，pat 拍肩
# roll 拉杆箱，drv 电批，slide 纸杯滑过桌面，sigh 舒一口气，clink 碰杯，dish 上菜，latch 锁舌，ice 新字浮出来
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _hits(t, L):                              # L = [(时刻, 频率, 衰减, 响度), …]
    return sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, f, k, a in L)
def _nzt(d, lo, hi): return _nz(d, lo, hi)[:len(tm(d))]
def thaw(g, d=2.0):
    t = tm(d); return g * (_nzt(d, 2500, 9000) * (_nzt(d, 5, 40) > .1) * .5 + _hits(t, [(.1 + .17 * i, 1800 + 370 * (i * 7 % 5), 30, .18) for i in range(9)])) * _env(t, d, .3, .9)
def drip(g):
    t = tm(.35); return g * np.sin(2 * np.pi * (900 * t + 900 * t * t)) * np.exp(-t * 26)
def bloom(g, d=1.8):
    t = tm(d); return g * _hits(t, [(.0 + .11 * i, f, 5, .16) for i, f in enumerate((523, 659, 784, 988, 1175, 1319))]) * np.minimum(1, t / .02)
def bird(g, d=1.4):
    t = tm(d); x = 0
    for o, f in ((0, 3100), (.16, 3600), (.3, 3300), (.75, 3500), (.9, 3900)): u = np.clip(t - o, 0, .12); x = x + np.where((t > o) & (t < o + .12), np.sin(2 * np.pi * (f * u + 2600 * u * u)) * np.sin(np.pi * u / .12), 0)
    return g * x * .5
def ratchet(g):
    t = tm(.6); return g * (sum(np.where(t > o, _nzt(.6, 1200, 5200) * np.exp(-np.maximum(t - o, 0) * 120), 0) for o in (0, .07, .14, .21, .28)) * .5 + _hits(t, [(.34, 210, 18, .8), (.34, 940, 30, .3)]))
def flow(g, d=2.2):
    t = tm(d); return g * _nzt(d, 250, 1300) * (.7 + .3 * np.sin(2 * np.pi * 5.3 * t + 2 * np.sin(2 * np.pi * 1.1 * t))) * _env(t, d, .4, .9)
def train(g, d=2.6):
    t = tm(d); return g * (_nzt(d, 60, 600) * .5 + _hits(t, [(o + e, 160, 30, .55) for o in (.3, 1.0, 1.7) for e in (0, .13)])) * _env(t, d, .4, .9)
def icecr(g, d=1.3):                          # 冰裂：一声脆的，接着往远处窜
    t = tm(d); L = [(0, 420, 16, .9), (0, 1330, 30, .5)] + [(.05 + .06 * i * (1 + .05 * i), 900 + 260 * (i * 5 % 7), 40, .5 - .03 * i) for i in range(12)]
    return g * (_hits(t, L) * .7 + _nzt(d, 1500, 7000) * np.exp(-t * 14) * .4 + np.sin(2 * np.pi * (180 * t - 40 * t * t)) * np.exp(-t * 4) * .35)
def snap(g):
    t = tm(.2); return g * (_hits(t, [(0, 1500, 60, .6), (.02, 620, 40, .6)]) + _nzt(.2, 2000, 8000) * np.exp(-t * 120) * .4)
def step(g):
    t = tm(.25); return g * (_hits(t, [(0, 92, 28, .9)]) + _nzt(.25, 200, 1800) * np.exp(-t * 45) * .4)
def creak(g, d=.9):
    t = tm(d); f = 310 + 130 * np.sin(2 * np.pi * .7 * t); return g * np.tanh(2.4 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * (.4 + .6 * (np.sin(2 * np.pi * 23 * t) > 0)) * _env(t, d, .1, .4) * .35
def laugh(g, d=1.6):                          # 隔着门的笑声：低通的一阵起伏
    t = tm(d); return g * sum(np.sin(2 * np.pi * f * t + 3 * np.sin(2 * np.pi * 5 * t)) for f in (190, 235, 287)) * (.5 + .5 * np.sin(2 * np.pi * 5.4 * t)) ** 2 * _env(t, d, .15, .7) * .3
def page(g):
    t = tm(.42); return g * _nzt(.42, 900, 6500) * np.sin(np.pi * np.clip(t / .42, 0, 1)) ** 2 * (.6 + .4 * np.sin(2 * np.pi * 17 * t))
def stamp(g):
    t = tm(.3); return g * (_hits(t, [(0, 118, 26, 1), (0, 330, 40, .4)]) + _nzt(.3, 300, 2500) * np.exp(-t * 70) * .4)
def scrib(g):
    t = tm(.3); return g * _nzt(.3, 1800, 6000) * (.4 + .6 * np.abs(np.sin(2 * np.pi * 9 * t))) * _env(t, .3, .03, .12)
def boil(g, d=2.6):
    t = tm(d); return g * (_nzt(d, 180, 900) * .5 * (.6 + .4 * np.sin(2 * np.pi * 7 * t)) + _hits(t, [(.13 * i + .05 * (i * 7 % 3), 260 + 60 * (i * 5 % 6), 34, .4) for i in range(18)])) * _env(t, d, .3, .8)
def jet(g, d=2.4):
    t = tm(d); return g * _nzt(d, 120, 1500) * np.sin(np.pi * t / d) ** 2
def coin(g):
    t = tm(.5); return g * _hits(t, [(0, 2093, 14, .5), (0, 3136, 18, .35), (.09, 2637, 14, .5), (.09, 3951, 20, .3)])
def tock(g):
    t = tm(.12); return g * _hits(t, [(0, 1250, 70, .7), (0, 2480, 90, .3)])
def zipd(g):
    t = tm(.6); return g * np.sin(2 * np.pi * (900 * t - 560 * t * t)) * _env(t, .6, .03, .3) * .5
def glint(g):
    t = tm(.9); return g * _hits(t, [(0, 2637, 6, .3), (.05, 3520, 7, .25), (.1, 5274, 9, .15)])
def gate(g, d=1.1):
    t = tm(d); return g * (np.sin(2 * np.pi * (70 * t + 5 * np.sin(2 * np.pi * 2 * t))) * .6 + _nzt(d, 90, 520) * .5) * _env(t, d, .15, .5) + g * _hits(t, [(0, 180, 24, .5)])
def clap(g):
    t = tm(.15); return g * _nzt(.15, 700, 4200) * np.exp(-t * 60)
def fan(g, d=3.2):
    t = tm(d); return g * (_nzt(d, 120, 1100) * .7 + np.sin(2 * np.pi * 96 * t) * .25) * _env(t, d, 1.1, 1.0)
def pump(g, d=2.6):
    t = tm(d); return g * (np.sin(2 * np.pi * 100 * t) * .5 + np.sin(2 * np.pi * 200 * t) * .2 + _nzt(d, 200, 900) * .3) * _env(t, d, .4, .8)
def altar(g, d=2.6):
    t = tm(d); return g * (np.sin(2 * np.pi * 65 * t) + .5 * np.sin(2 * np.pi * 98 * t) + .3 * np.sin(2 * np.pi * 131 * t)) * np.minimum(1, t / .25) * np.exp(-t * 1.5) * .7
def press(g):
    t = tm(.8); return g * (_hits(t, [(0, 58, 7, 1), (0, 140, 16, .5)]) + _nzt(.8, 1500, 6000) * np.exp(-t * 7) * .22)
def click(g):
    t = tm(.09); return g * _hits(t, [(0, 2100, 120, .6), (.045, 1700, 130, .4)])
def pat(g):
    t = tm(.16); return g * (_hits(t, [(0, 130, 40, .8)]) + _nzt(.16, 300, 1600) * np.exp(-t * 60) * .4)
def roll(g, d=1.7):
    t = tm(d); return g * _nzt(d, 300, 2400) * (.5 + .5 * (np.sin(2 * np.pi * 13 * t) > .3)) * _env(t, d, .15, .4)
def drv(g, d=.7):
    t = tm(d); return g * np.tanh(2 * np.sin(2 * np.pi * (330 * t + 40 * t * t))) * _env(t, d, .05, .12) * .4
def slide(g, d=.8):
    t = tm(d); return g * _nzt(d, 400, 2200) * np.sin(np.pi * t / d)
def sigh(g, d=1.6):
    t = tm(d); return g * _nzt(d, 350, 1900) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.6
def clink(g):
    t = tm(.6); return g * _hits(t, [(0, 430, 24, .7), (0, 1160, 20, .45), (.02, 1710, 24, .3)])
def dish(g):
    t = tm(.5); return g * _hits(t, [(0, 1900, 18, .4), (0, 2740, 22, .3), (.05, 610, 30, .4)])
def latch(g):
    t = tm(.22); return g * _hits(t, [(0, 260, 40, .8), (.05, 1050, 70, .5)])
def ice(g):
    t = tm(1.5); return g * _hits(t, [(0, 1568, 3.4, .3), (.06, 2349, 4, .2), (.12, 3136, 5, .12)]) * np.minimum(1, t / .05)
for _k, _g in dict(thaw=.10, drip=.10, bloom=.12, bird=.10, ratchet=.16, flow=.07, train=.10, icecr=.22, snap=.16, step=.14, creak=.10, laugh=.07, page=.12, stamp=.22, scrib=.08, boil=.07, jet=.07, coin=.08, tock=.12, zipd=.08, glint=.09, gate=.14, clap=.12, fan=.07, pump=.07, altar=.16, press=.20, click=.12, pat=.14, roll=.08, drv=.06, slide=.08, sigh=.07, clink=.16, dish=.08, latch=.14, ice=.09).items(): K[_k] = (lambda f, g: lambda: f(g))(globals()[_k], _g)
