# 本章音效：thud 书落下，wind 用公用的；chalkt 粉笔点字，pen 压感笔，swish 篮网，buzzer 远处终场哨笛，rowoff 灯一排排关，clip 令牌落位，snip 剪掉，link 链子扣上，beepok 通过，buzzp 手机震，msg 消息，door 门，tray 餐盘，flip 翻日历
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def thud(g):
    t = tm(.35); return g * (np.sin(2 * np.pi * (120 * t - 70 * t * t)) * np.exp(-t * 18) + _nz(.35, 200, 1600)[:len(t)] * np.exp(-t * 60) * .5)
def chalkt(g):
    t = tm(.09); return g * _nz(.09, 1200, 5200)[:len(t)] * np.exp(-t * 60)
def penk(g):
    t = tm(.5); return g * _nz(.5, 2200, 6500)[:len(t)] * np.sin(np.pi * t / .5) ** 2 * (.6 + .4 * np.sin(2 * np.pi * 9 * t))
def swish(g):
    t = tm(.42); return g * _nz(.42, 900, 5200)[:len(t)] * np.sin(np.pi * np.clip(t / .42, 0, 1)) ** 1.6
def buzzer(g):
    t = tm(1.3); return g * np.tanh(2.2 * (np.sin(2 * np.pi * 233 * t) + .6 * np.sin(2 * np.pi * 277 * t))) * np.minimum(1, t / .03) * np.clip((1.3 - t) / .5, 0, 1)
def lampoff(g):
    t = tm(.4); return g * (np.sin(2 * np.pi * 88 * t) * np.exp(-t * 16) + _nz(.4, 800, 3500)[:len(t)] * np.exp(-t * 120) * .5)
def clipk(g):
    t = tm(.08); return g * (np.sin(2 * np.pi * 1500 * t) * np.exp(-t * 70) + _nz(.08, 2000, 7000)[:len(t)] * np.exp(-t * 150) * .4)
def snip(g):
    t = tm(.24); return g * sum(np.where(t > o, _nz(.24, 2600, 9000)[:len(t)] * np.exp(-np.maximum(t - o, 0) * 70), 0) for o in (0, .11))
def link(g):
    t = tm(.3); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 42), 0) for o, f in ((0, 1900), (.09, 1400)))
def ok(g):
    t = tm(.6); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 9), 0) for o, f in ((0, 784), (.1, 1175)))
def buzzp(g):
    t = tm(.5); return g * np.tanh(3 * np.sin(2 * np.pi * 150 * t)) * (np.sin(2 * np.pi * 26 * t) * .3 + .7) * np.minimum(1, t / .02) * np.clip((.5 - t) / .08, 0, 1)
def msgk(g):
    t = tm(.22); return g * (np.sin(2 * np.pi * 988 * t) * np.exp(-t * 26) + np.where(t > .07, np.sin(2 * np.pi * 1319 * (t - .07)) * np.exp(-np.maximum(t - .07, 0) * 26), 0) * .8)
def flipk(g):
    t = tm(.2); return g * _nz(.2, 900, 5000)[:len(t)] * np.sin(np.pi * t / .2) ** 1.5
def bird(g):
    t = tm(.7); return g * sum(np.where((t > o) & (t < o + .13), np.sin(2 * np.pi * (f * (t - o) + 5200 * (t - o) ** 2)) * np.sin(np.pi * np.clip((t - o) / .13, 0, 1)) ** 2, 0) for o, f in ((0, 2900), (.2, 3300), (.42, 2700)))
def breeze(g, d=3.2):
    t = tm(d); return g * _nz(d, 160, 1300)[:len(t)] * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2 * (.7 + .3 * np.sin(2 * np.pi * .9 * t))
def mic(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (95 * t - 40 * t * t)) * np.exp(-t * 15) + _nz(.5, 300, 2200)[:len(t)] * np.exp(-t * 45) * .4)
K.update({'thud': lambda: thud(.16), 'chalkt': lambda: chalkt(.09), 'penk': lambda: penk(.035), 'swish': lambda: swish(.08), 'buzzer': lambda: buzzer(.022), 'lampoff': lambda: lampoff(.12), 'clipk': lambda: clipk(.05), 'snip': lambda: snip(.06), 'link': lambda: link(.05), 'ok': lambda: ok(.05), 'buzzp': lambda: buzzp(.05), 'msgk': lambda: msgk(.05), 'flipk': lambda: flipk(.08), 'bird': lambda: bird(.03), 'breeze': lambda: breeze(.05), 'mic': lambda: mic(.12)})
