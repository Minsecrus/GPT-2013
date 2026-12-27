# 本章音效。roar 整栋楼的欢呼，bang 砸门，pan 拍脸盆，fanh 电扇，pop9 开汽水，fizz 气泡，coin 硬币，thunk9 跌落，creak 旧木门，drop9 石子入水，weld 焊花，
# popc 爆米花，film 影厅低频，lap9 湖水拍岸，leaf 风过树叶，bell9 牵手时的一声轻响，bus9 校车，sizz 烤串
def _n(k, w): return np.convolve(rng.standard_normal(k), np.ones(w) / w, 'same')
def _env(t, d, a, r): return np.minimum(1, t / a) * np.clip((d - t) / r, 0, 1)
def _band(d, lo, hi):
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + lo)) / (1 + (f / hi) ** 2), n); return x / np.abs(x).max()
def roar(g, d=3.4): t = tm(d); return g * _band(d, 420, 1100) * (.6 + .25 * np.sin(2 * np.pi * 5.1 * t + np.sin(2 * np.pi * .9 * t) * 2) + .15 * np.sin(2 * np.pi * 2.3 * t)) * _env(t, d, .25, 2.0)
def bang(g): t = tm(.6); return g * (np.sin(2 * np.pi * (96 * t - 30 * t * t)) * np.exp(-t * 13) + sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * 11) for f, a in ((311, .4), (523, .25), (742, .18))) + _n(len(t), 8) * np.exp(-t * 60))
def pan(g): t = tm(.7); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((610, .6, 9), (1230, .4, 12), (1890, .3, 15), (2750, .2, 20)))
def fanh(g, d=4.0): t = tm(d); return g * (_band(d, 60, 420) * (.8 + .2 * np.sin(2 * np.pi * 21 * t)) + .25 * np.sin(2 * np.pi * 92 * t)) * (.75 + .25 * np.sin(2 * np.pi * .4 * t)) * _env(t, d, .5, 1.0)
def pop9(g): t = tm(.5); return g * (np.sin(2 * np.pi * (420 * t - 300 * t * t)) * np.exp(-t * 34) + _band(.5, 2500, 7000) * np.exp(-t * 7) * .55)
def fizz(g, d=2.4): t = tm(d); return g * _band(d, 3500, 9000) * _env(t, d, .1, 1.8)
def coin(g): t = tm(.5); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 13), 0) for o, f in ((0, 2093), (.07, 2794)))
def thunk9(g): t = tm(.4); return g * (np.sin(2 * np.pi * (92 * t - 40 * t * t)) * np.exp(-t * 18) + _n(len(t), 26) * np.exp(-t * 45) * .8)
def creak(g): t = tm(.9); f = 240 + 90 * np.sin(2 * np.pi * 1.1 * t) + 30 * np.sin(2 * np.pi * 7 * t); return g * np.tanh(2.4 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * (rng.random(len(t) // 260 + 1) > .3).astype(float).repeat(260)[:len(t)] * np.sin(np.pi * t / .9) ** 1.2 * .5
def drop9(g): t = tm(1.0); return g * np.sin(2 * np.pi * (560 * t + 300 * t * t)) * np.exp(-t * 7) * np.minimum(1, t / .004)
def weld(g): t = tm(.7); x = rng.standard_normal(len(t)); return g * x * (rng.random(len(t) // 420 + 1) > .5).astype(float).repeat(420)[:len(t)] * np.exp(-t * 4) * .6
def popc(g): t = tm(.12); return g * (np.sin(2 * np.pi * (700 * t - 1500 * t * t)) * np.exp(-t * 60) + _n(len(t), 6) * np.exp(-t * 120) * .5)
def film(g, d=6.0): t = tm(d); return g * (_band(d, 30, 110) + .4 * np.sin(2 * np.pi * (41 * t + 1.2 * np.sin(1.7 * t)))) * _env(t, d, .8, 2.5)
def lap9(g, d=6.0): t = tm(d); return g * _band(d, 260, 800) * (.35 + .65 * np.maximum(0, np.sin(2 * np.pi * .31 * t)) ** 2) * _env(t, d, 1.4, 2.2)
def leaf(g, d=4.5): t = tm(d); return g * _band(d, 1500, 4200) * (.5 + .5 * np.sin(2 * np.pi * .37 * t + .6)) * _env(t, d, 1.3, 2.2)
def bell9(g): t = tm(4.0); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((523.25, .55, 1.3), (659.25, .38, 1.5), (783.99, .3, 1.7), (1046.5, .16, 2.3))) * np.minimum(1, t / .05)
def bus9(g, d=4.0): t = tm(d); return g * (_band(d, 40, 170) + .4 * np.sin(2 * np.pi * (58 * t + 5 * t * t)) * (.7 + .3 * np.sin(2 * np.pi * 14 * t))) * _env(t, d, .8, 1.8)
def sizz(g, d=3.0): t = tm(d); return g * _band(d, 2600, 8000) * (.6 + .4 * (rng.random(len(t) // 900 + 1) > .6).astype(float).repeat(900)[:len(t)]) * _env(t, d, .3, 1.2)
K.update({'roar': lambda: roar(.13), 'bang': lambda: bang(.20), 'pan': lambda: pan(.13), 'fanh': lambda: fanh(.06), 'pop9': lambda: pop9(.18), 'fizz': lambda: fizz(.05), 'coin': lambda: coin(.06), 'thunk9': lambda: thunk9(.22), 'creak': lambda: creak(.07), 'drop9': lambda: drop9(.12), 'weld': lambda: weld(.08), 'popc': lambda: popc(.10), 'film': lambda: film(.12), 'lap9': lambda: lap9(.10), 'leaf': lambda: leaf(.035), 'bell9': lambda: bell9(.09), 'bus9': lambda: bus9(.09), 'sizz': lambda: sizz(.045)})
