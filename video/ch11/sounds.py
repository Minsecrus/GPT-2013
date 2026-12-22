# 本章音效：lub 一次心跳（两下低沉的搏动），pour 内存倾泻（细碎的数字噪声），音量都压在人声下面
def lub(g):
    t = tm(.55); b = lambda o, f, d: np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * d) * np.minimum(1, np.maximum(t - o, 0) / .006), 0)
    return g * (b(0, 62, 17) + .65 * b(.15, 78, 22))
def pour(g):
    t = tm(1.7); x = rng.standard_normal(len(t)); x = x - np.convolve(x, np.ones(5) / 5, 'same'); n = len(t) // 260 + 1
    grain = np.repeat(rng.random(n) ** 3, 260)[:len(t)] * np.tile(np.exp(-np.arange(260) / 60), n)[:len(t)]
    return g * x * grain * np.minimum(1, t / .04) * np.exp(-t * 1.5)
K['lub'] = lambda: lub(.17); K['pour'] = lambda: pour(.16)
