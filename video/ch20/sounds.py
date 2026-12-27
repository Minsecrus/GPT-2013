# 本章音效：fall20 往下坠，rise20 往上冲，star20 一颗星亮起，ding20 星标到位，roll20 计数滚动，step20 榜单往上跳，top20 登顶，slam20 重锤，drip20 滴水，sms20 短信，enter20 回车
# sizz20 炭火，clink20 碰杯，crack20 切瓜，bite20 咬西瓜，pot20 锅盖，fan20 电扇和空调，night20 夏夜虫声，leaf20 树叶，whoosh20 抛帽子，swipe20 签字，door20 楼门，pad20 回望时的长音
def _n(k, w): return np.convolve(rng.standard_normal(k), np.ones(w) / w, 'same')
def _env(t, d, a, r): return np.minimum(1, t / a) * np.clip((d - t) / r, 0, 1)
def _band(d, lo, hi):
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + lo)) / (1 + (f / hi) ** 2), n); return x / np.abs(x).max()
def _sw(t, f): return np.sin(2 * np.pi * np.cumsum(f) / SR)
def fall20(g): t = tm(2.1); return g * (_sw(t, 420 * np.exp(-t * 1.15)) * .6 + _sw(t, 630 * np.exp(-t * 1.15)) * .25) * _env(t, 2.1, .08, .9)
def rise20(g): t = tm(1.7); return g * (_sw(t, 180 * np.exp(t * 1.05)) * .55 + _sw(t, 270 * np.exp(t * 1.05)) * .25) * np.minimum(1, t / 1.2) ** 1.5 * np.clip((1.7 - t) / .15, 0, 1)
def bellz(t, L): return sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in L)
def star20(g): t = tm(2.6); return g * bellz(t, ((1046.5, .5, 2.2), (1568, .3, 2.9), (2093, .22, 3.6), (3136, .1, 5))) * np.minimum(1, t / .004)
def ding20(g): t = tm(1.2); return g * bellz(t, ((1318.5, .55, 5), (1975.5, .3, 6.5), (2637, .15, 9))) * np.minimum(1, t / .003)
def roll20(g):
    t = tm(.55); x = np.zeros(len(t))
    for i in range(15):
        o = int((.55 * (1 - (1 - i / 15) ** 1.7)) * SR); m = tm(.03); y = np.sin(2 * np.pi * (900 + 60 * i) * m) * np.exp(-m * 190); x[o:o + len(y)] += y[:len(x) - o]
    return g * x
def step20(g): t = tm(.5); return g * (np.sin(2 * np.pi * (300 * t + 260 * t * t)) * np.exp(-t * 9) + .5 * np.sin(2 * np.pi * 784 * t) * np.exp(-t * 12)) * np.minimum(1, t / .004)
def top20(g):
    t = tm(3.2); return g * (sum(np.where(t > o, bellz(np.maximum(t - o, 0), ((f, .5, 1.7), (f * 2, .2, 2.6))), 0) for f, o in ((392, 0), (523.25, .09), (659.25, .18), (783.99, .27))) + 1.1 * np.sin(2 * np.pi * 52 * t) * np.exp(-t * 4))
def slam20(g): t = tm(.9); return g * (np.sin(2 * np.pi * (74 * t - 26 * t * t)) * np.exp(-t * 8) + _n(len(t), 14) * np.exp(-t * 34) * 1.3)
def drip20(g): t = tm(.4); return g * np.sin(2 * np.pi * (780 * t + 900 * t * t)) * np.exp(-t * 17) * np.minimum(1, t / .003)
def sms20(g): t = tm(.42); return g * (np.sin(2 * np.pi * 1568 * t) * np.exp(-t * 12) + np.where(t > .11, np.sin(2 * np.pi * 2093 * t) * np.exp(-np.maximum(t - .11, 0) * 13), 0)) * np.minimum(1, t / .004)
def enter20(g): t = tm(.5); return g * (np.sin(2 * np.pi * (130 * t - 60 * t * t)) * np.exp(-t * 22) + _n(len(t), 5) * np.exp(-t * 120) * .8 + np.where(t > .16, _n(len(t), 5) * np.exp(-np.maximum(t - .16, 0) * 150) * .4, 0))
def sizz20(g, d=2.6): t = tm(d); return g * _band(d, 2600, 8000) * (.6 + .4 * (rng.random(len(t) // 900 + 1) > .6).astype(float).repeat(900)[:len(t)]) * _env(t, d, .3, 1.3)
def clink20(g): t = tm(1.0); return g * bellz(t, ((2793, .5, 9), (4186, .3, 12), (5588, .16, 16), (1396, .2, 11))) * np.minimum(1, t / .002)
def crack20(g): t = tm(.55); return g * (_n(len(t), 9) * (rng.random(len(t) // 300 + 1) > .45).astype(float).repeat(300)[:len(t)] * np.exp(-t * 9) + np.sin(2 * np.pi * (150 * t - 80 * t * t)) * np.exp(-t * 20) * .6)
def bite20(g): t = tm(.26); return g * _n(len(t), 6) * (rng.random(len(t) // 160 + 1) > .4).astype(float).repeat(160)[:len(t)] * np.exp(-((t - .07) / .06) ** 2)
def pot20(g):
    t = tm(1.6); return g * sum(np.where(t > o, bellz(np.maximum(t - o, 0), ((620, .5, 20), (1480, .35, 26), (2310, .2, 32))), 0) for o in (0, .17, .31, .5, .63, .82, .98, 1.18))
def fan20(g, d=4.2): t = tm(d); return g * (_band(d, 60, 420) * (.8 + .2 * np.sin(2 * np.pi * 19 * t)) + .2 * np.sin(2 * np.pi * 92 * t)) * _env(t, d, .7, 1.6)
def night20(g, d=7.5):
    t = tm(d); a = np.maximum(0, np.sin(2 * np.pi * 2.1 * t)) ** 3 * (.6 + .4 * np.sin(2 * np.pi * .23 * t)); b = np.maximum(0, np.sin(2 * np.pi * 1.37 * t + 1.4)) ** 4
    return g * ((np.sin(2 * np.pi * 4350 * t) * a * .5 + np.sin(2 * np.pi * 3720 * t) * b * .35) * (.5 + .5 * np.sin(2 * np.pi * 31 * t)) + _band(d, 300, 1400) * .22) * _env(t, d, 1.6, 2.6)
def leaf20(g, d=4.8): t = tm(d); return g * _band(d, 1500, 4200) * (.5 + .5 * np.sin(2 * np.pi * .37 * t + .6)) * _env(t, d, 1.2, 2.2)
def whoosh20(g): t = tm(.8); return g * _band(.8, 500, 2600) * np.sin(np.pi * t / .8) ** 2
def swipe20(g): t = tm(.6); return g * _n(len(t), 8) * (.4 + .6 * np.abs(np.sin(2 * np.pi * 5.2 * t))) * _env(t, .6, .05, .2)
def door20(g): t = tm(.8); return g * (np.where(t > .22, np.sin(2 * np.pi * (88 * (t - .22))) * np.exp(-np.maximum(t - .22, 0) * 16), 0) + _n(len(t), 22) * (np.exp(-((t - .06) / .05) ** 2) * .3 + np.where(t > .22, np.exp(-np.maximum(t - .22, 0) * 50), 0)))
def pad20(g, d=9.0): t = tm(d); return g * sum(a * np.sin(2 * np.pi * f * t + p) * (1 + .12 * np.sin(2 * np.pi * r * t)) for f, a, r, p in ((130.8, .5, .19, 0), (196, .38, .15, 1), (261.6, .3, .13, 2), (392, .16, .21, .4))) * _env(t, d, 2.6, 3.6)
K.update({'fall20': lambda: fall20(.13), 'rise20': lambda: rise20(.11), 'star20': lambda: star20(.10), 'ding20': lambda: ding20(.085), 'roll20': lambda: roll20(.10), 'step20': lambda: step20(.13), 'top20': lambda: top20(.10), 'slam20': lambda: slam20(.34), 'drip20': lambda: drip20(.10), 'sms20': lambda: sms20(.07), 'enter20': lambda: enter20(.34), 'sizz20': lambda: sizz20(.05), 'clink20': lambda: clink20(.07), 'crack20': lambda: crack20(.28), 'bite20': lambda: bite20(.30), 'pot20': lambda: pot20(.07), 'fan20': lambda: fan20(.05), 'night20': lambda: night20(.032), 'leaf20': lambda: leaf20(.045), 'whoosh20': lambda: whoosh20(.12), 'swipe20': lambda: swipe20(.13), 'door20': lambda: door20(.26), 'pad20': lambda: pad20(.05)})
