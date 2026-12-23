# 本章音效：lit 图标亮起（两声上行的玻璃音），swipe 划走，thud 把手机扣在木桌上，lockin 校准到位，roar 门外的轰鸣，puffout 熄灭
def lit(g):
    t = tm(1.8); return g * sum(np.where(t > o, a * np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * d) * np.minimum(1, np.maximum(t - o, 0) / .004), 0) for f, o, a, d in ((784, 0, 1, 5), (1568, 0, .3, 8), (1174.7, .11, 1, 3.4), (2349.3, .11, .28, 6)))
def swipe(g):
    t = tm(.32); x = rng.standard_normal(len(t)); x = np.convolve(x, np.ones(12) / 12, 'same'); return g * x * np.sin(np.pi * t / .32) ** 2 * (1 + .6 * t / .32)
def thud(g):
    t = tm(.3); x = np.convolve(rng.standard_normal(len(t)), np.ones(30) / 30, 'same'); return g * (np.sin(2 * np.pi * (128 * t - 60 * t * t)) * np.exp(-t * 30) + x * np.exp(-t * 70) * 1.2)
def lockin(g):
    t = tm(1.6); return g * (sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 140), 0) for o, f in ((0, 1900), (.07, 1300))) * .8 + sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((587.3, .5, 3), (880, .35, 3.6))) * np.minimum(1, t / .01))
def roar(d, g):                               # 门外的轰鸣：低频噪声，慢起慢落
    n = int(d * SR); t = np.arange(n) / SR; F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + 35)) / (1 + (f / 130) ** 2), n); x /= np.abs(x).max()
    return g * x * (.75 + .25 * np.sin(2 * np.pi * t / 1.3)) * np.minimum(1, t / 1.2) * np.clip((d - t) / 2.4, 0, 1)
def puffout(g): t = tm(.7); return g * np.sin(2 * np.pi * (620 * t - 330 * t * t)) * np.exp(-t * 6) * np.minimum(1, t / .01)
K.update({'lit': lambda: lit(.085), 'swipe': lambda: swipe(.34), 'thud': lambda: thud(.34), 'lockin': lambda: lockin(.12), 'roar': lambda: roar(5.2, .30), 'puffout': lambda: puffout(.05)})
