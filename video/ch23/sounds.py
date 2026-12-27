# 本章音效：keyin 钥匙插进锁孔，latch 锁舌弹开，door 门轴，keys 两把钥匙碰响，stamp 盖章，stampM 冲床落锤，air 电磁气吹，cloth 幕布，slap 拍脑门，coin 硬币，pen 笔尖，lid 合盖，
# ring 来电，ding 到账「叮咚」，heavy 秤砣落地，dog 一声狗叫，boot 上电，crunchA 啃苹果，tickW 机械表，hum 机箱低鸣，rain 雨，sea 潮声，frost 冰晶，bloom 柔和亮起
def nz(n, a, b): F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f > a) * (f < b), n); return x / (np.abs(x).max() + 1e-9)
def tone(d, L): t = tm(d); return sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * k) for f, a, k in L) * np.minimum(1, t / .003)
def keyin(g):
    t = tm(.5); x = nz(len(t), 1500, 9000); return g * sum(x * np.exp(-np.maximum(t - o, 0) * 160) * (t > o) for o in (0, .07, .13, .2, .3)) * .8
def latch(g):
    t = tm(.4); x = nz(len(t), 300, 5000); return g * ((x + np.sin(2 * np.pi * 420 * t)) * np.exp(-t * 60) + np.where(t > .09, (x + np.sin(2 * np.pi * 260 * t)) * np.exp(-np.maximum(t - .09, 0) * 40), 0))
def door(g):
    t = tm(1.5); f = 170 + 60 * np.sin(2 * np.pi * .7 * t); return g * np.sin(2 * np.pi * np.cumsum(f) / SR) * (.5 + .5 * np.sign(np.sin(2 * np.pi * 23 * t))) * np.sin(np.pi * t / 1.5) ** 2 * .35 + g * nz(len(t), 80, 500) * np.sin(np.pi * t / 1.5) ** 2 * .3
def keysS(g):
    t = tm(.7); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 18), 0) for f, o in ((3900, 0), (5200, .05), (4400, .13), (6100, .19), (4900, .3))) * .3
def stamp(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * (130 * t - 90 * t * t)) * np.exp(-t * 28) + nz(len(t), 100, 1800) * np.exp(-t * 60) * .6)
def stampM(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (74 * t - 30 * t * t)) * np.exp(-t * 12) + nz(len(t), 200, 4000) * np.exp(-t * 40) * .7)
def air(g):
    t = tm(.26); return g * nz(len(t), 2600, 12000) * np.minimum(1, t / .004) * np.exp(-t * 17)
def cloth(g):
    t = tm(1.0); return g * nz(len(t), 300, 2600) * np.sin(np.pi * t) ** 1.5 * (.7 + .3 * np.sin(2 * np.pi * 9 * t))
def slap(g):
    t = tm(.16); return g * nz(len(t), 500, 4500) * np.exp(-t * 60)
def coin(g): return g * tone(.9, [(2093, .5, 7), (3136, .35, 9), (5274, .2, 14)])
def pen(g):
    t = tm(.42); return g * nz(len(t), 2200, 7500) * np.abs(np.sin(2 * np.pi * 6.5 * t)) ** 2 * np.clip((.42 - t) / .1, 0, 1)
def lid(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * 150 * t) * np.exp(-t * 34) + nz(len(t), 200, 2500) * np.exp(-t * 80) * .7)
def ringT(g):
    t = tm(1.5); return g * (np.sin(2 * np.pi * 880 * t) + np.sin(2 * np.pi * 1108 * t)) * .5 * (np.sin(2 * np.pi * 10 * t) > 0) * ((t < .55) | ((t > .8) & (t < 1.35)))
def ding(g):
    t = tm(1.6); return g * (tone(1.6, [(1318.5, .5, 4), (2637, .16, 7)]) + np.where(t > .2, np.sin(2 * np.pi * 1046.5 * (t - .2)) * np.exp(-np.maximum(t - .2, 0) * 3.6) * .5, 0))
def heavy(g):
    t = tm(.8); return g * (np.sin(2 * np.pi * (62 * t - 16 * t * t)) * np.exp(-t * 8) + nz(len(t), 60, 700) * np.exp(-t * 26) * .6)
def dog(g):
    t = tm(.2); f = 520 - 900 * t; return g * np.tanh(3 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * np.sin(np.pi * t / .2) ** .7 * .6
def boot(g):
    t = tm(.7); return g * np.sin(2 * np.pi * (330 * t + 260 * t * t)) * np.sin(np.pi * t / .7) ** 2
def crunchA(g):
    t = tm(.34); return g * nz(len(t), 900, 7000) * (rng.random(len(t) // 260 + 1) > .45).astype(float).repeat(260)[:len(t)] * np.exp(-t * 9)
def tickW(g):
    t = tm(.06); return g * nz(len(t), 3000, 9000) * np.exp(-t * 180)
def hum(g):
    t = tm(4.5); return g * (np.sin(2 * np.pi * 100 * t) * .6 + np.sin(2 * np.pi * 150 * t) * .25 + nz(len(t), 150, 900) * .25) * np.minimum(1, t / .8) * np.clip((4.5 - t) / 1.2, 0, 1)
def rain(g, d=8.0):
    n = int(d * SR); t = np.arange(n) / SR; x = nz(n, 900, 9000) * .8 + nz(n, 2500, 12000) * (rng.random(n // 90 + 1) > .86).astype(float).repeat(90)[:n]; return g * x * np.minimum(1, t / 1.2) * np.clip((d - t) / 1.6, 0, 1)
def sea(g, d=14.0):
    n = int(d * SR); t = np.arange(n) / SR; return g * nz(n, 60, 1400) * (.35 + .65 * np.sin(np.pi * t / 5.2) ** 2) * np.minimum(1, t / 2) * np.clip((d - t) / 2.5, 0, 1)
def frost(g):
    t = tm(1.0); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) * (t > o) for f, a, d, o in ((3136, .5, 11, 0), (4186, .35, 14, .03), (5274, .22, 18, .07), (2637, .3, 9, .05)))
def bloom(g, d=4.5):
    n = int(d * SR); t = np.arange(n) / SR; e = np.minimum(1, t / 1.2) ** 1.6 * np.clip((d - t) / 2.4, 0, 1); return g * e * sum(a * np.sin(2 * np.pi * f * t + p) * (1 + .12 * np.sin(2 * np.pi * r * t)) for f, a, r, p in ((110, .5, .21, 0), (164.8, .4, .17, 1), (220, .3, .13, 2), (329.6, .22, .24, .5), (493.9, .1, .3, 1.4)))
def thud(g):
    t = tm(.35); return g * (np.sin(2 * np.pi * (110 * t - 50 * t * t)) * np.exp(-t * 24) + nz(len(t), 100, 1200) * np.exp(-t * 55) * .5)
K.update({'keyin': lambda: keyin(.13), 'latch': lambda: latch(.2), 'door': lambda: door(.1), 'keys': lambda: keysS(.13), 'stamp': lambda: stamp(.34), 'stampM': lambda: stampM(.26), 'air': lambda: air(.16), 'cloth': lambda: cloth(.07), 'slap': lambda: slap(.2), 'coin': lambda: coin(.09), 'pen': lambda: pen(.07), 'lid': lambda: lid(.24), 'ring': lambda: ringT(.05), 'ding': lambda: ding(.12), 'heavy': lambda: heavy(.3), 'dog': lambda: dog(.09), 'boot': lambda: boot(.05), 'crunchA': lambda: crunchA(.2), 'tickW': lambda: tickW(.16), 'hum': lambda: hum(.05), 'rain7': lambda: rain(.045, 7), 'rain9': lambda: rain(.045, 9), 'rain42': lambda: rain(.045, 42), 'sea': lambda: sea(.1, 14), 'frost': lambda: frost(.055), 'bloom': lambda: bloom(.12), 'thud': lambda: thud(.34)})
