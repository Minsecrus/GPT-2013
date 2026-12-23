# 本章音效：落叶、门锁、一小段木吉他（自己写的分解和弦，不取自任何歌曲）
def rustle(g):
    t = tm(1.1); x = rng.standard_normal(len(t)); x = x - np.convolve(x, np.ones(10) / 10, 'same')
    return g * x * np.repeat(rng.random(len(t) // 700 + 1), 700)[:len(t)] * np.sin(np.pi * np.minimum(1, t / 1.1)) ** 2
def latch(g):
    t = tm(.4); x = rng.standard_normal(len(t)); r = np.zeros(len(t))
    for o, a, f in ((0, 1, 2100), (.075, .75, 1350)):
        s = np.maximum(t - o, 0); r += np.where(t > o, a * (x * np.exp(-s * 420) * .5 + np.sin(2 * np.pi * f * s) * np.exp(-s * 130) * .5 + np.sin(2 * np.pi * 210 * s) * np.exp(-s * 48) * .7), 0)
    return g * r
def gtr(g):
    r = np.zeros(int(SR * 7.5))
    for i, f in enumerate((130.8, 196, 261.6, 329.6, 392, 329.6, 261.6, 196, 110, 164.8, 220, 261.6, 329.6, 261.6)):
        n = int(SR * 3); p = int(SR / f); b = rng.standard_normal(p); b = (b + np.roll(b, 1) + np.roll(b, 2)) / 3; y = np.zeros(n)
        for k in range(0, n, p): y[k:k + p] = b[:len(y[k:k + p])]; b = .497 * (b + np.roll(b, 1))
        a = int(i * .3 * SR); r[a:a + n] += y[:len(r) - a] * (.8 if i % 8 else 1)
    return g * r
K.update({'rustle': lambda: rustle(.05), 'latch': lambda: latch(.20), 'gtr': lambda: gtr(.10)})
