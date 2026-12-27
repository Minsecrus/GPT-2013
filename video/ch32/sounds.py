# 本章音效：train 列车驶过，horn 高铁轻鸣，paper 翻纸，thud 落地，breeze 暖风，rain 细雨，street 车流，cheer 欢呼，clap 掌声，launch 火箭，servo 机械臂，clack 卡扣，zap 电光
# coin 金币，pat 轻拍，riser 上扬，pop 气球破，hiss 嗤，confetti 彩纸炮，ghost 冷色的未来，collapse 坍塌，card 名片，slam 落板，lock 上锁，lid 杯盖，stick 贴牌，door 推门，hum 三相电
# stamp 盖章，lake 湖水，pen 签字，zip 拉链，glass 碰瓶，msg 消息，glint 冷光一闪
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _hits(d, os, f):                          # 在若干时刻放同一个短声
    n = int(d * SR); x = np.zeros(n + SR)
    for o, g in os: y = f() * g; i = int(o * SR); x[i:i + len(y)] += y
    return x[:n]
def train(g, d=4.6):
    t = tm(d); x = _nz(d, 60, 900)[:len(t)] * (.7 + .3 * np.sin(2 * np.pi * 1.1 * t)); c = sum(np.where(t > o, np.exp(-np.maximum(t - o, 0) * 38) * np.sin(2 * np.pi * 150 * (t - o)), 0) for k in np.arange(.5, d - .6, 1.0) for o in (k, k + .16)); return g * (x * .55 + c * .5) * _env(t, d, 1.3, 1.6)
def horn(g, d=2.2):
    t = tm(d); v = 1 + .004 * np.sin(2 * np.pi * 5 * t); return g * sum(a * np.sin(2 * np.pi * f * v * t) for f, a in ((370, .5), (466, .4), (740, .16), (932, .1))) * _env(t, d, .18, 1.1)
def paper(g, d=.5):
    t = tm(d); return g * _nz(d, 900, 6500)[:len(t)] * (np.sin(np.pi * t / d) ** 2) * (.6 + .4 * np.sign(np.sin(2 * np.pi * 19 * t)))
def thud(g):
    t = tm(.4); return g * (np.sin(2 * np.pi * (96 * t - 60 * t * t)) * np.exp(-t * 17) + _nz(.4, 150, 1400)[:len(t)] * np.exp(-t * 60) * .5)
def breeze(g, d=3.0):
    t = tm(d); return g * _nz(d, 180, 1300)[:len(t)] * np.sin(np.pi * t / d) ** 2 * (.75 + .25 * np.sin(2 * np.pi * .9 * t))
def rain(g, d=3.4):
    t = tm(d); return g * (_nz(d, 1800, 8000)[:len(t)] * .5 + _hits(d, [(o, a) for o, a in zip(rng.uniform(0, d - .1, 46), rng.uniform(.2, 1, 46))], lambda: (lambda u: np.sin(2 * np.pi * rng.uniform(1300, 2900) * u) * np.exp(-u * 90))(np.arange(int(.06 * SR)) / SR))[:len(t)] * .5) * _env(t, d, .7, 1.0)
def street(g, d=3.0):
    t = tm(d); return g * (_nz(d, 70, 700)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * .7 * t)) + .16 * np.where((t > .9) & (t < 1.12), np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 554 * t), 0)) * _env(t, d, .4, .9)
def cheer(g, d=3.4):
    t = tm(d); return g * _nz(d, 350, 2600)[:len(t)] * (.7 + .3 * np.sin(2 * np.pi * 3.1 * t + np.sin(t * 7))) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.3
def clap(g, d=2.2):
    os = [(o, a) for o, a in zip(np.sort(rng.uniform(0, d - .15, 120)), rng.uniform(.25, 1, 120))]; x = _hits(d, os, lambda: (lambda u: rng.standard_normal(len(u)) * np.exp(-u * 160))(np.arange(int(.03 * SR)) / SR)); F = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); x = np.fft.irfft(F * ((f > 700) & (f < 3800)), len(x)); t = np.arange(len(x)) / SR; return g * x / np.abs(x).max() * _env(t, d, .15, .9)
def launch(g, d=3.3):
    t = tm(d); return g * _nz(d, 40, 480)[:len(t)] * np.minimum(1, t / .5) * np.exp(-np.maximum(t - 1.4, 0) * 1.6) * (.8 + .2 * np.sin(2 * np.pi * 23 * t))
def servo(g, d=.7):
    t = tm(d); f = 420 + 260 * np.sin(np.pi * t / d); return g * np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * .3 * np.sin(np.pi * t / d) ** .7
def clack(g):
    t = tm(.16); return g * (np.sin(2 * np.pi * 760 * t) * np.exp(-t * 60) + _nz(.16, 900, 5000)[:len(t)] * np.exp(-t * 130) * .7)
def zap(g):
    t = tm(.35); return g * _nz(.35, 1200, 8000)[:len(t)] * np.exp(-t * 14) * (np.sin(2 * np.pi * 47 * t) > -.2)
def coin(g):
    t = tm(.4); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((2093, .5, 14), (3136, .35, 18), (4699, .2, 24)))
def pat(g):
    t = tm(.22); return g * (np.sin(2 * np.pi * (170 * t - 120 * t * t)) * np.exp(-t * 32) + _nz(.22, 300, 2200)[:len(t)] * np.exp(-t * 75) * .5)
def riser(g, d=1.3):
    t = tm(d); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 9), 0) for o, f in ((0, 523), (.22, 659), (.44, 784), (.66, 1047)))
def pop(g):
    t = tm(.2); return g * _nz(.2, 300, 5000)[:len(t)] * np.exp(-t * 45)
def hiss(g):                                  # 「嗤」：气阀一开一合
    t = tm(.3); return g * (_nz(.3, 2500, 9000)[:len(t)] * np.minimum(1, t / .004) * np.exp(-t * 14) + np.sin(2 * np.pi * 420 * t) * np.exp(-t * 130) * .5)
def confetti(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (120 * t - 90 * t * t)) * np.exp(-t * 20) + _nz(.5, 1500, 8000)[:len(t)] * np.exp(-t * 11) * .5)
def ghost(g, d=5.6):
    t = tm(d); return g * sum(a * np.sin(2 * np.pi * f * t + 1.4 * np.sin(2 * np.pi * r * t)) for f, a, r in ((174.6, .5, .21), (207.7, .4, .17), (261.6, .22, .3))) * _env(t, d, 1.2, 1.8)
def collapse(g, d=1.7):
    os = [(o, a) for o, a in zip(np.sort(rng.beta(1.6, 2.6, 26) * (d - .3)), rng.uniform(.3, 1, 26))]; return g * _hits(d, os, lambda: (lambda u, f: np.sin(2 * np.pi * f * u) * np.exp(-u * 26) + rng.standard_normal(len(u)) * np.exp(-u * 70) * .4)(np.arange(int(.2 * SR)) / SR, rng.uniform(300, 1500)))
def card(g):
    t = tm(.12); return g * _nz(.12, 1500, 6000)[:len(t)] * np.sin(np.pi * t / .12) ** 2
def slam(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (74 * t - 30 * t * t)) * np.exp(-t * 11) + _nz(.5, 200, 1500)[:len(t)] * np.exp(-t * 60) * .4)
def lock(g):
    t = tm(.4); return g * sum(np.where(t > o, (np.sin(2 * np.pi * f * (t - o)) * .6 + np.sin(2 * np.pi * f * 2.3 * (t - o)) * .3) * np.exp(-np.maximum(t - o, 0) * 60), 0) for o, f in ((0, 1500), (.12, 900)))
def lid(g):                                   # 瓷盖落在杯口
    t = tm(.5); return g * sum(np.where(t > o, k * sum(np.sin(2 * np.pi * f * (t - o)) * a for f, a in ((1870, .5), (3120, .35), (4650, .2))) * np.exp(-np.maximum(t - o, 0) * 26), 0) for o, k in ((0, 1), (.09, .45), (.16, .2)))
def stick(g):
    t = tm(.26); return g * (_nz(.26, 800, 4500)[:len(t)] * np.exp(-t * 24) * .6 + np.sin(2 * np.pi * 130 * t) * np.exp(-t * 34))
def door(g):
    t = tm(.9); return g * (_nz(.9, 250, 900)[:len(t)] * np.sin(np.pi * np.clip(t / .8, 0, 1)) ** 2 * .5 + np.where(t > .02, np.sin(2 * np.pi * 900 * t) * np.exp(-t * 60), 0) * .6)
def hum(g, d=2.0):
    t = tm(d); return g * (np.sin(2 * np.pi * 50 * t) * .5 + np.sin(2 * np.pi * 100 * t) * .6 + np.sin(2 * np.pi * 200 * t) * .25) * _env(t, d, .25, .7)
def stamp(g):
    t = tm(.42); return g * (np.sin(2 * np.pi * (128 * t - 80 * t * t)) * np.exp(-t * 17) + _nz(.42, 180, 1700)[:len(t)] * np.exp(-t * 62) * .8)
def lake(g, d=4.2):
    t = tm(d); return g * _nz(d, 160, 900)[:len(t)] * (.5 + .5 * np.sin(2 * np.pi * .55 * t) ** 2) * _env(t, d, 1.0, 1.6)
def pen(g, d=.6):
    t = tm(d); return g * _nz(d, 2200, 7000)[:len(t)] * (np.abs(np.sin(2 * np.pi * 5.5 * t)) ** 1.5) * _env(t, d, .05, .15)
def zipp(g, d=.7):
    t = tm(d); f = 60 + 90 * t / d; return g * _nz(d, 1500, 6500)[:len(t)] * (np.sin(2 * np.pi * np.cumsum(f) / SR) > 0) * _env(t, d, .05, .1)
def glass(g):
    t = tm(.6); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((2480, .5, 9), (3910, .35, 13), (5870, .2, 18)))
def msg(g):
    t = tm(.22); return g * (np.sin(2 * np.pi * 988 * t) * np.exp(-t * 26) + np.where(t > .07, np.sin(2 * np.pi * 1319 * (t - .07)) * np.exp(-np.maximum(t - .07, 0) * 26), 0) * .8)
def glint(g):
    t = tm(1.8); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((1047, .4, 2.4), (1568, .3, 3), (2093, .2, 4))) * np.minimum(1, t / .05)
K.update({'train': lambda: train(.07), 'horn': lambda: horn(.045), 'paper': lambda: paper(.05), 'thud': lambda: thud(.16), 'breeze': lambda: breeze(.055), 'rain': lambda: rain(.045), 'street': lambda: street(.05), 'cheer': lambda: cheer(.05), 'clap': lambda: clap(.07), 'launch': lambda: launch(.11), 'servo': lambda: servo(.05), 'clack': lambda: clack(.11), 'zap': lambda: zap(.05),
          'coin': lambda: coin(.045), 'pat': lambda: pat(.14), 'riser': lambda: riser(.045), 'pop': lambda: pop(.12), 'hiss': lambda: hiss(.15), 'confetti': lambda: confetti(.09), 'ghost': lambda: ghost(.045), 'collapse': lambda: collapse(.06), 'card': lambda: card(.08), 'slam': lambda: slam(.17), 'lock': lambda: lock(.11), 'lid': lambda: lid(.075), 'stick': lambda: stick(.14), 'door': lambda: door(.09),
          'hum': lambda: hum(.05), 'stamp': lambda: stamp(.2), 'lake': lambda: lake(.045), 'pen': lambda: pen(.05), 'zip': lambda: zipp(.05), 'glass': lambda: glass(.05), 'msg': lambda: msg(.05), 'glint': lambda: glint(.05)})
