# 本章音效：pen 笔尖划过纸，shim 冷光一行字浮出来，crack 细小的裂声，thud 闷响，roll 拉杆箱轮子，cloth 罩子落下，tock 暖气片，step 脚步，paper 翻纸，bite 咬苹果，gate 推门，seat 木椅
# pipe 暖气管里的水，twig 枯枝刮玻璃，cap 笔帽，drip 一滴，gravel 石子，hum 水泵极轻的声音（d 秒），click 关灯，swipe 翻屏，whirl 飞轮，chime 灵光，mark 记号笔，snap 卡上，shut 卷帘门，lock 锁，lid 本子开合
# ice 光标一闪，halt 卡住，truck 重卡，train 列车，clap 拍手，msg 微信，crisp 糖壳，warm 最后一声暖和弦，carve 凿石，rise 往上升，gong 低沉的一声
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _hits(t, L):                              # L = [(时刻, 频率, 衰减, 响度), …]
    return sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, f, k, a in L)
def pen(g):
    t = tm(.24); return g * _nz(.24, 2200, 7000)[:len(t)] * np.sin(np.pi * t / .24) ** 1.5 * (.6 + .4 * np.sin(2 * np.pi * 23 * t))
def shim(g):
    t = tm(3.2); return g * sum(np.sin(2 * np.pi * f * t + .4 * np.sin(2 * np.pi * 3.1 * t)) * a * np.exp(-np.maximum(t - o, 0) * .9) * np.minimum(1, np.maximum(t - o, 0) / .5) for f, a, o in ((523, .4, 0), (784, .3, .35), (1047, .2, .7), (1568, .1, 1.0))) * np.clip((3.2 - t) / 1.2, 0, 1)
def crack(g):
    t = tm(.5); return g * sum(np.where(t > o, _nz(.5, 1800, 9000)[:len(t)] * np.exp(-np.maximum(t - o, 0) * 160) * a, 0) for o, a in ((0, 1), (.05, .6), (.13, .45), (.24, .25)))
def thud(g):
    t = tm(.5); return g * (np.sin(2 * np.pi * (78 * t - 30 * t * t)) * np.exp(-t * 13) + _nz(.5, 100, 900)[:len(t)] * np.exp(-t * 32) * .5)
def roll(g):
    t = tm(.4); return g * _nz(.4, 150, 1300)[:len(t)] * _env(t, .4, .06, .12) * (.6 + .4 * (np.sin(2 * np.pi * 19 * t) > 0))
def cloth(g):
    t = tm(.9); return g * _nz(.9, 300, 2600)[:len(t)] * np.sin(np.pi * np.clip(t / .9, 0, 1)) ** 2
def tock(g):
    t = tm(.3); return g * _hits(t, [(0, 620, 38, .7), (0, 1480, 60, .35), (.045, 540, 46, .4)])
def step(g):
    t = tm(.2); return g * (np.sin(2 * np.pi * 96 * t) * np.exp(-t * 34) + _nz(.2, 200, 1600)[:len(t)] * np.exp(-t * 60) * .4)
def paper(g):
    t = tm(.5); return g * _nz(.5, 1400, 7000)[:len(t)] * np.sin(np.pi * t / .5) ** 2 * (.5 + .5 * np.repeat(rng.random(len(t) // 500 + 1), 500)[:len(t)])
def bite(g):
    t = tm(.4); return g * sum(np.where(t > o, _nz(.4, 700, 6000)[:len(t)] * np.exp(-np.maximum(t - o, 0) * 55) * a, 0) for o, a in ((0, 1), (.06, .7), (.12, .5), (.2, .3)))
def gate(g):
    t = tm(1.0); return g * (_nz(1.0, 120, 700)[:len(t)] * np.sin(np.pi * np.clip(t / .85, 0, 1)) ** 2 * .6 + _hits(t, [(0, 900, 60, .4), (.8, 85, 22, .8)]))
def seat(g):
    t = tm(.6); return g * (_hits(t, [(0, 170, 24, .8), (.18, 140, 20, .5)]) + np.sin(2 * np.pi * (320 * t + 90 * t * t)) * np.exp(-((t - .1) / .06) ** 2) * .16)
def pipe(g, d=6.4):
    t = tm(d); return g * _nz(d, 260, 1100)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * 2.3 * t + 2 * np.sin(2 * np.pi * .7 * t))) * _env(t, d, 1.2, 1.6)
def twig(g):
    t = tm(.55); return g * _nz(.55, 2400, 6500)[:len(t)] * np.sin(np.pi * t / .55) ** 2 * (.4 + .6 * (np.sin(2 * np.pi * 34 * t) > .1))
def cap(g):
    t = tm(.2); return g * _hits(t, [(0, 1900, 90, .7), (.03, 1250, 70, .7)])
def drip(g):
    t = tm(.35); return g * np.sin(2 * np.pi * (620 * t + 900 * t * t)) * np.exp(-t * 17)
def gravel(g, d=2.0):
    t = tm(d); return g * _nz(d, 500, 4200)[:len(t)] * np.repeat(rng.random(len(t) // 900 + 1) ** 2, 900)[:len(t)] * _env(t, d, .2, .8)
def hum(g, d=6.0, cut=0):
    t = tm(d); return g * (np.sin(2 * np.pi * 73 * t) * .5 + np.sin(2 * np.pi * 146 * t) * .2 + _nz(d, 220, 900)[:len(t)] * .3) * (.85 + .15 * np.sin(2 * np.pi * 1.3 * t)) * _env(t, d, .8 if not cut else 1.6, .03 if cut == 1 else 1.4)
def click(g):
    t = tm(.16); return g * _hits(t, [(0, 1100, 90, .7), (.018, 320, 46, .6)])
def swipe(g):
    t = tm(.3); return g * _nz(.3, 900, 3800)[:len(t)] * np.sin(np.pi * t / .3) ** 2
def whirl(g, d=4.0):
    t = tm(d); return g * (np.sin(2 * np.pi * (52 * t + 3 * t * t)) * .5 + _nz(d, 120, 700)[:len(t)] * .5 * (.6 + .4 * np.sin(2 * np.pi * 1.6 * t))) * _env(t, d, .9, 1.4)
def chime(g):
    t = tm(1.2); return g * _hits(t, [(0, 1047, 5, .4), (.12, 1568, 5, .4), (.24, 2093, 5, .3)])
def mark(g):
    t = tm(.8); return g * (_nz(.8, 1600, 5200)[:len(t)] * .7 + np.sin(2 * np.pi * (1500 * t + 300 * t * t)) * .12) * _env(t, .8, .04, .12)
def snap(g):
    t = tm(.25); return g * _hits(t, [(0, 1500, 70, .6), (.045, 980, 60, .8), (.045, 2900, 90, .3)])
def shut(g, d=1.1):
    t = tm(d); return g * (_nz(d, 500, 3400)[:len(t)] * (.35 + .65 * (np.sin(2 * np.pi * 21 * t) > .2)) * _env(t, d, .1, .2) + _hits(t, [(.98, 90, 24, 1.2)]))
def lock(g):
    t = tm(.5); return g * _hits(t, [(0, 1500, 60, .6), (.12, 900, 60, .6), (.14, 160, 30, .8)])
def lid(g):
    t = tm(.35); return g * (_hits(t, [(0, 210, 30, .8), (.02, 880, 60, .3)]) + _nz(.35, 200, 1500)[:len(t)] * np.exp(-t * 50) * .3)
def ice(g):
    t = tm(1.1); return g * sum(np.sin(2 * np.pi * f * t) * a for f, a in ((784, .4), (1175, .3), (1760, .15))) * np.minimum(1, t / .05) * np.exp(-t * 3.4)
def halt(g):                                  # 一下断掉，半秒空白，再接回来
    t = tm(.75); return g * _hits(t, [(0, 130, 30, .9), (0, 1240, 90, .3), (.5, 196, 14, .6), (.5, 784, 22, .25)])
def truck(g, d=5.0):
    t = tm(d); return g * (np.tanh(1.6 * np.sin(2 * np.pi * (41 * t + .6 * np.sin(2 * np.pi * .4 * t)))) * .5 + _nz(d, 40, 260)[:len(t)] * .7) * np.sin(np.pi * t / d) ** 1.4
def train(g, d=3.6):
    t = tm(d); return g * (_nz(d, 90, 900)[:len(t)] * .6 + sum(np.where(t > o, np.sin(2 * np.pi * 120 * (t - o)) * np.exp(-np.maximum(t - o, 0) * 26) * .5, 0) for o in (.5, .62, 1.3, 1.42, 2.1, 2.22))) * _env(t, d, .6, 1.3)
def clap(g):
    t = tm(.15); return g * _nz(.15, 700, 5000)[:len(t)] * np.exp(-t * 60)
def msg(g):
    t = tm(.3); return g * _hits(t, [(0, 988, 24, 1), (.08, 1319, 24, .8)])
def crisp(g):
    t = tm(.5); return g * (sum(np.where(t > o, _nz(.5, 2600, 11000)[:len(t)] * np.exp(-np.maximum(t - o, 0) * 90) * a, 0) for o, a in ((0, 1), (.04, .8), (.09, .6), (.17, .4))) + _hits(t, [(0, 2400, 50, .25)]))
def warm(g):
    t = tm(6.4); return g * sum(np.sin(2 * np.pi * f * t) * a * np.minimum(1, np.maximum(t - o, 0) / .9) for f, a, o in ((131, .5, 0), (196, .36, .2), (262, .3, .5), (330, .24, .9), (392, .14, 1.3))) * np.exp(-t * .22) * np.clip((6.4 - t) / 2.2, 0, 1)
def carve(g):
    t = tm(.28); return g * (_hits(t, [(0, 2300, 60, .5), (0, 960, 46, .5)]) + _nz(.28, 1200, 5000)[:len(t)] * np.exp(-t * 50) * .5)
def rise(g, d=2.6):
    t = tm(d); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.minimum(1, np.maximum(t - o, 0) / .35), 0) * a for f, o, a in ((98, 0, .5), (147, .3, .4), (196, .6, .35), (294, .95, .25), (392, 1.3, .16))) * np.clip((d - t) / 1.1, 0, 1)
def gong(g):
    t = tm(3.0); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((196, .6, 1.5), (392, .35, 2.1), (523, .2, 2.8), (988, .1, 5))) * np.minimum(1, t / .008)
for _k, _g in dict(pen=.05, shim=.075, crack=.07, thud=.13, roll=.05, cloth=.06, tock=.12, step=.1, paper=.06, bite=.07, gate=.1, seat=.08, pipe=.03, twig=.045, cap=.08, drip=.08, gravel=.06, click=.12, swipe=.045, whirl=.05, chime=.045, mark=.06, snap=.1, shut=.06, lock=.12, lid=.1, ice=.045, halt=.13, truck=.06, train=.055, clap=.07, msg=.05, crisp=.07, warm=.085, carve=.045, rise=.07, gong=.11).items():
    K[_k] = (lambda f=globals()[_k], g=_g: f(g))
# 水泵声的长短写在事件里（hum1、hum2……各不相同）；cut 1 = 到那一刻突然断掉
for _e in json.loads((out / 'events.json').read_text('utf-8')):
    if _e['k'].startswith('hum'): K[_e['k']] = (lambda d=_e['d'], c=_e.get('cut', 0): hum(.03, d, c))
