# 本章音效。带时长的写成「名字:秒数」（scene4.js 末尾统一改名），这里先读一遍 events.json，把用到的都登记进 K
# cicada 蝉鸣，thunder 闷雷，rain 雨，dripm 檐水，cricket 夜虫，pumpq 试验舱的水泵，sizzle 炭火，boil 沸腾；dawn 斜阳进来；puff 气吹阀那一声「嗤」
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _hits(t, L): return sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, f, k, a in L)
def _fit(x, n): return x[:n] if len(x) >= n else np.pad(x, (0, n - len(x)))
# ---- 天气和环境 ----
def cicada(g, d=4.0):                         # 两只蝉，一高一低，音量一涨一落
    t = tm(d); return g * (np.sin(2 * np.pi * 4350 * t) * (.5 + .5 * np.sin(2 * np.pi * 118 * t)) * (.55 + .45 * np.sin(2 * np.pi * .37 * t)) + .6 * np.sin(2 * np.pi * 5120 * t) * (.5 + .5 * np.sin(2 * np.pi * 96 * t)) * (.5 + .5 * np.sin(2 * np.pi * .29 * t + 2))) * _env(t, d, min(1.0, d / 3), min(1.6, d / 3))
def thunder(g, d=4.2):
    t = tm(d); return g * (_fit(_nz(d, 24, 170), len(t)) * (np.exp(-t * 1.0) + .55 * np.exp(-((t - .9) / .45) ** 2) + .35 * np.exp(-((t - 1.9) / .6) ** 2)) + _fit(_nz(d, 150, 900), len(t)) * np.exp(-t * 7) * .3) * _env(t, d, .05, 1.3)
def rain(g, d=7.0):
    t = tm(d); return g * _fit(_nz(d, 600, 6500), len(t)) * (.85 + .15 * np.sin(2 * np.pi * .23 * t)) * _env(t, d, min(1.0, d / 4), min(2.6, d / 3))
def dripm(g, d=6.0):                          # 雨停以后檐上往下滴
    t = tm(d); return g * sum(np.where(t > o, np.sin(2 * np.pi * (f * (t - o) + 900 * (t - o) ** 2)) * np.exp(-np.maximum(t - o, 0) * 34), 0) * a for o, f, a in zip(np.cumsum(rng.uniform(.22, .8, 14)), rng.uniform(900, 1700, 14), np.linspace(1, .4, 14)))
def cricket(g, d=10.0):
    t = tm(d); return g * (np.sin(2 * np.pi * 3900 * t) * (np.sin(2 * np.pi * 27 * t) > .2) * ((t % 1.15) < .42) + .5 * np.sin(2 * np.pi * 3420 * t) * (np.sin(2 * np.pi * 23 * t) > .2) * (((t + .5) % 1.52) < .5)) * _env(t, d, 2.4, 3.2)
def pumpq(g, d=10.0):                         # 像呼吸一样起伏的水泵
    t = tm(d); return g * (np.sin(2 * np.pi * 73 * t) * .55 + np.sin(2 * np.pi * 146 * t) * .2 + _fit(_nz(d, 200, 900), len(t)) * .28) * (.8 + .2 * np.sin(2 * np.pi * .27 * t)) * _env(t, d, 1.6, .5)
def sizzle(g, d=2.8):
    t = tm(d); return g * _fit(_nz(d, 2600, 9000), len(t)) * (.35 + .65 * np.repeat(rng.random(len(t) // 1500 + 1), 1500)[:len(t)]) * _env(t, d, .2, .8)
def boil(g, d=1.9):
    t = tm(d); return g * sum(np.where((t > o) & (t < o + .09), np.sin(2 * np.pi * (f * (t - o) + 2600 * (t - o) ** 2)) * np.sin(np.pi * np.clip((t - o) / .09, 0, 1)), 0) for o, f in zip(np.sort(rng.uniform(0, d - .1, 24)), rng.uniform(260, 700, 24)))
def nib(g, d=1.5):                            # 钢笔尖划过纸
    t = tm(d); return g * _fit(_nz(d, 1800, 7200), len(t)) * (.25 + .75 * np.abs(np.sin(2 * np.pi * 2.9 * t))) * _env(t, d, .04, .12)
# ---- 门、车、机器 ----
def roll(g, d=1.5):
    t = tm(d); return g * _fit(_nz(d, 500, 3600), len(t)) * (.35 + .65 * (np.sin(2 * np.pi * 21 * t) > .2)) * _env(t, d, .1, .3)
def gate(g):
    t = tm(1.0); return g * (_fit(_nz(1.0, 120, 700), len(t)) * np.sin(np.pi * np.clip(t / .85, 0, 1)) ** 2 * .6 + _hits(t, [(0, 900, 60, .4), (.8, 85, 22, .8)]))
def car(g, d=2.4):
    t = tm(d); return g * (np.tanh(2 * np.sin(2 * np.pi * (58 * t + 6 * t * t))) * .5 + _fit(_nz(d, 60, 500), len(t)) * .6) * _env(t, d, .5, 1.1)
def stampM(g):                                # 冲压机砸一下
    t = tm(.6); return g * (np.sin(2 * np.pi * (92 * t - 50 * t * t)) * np.exp(-t * 11) + _fit(_nz(.6, 300, 3000), len(t)) * np.exp(-t * 42) * .6)
def puff(g):
    t = tm(.42); return g * _fit(_nz(.42, 1800, 9500), len(t)) * np.minimum(1, t / .006) * np.exp(-t * 11)
def press(g, d=.9):                           # 往里压：低音往下沉，最后抵住
    t = tm(d); return g * (np.sin(2 * np.pi * (170 * t - 62 * t * t)) * _env(t, d, .12, .2) * .6 + np.where(t > .7, np.sin(2 * np.pi * 88 * (t - .7)) * np.exp(-np.maximum(t - .7, 0) * 20), 0))
# ---- 桌面上的小声音 ----
def paper(g):
    t = tm(.5); return g * _fit(_nz(.5, 1400, 7000), len(t)) * np.sin(np.pi * t / .5) ** 2 * (.5 + .5 * np.repeat(rng.random(len(t) // 500 + 1), 500)[:len(t)])
def thud(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (78 * t - 30 * t * t)) * np.exp(-t * 13) + _fit(_nz(.5, 100, 900), len(t)) * np.exp(-t * 32) * .5)
def slap(g):
    t = tm(.3); return g * (_fit(_nz(.3, 500, 5200), len(t)) * np.exp(-t * 58) + np.sin(2 * np.pi * 150 * t) * np.exp(-t * 34) * .8)
def stamp(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * (140 * t - 90 * t * t)) * np.exp(-t * 24) + _fit(_nz(.3, 200, 1800), len(t)) * np.exp(-t * 70))
def capoff(g):                                # 笔帽旋开，轻轻一拔
    t = tm(.8); return g * (_fit(_nz(.8, 1500, 4200), len(t)) * (np.sin(2 * np.pi * 7 * t) > .3) * np.clip((.55 - t) * 8, 0, 1) * .4 + _hits(t, [(.62, 1500, 60, .7), (.62, 620, 45, .5)]))
def pen(g):
    t = tm(1.0); return g * _fit(_nz(1.0, 2200, 6800), len(t)) * (np.sin(2 * np.pi * 5.5 * t) > -.2) * _env(t, 1.0, .03, .15)
def coin(g):
    t = tm(.5); return g * _hits(t, [(0, 2093, 14, .5), (0, 3136, 18, .35), (.09, 2637, 14, .5), (.09, 3951, 20, .3)])
def bead(g):
    t = tm(.1); return g * _hits(t, [(0, 1750, 70, .7), (.03, 1430, 80, .5)])
def pop(g):
    t = tm(.16); return g * np.sin(2 * np.pi * (420 * t + 1900 * t * t)) * np.exp(-t * 26)
def push(g):                                  # 推上去：一声上行
    t = tm(.7); return g * np.sin(2 * np.pi * (330 * t + 260 * t * t)) * np.sin(np.pi * t / .7) ** 2
def clang(g):
    t = tm(.8); return g * (_hits(t, [(0, 740, 9, .5), (0, 1190, 11, .4), (0, 2310, 15, .25)]) + _fit(_nz(.8, 300, 3000), len(t)) * np.exp(-t * 70) * .4)
def ring(g, d=1.7):                           # 电话铃
    t = tm(d); return g * (np.sin(2 * np.pi * 1200 * t) + np.sin(2 * np.pi * 1500 * t)) * .5 * (np.sin(2 * np.pi * 21 * t) > 0) * ((t % .85) < .6) * _env(t, d, .01, .1)
def bite(g):
    t = tm(.4); return g * _fit(_nz(.4, 500, 5200), len(t)) * (np.exp(-((t - .05) / .03) ** 2) + .7 * np.exp(-((t - .16) / .04) ** 2) + .4 * np.exp(-((t - .28) / .04) ** 2))
def pour(g, d=1.9):
    t = tm(d); return g * _fit(_nz(d, 300, 4800), len(t)) * np.minimum(1, t / .12) * np.exp(-np.maximum(t - .8, 0) * 2.4)
def fill(g, d=1.8):
    t = tm(d); return g * _fit(_nz(d, 180, 900), len(t)) * (.6 + .4 * np.sin(2 * np.pi * (3 * t + 1.6 * t * t))) * _env(t, d, .3, .5)
# ---- 三根手指 ----
def fold(g):
    t = tm(.3); return g * _hits(t, [(0, 180, 26, .8), (.03, 420, 50, .4)])
def hiss(g):                                  # 火苗灭掉
    t = tm(.9); return g * _fit(_nz(.9, 2200, 8000), len(t)) * np.minimum(1, t / .03) * np.exp(-t * 5)
def err(g):
    t = tm(.6); return g * (np.sin(2 * np.pi * 196 * t) + .6 * np.sin(2 * np.pi * 185 * t)) * .6 * _env(t, .6, .01, .35)
# ---- 斜阳、关灯 ----
def dawn(g, d=5.2):
    t = tm(d); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.minimum(1, np.maximum(t - o, 0) / .9), 0) * a for f, o, a in ((196, 0, .5), (294, .5, .38), (392, 1.1, .3), (494, 1.7, .22), (587, 2.3, .15))) * np.clip((d - t) / 2.2, 0, 1)
def lidq(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * 130 * t) * np.exp(-t * 34) + _fit(_nz(.3, 400, 1800), len(t)) * np.exp(-t * 60) * .4)
def swoff(g):
    t = tm(.3); return g * _hits(t, [(0, 1100, 70, .5), (.02, 260, 40, .8)])
_G = dict(cicada=.016, thunder=.16, rain=.034, dripm=.03, cricket=.010, pumpq=.026, sizzle=.03, boil=.05, nib=.05, roll=.05, gate=.09, car=.05, stampM=.12, puff=.11, press=.09, paper=.06, thud=.12, slap=.15, stamp=.14, capoff=.07, pen=.05, coin=.045, bead=.06, pop=.09, push=.05, clang=.08, ring=.045, bite=.10, pour=.07, fill=.05, fold=.11, hiss=.05, err=.07, dawn=.045, lidq=.12, swoff=.12)
for _k, _g in _G.items(): K[_k] = (lambda f=globals()[_k], g=_g: f(g))
for _e in json.loads((out / 'events.json').read_text('utf-8')):
    if ':' in _e['k']: _n, _d = _e['k'].split(':'); K[_e['k']] = (lambda f=globals()[_n], g=_G[_n], d=float(_d): f(g, d))
