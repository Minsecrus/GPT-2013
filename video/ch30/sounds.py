# 第三十章音效。雨 rainL 按时间轴自动算长短：念字时压低，停顿时抬起来；咖啡馆里隔着玻璃，更闷更轻
# pick 吸嘴、scrape 刮刀、oven 炉子、led 点亮、sizz 烙铁、cic 蝉、cricket 夏虫、rainS 开场的雨、far 远雷、thunder 炸雷、drop 大雨点、steam 白雾、pen 针管笔、mark 记号笔、match 轮廓重合……
_TL = {l['id']: l for l in json.loads((out / 'timeline.js').read_text('utf-8')[len('window.TL='):])['lines']}
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _tone(t, fs): return sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * k) for f, a, k in fs)
def _drops(n, rate, lo=1800, hi=5200):         # 细碎的雨点声
    x = np.zeros(n + 2000)
    for i in rng.integers(0, n, int(n / SR * rate)): m = 700; u = np.arange(m) / SR; x[i:i + m] += np.sin(2 * np.pi * rng.uniform(lo, hi) * u) * np.exp(-u * rng.uniform(240, 600)) * rng.uniform(.2, 1)
    return x[:n]
def rainL():
    w = {q['a']: q['t'] for q in _TL['p20']['words']}; a = w[_TL['p20']['text'].index('沈阳')] - .2; z = _TL['p29']['t1'] + 2.6; n = int((z - a) * SR); t = np.arange(n) / SR
    m = 40 * SR; k = SR; h = lambda y: np.concatenate([y[:m - k], y[m - k:] * np.linspace(1, 0, k) + y[:k] * np.linspace(0, 1, k)])[k:]      # 40 秒一段，首尾接上再循环
    o = np.resize(h(_nz(40, 500, 7000) * .75 + _nz(40, 90, 420) * .3 + _drops(m, 60) * .10), n); q = np.resize(h(_nz(40, 120, 900) * .8 + _drops(m, 16, 500, 1300) * .22), n)
    c0, c1 = _TL['p22.0']['t0'] - a, _TL['p28']['t1'] - a; ins = np.clip((t - c0 + .5) / 1.5, 0, 1) * np.clip((c1 + 1.2 - t) / 1.2, 0, 1)
    s = v[int(a * SR):int(a * SR) + n]; s = np.pad(np.abs(s), (0, n - len(s)))[::480]; e = np.convolve(s, np.ones(36) / 36, 'same'); talk = np.interp(np.arange(n), np.arange(len(e)) * 480, np.clip(e / .05, 0, 1))
    p9 = _TL['p29']['t0'] - a; end = 1 - np.clip((t - p9 - .6) / 3.4, 0, 1) ** .8
    return (o * (1 - ins) * (.115 - .062 * talk) + q * ins * (.075 - .040 * talk)) * np.minimum(1, t / 2) * end
def rainS(d=4.6): t = tm(d); return (_nz(d, 500, 7000)[:len(t)] * .8 + _drops(len(t), 60) * .1) * _env(t, d, 1.6, 1.5)
def boom(d, k): t = tm(d); x = _nz(d, 28, 190)[:len(t)]; r = np.interp(t, np.linspace(0, d, 26), .35 + .65 * rng.random(26)); return x * r * np.minimum(1, t / .05) * np.exp(-t * k)
def thunder(): t = tm(5.0); return boom(5.0, .75) + _nz(5.0, 300, 2600)[:len(t)] * np.exp(-t * 7) * .28
def pick(): t = tm(.09); return _tone(t, ((1450, .5, 70), (2600, .3, 90))) + _nz(.09, 1500, 7000)[:len(t)] * np.exp(-t * 90) * .4
def led(): t = tm(.5); return _tone(t, ((1318, .5, 9), (1976, .3, 12))) * np.minimum(1, t / .004)
def scrape(d=1.3): t = tm(d); return _nz(d, 900, 3600)[:len(t)] * np.sin(np.pi * t / d) ** .8 * (.7 + .3 * np.sin(2 * np.pi * 17 * t))
def oven(d=2.0): t = tm(d); return (np.sin(2 * np.pi * 98 * t) * .4 + _nz(d, 140, 700)[:len(t)] * .7) * _env(t, d, .4, .7)
def sizz(d=1.1): t = tm(d); return _nz(d, 3000, 11000)[:len(t)] * _env(t, d, .03, .8) * (.6 + .4 * np.repeat(rng.random(len(t) // 300 + 1), 300)[:len(t)])
def cic(d=1.9): t = tm(d); return np.sin(2 * np.pi * 4300 * t + .8 * np.sin(2 * np.pi * 170 * t)) * (.5 + .5 * np.sign(np.sin(2 * np.pi * 88 * t))) * _env(t, d, .35, .5) * (.75 + .25 * np.sin(2 * np.pi * 5 * t))
def cricket(): t = tm(.62); return sum(np.where((t > o) & (t < o + .07), np.sin(2 * np.pi * 4150 * t) * np.sin(np.pi * np.clip((t - o) / .07, 0, 1)) ** 2, 0) for o in (0, .11, .22, .33))
def cloth(): t = tm(.5); return _nz(.5, 600, 3000)[:len(t)] * np.sin(np.pi * t / .5) ** 2
def snap(): t = tm(.14); return _tone(t, ((880, .6, 60), (2300, .4, 80))) + _nz(.14, 1500, 6000)[:len(t)] * np.exp(-t * 120) * .5
def clank(): t = tm(.9); return _tone(t, ((311, .5, 7), (742, .35, 9), (1270, .25, 12), (2110, .15, 16))) + _nz(.9, 100, 900)[:len(t)] * np.exp(-t * 30) * .6
def tickS(): t = tm(.22); return _tone(t, ((1046, .5, 24), (1568, .3, 28)))
def thud(): t = tm(.6); return np.sin(2 * np.pi * (92 * t - 45 * t * t)) * np.exp(-t * 12) + _nz(.6, 120, 1400)[:len(t)] * np.exp(-t * 45) * .5
def feet(d=2.2):
    n = int(d * SR); x = np.zeros(n + 6000)
    for o in rng.uniform(0, d - .2, 26): i = int(o * SR); m = 3600; u = np.arange(m) / SR; x[i:i + m] += (np.sin(2 * np.pi * rng.uniform(80, 130) * u) + rng.standard_normal(m) * .25) * np.exp(-u * 55) * rng.uniform(.3, 1)
    t = np.arange(n) / SR; return x[:n] / np.abs(x).max() * _env(t, d, .3, .6)
def slap(): t = tm(.16); return _nz(.16, 400, 4200)[:len(t)] * np.exp(-t * 52) + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 46) * .5
def lock(): t = tm(.4); return sum(np.where(t > o, (np.sin(2 * np.pi * f * (t - o)) * .6 + np.sin(2 * np.pi * f * 2.3 * (t - o)) * .3) * np.exp(-np.maximum(t - o, 0) * 60), 0) for o, f in ((0, 1500), (.12, 900)))
def creak(d=.8): t = tm(d); f = 210 + 130 * t + 16 * np.sin(2 * np.pi * 9 * t); return np.tanh(2 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * (.4 + .6 * np.repeat(rng.random(len(t) // 900 + 1), 900)[:len(t)]) * _env(t, d, .08, .3)
def ding(): t = tm(1.1); return _tone(t, ((1568, .5, 5), (3136, .25, 8), (4704, .12, 12)))
def whoosh(d=.7): t = tm(d); return _nz(d, 300, 2400)[:len(t)] * np.sin(np.pi * t / d) ** 2
def mark(d=.42): t = tm(d); return _nz(d, 1800, 5200)[:len(t)] * np.sin(np.pi * t / d) ** .7 * (.6 + .4 * np.sin(2 * np.pi * 23 * t))
def pen(d=.45): t = tm(d); return _nz(d, 3200, 8000)[:len(t)] * np.sin(np.pi * t / d) * (.6 + .4 * np.sin(2 * np.pi * 14 * t))
def train(d=2.6): t = tm(d); return (_nz(d, 60, 900)[:len(t)] * .6 + sum(np.where(t > o, np.exp(-np.maximum(t - o, 0) * 38) * np.sin(2 * np.pi * 150 * (t - o)), 0) for k in np.arange(.3, d - .5, .8) for o in (k, k + .14)) * .5) * _env(t, d, .6, .9)
def grind(d=.7): t = tm(d); return _nz(d, 2200, 9000)[:len(t)] * np.abs(np.sin(2 * np.pi * 1.45 * t)) * _env(t, d, .04, .2)
def low(): t = tm(1.6); return _tone(t, ((110, .6, 2.6), (165, .35, 3.2), (220, .2, 4))) * np.minimum(1, t / .02)
def sand(d=1.0): t = tm(d); return _nz(d, 2400, 10000)[:len(t)] * _env(t, d, .06, .2)
def drop(): t = tm(.5); return np.sin(2 * np.pi * (330 * t + 900 * t * t)) * np.exp(-t * 20) * .7 + _nz(.5, 800, 5000)[:len(t)] * np.exp(-t * 26) * .5
def steam(d=1.8): t = tm(d); return _nz(d, 1500, 7000)[:len(t)] * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2
def stampM(): t = tm(.3); return np.sin(2 * np.pi * (140 * t - 90 * t * t)) * np.exp(-t * 24) + _nz(.3, 200, 1800)[:len(t)] * np.exp(-t * 70)
def match(): t = tm(1.9); return _tone(t, ((523, .5, 2.6), (784, .4, 3), (1175, .25, 4), (392, .3, 2.4))) * np.minimum(1, t / .015)
def splash(): t = tm(.3); return _nz(.3, 500, 3600)[:len(t)] * (np.exp(-((t - .05) / .03) ** 2) + .5 * np.exp(-((t - .15) / .05) ** 2))
def click30(): t = tm(.12); return _tone(t, ((420, .6, 60), (1900, .4, 90)))
def gust(d=2.8): t = tm(d); return _nz(d, 120, 1400)[:len(t)] * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2
def door(d=.9): t = tm(d); return _nz(d, 250, 900)[:len(t)] * np.sin(np.pi * np.clip(t / .8, 0, 1)) ** 2 * .6 + np.sin(2 * np.pi * 900 * t) * np.exp(-t * 60) * .5
def star(): t = tm(1.0); return _tone(t, ((1568, .5, 6), (2349, .3, 8), (3136, .2, 11)))
def lid(): t = tm(.3); return np.sin(2 * np.pi * 130 * t) * np.exp(-t * 34) + _nz(.3, 300, 3000)[:len(t)] * np.exp(-t * 90) * .5
def heart(): t = tm(.5); return (np.sin(2 * np.pi * (62 * t - 18 * t * t)) * np.exp(-t * 13) + .55 * np.where(t > .16, np.sin(2 * np.pi * 54 * (t - .16)) * np.exp(-np.maximum(t - .16, 0) * 15), 0)) * np.minimum(1, t / .006)
_G = {'rainS': .06, 'far': .15, 'thunder': .26, 'pick': .05, 'led': .045, 'scrape': .035, 'oven': .035, 'sizz': .035, 'cic': .010, 'cricket': .014, 'cloth': .045, 'snap': .09, 'clank': .11, 'tickS': .05, 'thud': .17, 'feet': .07, 'slap': .10, 'lock': .10, 'creak': .035,
      'ding': .045, 'whoosh': .05, 'mark': .04, 'pen': .022, 'train': .05, 'grind': .035, 'low': .09, 'sand': .03, 'drop': .09, 'steam': .035, 'stampM': .15, 'match': .06, 'splash': .05, 'click30': .10, 'gust': .05, 'door': .08, 'star': .05, 'lid': .18, 'heart': .12}
_F = {'far': lambda: boom(4.2, 1.0)}
def _mk(k): f = _F.get(k) or globals()[k]; return lambda: f() * _G[k]
K.update({k: _mk(k) for k in _G}); K['rainL'] = rainL
