# 本章音效：stone 落子，low 低沉的一下，tock 棋钟走一格，lock 停钟，chair 挪椅子，paper 翻纸，door 推门，drop 水滴，leafs 树叶，rain 细雨，bus 校车，whoosh 掠过，dot 蓝点，thunk 盖上，tick2 计数，flood 水涨
# pen 落笔，stamp 盖章，pop 气球破，plug 插进接口，pour 倒水，clap 拍腿，weld 焊接，sizz 铁板，water 水面，chi 气吹，lamp 路灯亮，foot 脚步
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _s(t, f): return np.sin(2 * np.pi * f * t)
def _at(t, o, d): return np.where(t > o, np.exp(-np.maximum(t - o, 0) * d), 0)
def stone(g):                                 # 棋子落在榧木盘上（同第二十六章）
    t = tm(.42); p = rng.uniform(.97, 1.03); return g * ((_s(t, 2650 * p) * .5 + _s(t, 4180 * p) * .28) * np.exp(-t * 95) + _s(t, 415 * p) * np.exp(-t * 26) * .75 + _s(t, 208 * p) * np.exp(-t * 17) * .5 + _nz(.42, 1800, 9000)[:len(t)] * np.exp(-t * 260) * .6)
def low(g):
    t = tm(1.7); return g * np.sin(2 * np.pi * (48 * t + 4 * (1 - np.exp(-t * 14)))) * np.exp(-t * 2.7) * np.minimum(1, t / .008)
def tock(g):                                  # 机械棋钟
    t = tm(.12); return g * (_s(t, 2100) * np.exp(-t * 150) * .5 + _s(t, 720) * np.exp(-t * 70) * .6 + _nz(.12, 1500, 7000)[:len(t)] * np.exp(-t * 300) * .4)
def lock(g):
    t = tm(.5); return g * sum((_s(t, f) * .6 + _s(t, f * 2.3) * .3) * _at(t, o, 50) for o, f in ((0, 1100), (.09, 640)))
def chair(g):
    t = tm(.6); return g * (_nz(.6, 260, 1300)[:len(t)] * np.sin(np.pi * t / .6) ** 1.5 * (.6 + .4 * np.sign(_s(t, 31))))
def paper(g):
    t = tm(.5); return g * _nz(.5, 1400, 7000)[:len(t)] * np.sin(np.pi * t / .5) ** 2 * (.5 + .5 * np.repeat(rng.random(len(t) // 500 + 1), 500)[:len(t)])
def door(g):
    t = tm(1.1); return g * (_nz(1.1, 220, 900)[:len(t)] * np.sin(np.pi * np.clip(t / 1, 0, 1)) ** 2 * .6 + _s(t, 860) * np.exp(-t * 55) * .5)
def drop(g):
    t = tm(.5); return g * np.sin(2 * np.pi * (780 * t + 900 * t * t)) * np.exp(-t * 13) * np.minimum(1, t / .004)
def leafs(g, d=2.4):
    t = tm(d); return g * _nz(d, 1800, 7000)[:len(t)] * np.sin(np.pi * t / d) ** 2 * (.5 + .5 * np.interp(t, np.linspace(0, d, 40), rng.random(40)))
def rain(g, d=11.0):
    t = tm(d); return g * _nz(d, 900, 7000)[:len(t)] * _env(t, d, 1.0, 3.0)
def bus(g, d=2.6):
    t = tm(d); return g * (np.tanh(2 * np.sin(2 * np.pi * (52 * t + 3 * t * t))) * .4 + _nz(d, 80, 700)[:len(t)] * .6) * _env(t, d, .7, 1.1)
def whoosh(g, d=.8):
    t = tm(d); return g * _nz(d, 300, 2600)[:len(t)] * np.sin(np.pi * t / d) ** 2.2
def dot(g):
    t = tm(1.5); return g * (_s(t, 1318.5) * .5 + _s(t, 1975.5) * .26 + _s(t, 659.3) * .3) * np.exp(-t * 2.9) * np.minimum(1, t / .012)
def thunk(g):
    t = tm(.4); return g * (np.sin(2 * np.pi * (150 * t - 90 * t * t)) * np.exp(-t * 20) + _nz(.4, 200, 1500)[:len(t)] * np.exp(-t * 60) * .6)
def tick2(g):
    t = tm(.05); return g * _s(t, 1900) * np.exp(-t * 130)
def flood(g, d=3.0):
    t = tm(d); return g * _nz(d, 60, 900)[:len(t)] * np.minimum(1, t / 1.6) ** 1.5 * np.clip((d - t) / .9, 0, 1)
def pen(g):
    t = tm(.5); return g * _nz(.5, 2000, 7500)[:len(t)] * np.abs(_s(t, 4.6)) ** .7 * _env(t, .5, .02, .1)
def stamp(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * (140 * t - 90 * t * t)) * np.exp(-t * 24) + _nz(.3, 200, 1800)[:len(t)] * np.exp(-t * 70))
def pop(g):
    t = tm(.45); return g * sum(_nz(.45, 500, 5000)[:len(t)] * _at(t, o, 80) for o in (0, .14, .28))
def plug(g):
    t = tm(.3); return g * (_s(t, 1300) * np.exp(-t * 80) * .5 + _s(t, 240) * _at(t, .05, 45) + _nz(.3, 800, 5000)[:len(t)] * _at(t, .05, 120) * .7)
def pour(g, d=1.15):
    t = tm(d); return g * _nz(d, 400, 2600)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * (7 * t + 1.5 * t * t))) * _env(t, d, .2, .4)
def clap(g):
    t = tm(.22); return g * (_nz(.22, 500, 4200)[:len(t)] * np.exp(-t * 55) + _s(t, 170) * np.exp(-t * 40) * .5)
def weld(g, d=1.0):
    t = tm(d); k = np.repeat(rng.random(len(t) // 900 + 1) > .28, 900)[:len(t)]; k = np.convolve(k, np.ones(240) / 240, 'same'); return g * _nz(d, 1500, 9000)[:len(t)] * k * _env(t, d, .02, .3)
def sizz(g, d=4.0):
    t = tm(d); return g * (_nz(d, 2500, 9500)[:len(t)] * (.55 + .45 * np.interp(t, np.linspace(0, d, 120), rng.random(120)))) * _env(t, d, .15, 1.6)
def water(g, d=1.8):
    t = tm(d); return g * _nz(d, 300, 2200)[:len(t)] * np.minimum(1, t / .2) * np.exp(-t * 2) * (.7 + .3 * _s(t, 5))
def chi(g):                                   # 气吹：“嗤”
    t = tm(.4); return g * _nz(.4, 2600, 11000)[:len(t)] * np.minimum(1, t / .006) * np.exp(-t * 14)
def lamp(g):                                  # 钠灯点亮：继电器一声轻响，再一点暖的嗡鸣
    t = tm(1.3); return g * (_s(t, 1500) * np.exp(-t * 120) * .5 + (_s(t, 392) * .4 + _s(t, 588) * .22 + _s(t, 784) * .12) * np.minimum(1, t / .08) * np.exp(-t * 3.2))
def foot(g):
    t = tm(.2); return g * (_s(t, 95) * np.exp(-t * 40) * .8 + _nz(.2, 300, 2400)[:len(t)] * np.exp(-t * 55) * .5)
K.update({'stone': lambda: stone(.17), 'low': lambda: low(.2), 'tock': lambda: tock(.13), 'lock': lambda: lock(.16), 'chair': lambda: chair(.08), 'paper': lambda: paper(.09), 'door': lambda: door(.1), 'drop': lambda: drop(.09), 'leafs': lambda: leafs(.05), 'rain': lambda: rain(.022), 'bus': lambda: bus(.06), 'whoosh': lambda: whoosh(.07), 'dot': lambda: dot(.075), 'thunk': lambda: thunk(.16), 'tick2': lambda: tick2(.05),
          'flood': lambda: flood(.11), 'pen': lambda: pen(.05), 'stamp': lambda: stamp(.16), 'pop': lambda: pop(.1), 'plug': lambda: plug(.14), 'pour': lambda: pour(.06), 'clap': lambda: clap(.14), 'weld': lambda: weld(.07), 'sizz': lambda: sizz(.028), 'water': lambda: water(.06), 'chi': lambda: chi(.11), 'lamp': lambda: lamp(.075), 'foot': lambda: foot(.1)})
