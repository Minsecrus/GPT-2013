# 本章音效：frost 冰晶轻响，bloom 屏幕柔和亮起，heart 光标心跳，line8 一行日志，power 电源键，bzz 主板蜂鸣器，relay 网卡灯，zap 焊接，pour 倒水，knock 敲门，thud8 拍板子，swipe8 扫描
def frost(g):
    t = tm(1.0); return g * sum(a * np.sin(2 * np.pi * f * (1 + .012 * rng.standard_normal()) * t) * np.exp(-t * d) * (t > o) for f, a, d, o in ((3136, .5, 11, 0), (4186, .35, 14, .03), (5274, .22, 18, .07), (2637, .3, 9, .05)))
def bloom(g, d=5.0):
    n = int(d * SR); t = np.arange(n) / SR; e = np.minimum(1, t / 1.5) ** 1.6 * np.clip((d - t) / 2.6, 0, 1); return g * e * sum(a * np.sin(2 * np.pi * f * t + p) * (1 + .12 * np.sin(2 * np.pi * r * t)) for f, a, r, p in ((110, .5, .21, 0), (164.8, .4, .17, 1), (220, .3, .13, 2), (329.6, .22, .24, .5), (493.9, .1, .3, 1.4)))
def heart(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (62 * t - 18 * t * t)) * np.exp(-t * 13) + .55 * np.where(t > .16, np.sin(2 * np.pi * 54 * (t - .16)) * np.exp(-np.maximum(t - .16, 0) * 15), 0)) * np.minimum(1, t / .006)
def line8(g):
    t = tm(.42); return g * (np.sin(2 * np.pi * 880 * t) * .5 + np.sin(2 * np.pi * 1318.5 * t) * .3) * np.exp(-t * 14) * np.minimum(1, t / .004)
def power(g):
    t = tm(.5); x = rng.standard_normal(len(t)); return g * ((x * .5 + np.sin(2 * np.pi * 300 * t)) * np.exp(-t * 90) + np.where(t > .11, (x * .3 + np.sin(2 * np.pi * 120 * t)) * np.exp(-np.maximum(t - .11, 0) * 45), 0))
def bzz(g):                                   # 主板蜂鸣器：一声短促的方波
    t = tm(.3); return g * np.tanh(4 * np.sin(2 * np.pi * 1000 * t)) * np.minimum(1, np.minimum(t, .3 - t) / .004)
def relay(g):
    t = tm(.5); x = rng.standard_normal(len(t)); return g * (x * np.exp(-t * 420) * .7 + np.sin(2 * np.pi * 2093 * t) * np.exp(-t * 16) * .5 + np.sin(2 * np.pi * 3136 * t) * np.exp(-t * 20) * .25)
def zap(g):
    t = tm(.55); x = rng.standard_normal(len(t)); return g * x * (rng.random(len(t) // 480 + 1) > .5).astype(float).repeat(480)[:len(t)] * np.exp(-t * 5) * .6
def pour(g, d=2.2):
    n = int(d * SR); t = np.arange(n) / SR; F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * np.exp(-((f - 900) / 500) ** 2), n); x /= np.abs(x).max(); return g * x * (.7 + .3 * np.sin(2 * np.pi * 11 * t)) * np.minimum(1, t / .2) * np.clip((d - t) / .5, 0, 1)
def knock(g):
    t = tm(.22); x = np.convolve(rng.standard_normal(len(t)), np.ones(24) / 24, 'same'); return g * (np.sin(2 * np.pi * 210 * t) * np.exp(-t * 48) + x * np.exp(-t * 90))
def thud8(g):
    t = tm(.35); x = np.convolve(rng.standard_normal(len(t)), np.ones(18) / 18, 'same'); return g * (np.sin(2 * np.pi * (120 * t - 60 * t * t)) * np.exp(-t * 26) + x * np.exp(-t * 60) * 1.4)
def swipe8(g):
    t = tm(.9); return g * np.sin(2 * np.pi * (900 * t + 500 * t * t)) * np.sin(np.pi * t / .9) ** 2 * .4
K.update({'frost': lambda: frost(.055), 'bloom': lambda: bloom(.12), 'heart': lambda: heart(.13), 'line8': lambda: line8(.07), 'power': lambda: power(.3), 'bzz': lambda: bzz(.13), 'relay': lambda: relay(.17), 'zap': lambda: zap(.09), 'pour': lambda: pour(.11), 'knock': lambda: knock(.38), 'thud8': lambda: thud8(.36), 'swipe8': lambda: swipe8(.08)})
