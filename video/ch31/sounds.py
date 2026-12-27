# 第三十一章音效：lake 水声，trainF 远处列车，bellR 擂台铃，gust 风，cloth 衣料，cut 切开，tinny 耳机落地，pat 拍肩，drum 开赛鼓，thunk 灯/合上，step 皮鞋，silver 金属光，clink 垫片搁桌
# motor 启动，belt 传送带，lock 锁定，chi 气吹，ding 垫片落筐，paper 纸，gold 金奖，door 门，lid 合盖，can 铁罐，scrape 拖凳，marker 白板笔，wipe 擦白板，pencil 红笔，shout 走廊回响，glass 碰杯，whistle 口哨
# whoosh 邮件飞走，shake 握手，rain31 雨，steps31 散步，thud 重物落地。chi、ding、motor、lock、silver 与第二十二章同一写法，好让那一声「嗤」是同一台机器
def _bd(d, lo, hi):
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + lo)) / (1 + (f / hi) ** 2), n); return x / np.abs(x).max()
def _bn(n, f0, w):
    F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * np.exp(-((f - f0) / w) ** 2), n); return x / np.abs(x).max()
def _ev(t, d, a, r): return np.minimum(1, t / a) * np.clip((d - t) / r, 0, 1)
def _sm(n, w): return np.convolve(rng.standard_normal(n), np.ones(w) / w, 'same')
def lake(g, d=8.0): t = tm(d); return g * _bd(d, 200, 900)[:len(t)] * (.55 + .45 * np.sin(2 * np.pi * .34 * t - .6)) * _ev(t, d, 1.6, 3.0)
def trainF(g, d=5.4):
    t = tm(d); x = _bd(d, 50, 420)[:len(t)]; c = sum(np.where(t > o, np.exp(-np.maximum(t - o, 0) * 34) * np.sin(2 * np.pi * 118 * (t - o)), 0) for k in np.arange(.7, d - .9, 1.05) for o in (k, k + .17)); return g * (x * .6 + c * .5) * _ev(t, d, 1.8, 2.2)
def bellR(g): t = tm(1.6); return g * sum(np.where(t > o, sum(a * np.sin(2 * np.pi * f * (t - o)) for f, a in ((1180, .5), (1770, .3), (2960, .16))) * np.exp(-np.maximum(t - o, 0) * 4.6), 0) for o in (0, .26))
def gust(g, d=3.4): t = tm(d); return g * _bd(d, 120, 1300)[:len(t)] * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2 * (.7 + .3 * np.sin(2 * np.pi * 1.3 * t))
def cloth(g): t = tm(.5); return g * _bd(.5, 600, 3000)[:len(t)] * np.sin(np.pi * t / .5) ** 2
def cut(g): t = tm(.7); return g * (_bd(.7, 1200, 4800)[:len(t)] * np.exp(-((t - .06) / .05) ** 2) + .4 * np.sin(2 * np.pi * 1760 * t) * np.exp(-t * 9) * np.minimum(1, t / .01))
def tinny(g): t = tm(1.3); return g * sum(np.where(t > o, a * (np.sin(2 * np.pi * 2350 * (t - o)) + .5 * np.sin(2 * np.pi * 3710 * (t - o))) * np.exp(-np.maximum(t - o, 0) * 60), 0) for o, a in ((0, 1), (.449, .5), (.898, .25)))
def pat(g): t = tm(.16); return g * (np.sin(2 * np.pi * 160 * t) * np.exp(-t * 60) + _sm(len(t), 12) * np.exp(-t * 90))
def drum(g): t = tm(.7); return g * (np.sin(2 * np.pi * (92 * t - 32 * t * t)) * np.exp(-t * 7.5) + _sm(len(t), 18) * np.exp(-t * 50) * .8)
def thunk(g): t = tm(.35); return g * (np.sin(2 * np.pi * (92 * t - 40 * t * t)) * np.exp(-t * 20) + _sm(len(t), 26) * np.exp(-t * 45) * .8)
def step(g): t = tm(.2); return g * (np.sin(2 * np.pi * 130 * t) * np.exp(-t * 48) + _sm(len(t), 7) * np.exp(-t * 130) * .8)
def silver(g): t = tm(1.3); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1760, .4, 4), (2637, .3, 5), (3951, .16, 7))) * np.minimum(1, t / .03)
def clink(g):
    t = tm(.6); return g * sum(np.where(t > o, sum(a * np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * d) for f, a, d in ((1820, .5, 26), (2930, .35, 34), (4600, .16, 46))) * k, 0) for o, k in ((0, 1), (.09, .5), (.15, .3), (.195, .2), (.23, .13)))
def motor(g):
    t = tm(2.0); f = 120 * (1 - np.exp(-t * 3)) + 24; ph = 2 * np.pi * np.cumsum(f) / SR; return g * (np.sin(ph) + .5 * np.sin(2 * ph) + .2 * np.sin(3.01 * ph)) * np.minimum(1, t / .05) * np.exp(-np.maximum(t - .9, 0) * 2.6) * .6
def belt(g, d=18.0): n = int(d * SR); t = np.arange(n) / SR; return g * _bn(n, 1500, 1100) * (.62 + .2 * np.sin(2 * np.pi * 3.1 * t) + .1 * np.sin(2 * np.pi * 7.3 * t)) * np.minimum(1, t / 1.0) * np.minimum(1, (d - t) / 1.6)
def lock(g): t = tm(.3); return g * (np.sin(2 * np.pi * 1318 * t) * np.exp(-t * 22) + np.where(t > .075, np.sin(2 * np.pi * 1976 * (t - .075)) * np.exp(-np.maximum(t - .075, 0) * 18), 0)) * np.minimum(1, t / .003)
def chi(g):                                   # 与第二十二章同一声：阀芯咔的一下，紧跟着一股短促干净的气，收得很快
    t = tm(.42); n = len(t); a = np.minimum(1, t / .004); body = _bn(n, 4300, 1900) * np.exp(-t * 17) + .55 * _bn(n, 2300, 900) * np.exp(-t * 26) + .28 * _bn(n, 6800, 1500) * np.exp(-t * 34); return g * (a * body + np.sin(2 * np.pi * 1450 * t) * np.exp(-t * 420) * .5 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 70) * .35)
def ding(g):
    t = tm(1.4); h = lambda o, k: np.where(t > o, sum(a * np.sin(2 * np.pi * f * k * (t - o)) * np.exp(-np.maximum(t - o, 0) * d) for f, a, d in ((2140, .5, 13), (3380, .34, 18), (5010, .16, 28))), 0); return g * (h(0, 1) + .5 * h(.349, 1.06) + .2 * h(.698, .97))                 # 和画面上垫片弹两下的时刻一致
def paper(g): t = tm(.5); return g * _sm(len(t), 4) * (np.repeat(rng.random(len(t) // 300 + 1), 300)[:len(t)] * .7 + .3) * np.sin(np.pi * t / .5) ** 1.5
def gold(g): t = tm(1.8); return g * sum(np.where(t > o, (np.sin(2 * np.pi * f * (t - o)) + .3 * np.sin(4 * np.pi * f * (t - o))) * np.exp(-np.maximum(t - o, 0) * 3.4) * np.minimum(1, np.maximum(t - o, 0) / .012), 0) for o, f in ((0, 523.3), (.1, 659.3), (.2, 784), (.34, 1046.5)))
def door(g): t = tm(.9); return g * (_bd(.9, 250, 900)[:len(t)] * np.sin(np.pi * np.clip(t / .8, 0, 1)) ** 2 * .5 + np.sin(2 * np.pi * 900 * t) * np.exp(-t * 60) * .6)
def lid(g): t = tm(.3); return g * (np.sin(2 * np.pi * 130 * t) * np.exp(-t * 34) + _bd(.3, 300, 3000)[:len(t)] * np.exp(-t * 90) * .5)
def can(g): t = tm(1.0); return g * (_bd(1.0, 500, 2200)[:len(t)] * np.sin(np.pi * np.clip(t / .8, 0, 1)) ** 1.4 * .45 + np.where(t > .82, (np.sin(2 * np.pi * 720 * (t - .82)) + .5 * np.sin(2 * np.pi * 1540 * (t - .82))) * np.exp(-np.maximum(t - .82, 0) * 40), 0))
def scrape(g, d=.8): t = tm(d); return g * (_bd(d, 300, 1500)[:len(t)] * .8 + np.tanh(2 * np.sin(2 * np.pi * (240 * t + 40 * t * t))) * .3) * _ev(t, d, .05, .2)
def marker(g, d=1.0): t = tm(d); return g * _bd(d, 1400, 4200)[:len(t)] * (.3 + .7 * (np.sin(2 * np.pi * 4.3 * t) > -.2)) * _ev(t, d, .05, .2)
def wipe(g, d=1.4): t = tm(d); return g * _bd(d, 500, 2000)[:len(t)] * np.abs(np.sin(2 * np.pi * 1.6 * t)) * _ev(t, d, .1, .3)
def pencil(g): t = tm(.32); return g * _bd(.32, 1800, 5200)[:len(t)] * np.sin(np.pi * t / .32) * (.6 + .4 * np.sin(2 * np.pi * 31 * t))
def shout(g, d=1.8): t = tm(d); return g * sum(np.where(t > o, a * _bn(len(t), 620, 260) * np.exp(-np.maximum(t - o, 0) * 7), 0) for o, a in ((0, 1), (.22, .55), (.44, .3), (.66, .16)))
def glass(g): t = tm(1.1); return g * (sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1490, .5, 8), (2270, .35, 11), (3420, .2, 15))) + _sm(len(t), 4) * np.exp(-t * 180) * .7)
def whistle(g): t = tm(.7); f = np.where(t < .3, 1300 + 1500 * (t / .3), 2100 - 1100 * np.clip((t - .36) / .3, 0, 1)); return g * (np.sin(2 * np.pi * np.cumsum(f) / SR) * .8 + _bn(len(t), 2000, 500) * .16) * np.where(t < .3, np.abs(np.sin(np.pi * t / .3)) ** .6, np.where(t > .36, np.abs(np.sin(np.pi * np.clip((t - .36) / .34, 0, 1))) ** .6, 0))
def whoosh(g): t = tm(.6); return g * _bd(.6, 500, 3200)[:len(t)] * np.sin(np.pi * t / .6) ** 2
def shake(g): t = tm(.3); return g * (np.sin(2 * np.pi * (150 * t - 80 * t * t)) * np.exp(-t * 26) + _sm(len(t), 14) * np.exp(-t * 60))
def rain31(g, d=5.5): t = tm(d); return g * (_bd(d, 900, 5200)[:len(t)] * .8 + _bd(d, 120, 420)[:len(t)] * .3) * _ev(t, d, .7, 2.4)
def steps31(g, d=7.6): t = tm(d); x = np.zeros(len(t)); s = _sm(len(t), 5); return g * sum(np.where(t > o, s * np.exp(-np.maximum(t - o, 0) * 42), 0) * (.7 + .3 * (i % 2)) for i, o in enumerate(np.arange(.1, d - .4, .55)))
def thud(g): t = tm(.5); return g * (np.sin(2 * np.pi * (74 * t - 34 * t * t)) * np.exp(-t * 13) + _sm(len(t), 30) * np.exp(-t * 40) * .9)
K.update({'lake': lambda: lake(.10), 'trainF': lambda: trainF(.075), 'bellR': lambda: bellR(.07), 'gust': lambda: gust(.075), 'cloth': lambda: cloth(.06), 'cut': lambda: cut(.11), 'tinny': lambda: tinny(.05), 'pat': lambda: pat(.26), 'drum': lambda: drum(.26), 'thunk': lambda: thunk(.28), 'step': lambda: step(.15), 'silver': lambda: silver(.05), 'clink': lambda: clink(.10),
          'motor': lambda: motor(.13), 'belt': lambda: belt(.026), 'lock': lambda: lock(.07), 'chi': lambda: chi(.28), 'ding': lambda: ding(.12), 'paper': lambda: paper(.17), 'gold': lambda: gold(.035), 'door': lambda: door(.09), 'lid': lambda: lid(.18), 'can': lambda: can(.10), 'scrape': lambda: scrape(.06), 'marker': lambda: marker(.04), 'wipe': lambda: wipe(.05), 'pencil': lambda: pencil(.075),
          'shout': lambda: shout(.10), 'glass': lambda: glass(.06), 'whistle': lambda: whistle(.05), 'whoosh': lambda: whoosh(.07), 'shake': lambda: shake(.22), 'rain31': lambda: rain31(.05), 'steps31': lambda: steps31(.10), 'thud': lambda: thud(.28)})
