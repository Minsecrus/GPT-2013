# 本章音效：train 列车驶过，gust 风头，lid 合盖，lock 上锁，slide 推拉，pour 续咖啡，heart 心跳，hiss 气吹，press 冲床，stamp 盖章
# door 推门，rattle 旧油烟机，card 福卡，fire 远处烟花，crackers 鞭炮，xiu 咻，msg 新消息，coin 红包，star 星标，gong 零点钟声，cloth 衣料
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def train(g, d=4.6):
    t = tm(d); x = _nz(d, 60, 900)[:len(t)] * (.7 + .3 * np.sin(2 * np.pi * 1.1 * t)); c = sum(np.where(t > o, np.exp(-np.maximum(t - o, 0) * 38) * np.sin(2 * np.pi * 150 * (t - o)), 0) for k in np.arange(.5, d - .6, 1.0) for o in (k, k + .16)); return g * (x * .55 + c * .5) * _env(t, d, 1.3, 1.6)
def gust(g, d=3.4):
    t = tm(d); return g * _nz(d, 120, 1500)[:len(t)] * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2 * (.7 + .3 * np.sin(2 * np.pi * 1.7 * t))
def lid(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * 130 * t) * np.exp(-t * 34) + _nz(.3, 300, 3000)[:len(t)] * np.exp(-t * 90) * .5)
def lock(g):
    t = tm(.4); return g * sum(np.where(t > o, (np.sin(2 * np.pi * f * (t - o)) * .6 + np.sin(2 * np.pi * f * 2.3 * (t - o)) * .3) * np.exp(-np.maximum(t - o, 0) * 60), 0) for o, f in ((0, 1500), (.12, 900)))
def slide(g, d=.9):
    t = tm(d); return g * _nz(d, 300, 2200)[:len(t)] * np.sin(np.pi * t / d) ** 1.4
def pour(g, d=1.0):
    t = tm(d); return g * _nz(d, 500, 1500)[:len(t)] * (.7 + .3 * np.sin(2 * np.pi * 11 * t)) * _env(t, d, .12, .35)
def heart(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (62 * t - 18 * t * t)) * np.exp(-t * 13) + .55 * np.where(t > .16, np.sin(2 * np.pi * 54 * (t - .16)) * np.exp(-np.maximum(t - .16, 0) * 15), 0)) * np.minimum(1, t / .006)
def hiss(g):                                  # 「嗤」：气阀一开一合
    t = tm(.26); return g * (_nz(.26, 2500, 9000)[:len(t)] * np.minimum(1, t / .004) * np.exp(-t * 17) + np.sin(2 * np.pi * 420 * t) * np.exp(-t * 130) * .5)
def press(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (88 * t - 40 * t * t)) * np.exp(-t * 14) + _nz(.5, 700, 4000)[:len(t)] * np.exp(-t * 55) * .5)
def stamp(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * (140 * t - 90 * t * t)) * np.exp(-t * 24) + _nz(.3, 200, 1800)[:len(t)] * np.exp(-t * 70))
def door(g):
    t = tm(.9); return g * (_nz(.9, 250, 900)[:len(t)] * np.sin(np.pi * np.clip(t / .8, 0, 1)) ** 2 * .5 + np.where(t > .02, np.sin(2 * np.pi * 900 * t) * np.exp(-t * 60), 0) * .6)
def rattle(g, d=1.9):
    t = tm(d); return g * (np.tanh(3 * np.sin(2 * np.pi * 96 * t)) * .5 + _nz(d, 400, 2600)[:len(t)] * (.5 + .5 * np.sign(np.sin(2 * np.pi * 23 * t))) * .5) * _env(t, d, .1, .5)
def card(g):
    t = tm(.12); return g * _nz(.12, 1500, 6000)[:len(t)] * np.sin(np.pi * t / .12) ** 2
def fire(g):                                  # 远处的烟花：一声闷响，后面细碎的噼啪
    t = tm(1.7); x = _nz(1.7, 1800, 7000)[:len(t)]; k = np.repeat(rng.random(len(t) // 700 + 1) > .8, 700)[:len(t)]; return g * (np.sin(2 * np.pi * (72 * t - 22 * t * t)) * np.exp(-t * 7) + _nz(1.7, 60, 500)[:len(t)] * np.exp(-t * 6) * .6 + x * k * np.where(t > .25, np.exp(-np.maximum(t - .25, 0) * 3.2), 0) * .22)
def crackers(g, d=3.0):
    n = int(d * SR); x = np.zeros(n + 9000)
    for o in np.cumsum(rng.uniform(.03, .13, 40)):
        if o < d - .1: i = int(o * SR); m = 4200; u = np.arange(m) / SR; x[i:i + m] += rng.standard_normal(m) * np.exp(-u * 130) * rng.uniform(.4, 1)
    x = x[:n]; t = np.arange(n) / SR; return g * x / np.abs(x).max() * np.clip((d - t) / .8, 0, 1)
def xiu(g):
    t = tm(.32); return g * np.sin(2 * np.pi * (700 * t + 2600 * t * t)) * np.sin(np.pi * t / .32) ** 2
def msg(g):
    t = tm(.22); return g * (np.sin(2 * np.pi * 988 * t) * np.exp(-t * 26) + np.where(t > .07, np.sin(2 * np.pi * 1319 * (t - .07)) * np.exp(-np.maximum(t - .07, 0) * 26), 0) * .8)
def coin(g):
    t = tm(.4); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((2093, .5, 14), (3136, .35, 18), (4699, .2, 24)))
def star(g):
    t = tm(.7); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((1568, .5, 8), (2349, .3, 10), (3136, .2, 13)))
def gong(g):                                  # 零点钟声
    t = tm(2.6); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((196, .6, 1.6), (392, .35, 2.2), (523, .2, 3), (988, .1, 5))) * np.minimum(1, t / .008)
def cloth(g):
    t = tm(.5); return g * _nz(.5, 600, 3000)[:len(t)] * np.sin(np.pi * t / .5) ** 2
K.update({'train': lambda: train(.075), 'gust': lambda: gust(.075), 'lid': lambda: lid(.2), 'lock': lambda: lock(.12), 'slide': lambda: slide(.05), 'pour': lambda: pour(.075), 'heart': lambda: heart(.12), 'hiss': lambda: hiss(.14), 'press': lambda: press(.13), 'stamp': lambda: stamp(.24),
          'door': lambda: door(.09), 'rattle': lambda: rattle(.05), 'card': lambda: card(.08), 'fire': lambda: fire(.11), 'crackers': lambda: crackers(.055), 'xiu': lambda: xiu(.05), 'msg': lambda: msg(.05), 'coin': lambda: coin(.045), 'star': lambda: star(.05), 'gong': lambda: gong(.12), 'cloth': lambda: cloth(.05)})
