# 第五章自己的音效：石英钟走一格、一张票被抢走、一屋子人的欢呼
def tock(g): t = tm(.12); return g * (np.sin(2 * np.pi * 1240 * t) * np.exp(-t * 95) * .7 + np.sin(2 * np.pi * 2680 * t) * np.exp(-t * 150) * .4 + rng.standard_normal(len(t)) * np.exp(-t * 700) * .5)
def flick(g): t = tm(.03); return g * rng.standard_normal(len(t)) * np.exp(-t * 420) * np.sin(2 * np.pi * (2600 + 900 * rng.random()) * t)
def cheer(g):                                 # 远一点的人声：几条共振峰上的噪声，起得快、落得慢
    n = int(3.6 * SR); t = np.arange(n) / SR; F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    x = np.fft.irfft(F * sum(a * np.exp(-((f - c) / w) ** 2) for c, w, a in ((620, 190, 1), (1150, 260, .7), (2500, 420, .22))), n); x /= np.abs(x).max()
    return g * x * (.7 + .3 * np.sin(2 * np.pi * 3.1 * t + 1.2 * np.sin(2 * np.pi * .8 * t))) * np.minimum(1, t / .22) * np.minimum(1, (3.6 - t) / 2.2)
K.update({'tock': lambda: tock(.10), 'flick': lambda: flick(.05), 'cheer': lambda: cheer(.11)})
