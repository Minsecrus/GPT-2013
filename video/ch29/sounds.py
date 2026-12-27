# 本章音效。片头：dusk29 暮色长音，toss29 抛帽子，land29 落在路牌上，cric29 夏夜虫声；热闹：pops29 爆米花，fizz29 啤酒沫，gong29 钟，crowd29 人声起哄，shout29 一声喊，whis29 哨子，clnk29 碰杯
# 典礼：clap29 掌声，cica29 蝉，mic29 麦克风，line29 那条线走出屏幕，thud29 重物落地，stam29 盖章，sett29 沉下来，door29 门；石阶：leaf29 树叶，cloth29 衣料，clik29 极轻的快门，page29 相纸，lock29 锁屏
# 宿舍：thun29 远雷，fall29 往下跌，wash29 水房，msg29 消息，fan29 铁皮电扇，cut29 切瓜，bite29 咬瓜，sigh29 叹气，bulb29 想明白，scal29 上秤，bott29 空瓶子敲桌，sizz29 炭火；雨：rain29、rend29 收尾，drip29 檐滴
def _w(d, lo, hi):                            # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + lo)) / (1 + (f / hi) ** 2), n); return x / np.abs(x).max()
def _e(t, d, a, r): return np.minimum(1, t / a) * np.clip((d - t) / r, 0, 1)
def _b(t, L): return sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in L)
def _sp(t, seg, p): return np.convolve((rng.random(len(t) // seg + 1) > p).astype(float).repeat(seg)[:len(t)], np.ones(40) / 40, 'same')
def dusk29(g, d=5.6): t = tm(d); return g * sum(a * np.sin(2 * np.pi * f * t + p) for f, a, p in ((146.8, .5, 0), (220, .35, 1), (293.7, .22, 2), (370, .14, .5))) * (.85 + .15 * np.sin(2 * np.pi * .7 * t)) * _e(t, d, 1.6, 2.4)
def toss29(g): t = tm(.9); return g * _w(.9, 500, 2600)[:len(t)] * np.sin(np.pi * np.clip(t / .85, 0, 1)) ** 2
def land29(g): t = tm(.4); return g * (np.sin(2 * np.pi * (240 * t - 160 * t * t)) * np.exp(-t * 26) + _w(.4, 400, 2200)[:len(t)] * np.exp(-t * 60) * .5)
def cric29(g, d=7.5): t = tm(d); return g * np.sin(2 * np.pi * 4300 * t) * np.clip(np.sin(2 * np.pi * 21 * t), 0, 1) * (np.sin(2 * np.pi * .62 * t) > -.1) * _e(t, d, 1.2, 2.5)
def pops29(g, d=1.5):
    t = tm(d); x = np.zeros(len(t))
    for o in np.sort(rng.uniform(0, d - .1, 17)): i = int(o * SR); m = tm(.05); x[i:i + len(m)] += (rng.standard_normal(len(m)) * .5 + np.sin(2 * np.pi * rng.uniform(500, 1100) * m)) * np.exp(-m * 170) * rng.uniform(.4, 1)
    return g * x
def fizz29(g, d=1.6): t = tm(d); return g * _w(d, 4000, 12000)[:len(t)] * _sp(t, 260, .35) * np.exp(-t * 1.7) * np.minimum(1, t / .05)
def gong29(g): t = tm(3); return g * _b(t, ((196, .5, 1.5), (392, .32, 2), (587, .18, 2.8), (988, .08, 5))) * np.minimum(1, t / .008)
def crowd29(g, d=2.8):                        # 一群人远远的喧哗：几路带通噪声各自起伏
    t = tm(d); return g * sum(_w(d, lo, hi)[:len(t)] * (.5 + .5 * np.sin(2 * np.pi * f * t + p)) for lo, hi, f, p in ((260, 700, 2.3, 0), (500, 1200, 3.1, 1.7), (900, 1900, 4.3, 3.1))) * _e(t, d, .5, 1.3)
def shout29(g): t = tm(.7); return g * (_w(.7, 350, 1100)[:len(t)] + .35 * np.tanh(2 * np.sin(2 * np.pi * (205 * t - 30 * t * t)))) * np.sin(np.pi * np.clip(t / .66, 0, 1)) ** 1.5
def whis29(g): t = tm(.75); return g * np.sin(2 * np.pi * 2650 * t + 2.2 * np.sin(2 * np.pi * 34 * t)) * _e(t, .75, .02, .12)
def clnk29(g): t = tm(1); return g * sum(np.where(t > o, _b(np.maximum(t - o, 0), ((2793, .5, 9), (4186, .3, 12), (1396, .2, 11))), 0) for o in (0, .16))
def clap29(g, d=3.4):
    t = tm(d); x = np.zeros(len(t))
    for o in rng.uniform(0, d - .1, 190): i = int(o * SR); m = tm(.03); x[i:i + len(m)] += rng.standard_normal(len(m)) * np.exp(-m * 230) * rng.uniform(.2, 1)
    return g * np.convolve(x, np.ones(5) / 5, 'same') * _e(t, d, .7, 1.8)
def cica29(g, d=4.2): t = tm(d); return g * _w(d, 4200, 6800)[:len(t)] * (.55 + .45 * np.sin(2 * np.pi * 46 * t)) * (.7 + .3 * np.sin(2 * np.pi * .5 * t)) * _e(t, d, .8, 1.6)
def mic29(g): t = tm(.35); return g * (np.sin(2 * np.pi * 92 * t) * np.exp(-t * 22) + _w(.35, 200, 900)[:len(t)] * np.exp(-t * 40) * .5)
def line29(g): t = tm(4.2); return g * (_b(t, ((523.25, .4, .7), (783.99, .28, .85), (1046.5, .16, 1.2), (1318.5, .09, 1.7))) + .22 * np.sin(2 * np.pi * 130.8 * t) * np.exp(-t * .8)) * np.minimum(1, t / .35)
def thud29(g): t = tm(.6); return g * (np.sin(2 * np.pi * (86 * t - 34 * t * t)) * np.exp(-t * 11) + _w(.6, 120, 700)[:len(t)] * np.exp(-t * 30) * .5)
def stam29(g): t = tm(.3); return g * (np.sin(2 * np.pi * (140 * t - 90 * t * t)) * np.exp(-t * 24) + _w(.3, 200, 1800)[:len(t)] * np.exp(-t * 70))
def sett29(g): t = tm(1.5); return g * np.sin(2 * np.pi * (72 * t - 8 * t * t)) * np.exp(-t * 3) * np.minimum(1, t / .03)
def door29(g): t = tm(.9); return g * (_w(.9, 250, 900)[:len(t)] * np.sin(np.pi * np.clip(t / .8, 0, 1)) ** 2 * .5 + np.sin(2 * np.pi * 700 * t) * np.exp(-t * 60) * .5)
def leaf29(g, d=5): t = tm(d); return g * _w(d, 1800, 6500)[:len(t)] * (.4 + .6 * np.sin(2 * np.pi * .42 * t - .6) ** 2) * (.75 + .25 * np.sin(2 * np.pi * 6.1 * t)) * _e(t, d, .9, 2.2)
def cloth29(g): t = tm(.6); return g * _w(.6, 500, 2600)[:len(t)] * np.sin(np.pi * t / .6) ** 2
def clik29(g): t = tm(.3); return g * sum(np.where(t > o, (_w(.3, 1500, 7000)[:len(t)] * .5 + np.sin(2 * np.pi * f * t) * .6) * np.exp(-np.maximum(t - o, 0) * 150), 0) for o, f in ((0, 2900), (.07, 2100)))
def page29(g): t = tm(.5); return g * _w(.5, 1200, 5200)[:len(t)] * (np.sin(np.pi * np.clip(t / .42, 0, 1)) ** 2 * .7 + np.exp(-((t - .4) / .02) ** 2))
def lock29(g): t = tm(.12); return g * (np.sin(2 * np.pi * 1700 * t) * np.exp(-t * 110) + np.sin(2 * np.pi * 620 * t) * np.exp(-t * 80) * .6)
def thun29(g, d=3.4): t = tm(d); return g * _w(d, 30, 160)[:len(t)] * (np.exp(-((t - .5) / .4) ** 2) + .7 * np.exp(-((t - 1.5) / .7) ** 2)) * _e(t, d, .1, 1)
def fall29(g): t = tm(1.7); return g * np.sin(2 * np.pi * np.cumsum(430 * np.exp(-t * 1.2)) / SR) * _e(t, 1.7, .06, .8)
def wash29(g, d=2.8): t = tm(d); return g * _w(d, 700, 3600)[:len(t)] * (.75 + .25 * np.sin(2 * np.pi * 9 * t)) * _e(t, d, .25, 1)
def msg29(g): t = tm(.24); return g * (np.sin(2 * np.pi * 988 * t) * np.exp(-t * 26) + np.where(t > .07, np.sin(2 * np.pi * 740 * (t - .07)) * np.exp(-np.maximum(t - .07, 0) * 24), 0) * .8)
def fan29(g, d=40): t = tm(d); return g * (_w(d, 90, 480)[:len(t)] * (.8 + .2 * np.sin(2 * np.pi * 10.4 * t)) + .1 * np.sin(2 * np.pi * 1180 * t + 3 * np.sin(2 * np.pi * .9 * t)) * np.clip(np.sin(2 * np.pi * .45 * t) - .82, 0, 1) * 4) * _e(t, d, .8, 4)
def cut29(g): t = tm(.4); return g * (_w(.4, 500, 3000)[:len(t)] * _sp(t, 300, .4) * np.exp(-t * 11) + np.sin(2 * np.pi * (150 * t - 80 * t * t)) * np.exp(-t * 24) * .6)
def bite29(g): t = tm(.3); return g * _w(.3, 700, 5000)[:len(t)] * _sp(t, 160, .4) * np.exp(-((t - .08) / .06) ** 2)
def sigh29(g): t = tm(1.3); return g * _w(1.3, 300, 1300)[:len(t)] * np.sin(np.pi * np.clip(t / 1.25, 0, 1)) ** 2 * np.exp(-t * .8)
def bulb29(g): t = tm(1.3); return g * _b(t, ((1318.5, .5, 5), (1975.5, .3, 6.5), (2637, .15, 9))) * np.minimum(1, t / .003)
def scal29(g): t = tm(1.4); return g * (np.sin(2 * np.pi * 110 * t) * np.exp(-t * 14) + .35 * np.sin(2 * np.pi * (640 + 60 * np.sin(2 * np.pi * 4.5 * t)) * t) * np.exp(-t * 4)) * np.minimum(1, t / .005)
def bott29(g): t = tm(.3); return g * (np.sin(2 * np.pi * (330 * t - 120 * t * t)) * np.exp(-t * 30) + _w(.3, 900, 4000)[:len(t)] * np.exp(-t * 60) * .7)
def sizz29(g, d=2.6): t = tm(d); return g * _w(d, 2600, 8000)[:len(t)] * (.6 + .4 * _sp(t, 900, .6)) * _e(t, d, .3, 1.3)
def rain29(g, d=29, r=2): t = tm(d); return g * (_w(d, 700, 5200)[:len(t)] * .8 + _w(d, 90, 420)[:len(t)] * .5) * (.9 + .1 * np.sin(2 * np.pi * .13 * t)) * _e(t, d, 1.6, r)
def drip29(g): t = tm(.35); return g * np.sin(2 * np.pi * (780 * t + 900 * t * t)) * np.exp(-t * 18) * np.minimum(1, t / .003)
K.update({'dusk29': lambda: dusk29(.05), 'toss29': lambda: toss29(.05), 'land29': lambda: land29(.14), 'cric29': lambda: cric29(.012), 'pops29': lambda: pops29(.06), 'fizz29': lambda: fizz29(.04), 'gong29': lambda: gong29(.09), 'crowd29': lambda: crowd29(.032), 'shout29': lambda: shout29(.06), 'whis29': lambda: whis29(.028), 'clnk29': lambda: clnk29(.05),
          'clap29': lambda: clap29(.05), 'cica29': lambda: cica29(.022), 'mic29': lambda: mic29(.12), 'line29': lambda: line29(.075), 'thud29': lambda: thud29(.2), 'stam29': lambda: stam29(.22), 'sett29': lambda: sett29(.12), 'door29': lambda: door29(.08), 'leaf29': lambda: leaf29(.045), 'cloth29': lambda: cloth29(.05), 'clik29': lambda: clik29(.13), 'page29': lambda: page29(.06), 'lock29': lambda: lock29(.08),
          'thun29': lambda: thun29(.12), 'fall29': lambda: fall29(.05), 'wash29': lambda: wash29(.03), 'msg29': lambda: msg29(.05), 'fan29': lambda: fan29(.018), 'cut29': lambda: cut29(.11), 'bite29': lambda: bite29(.12), 'sigh29': lambda: sigh29(.035), 'bulb29': lambda: bulb29(.045), 'scal29': lambda: scal29(.09), 'bott29': lambda: bott29(.12), 'sizz29': lambda: sizz29(.03),
          'rain29': lambda: rain29(.03), 'rend29': lambda: rain29(.03, 27, 7), 'drip29': lambda: drip29(.05)})
