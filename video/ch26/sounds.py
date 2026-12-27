# 本章音效：stone 落子，low 低沉的一下，glint 一闪，drop 水滴，puff 火苗，bus 校车，whoosh 掠过，door 推门，chair 挪椅子，tap 轻点，dot 蓝点亮起，lock 上锁，roll 碾过，thunder 闷雷，pop 弹框
# cheer 欢呼，thud 拍桌，msg 新消息，heart 心跳，clang 铁幕合拢，clink 碰杯，surf 浪，crack 结冰，star 星标，fire 起火，tick2 计数，rocket 火箭，coin 硬币，ring 电话，cloth 衣料，boil 开锅，knock 敲门，scrib 写字
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _s(t, f): return np.sin(2 * np.pi * f * t)
def _at(t, o, d): return np.where(t > o, np.exp(-np.maximum(t - o, 0) * d), 0)
def stone(g):                                 # 棋子落在榧木盘上：石头的脆响，跟着木头的一点空腔
    t = tm(.42); p = rng.uniform(.97, 1.03); return g * ((_s(t, 2650 * p) * .5 + _s(t, 4180 * p) * .28) * np.exp(-t * 95) + _s(t, 415 * p) * np.exp(-t * 26) * .75 + _s(t, 208 * p) * np.exp(-t * 17) * .5 + _nz(.42, 1800, 9000)[:len(t)] * np.exp(-t * 260) * .6)
def low(g):
    t = tm(1.7); return g * np.sin(2 * np.pi * (48 * t + 4 * (1 - np.exp(-t * 14)))) * np.exp(-t * 2.7) * np.minimum(1, t / .008)
def glint(g):
    t = tm(1.3); return g * sum(_s(t, f) * a * np.exp(-t * d) for f, a, d in ((1760, .4, 4.2), (2637, .3, 5.2), (3951, .16, 7))) * np.minimum(1, t / .03)
def drop(g):
    t = tm(.22); return g * np.sin(2 * np.pi * (900 * t + 2600 * t * t)) * np.exp(-t * 26) * np.minimum(1, t / .004)
def puff(g):
    t = tm(.6); return g * _nz(.6, 120, 900)[:len(t)] * np.minimum(1, t / .05) * np.exp(-t * 6)
def bus(g, d=2.6):
    t = tm(d); return g * (np.tanh(2 * np.sin(2 * np.pi * (52 * t + 3 * t * t))) * .4 + _nz(d, 80, 700)[:len(t)] * .6) * _env(t, d, .7, 1.1)
def whoosh(g, d=.8):
    t = tm(d); return g * _nz(d, 300, 2600)[:len(t)] * np.sin(np.pi * t / d) ** 2.2
def door(g):
    t = tm(1.1); return g * (_nz(1.1, 220, 900)[:len(t)] * np.sin(np.pi * np.clip(t / 1, 0, 1)) ** 2 * .6 + _s(t, 860) * np.exp(-t * 55) * .5)
def chair(g):
    t = tm(.6); return g * (_nz(.6, 260, 1300)[:len(t)] * np.sin(np.pi * t / .6) ** 1.5 * (.6 + .4 * np.sign(_s(t, 31))))
def tap(g):
    t = tm(.12); return g * (_s(t, 1250) * np.exp(-t * 70) * .6 + _nz(.12, 1500, 6000)[:len(t)] * np.exp(-t * 200))
def dot(g):                                   # 蓝点：一声冷而干净的长音
    t = tm(1.5); return g * (_s(t, 1318.5) * .5 + _s(t, 1975.5) * .26 + _s(t, 659.3) * .3) * np.exp(-t * 2.9) * np.minimum(1, t / .012)
def lock(g):
    t = tm(.4); return g * sum((_s(t, f) * .6 + _s(t, f * 2.3) * .3) * _at(t, o, 60) for o, f in ((0, 1500), (.12, 900)))
def roll(g, d=1.8):
    t = tm(d); return g * _nz(d, 40, 260)[:len(t)] * _env(t, d, .5, .7) * (.75 + .25 * _s(t, 7))
def thunder(g, d=2.6):
    t = tm(d); return g * (_nz(d, 35, 220)[:len(t)] * np.exp(-t * 1.5) + _nz(d, 400, 5000)[:len(t)] * np.exp(-t * 22) * .5) * np.minimum(1, t / .006)
def pop(g):
    t = tm(.3); return g * (_s(t, 740) * np.exp(-t * 20) + _s(t, 494) * _at(t, .09, 15))
def cheer(g, d=3.4):                          # 欢呼：远一点的人声噪声，起得快、落得慢
    t = tm(d); return g * _nz(d, 350, 2300)[:len(t)] * (.7 + .3 * np.interp(t, np.linspace(0, d, 40), rng.random(40))) * _env(t, d, .18, 2.3)
def thud(g):
    t = tm(.4); return g * (np.sin(2 * np.pi * (120 * t - 70 * t * t)) * np.exp(-t * 19) + _nz(.4, 200, 1600)[:len(t)] * np.exp(-t * 60) * .6)
def msg(g):
    t = tm(.22); return g * (_s(t, 988) * np.exp(-t * 26) + _s(t, 1319) * _at(t, .07, 26) * .8)
def heart(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (62 * t - 18 * t * t)) * np.exp(-t * 13) + .55 * np.where(t > .16, np.sin(2 * np.pi * 54 * (t - .16)), 0) * _at(t, .16, 15)) * np.minimum(1, t / .006)
def clang(g):
    t = tm(1.5); return g * (sum(_s(t, f) * a * np.exp(-t * d) for f, a, d in ((131, .7, 4), (287, .4, 5.5), (463, .3, 7), (911, .14, 10))) + _nz(1.5, 200, 3000)[:len(t)] * np.exp(-t * 40) * .5)
def clink(g):                                 # 陶杯碰玻璃杯
    t = tm(1.1); return g * sum(_s(t, f) * a * np.exp(-t * d) for f, a, d in ((2480, .5, 7), (3720, .34, 9), (5230, .2, 13), (1240, .2, 18)))
def surf(g, d=3.2):
    t = tm(d); return g * _nz(d, 90, 2400)[:len(t)] * np.minimum(1, t / .12) * np.exp(-t * 1.25)
def crack(g):
    t = tm(.8); return g * sum(_nz(.8, 1500, 8000)[:len(t)] * _at(t, o, 70) for o in (0, .07, .16, .31, .37))
def star(g):
    t = tm(.8); return g * sum(_s(t, f) * a * np.exp(-t * d) for f, a, d in ((1568, .5, 7), (2349, .3, 9), (3136, .2, 12)))
def fire(g, d=2.4):
    t = tm(d); k = np.repeat(rng.random(len(t) // 500 + 1) > .86, 500)[:len(t)]; return g * (_nz(d, 80, 700)[:len(t)] * .7 + _nz(d, 1500, 7000)[:len(t)] * k * .5) * _env(t, d, .15, 1.3)
def tick2(g):
    t = tm(.05); return g * _s(t, 1900) * np.exp(-t * 130)
def rocket(g, d=2.2):
    t = tm(d); return g * _nz(d, 70, 1100)[:len(t)] * _env(t, d, .35, .9)
def coin(g):
    t = tm(.4); return g * sum(_s(t, f) * a * np.exp(-t * d) for f, a, d in ((2093, .5, 14), (3136, .35, 18), (4699, .2, 24)))
def ring(g):
    t = tm(.9); return g * (_s(t, 1480) + _s(t, 1840)) * .5 * (.5 + .5 * np.sign(_s(t, 22))) * _env(t, .9, .02, .25)
def cloth(g):
    t = tm(.5); return g * _nz(.5, 600, 3000)[:len(t)] * np.sin(np.pi * t / .5) ** 2
def boil(g, d=2.2):
    t = tm(d); r = np.interp(t, np.linspace(0, d, 60), rng.random(60)); return g * (_nz(d, 200, 1200)[:len(t)] * (.4 + .6 * r) + _nz(d, 1800, 5200)[:len(t)] * (.5 + .5 * np.sign(_s(t, 15))) * .22) * _env(t, d, .3, .8)
def knock(g):
    t = tm(.2); return g * (_s(t, 260) * np.exp(-t * 38) + _nz(.2, 300, 2200)[:len(t)] * np.exp(-t * 90) * .5)
def scrib(g):
    t = tm(.34); return g * _nz(.34, 1800, 6500)[:len(t)] * np.abs(_s(t, 6.5)) * _env(t, .34, .02, .06)
K.update({'stone': lambda: stone(.17), 'low': lambda: low(.2), 'glint': lambda: glint(.05), 'drop': lambda: drop(.09), 'puff': lambda: puff(.1), 'bus': lambda: bus(.06), 'whoosh': lambda: whoosh(.07), 'door': lambda: door(.1), 'chair': lambda: chair(.08), 'tap': lambda: tap(.12), 'dot': lambda: dot(.075),
          'lock': lambda: lock(.12), 'roll': lambda: roll(.13), 'thunder': lambda: thunder(.16), 'pop': lambda: pop(.08), 'cheer': lambda: cheer(.06), 'thud': lambda: thud(.16), 'msg': lambda: msg(.05), 'heart': lambda: heart(.12), 'clang': lambda: clang(.1), 'clink': lambda: clink(.075), 'surf': lambda: surf(.08),
          'crack': lambda: crack(.05), 'star': lambda: star(.05), 'fire': lambda: fire(.07), 'tick2': lambda: tick2(.05), 'rocket': lambda: rocket(.075), 'coin': lambda: coin(.045), 'ring': lambda: ring(.03), 'cloth': lambda: cloth(.05), 'boil': lambda: boil(.05), 'knock': lambda: knock(.13), 'scrib': lambda: scrib(.04)})
