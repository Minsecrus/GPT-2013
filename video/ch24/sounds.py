# 本章音效：nd0–4 图上长出一个节点（五声音阶），thud24 重物落下，swish24 甩过去，lock24 画死，cap24 拔笔帽，zap24 电门，stamp24 盖章，rew24 倒带，flame24 火苗，bloom24 名字亮起
# air24 空调吐气，soft24 轻敲键，tun24 隧道亮一瞬，dawn24 极轻的和弦，pen24 签字，split24 一分为二，cloth24 红绸落下，clap24 掌声，gale24 涌来，crowd24 压低的人声，crisp24 掰开红薯，boil24 汤滚
def band24(n, lo, hi):
    F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f > lo) / (1 + (f / hi) ** 6), n); return x / np.abs(x).max()
def node24(f, g):
    t = tm(.9); return g * (np.sin(2 * np.pi * f * t) + .35 * np.sin(2 * np.pi * 2.01 * f * t) * np.exp(-t * 6) + .12 * np.sin(2 * np.pi * 3.98 * f * t) * np.exp(-t * 14)) * np.exp(-t * 6.5) * np.minimum(1, t / .004)
def thud24(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (92 * t - 40 * t * t)) * np.exp(-t * 15) + band24(len(t), 60, 900) * np.exp(-t * 40) * .8)
def swish24(g):
    t = tm(.42); return g * band24(len(t), 500, 3800) * np.sin(np.pi * np.minimum(1, t / .42)) ** 2
def lock24(g):
    t = tm(.5); return g * sum(np.where(t > o, (np.sin(2 * np.pi * f * (t - o)) + .5 * band24(len(t), 900, 6000)) * np.exp(-np.maximum(t - o, 0) * d), 0) for f, o, d in ((420, 0, 60), (210, .09, 34)))
def cap24(g):
    t = tm(.12); return g * (np.sin(2 * np.pi * 760 * t) * np.exp(-t * 90) + band24(len(t), 1200, 7000) * np.exp(-t * 160) * .7)
def zap24(g):
    t = tm(.4); return g * band24(len(t), 700, 9000) * (rng.random(len(t) // 300 + 1) > .45).astype(float).repeat(300)[:len(t)] * np.exp(-t * 9)
def stamp24(g):
    t = tm(.7); return g * (np.sin(2 * np.pi * (70 * t - 16 * t * t)) * np.exp(-t * 11) + band24(len(t), 80, 1500) * np.exp(-t * 55))
def rew24(g):
    t = tm(1.1); f = 500 + 900 * t / 1.1; return g * np.tanh(1.6 * np.sin(2 * np.pi * np.cumsum(f * (1 + .05 * np.sin(2 * np.pi * 17 * t))) / SR)) * np.sin(np.pi * t / 1.1) ** 1.2
def flame24(g):
    t = tm(1.4); return g * band24(len(t), 40, 700) * (.6 + .4 * np.sin(2 * np.pi * 9 * t + 3 * np.sin(2 * np.pi * 2.3 * t))) * np.minimum(1, t / .15) * np.clip((1.4 - t) / .9, 0, 1)
def chord24(fs, d, a, g):
    n = int(d * SR); t = np.arange(n) / SR; return g * np.minimum(1, t / a) ** 1.4 * np.clip((d - t) / (d * .55), 0, 1) ** 1.3 * sum(np.sin(2 * np.pi * f * t + i) * (1 + .1 * np.sin(2 * np.pi * (.17 + .05 * i) * t)) / (1 + .5 * i) for i, f in enumerate(fs))
def air24(g):
    n = int(5.5 * SR); t = np.arange(n) / SR; return g * band24(n, 60, 520) * (.5 + .5 * np.sin(1.5 * t)) * np.minimum(1, t / 1.2) * np.clip((5.5 - t) / 1.6, 0, 1)
def tun24(g):
    t = tm(1.8); return g * sum(np.sin(2 * np.pi * f * t * (1 + .004 * t)) * np.exp(-((t - .45) / .32) ** 2) * a for f, a in ((523.3, .5), (784, .35), (1174.7, .22), (1568, .12)))
def pen24(g):
    t = tm(1.0); return g * band24(len(t), 1500, 5200) * np.abs(np.sin(2 * np.pi * 4.6 * t)) ** 1.5 * np.sin(np.pi * t / 1.0) ** .6
def split24(g):
    t = tm(1.1); return g * (np.sin(2 * np.pi * np.cumsum(330 + 110 * t) / SR) + np.sin(2 * np.pi * np.cumsum(330 - 82 * np.minimum(t, 1)) / SR)) * np.sin(np.pi * t / 1.1) ** 2
def cloth24(g):
    t = tm(.9); return g * band24(len(t), 200, 2600) * np.minimum(1, t / .08) * np.exp(-t * 4.2)
def clap24(g, d=4.2):
    n = int(d * SR); x = np.zeros(n + SR // 5); t = tm(.05)
    for _ in range(520): o = int(rng.random() * n); x[o:o + len(t)] += band24(len(t), 700, 4200) * np.exp(-t * 130) * (.3 + .7 * rng.random())
    s = np.arange(n) / SR; return g * x[:n] * np.minimum(1, s / .5) * np.clip((d - s) / 1.6, 0, 1)
def gale24(g):
    t = tm(2.6); return g * band24(len(t), 120, 1600) * np.minimum(1, t / .9) * np.clip((2.6 - t) / 1.2, 0, 1) * (.7 + .3 * np.sin(2 * np.pi * 6 * t))
def crowd24(g):
    n = int(2.6 * SR); t = np.arange(n) / SR; x = sum(band24(n, 180 + 90 * i, 520 + 160 * i) * (.5 + .5 * np.sin(2 * np.pi * (2.1 + .7 * i) * t + i * 2)) for i in range(4)); return g * x * np.minimum(1, t / .35) * np.clip((2.6 - t) / 1.3, 0, 1)
def crisp24(g):
    t = tm(.45); return g * band24(len(t), 500, 5000) * (rng.random(len(t) // 160 + 1) > .55).astype(float).repeat(160)[:len(t)] * np.sin(np.pi * t / .45)
def boil24(g):
    n = int(4.4 * SR); x = np.zeros(n + SR); s = np.arange(n) / SR
    for _ in range(150): o = int(rng.random() * n); q = tm(.07); f = 260 + 420 * rng.random(); x[o:o + len(q)] += np.sin(2 * np.pi * (f * q + 900 * q * q)) * np.exp(-q * 60) * (.3 + .7 * rng.random())
    return g * (x[:n] + .25 * band24(n, 100, 700)) * np.minimum(1, s / .6) * np.clip((4.4 - s) / 1.4, 0, 1)
K.update({f'nd{i}': (lambda f: lambda: node24(f, .06))(f) for i, f in enumerate((392.0, 440.0, 523.3, 587.3, 659.3))})
K.update({'thud24': lambda: thud24(.30), 'knock': lambda: thud24(.22), 'swish24': lambda: swish24(.07), 'lock24': lambda: lock24(.14), 'cap24': lambda: cap24(.18), 'zap24': lambda: zap24(.10), 'stamp24': lambda: stamp24(.26), 'rew24': lambda: rew24(.022), 'flame24': lambda: flame24(.12), 'bloom24': lambda: chord24((130.8, 196, 261.6, 392, 587.3), 4.5, .5, .055),
          'air24': lambda: air24(.045), 'soft24': lambda: key(.09), 'tun24': lambda: tun24(.05), 'dawn24': lambda: chord24((98, 146.8, 246.9, 293.7), 6.5, 2.2, .035), 'pen24': lambda: pen24(.05), 'split24': lambda: split24(.045), 'cloth24': lambda: cloth24(.13), 'clap24': lambda: clap24(.10), 'gale24': lambda: gale24(.08), 'crowd24': lambda: crowd24(.05), 'crisp24': lambda: crisp24(.10), 'boil24': lambda: boil24(.06)})
