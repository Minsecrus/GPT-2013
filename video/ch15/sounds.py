# 本章音效：snap 六十八个点一齐贴住，swipe 手指划过屏幕，thud 纸杯落桌，road 四环路的车流，plug 数据线插到位
def snap(g):
    t = tm(1.1); return g * (np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 120) * .5 + sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((659.3, .5, 4.2), (987.8, .35, 5), (1975.5, .12, 9))) * np.minimum(1, t / .006))
def swipe(g):
    t = tm(.32); x = np.convolve(rng.standard_normal(len(t)), np.ones(12) / 12, 'same'); return g * x * np.sin(np.pi * t / .32) ** 2 * (1 + .6 * t / .32)
def thud(g):
    t = tm(.3); x = np.convolve(rng.standard_normal(len(t)), np.ones(30) / 30, 'same'); return g * (np.sin(2 * np.pi * (128 * t - 60 * t * t)) * np.exp(-t * 30) + x * np.exp(-t * 70) * 1.2)
def road(g, d=7.0):
    n = int(d * SR); t = np.arange(n) / SR; F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + 60)) / (1 + (f / 260) ** 2), n); x /= np.abs(x).max()
    return g * x * (.6 + .4 * np.sin(2 * np.pi * t / 3.1) ** 2) * np.minimum(1, t / 1.5) * np.clip((d - t) / 2, 0, 1)
def plug(g):
    t = tm(.2); x = rng.standard_normal(len(t)); return g * sum(np.where(t > o, (x * .5 + np.sin(2 * np.pi * f * t)) * np.exp(-np.maximum(t - o, 0) * 170), 0) for o, f in ((0, 1500), (.06, 900)))
K.update({'snap': lambda: snap(.11), 'swipe': lambda: swipe(.34), 'thud': lambda: thud(.34), 'road': lambda: road(.16), 'plug': lambda: plug(.16)})
