# 本章音效：glow 一格一格亮齐，thump 书本落下，pop 铜脚按到底的“啪”，swipe 镜头扫过，can 易拉罐落进取物口，ping 观测窗记到一次缺页，latch 上锁，zip6 拉链拉严
def glow(g):
    t = tm(1.3); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((523.3, .5, 3.4), (784.0, .35, 4), (1174.7, .16, 6))) * np.minimum(1, t / .02)
def thump(g):
    t = tm(.32); x = np.convolve(rng.standard_normal(len(t)), np.ones(40) / 40, 'same'); return g * (np.sin(2 * np.pi * (112 * t - 50 * t * t)) * np.exp(-t * 26) + x * np.exp(-t * 60) * 1.4)
def pop(g):
    t = tm(.16); x = rng.standard_normal(len(t)); return g * ((x * .55 + np.sin(2 * np.pi * 1250 * t)) * np.exp(-t * 210) + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 60) * .7)
def swipe(g):
    t = tm(.32); x = np.convolve(rng.standard_normal(len(t)), np.ones(12) / 12, 'same'); return g * x * np.sin(np.pi * t / .32) ** 2 * (1 + .6 * t / .32)
def can(g):
    t = tm(.5); x = rng.standard_normal(len(t)); return g * sum(np.where(t > o, k * (x * .35 * np.exp(-np.maximum(t - o, 0) * 90) + sum(np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * d) for f, d in ((410, 26), (1130, 34), (2270, 48))) * .4), 0) for o, k in ((0, 1), (.13, .45)))
def ping(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * 1760 * t) + .3 * np.sin(2 * np.pi * 3520 * t)) * np.exp(-t * 15) * np.minimum(1, t / .003)
def latch(g):
    t = tm(.24); x = rng.standard_normal(len(t)); return g * sum(np.where(t > o, k * (x * .4 + np.sin(2 * np.pi * f * t)) * np.exp(-np.maximum(t - o, 0) * 120), 0) for o, f, k in ((0, 900, .7), (.09, 620, 1)))
def zip6(g):
    t = tm(.55); x = rng.standard_normal(len(t)); return g * x * (.35 + .65 * (np.sin(2 * np.pi * (70 * t + 90 * t * t)) > .2)) * np.minimum(1, t / .05) * np.clip((.55 - t) / .06, 0, 1)
K.update({'glow': lambda: glow(.1), 'thump': lambda: thump(.3), 'pop': lambda: pop(.2), 'swipe': lambda: swipe(.3), 'can': lambda: can(.16), 'ping': lambda: ping(.055), 'latch': lambda: latch(.17), 'zip6': lambda: zip6(.07)})
