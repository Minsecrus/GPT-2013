# 第二十八章的音效：box 纸箱落地，breeze 暖风，boom 炸开，squish 踩牙膏，scrape 摩擦，ting 一亮，cheer 起哄，knock 叩桌，plug 插 U 盘，lock 上锁
# blind 百叶窗，fanw 散热风声，paper 翻纸，door 推门，slap 拍桌，coin 钱币，low 沉下去，print 打印机，winop 开窗，anvil 铁砧，hum 三相电，flood 水漫上来
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def box(g):
    t = tm(.4); return g * (np.sin(2 * np.pi * (96 * t - 50 * t * t)) * np.exp(-t * 17) + _nz(.4, 180, 1400)[:len(t)] * np.exp(-t * 34) * .7)
def breeze(g, d=3.4):
    t = tm(d); return g * _nz(d, 180, 1300)[:len(t)] * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2 * (.75 + .25 * np.sin(2 * np.pi * .9 * t))
def boom(g):
    t = tm(.9); return g * (np.sin(2 * np.pi * (74 * t - 24 * t * t)) * np.exp(-t * 7) + _nz(.9, 300, 3000)[:len(t)] * np.exp(-t * 13) * .5)
def squish(g):
    t = tm(.42); return g * _nz(.42, 500, 2600)[:len(t)] * np.sin(np.pi * t / .42) ** .8 * (.6 + .4 * np.sin(2 * np.pi * 24 * t))
def scrape(g, d=1.1):
    t = tm(d); return g * _nz(d, 700, 3200)[:len(t)] * (.45 + .55 * np.abs(np.sin(2 * np.pi * 2.1 * t))) * _env(t, d, .05, .35)
def ting(g):
    t = tm(.8); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((1319, .5, 7), (1976, .35, 9), (2637, .2, 12)))
def cheer(g, d=1.8):
    t = tm(d); return g * _nz(d, 350, 1900)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * 5.3 * t + 2 * np.sin(2 * np.pi * .9 * t))) * _env(t, d, .25, .9)
def knock(g):
    t = tm(.18); return g * (np.sin(2 * np.pi * 310 * t) * np.exp(-t * 60) + np.sin(2 * np.pi * 172 * t) * np.exp(-t * 42) * .7)
def plug(g):
    t = tm(.2); return g * (_nz(.2, 900, 4200)[:len(t)] * np.exp(-t * 70) + np.where(t > .05, np.sin(2 * np.pi * 640 * (t - .05)) * np.exp(-np.maximum(t - .05, 0) * 70), 0) * .6)
def lock(g):
    t = tm(.4); return g * sum(np.where(t > o, (np.sin(2 * np.pi * f * (t - o)) * .6 + np.sin(2 * np.pi * f * 2.3 * (t - o)) * .3) * np.exp(-np.maximum(t - o, 0) * 60), 0) for o, f in ((0, 1500), (.12, 900)))
def blind(g, d=.9):
    t = tm(d); return g * _nz(d, 1200, 5200)[:len(t)] * (np.sin(2 * np.pi * 19 * t) > 0) * _env(t, d, .04, .3)
def fanw(g, d=5.2):
    t = tm(d); return g * (_nz(d, 120, 900)[:len(t)] + .25 * np.sin(2 * np.pi * 182 * t)) * _env(t, d, .9, 1.4) * (.85 + .15 * np.sin(2 * np.pi * 1.1 * t))
def paper(g):
    t = tm(.5); return g * _nz(.5, 1400, 6500)[:len(t)] * np.sin(np.pi * t / .5) ** 2 * (.6 + .4 * np.sin(2 * np.pi * 17 * t))
def door(g):
    t = tm(.9); return g * (_nz(.9, 250, 900)[:len(t)] * np.sin(np.pi * np.clip(t / .8, 0, 1)) ** 2 * .5 + np.where(t > .02, np.sin(2 * np.pi * 900 * t) * np.exp(-t * 60), 0) * .6)
def slap(g):
    t = tm(.3); return g * (_nz(.3, 400, 5000)[:len(t)] * np.exp(-t * 52) + np.sin(2 * np.pi * 150 * t) * np.exp(-t * 30) * .7)
def coin(g):
    t = tm(.4); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((2093, .5, 14), (3136, .35, 18), (4699, .2, 24)))
def low(g):
    t = tm(1.4); return g * np.sin(2 * np.pi * (112 * t - 26 * t * t)) * _env(t, 1.4, .05, 1.0)
def prn(g, d=2.0):
    t = tm(d); return g * (_nz(d, 600, 2600)[:len(t)] * (.4 + .6 * (np.sin(2 * np.pi * 7.5 * t) > .1)) + .2 * np.sin(2 * np.pi * 240 * t)) * _env(t, d, .1, .4)
def winop(g):
    t = tm(1.0); return g * (_nz(1.0, 300, 1400)[:len(t)] * np.sin(np.pi * t) ** 2 + np.where(t > .06, np.sin(2 * np.pi * 760 * t) * np.exp(-t * 34), 0) * .5)
def anvil(g):
    t = tm(1.3); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((523, .5, 4), (1180, .35, 6), (1874, .2, 8), (2790, .1, 11)))
def hum(g, d=2.6):
    t = tm(d); return g * (np.sin(2 * np.pi * 50 * t) + .5 * np.sin(2 * np.pi * 100 * t) + .25 * np.sin(2 * np.pi * 150 * t)) * _env(t, d, .4, .8)
def flood(g, d=3.0):
    t = tm(d); return g * _nz(d, 90, 1100)[:len(t)] * np.clip(t / 2, 0, 1) * np.clip((d - t) / .7, 0, 1) * (.8 + .2 * np.sin(2 * np.pi * .8 * t))
K.update({'box': lambda: box(.2), 'breeze': lambda: breeze(.075), 'boom': lambda: boom(.2), 'squish': lambda: squish(.12), 'scrape': lambda: scrape(.08), 'ting': lambda: ting(.09), 'cheer': lambda: cheer(.09), 'knock': lambda: knock(.22), 'plug': lambda: plug(.16), 'lock': lambda: lock(.13),
          'blind': lambda: blind(.09), 'fanw': lambda: fanw(.09), 'paper': lambda: paper(.11), 'door': lambda: door(.1), 'slap': lambda: slap(.24), 'coin': lambda: coin(.06), 'low': lambda: low(.17), 'print': lambda: prn(.075), 'winop': lambda: winop(.1), 'anvil': lambda: anvil(.11), 'hum': lambda: hum(.07), 'flood': lambda: flood(.13)})
