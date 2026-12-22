# 第八章自己的音效：官网点亮时的一声长和弦、几个人同时吸气、滚轮的轻响
def bloom(g):
    t = tm(13); e = np.minimum(1, t / 2.6) * np.minimum(1, (13 - t) / 6)
    return g * e * sum(a * np.sin(2 * np.pi * f * t + .6 * np.sin(2 * np.pi * .19 * t + i)) for i, (f, a) in enumerate(((110, .5), (164.8, .42), (220, .36), (277.2, .22), (329.6, .2), (493.9, .08), (659.3, .05))))
def gasp(g):
    t = tm(.62); x = rng.standard_normal(len(t)); x = np.convolve(x, np.ones(5) / 5, 'same') - np.convolve(x, np.ones(40) / 40, 'same')
    return g * x * np.sin(np.pi * np.clip(t / .62, 0, 1) ** .7) ** 2
def notch(g): t = tm(.03); return g * (rng.standard_normal(len(t)) * .5 + np.sin(2 * np.pi * 900 * t)) * np.exp(-t * 260)
K.update({'bloom': lambda: bloom(.055), 'gasp': lambda: gasp(.10), 'notch': lambda: notch(.10)})
