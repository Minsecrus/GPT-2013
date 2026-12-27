# 本章音效。river 冰下的流水，crack 冰面开裂，bus 校车驶过，zip 拉链，blow 热风，pew 电容飞出去，tink 掉进键缝，led 绿灯亮起，frost 雾凇
def _n(k, w): return np.convolve(rng.standard_normal(k), np.ones(w) / w, 'same')
def _env(t, d, a, r): return np.minimum(1, t / a) * np.clip((d - t) / r, 0, 1)
def _band(d, lo, hi):
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + lo)) / (1 + (f / hi) ** 2), n); return x / np.abs(x).max()
def river(g, d=5.0): t = tm(d); return g * _band(d, 240, 900) * (.65 + .35 * np.sin(2 * np.pi * 1.7 * t) * np.sin(2 * np.pi * .43 * t)) * _env(t, d, 1.2, 1.8)
def crack(g): t = tm(.9); x = rng.standard_normal(len(t)); return g * (sum(np.where(t > o, x * np.exp(-np.maximum(t - o, 0) * 150) * a, 0) for o, a in ((0, 1), (.05, .6), (.13, .8), (.21, .35))) * .5 + np.sin(2 * np.pi * (190 * t - 90 * t * t)) * np.exp(-t * 9) * .7)
def bus(g, d=4.0): t = tm(d); return g * (_band(d, 40, 170) + .4 * np.sin(2 * np.pi * (58 * t + 5 * t * t)) * (.7 + .3 * np.sin(2 * np.pi * 14 * t))) * _env(t, d, .8, 1.8)
def zipp(g, d=.8): t = tm(d); return g * _n(len(t), 3) * (.35 + .65 * (np.sin(2 * np.pi * 85 * t * (1 + .5 * t)) > .2)) * _env(t, d, .06, .1)
def step(g): t = tm(.16); return g * (np.sin(2 * np.pi * 105 * t) * np.exp(-t * 42) + _n(len(t), 20) * np.exp(-t * 80))
def paper(g): t = tm(.5); return g * _n(len(t), 4) * (np.repeat(rng.random(len(t) // 300 + 1), 300)[:len(t)] * .7 + .3) * np.sin(np.pi * t / .5) ** 1.5
def pencil(g): t = tm(.22); return g * _band(.22, 1800, 5200) * np.sin(np.pi * t / .22) * (.6 + .4 * np.sin(2 * np.pi * 31 * t))
def drop(g): t = tm(.9); return g * np.sin(2 * np.pi * (620 * t + 260 * t * t)) * np.exp(-t * 7) * np.minimum(1, t / .004)
def thunk(g): t = tm(.35); return g * (np.sin(2 * np.pi * (92 * t - 40 * t * t)) * np.exp(-t * 20) + _n(len(t), 26) * np.exp(-t * 45) * .8)
def frost(g): t = tm(2.0); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 3.4), 0) * a for o, f, a in ((0, 1318.5, .5), (.12, 1975.5, .35), (.27, 2637, .22), (.44, 3951, .12)))
def tink(g): t = tm(.4); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((4180, .5, 26), (6240, .35, 34), (2710, .3, 30)))
def stamp(g): t = tm(.3); return g * (np.sin(2 * np.pi * (120 * t - 70 * t * t)) * np.exp(-t * 26) + _n(len(t), 14) * np.exp(-t * 90))
def whoosh(g): t = tm(.45); return g * _band(.45, 500, 1700) * np.sin(np.pi * t / .45) ** 2
def crash(g): t = tm(1.3); x = _n(len(t), 18); return g * (sum(np.where(t > o, x * np.exp(-np.maximum(t - o, 0) * 14) * a, 0) for o, a in ((0, 1), (.12, .8), (.26, .9), (.42, .5), (.6, .35))) * 1.6 + np.sin(2 * np.pi * (70 * t - 18 * t * t)) * np.exp(-t * 6) * .6)
def click(g): t = tm(.06); return g * (rng.standard_normal(len(t)) * np.exp(-t * 420) * .6 + np.sin(2 * np.pi * 1700 * t) * np.exp(-t * 210) * .5)
def blow(g, d=2.6): t = tm(d); return g * _band(d, 300, 1300) * _env(t, d, .12, .9)
def pew(g): t = tm(.5); return g * (np.sin(2 * np.pi * (1500 * t - 1050 * t * t)) * np.exp(-t * 7) * .6 + _band(.5, 900, 3000) * np.exp(-t * 11) * .7) * np.minimum(1, t / .004)
def rattle(g): t = tm(.2); return g * sum(np.where(t > o, rng.standard_normal(len(t)) * np.exp(-np.maximum(t - o, 0) * 190), 0) for o in (0, .05, .11)) * .6
def scan(g): t = tm(.7); return g * np.sin(2 * np.pi * (880 * t + 620 * t * t)) * np.sin(np.pi * t / .7) ** 2
def slap(g): t = tm(.2); return g * _n(len(t), 5) * np.exp(-t * 55)
def ding(g): t = tm(1.3); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 4.2), 0) for o, f in ((0, 784), (.13, 1174.7)))
def led(g): t = tm(2.4); return g * (np.sin(2 * np.pi * 523.25 * t) + .5 * np.sin(2 * np.pi * 784 * t) + .25 * np.sin(2 * np.pi * 1046.5 * t)) * np.minimum(1, t / .25) * np.exp(-t * 1.7)
def plugin(g): t = tm(.2); x = rng.standard_normal(len(t)); return g * sum(np.where(t > o, (x * .5 + np.sin(2 * np.pi * f * t)) * np.exp(-np.maximum(t - o, 0) * 170), 0) for o, f in ((0, 1500), (.06, 900)))
K.update({'river': lambda: river(.12), 'crack': lambda: crack(.22), 'bus': lambda: bus(.10), 'zip': lambda: zipp(.16), 'step': lambda: step(.20), 'paper': lambda: paper(.20), 'pencil': lambda: pencil(.07), 'drop': lambda: drop(.10), 'thunk': lambda: thunk(.24), 'frost': lambda: frost(.10), 'tink': lambda: tink(.10), 'stamp': lambda: stamp(.32), 'whoosh': lambda: whoosh(.20), 'crash': lambda: crash(.22), 'click': lambda: click(.24), 'blow': lambda: blow(.12), 'pew': lambda: pew(.17), 'rattle': lambda: rattle(.14), 'scan': lambda: scan(.06), 'slap': lambda: slap(.34), 'ding': lambda: ding(.11), 'led': lambda: led(.07), 'plugin': lambda: plugin(.15)})
