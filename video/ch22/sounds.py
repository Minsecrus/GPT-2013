# 本章音效：chi 气吹阀那一声，ding 零件落进筐，lock 高亮框锁定，press 冲床，belt 传送带沙沙，motor 电机启动，stopb 停带，fanb 厚本子的风声，silver 银线
# 还有 wake 开机，plug 插头，relay22 继电器，ratch 扳手，thud22 拍桌子，gate 铁门，busr 公交车，thun 远雷，pour22 倒零件，fizz 按灭烟头，low 低音提示，laugh 笑声的混响
def band(n, f0, w, tilt=0.0):                 # 以 f0 为中心、宽 w 的噪声，两头缓缓落下去，不刺耳
    F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * np.exp(-((f - f0) / w) ** 2) * (1 + tilt * f / 8000), n); return x / np.abs(x).max()
def chi(g):                                   # 阀芯咔的一下，紧跟着一股短促干净的气，收得很快
    t = tm(.42); n = len(t); a = np.minimum(1, t / .004); body = band(n, 4300, 1900) * np.exp(-t * 17) + .55 * band(n, 2300, 900) * np.exp(-t * 26) + .28 * band(n, 6800, 1500) * np.exp(-t * 34)
    click = np.sin(2 * np.pi * 1450 * t) * np.exp(-t * 420) * .5 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 70) * .35; return g * (a * body + click)
def ding(g):
    t = tm(.7); hit1 = lambda o, k: np.where(t > o, sum(a * np.sin(2 * np.pi * f * k * (t - o)) * np.exp(-np.maximum(t - o, 0) * d) for f, a, d in ((2140, .5, 16), (3380, .34, 21), (5010, .16, 30))), 0); return g * (hit1(0, 1) + .5 * hit1(.095, 1.06) + .24 * hit1(.165, .97))
def lock(g):
    t = tm(.3); return g * (np.sin(2 * np.pi * 1318 * t) * np.exp(-t * 22) + np.where(t > .075, np.sin(2 * np.pi * 1976 * (t - .075)) * np.exp(-np.maximum(t - .075, 0) * 18), 0)) * np.minimum(1, t / .003)
def press(g):
    t = tm(.5); x = np.convolve(rng.standard_normal(len(t)), np.ones(30) / 30, 'same'); return g * (np.sin(2 * np.pi * (70 * t - 26 * t * t)) * np.exp(-t * 13) + x * np.exp(-t * 46) * 1.5 + np.sin(2 * np.pi * 810 * t) * np.exp(-t * 55) * .12)
def belt(g, d=10.0):                          # 传送带：均匀的沙沙声，带一点皮带接头的起伏
    n = int(d * SR); t = np.arange(n) / SR; return g * band(n, 1500, 1100) * (.62 + .2 * np.sin(2 * np.pi * 3.1 * t) + .1 * np.sin(2 * np.pi * 7.3 * t)) * np.minimum(1, t / 1.0) * np.minimum(1, (d - t) / 1.0)
def motor(g):
    t = tm(2.0); f = 120 * (1 - np.exp(-t * 3)) + 24; ph = 2 * np.pi * np.cumsum(f) / SR; return g * (np.sin(ph) + .5 * np.sin(2 * ph) + .2 * np.sin(3.01 * ph)) * np.minimum(1, t / .05) * np.exp(-np.maximum(t - .9, 0) * 2.6) * .6
def stopb(g):
    t = tm(1.6); f = 130 * np.exp(-t * 2.2) + 20; ph = 2 * np.pi * np.cumsum(f) / SR; return g * (np.sin(ph) + .4 * np.sin(2 * ph)) * np.exp(-t * 2.4) * np.minimum(1, t / .05) * .6
def fanb(g, d=10.0):                          # 厚本子满载：低沉、浑厚的风，没有尖啸
    n = int(d * SR); t = np.arange(n) / SR; return g * (band(n, 260, 220) * .9 + .12 * np.sin(2 * np.pi * 172 * t + .8 * np.sin(2 * np.pi * .7 * t))) * (.86 + .14 * np.sin(2 * np.pi * .23 * t)) * np.minimum(1, t / 1.4) * np.minimum(1, (d - t) / 1.4)
def silver(g):
    t = tm(1.3); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1760, .4, 4), (2637, .3, 5), (3951, .16, 7))) * np.minimum(1, t / .03)
def wake(g):
    t = tm(2.4); ph = 2 * np.pi * np.cumsum(55 + 110 * (1 - np.exp(-t * 1.7))) / SR; return g * (np.sin(ph) + .4 * np.sin(1.5 * ph) + .25 * np.sin(3 * ph)) * np.minimum(1, t / .4) * np.exp(-np.maximum(t - 1.1, 0) * 2.4) * .5
def plug(g):
    t = tm(.22); x = rng.standard_normal(len(t)); return g * (x * np.exp(-t * 130) * .5 + np.sin(2 * np.pi * 240 * t) * np.exp(-t * 60) + np.where(t > .06, x * np.exp(-np.maximum(t - .06, 0) * 160) * .5, 0))
def relay22(g):
    t = tm(.4); x = rng.standard_normal(len(t)); return g * (x * np.exp(-t * 400) * .7 + np.sin(2 * np.pi * 1568 * t) * np.exp(-t * 15) * .4)
def ratch(g):
    t = tm(.3); x = rng.standard_normal(len(t)); return g * sum(np.where(t > o, x * np.exp(-np.maximum(t - o, 0) * 330), 0) for o in (0, .05, .1, .15)) * .7
def thud22(g):
    t = tm(.4); x = np.convolve(rng.standard_normal(len(t)), np.ones(20) / 20, 'same'); return g * (np.sin(2 * np.pi * (112 * t - 54 * t * t)) * np.exp(-t * 22) + x * np.exp(-t * 55) * 1.4)
def gate(g):
    t = tm(1.4); n = len(t); return g * (band(n, 420, 260) * np.exp(-((t - .5) / .4) ** 2) * .5 + sum(a * np.sin(2 * np.pi * f * t) for f, a in ((146, .5), (233, .3), (371, .16))) * np.exp(-t * 4) * .7)
def busr(g, d=4.5):
    n = int(d * SR); t = np.arange(n) / SR; return g * (band(n, 120, 90) + .3 * np.sin(2 * np.pi * 46 * t + 1.2 * np.sin(2 * np.pi * 1.1 * t))) * np.minimum(1, t / .8) * np.minimum(1, (d - t) / 1.2)
def thun(g, d=3.2):
    n = int(d * SR); t = np.arange(n) / SR; return g * band(n, 80, 90) * (np.exp(-t * 1.5) + .5 * np.exp(-((t - .8) / .35) ** 2)) * np.minimum(1, t / .02)
def pour22(g):
    t = tm(1.1); return g * sum(np.where(t > o, a * np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 34), 0) for o, a, f in zip(np.sort(rng.random(21)) * .7, .3 + .5 * rng.random(21), 1700 + 2400 * rng.random(21))) * .45
def fizz(g):
    t = tm(.8); return g * band(len(t), 5200, 1800) * np.exp(-t * 5) * np.minimum(1, t / .03) * (rng.random(len(t) // 300 + 1) > .3).astype(float).repeat(300)[:len(t)]
def low(g):
    t = tm(1.8); return g * (np.sin(2 * np.pi * 58 * t) + .4 * np.sin(2 * np.pi * 87 * t)) * np.minimum(1, t / .05) * np.exp(-t * 1.9)
def laugh(g):                                 # 笑声震得铁皮嗡嗡响：只做低频的混响，不仿人声
    t = tm(1.6); return g * (np.sin(2 * np.pi * 98 * t) + .5 * np.sin(2 * np.pi * 147 * t)) * (.5 + .5 * np.sin(2 * np.pi * 5.2 * t)) * np.exp(-t * 2.2) * np.minimum(1, t / .04)
K.update({'chi': lambda: chi(.26), 'ding': lambda: ding(.12), 'lock': lambda: lock(.09), 'press': lambda: press(.3), 'belt': lambda: belt(.035), 'motor': lambda: motor(.16), 'stopb': lambda: stopb(.16), 'fanb': lambda: fanb(.05), 'silver': lambda: silver(.07), 'wake': lambda: wake(.2), 'plug': lambda: plug(.2), 'relay22': lambda: relay22(.15), 'ratch': lambda: ratch(.14), 'thud22': lambda: thud22(.38), 'gate': lambda: gate(.18), 'busr': lambda: busr(.09), 'thun': lambda: thun(.3), 'pour22': lambda: pour22(.16), 'fizz': lambda: fizz(.09), 'low': lambda: low(.22), 'laugh': lambda: laugh(.16)})
