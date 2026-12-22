# 本章音效：叩门、门锁咔哒、计数器「叮」、落叶
def knock(g):
    t = tm(.22); x = rng.standard_normal(len(t)); x = np.convolve(x, np.ones(24) / 24, 'same')
    return g * (np.sin(2 * np.pi * (165 * t - 90 * t * t)) * np.exp(-t * 34) + x * np.exp(-t * 90) * 1.4)
def latch(g):                                 # 锁舌弹回，再碰一下门框
    t = tm(.4); x = rng.standard_normal(len(t)); r = np.zeros(len(t))
    for o, a, f in ((0, 1, 2100), (.075, .75, 1350)):
        s = np.maximum(t - o, 0); r += np.where(t > o, a * (x * np.exp(-s * 420) * .5 + np.sin(2 * np.pi * f * s) * np.exp(-s * 130) * .5 + np.sin(2 * np.pi * 210 * s) * np.exp(-s * 48) * .7), 0)
    return g * r
def ding(g):
    t = tm(2.2); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1318.5, 1, 2.6), (2637, .42, 4.2), (3955, .16, 7), (5274, .07, 11))) * np.minimum(1, t / .003)
def rustle(g):
    t = tm(1.1); x = rng.standard_normal(len(t)); x = x - np.convolve(x, np.ones(10) / 10, 'same')
    return g * x * np.repeat(rng.random(len(t) // 700 + 1), 700)[:len(t)] * np.sin(np.pi * np.minimum(1, t / 1.1)) ** 2
K.update({'knock': lambda: knock(.34), 'latch': lambda: latch(.20), 'ding': lambda: ding(.13), 'rustle': lambda: rustle(.05)})
