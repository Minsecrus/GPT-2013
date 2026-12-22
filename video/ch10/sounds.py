# 第十章自己的音效：笔、纸、铃、铁锅、滴水、落锁、拉杆箱
def _hp(x, n): return x - np.convolve(x, np.ones(n) / n, 'same')
def _env(t, d, a=.02, b=.08): return np.minimum(1, t / a) * np.minimum(1, np.maximum(d - t, 0) / b)
def pen(g):                                   # 笔尖划过纸：半秒，几笔一顿
    t = tm(.5); x = _hp(rng.standard_normal(len(t)), 7); f = 7 + 3 * rng.random(); s = np.clip(np.sin(2 * np.pi * (f * t + rng.random())), 0, 1) ** .6
    return g * x * s * (.6 + .4 * rng.random()) * _env(t, .5, .02, .1)
def pens(g, d=7.0):                           # 几十支笔同时在写
    t = tm(d); x = _hp(rng.standard_normal(len(t)), 6); s = sum(np.clip(np.sin(2 * np.pi * ((5 + 5 * rng.random()) * t + rng.random())), 0, 1) for _ in range(7)) / 7
    return g * x * s * _env(t, d, 1.2, 1.6)
def flap(g):                                  # 翻动一张纸
    t = tm(.42); x = _hp(rng.standard_normal(len(t)), 11); m = np.interp(t, np.linspace(0, .42, 15), rng.random(15))
    return g * x * m * np.exp(-((t - .14) / .11) ** 2)
def tock(g): t = tm(.06); return g * (np.sin(2 * np.pi * 2300 * t) * .5 + rng.standard_normal(len(t)) * .3) * np.exp(-t * 170)
def stamp(g): t = tm(.3); return g * (np.sin(2 * np.pi * 92 * t) * np.exp(-t * 26) + .25 * _hp(rng.standard_normal(len(t)), 20) * np.exp(-t * 90))
def ring(g, d=2.4):                           # 走廊里的电铃
    t = tm(d); h = np.exp(-((t * 21) % 1) * 3.2); return g * h * sum(a * np.sin(2 * np.pi * f * t) for f, a in ((2080, .5), (3170, .35), (4630, .15))) * _env(t, d, .01, .5)
def hum(g, d=4.6):                            # 满走廊低声背书
    t = tm(d); n = len(t); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * sum(np.exp(-((f - c) / w) ** 2) for c, w in ((210, 60), (480, 110), (900, 160))), n); x /= np.abs(x).max()
    m = sum(np.sin(2 * np.pi * (2.6 + 2.4 * rng.random()) * t + 6 * rng.random()) for _ in range(5)) / 5; return g * x * (.6 + .5 * m) * _env(t, d, .8, 1.2)
def hiss(g, d=3.2):                           # 掀开锅盖，白汽冲上来
    t = tm(d); n = len(t); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + 900)) / (1 + (f / 5200) ** 2), n); x /= np.abs(x).max()
    return g * x * np.minimum(1, t / .12) * np.exp(-t * 1.1) * _env(t, d, .01, .6)
def clink(g):                                 # 塑料杯碰在一起
    t = tm(.5); r = np.zeros(len(t))
    for o in (0, .05, .09, .17): q = np.maximum(t - o, 0); r += np.where(t > o, (np.sin(2 * np.pi * (620 + 300 * rng.random()) * q) + .4 * rng.standard_normal(len(t))) * np.exp(-q * 60), 0)
    return g * r
def sole(g): t = tm(.2); return g * (np.sin(2 * np.pi * 78 * t) * np.exp(-t * 34) + .16 * _hp(rng.standard_normal(len(t)), 9) * np.exp(-((t - .05) / .03) ** 2))
def slap(g): t = tm(.16); return g * _hp(rng.standard_normal(len(t)), 30) * np.exp(-t * 55)
def drip(g):                                  # 楼道尽头的水龙头
    t = tm(.9); f = 760 + 900 * (1 - np.exp(-t * 26)); y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 34); r = y.copy()
    for o, a in ((.11, .35), (.23, .18), (.37, .09)): k = int(o * SR); r[k:] += a * y[:-k]
    return g * r
def latch(g):                                 # 咔哒：锁舌先碰上，再落到位
    t = tm(.9); r = np.zeros(len(t))
    for o, a, f, d in ((0, .55, 2600, 90), (.004, .4, 1500, 70), (.125, 1, 1850, 60), (.128, .8, 940, 42), (.13, 1.1, 128, 24)): q = np.maximum(t - o, 0); r += np.where(t > o, a * np.sin(2 * np.pi * f * q) * np.exp(-q * d), 0)
    for o, a in ((0, .5), (.125, .8)): q = np.maximum(t - o, 0); r += np.where(t > o, a * rng.standard_normal(len(t)) * np.exp(-q * 160), 0)
    e = r.copy()
    for o, a in ((.19, .12), (.31, .06)): k = int(o * SR); r[k:] += a * e[:-k]
    return g * r
def roll(g, d):                               # 拉杆箱的轮子：低低的滚动声，隔一会儿碾过一道砖缝
    t = tm(d); n = len(t); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + 160)) / (1 + (f / 1100) ** 2), n); x /= np.abs(x).max(); r = .5 * x * (.8 + .2 * np.sin(2 * np.pi * 1.7 * t))
    o = .3
    while o < d - .3:
        for dt, a in ((0, 1), (.07, .8)): k = int((o + dt) * SR); q = tm(.09); r[k:k + len(q)] += a * .55 * (np.sin(2 * np.pi * 410 * q) + .7 * np.sin(2 * np.pi * 1230 * q) + .3 * rng.standard_normal(len(q))) * np.exp(-q * 75)
        o += .52 + .05 * rng.random()
    return g * r * np.minimum(1, t / .8) * np.minimum(1, (d - t) / 4.5)
_d = {e['k']: e['d'] for e in json.loads((out / 'events.json').read_text('utf-8')) if e['k'] in ('roll', 'rollend')}
K |= {'pen': lambda: pen(.045), 'pens': lambda: pens(.075), 'flap': lambda: flap(.17), 'tock': lambda: tock(.10), 'stamp': lambda: stamp(.30), 'ring': lambda: ring(.05), 'hum': lambda: hum(.045), 'hiss': lambda: hiss(.12), 'clink': lambda: clink(.10),
      'sole': lambda: sole(.26), 'slap': lambda: slap(.13), 'drip': lambda: drip(.16), 'latch': lambda: latch(.27), 'roll': lambda: roll(.10, _d['roll']), 'rollend': lambda: roll(.10, _d['rollend'])}
