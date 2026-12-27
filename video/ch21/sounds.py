# 第二十一章音效：surf 退潮，swell 远处涌起的低吼，roll 拉杆箱，pat 拍两下，tape 贴胶带，thunk 合盖，thud 重物落桌，rainA/rainB 雨，far 远雷，thunder 炸雷，cut 切开，gap 裂缝拓宽，land 电脑包落定
# snap 拼图咬合，plug 插线，zap 焊接，knock 敲门，creak 推门，scrape 拖凳，slam 活页夹拍桌，paper 翻页，pencil 写字，coin 进账，factory 车间，clang 铿锵，stampp 盖章，boing 花哨，cup 纸杯，flame 点燃
def _n(k, w): return np.convolve(rng.standard_normal(k), np.ones(w) / w, 'same')
def _env(t, d, a, r): return np.minimum(1, t / a) * np.clip((d - t) / r, 0, 1)
def _band(d, lo, hi):
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + lo)) / (1 + (f / hi) ** 2), n); return x / np.abs(x).max()
def surf(g, d=6.0): t = tm(d); return g * _band(d, 260, 1100) * _env(t, d, 1.0, 3.4) * (1 - .55 * t / d)
def swell(g, d=5.6): t = tm(d); return g * (_band(d, 24, 120) + .5 * np.sin(2 * np.pi * (41 * t + .6 * np.sin(1.1 * t)))) * np.sin(np.pi * t / d) ** 1.6
def roll(g, d=1.3): t = tm(d); return g * _band(d, 180, 900) * (.5 + .5 * (np.sin(2 * np.pi * 17 * t) > .3)) * _env(t, d, .1, .5)
def pat(g): t = tm(.16); return g * (np.sin(2 * np.pi * 160 * t) * np.exp(-t * 60) + _n(len(t), 12) * np.exp(-t * 90))
def tape(g, d=.7): t = tm(d); return g * _band(d, 1500, 5200) * (.5 + .5 * np.repeat(rng.random(len(t) // 400 + 1), 400)[:len(t)]) * _env(t, d, .04, .1)
def thunk(g): t = tm(.35); return g * (np.sin(2 * np.pi * (92 * t - 40 * t * t)) * np.exp(-t * 20) + _n(len(t), 26) * np.exp(-t * 45) * .8)
def thud(g): t = tm(.5); return g * (np.sin(2 * np.pi * (74 * t - 34 * t * t)) * np.exp(-t * 13) + _n(len(t), 30) * np.exp(-t * 40) * .9)
def click(g): t = tm(.06); return g * (rng.standard_normal(len(t)) * np.exp(-t * 420) * .6 + np.sin(2 * np.pi * 1700 * t) * np.exp(-t * 210) * .5)
def rainx(g, d, a, r): t = tm(d); return g * (_band(d, 700, 4200) * .8 + _band(d, 120, 420) * .35) * _env(t, d, a, r) * (.85 + .15 * np.sin(2 * np.pi * t / 5.3))
def far(g, d=3.0): t = tm(d); return g * _band(d, 20, 90) * np.exp(-((t - .5) / .55) ** 2) + g * .5 * _band(d, 20, 70) * np.exp(-((t - 1.6) / .6) ** 2)
def thunder(g, d=6.5):
    t = tm(d); x = rng.standard_normal(len(t)); c = sum(np.where(t > o, x * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, a, k in ((0, 1, 26), (.05, .7, 18), (.13, .8, 11), (.24, .4, 9)))
    return g * (np.convolve(c, np.ones(7) / 7, 'same') * 1.1 + _band(d, 18, 85) * (np.exp(-t * .75) * np.minimum(1, t / .05)) * 1.7 + .5 * _band(d, 18, 60) * np.exp(-((t - 2.1) / .8) ** 2)) * np.clip((d - t) / 1.5, 0, 1)
def cut(g): t = tm(.8); return g * (_band(.8, 1200, 4800) * np.exp(-((t - .07) / .06) ** 2) + .5 * np.sin(2 * np.pi * 1760 * t) * np.exp(-t * 7) * np.minimum(1, t / .01) + .3 * np.sin(2 * np.pi * 2637 * t) * np.exp(-t * 9))
def gap(g, d=2.0): t = tm(d); e = np.exp(-((t - .5) / .4) ** 2); return g * e * (np.sin(2 * np.pi * 110 * t) * .6 + np.sin(2 * np.pi * 329.6 * t) * .4 + np.sin(2 * np.pi * 987.8 * t) * .25 + _band(d, 500, 2600) * .4)
def land(g): t = tm(.6); return g * (np.sin(2 * np.pi * (58 * t - 16 * t * t)) * np.exp(-t * 9) + _n(len(t), 40) * np.exp(-t * 22) * 1.1)
def snap(g): t = tm(.9); return g * (_n(len(t), 5) * np.exp(-t * 170) * .9 + np.sin(2 * np.pi * 150 * t) * np.exp(-t * 40) * .8 + (np.sin(2 * np.pi * 659.3 * t) * .3 + np.sin(2 * np.pi * 987.8 * t) * .2) * np.exp(-t * 5) * np.minimum(1, t / .01))
def plug(g): t = tm(.2); x = rng.standard_normal(len(t)); return g * sum(np.where(t > o, (x * .5 + np.sin(2 * np.pi * f * t)) * np.exp(-np.maximum(t - o, 0) * 170), 0) for o, f in ((0, 1500), (.06, 900)))
def zap(g): t = tm(.55); x = rng.standard_normal(len(t)); return g * x * np.repeat(rng.random(len(t) // 480 + 1) > .5, 480)[:len(t)] * np.exp(-t * 5) * .6
def knock(g): t = tm(.24); x = _n(len(t), 24); return g * (np.sin(2 * np.pi * 205 * t) * np.exp(-t * 46) + .5 * np.sin(2 * np.pi * 410 * t) * np.exp(-t * 70) + x * np.exp(-t * 90))
def creak(g, d=1.1): t = tm(d); return g * np.tanh(2 * np.sin(2 * np.pi * (210 * t + 60 * t * t + 6 * np.sin(2 * np.pi * 9 * t)))) * _env(t, d, .1, .5) * (.4 + .6 * np.repeat(rng.random(len(t) // 700 + 1), 700)[:len(t)])
def scrape(g, d=.8): t = tm(d); return g * (_band(d, 300, 1500) * .8 + np.tanh(2 * np.sin(2 * np.pi * (240 * t + 40 * t * t))) * .3) * _env(t, d, .05, .2)
def slam(g): t = tm(.6); return g * (_n(len(t), 4) * np.exp(-t * 95) * 1.3 + np.sin(2 * np.pi * (96 * t - 40 * t * t)) * np.exp(-t * 17) + _n(len(t), 22) * np.exp(-t * 40))
def paper(g): t = tm(.5); return g * _n(len(t), 4) * (np.repeat(rng.random(len(t) // 300 + 1), 300)[:len(t)] * .7 + .3) * np.sin(np.pi * t / .5) ** 1.5
def pencil(g): t = tm(.22); return g * _band(.22, 1800, 5200) * np.sin(np.pi * t / .22) * (.6 + .4 * np.sin(2 * np.pi * 31 * t))
def coin(g): t = tm(1.2); return g * sum(np.where(t > o, (np.sin(2 * np.pi * f * (t - o)) + .5 * np.sin(2 * np.pi * 2.76 * f * (t - o))) * np.exp(-np.maximum(t - o, 0) * 6), 0) for o, f in ((0, 1318.5), (.09, 1975.5)))
def factory(g, d=8.0):
    t = tm(d); p = (t * 1.9) % 1; return g * (_band(d, 40, 260) * .7 + np.sin(2 * np.pi * 70 * t) * np.exp(-p * 16) * .9 + _n(len(t), 10) * np.exp(-p * 30) * .8 + np.tanh(np.sin(2 * np.pi * 50 * t) * 2) * .12) * _env(t, d, .8, 2.6)
def clang(g): t = tm(.9); return g * (sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1046, .5, 7), (1597, .4, 9), (2489, .3, 13), (3720, .2, 18))) + _n(len(t), 4) * np.exp(-t * 200))
def stampp(g): t = tm(.3); return g * (np.sin(2 * np.pi * (120 * t - 70 * t * t)) * np.exp(-t * 26) + _n(len(t), 14) * np.exp(-t * 90))
def boing(g): t = tm(.6); return g * np.sin(2 * np.pi * (300 * t + 9 * np.sin(2 * np.pi * 8 * t))) * np.exp(-t * 6)
def cup(g): t = tm(.25); return g * (np.sin(2 * np.pi * 260 * t) * np.exp(-t * 55) + _n(len(t), 9) * np.exp(-t * 80) * .8)
def flame(g, d=1.2): t = tm(d); return g * _band(d, 90, 700) * np.exp(-((t - .18) / .22) ** 2) * 1.2 + g * .35 * _band(d, 90, 500) * _env(t, d, .3, .7)
K.update({'surf': lambda: surf(.20), 'swell': lambda: swell(.30), 'roll': lambda: roll(.10), 'pat': lambda: pat(.30), 'tape': lambda: tape(.08), 'thunk': lambda: thunk(.32), 'thud': lambda: thud(.34), 'click': lambda: click(.20), 'rainA': lambda: rainx(.052, 50, 4, 5), 'rainB': lambda: rainx(.030, 43, 5, 7),
          'far': lambda: far(.24), 'thunder': lambda: thunder(.40), 'cut': lambda: cut(.13), 'gap': lambda: gap(.16), 'land': lambda: land(.34), 'snap': lambda: snap(.34), 'plug': lambda: plug(.16), 'zap': lambda: zap(.09), 'knock': lambda: knock(.40), 'creak': lambda: creak(.035), 'scrape': lambda: scrape(.07), 'slam': lambda: slam(.27),
          'paper': lambda: paper(.20), 'pencil': lambda: pencil(.09), 'coin': lambda: coin(.05), 'factory': lambda: factory(.085), 'clang': lambda: clang(.075), 'stampp': lambda: stampp(.26), 'boing': lambda: boing(.05), 'cup': lambda: cup(.24), 'flame': lambda: flame(.13)})
