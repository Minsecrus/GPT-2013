# 本章音效。克制：安静的地方就让它安静，只有动作到了才响一下
def _nz(d, lo, hi):                           # 一段带通噪声，峰值 1
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > lo) & (f < hi)), n); return x / np.abs(x).max()
def _env(t, d, a, b): return np.minimum(1, t / a) * np.clip((d - t) / b, 0, 1)
def _hits(t, L):                              # L = [(时刻, 频率, 衰减, 响度), …]
    return sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, f, k, a in L)
def _pad(d, F, a, b): t = tm(d); return sum(np.sin(2 * np.pi * f * t + .4 * np.sin(2 * np.pi * .23 * t + i)) * g for i, (f, g) in enumerate(F)) * _env(t, d, a, b)
def dawn(g): return g * _pad(4.6, ((147, .5), (220, .4), (294, .3), (440, .16)), 1.6, 2.2)
def air(g): t = tm(2.0); return g * _nz(2.0, 1800, 6000)[:len(t)] * np.sin(np.pi * t / 2.0) ** 2
def door(g): t = tm(.5); return g * (np.sin(2 * np.pi * (96 * t - 40 * t * t)) * np.exp(-t * 14) + _nz(.5, 200, 2200)[:len(t)] * np.exp(-t * 42) * .5)
def car(g, d): t = tm(d); return g * (np.tanh(1.6 * np.sin(2 * np.pi * 47 * t + .8 * np.sin(2 * np.pi * 3.1 * t))) * .3 + _nz(d, 40, 320)[:len(t)] * .6) * _env(t, d, 1.2, 2.6)
def brake(g): t = tm(1.6); return g * _nz(1.6, 300, 1500)[:len(t)] * _env(t, 1.6, .3, 1.1)
def glow(g): return g * _pad(4.0, ((262, .4), (392, .32), (523, .26), (784, .12)), 1.1, 2.4)
def hum(g, d): t = tm(d); return g * (np.sin(2 * np.pi * 196 * t) * .5 + np.sin(2 * np.pi * 392.7 * t) * .22 + np.sin(2 * np.pi * 98 * t) * .4) * (.75 + .25 * np.sin(2 * np.pi * 5.6 * t)) * _env(t, d, 1.2, .9)
def pluck(g): t = tm(3.4); return g * sum(np.sin(2 * np.pi * 196 * k * t * (1 + .0002 * k * k)) * np.exp(-t * (1.1 + .5 * k)) / k for k in range(1, 7))
def fire(g): t = tm(3.0); return g * _nz(3.0, 80, 900)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * 7 * t) * np.sin(2 * np.pi * 1.3 * t)) * _env(t, 3.0, .6, 1.2)
def close(g):                                 # 光收束：往下滑，然后一片静
    d = 1.2; t = tm(d); return g * (np.sin(2 * np.pi * (520 * t - 190 * t * t)) * .4 + _nz(d, 500, 4000)[:len(t)] * .4) * (t / d) ** 1.6 * np.clip((d - t) / .05, 0, 1)
def room(g, d): t = tm(d); return g * (np.sin(2 * np.pi * 50 * t) * .4 + np.sin(2 * np.pi * 100 * t) * .2 + _nz(d, 60, 400)[:len(t)] * .5) * _env(t, d, 2.5, 5)
def relay(g): t = tm(.2); return g * _hits(t, [(0, 1900, 90, .7), (.012, 640, 60, .6)])
def boot(g): t = tm(1.2); return g * _nz(1.2, 200, 1600)[:len(t)] * np.minimum(1, t / .7) * np.clip((1.2 - t) / .4, 0, 1)
def die(g):                                   # 那根线收掉：心跳似的一个音，越来越低、越来越轻
    d = 2.8; t = tm(d); return g * np.sin(2 * np.pi * (392 * t - 62 * t * t)) * np.exp(-t * 1.1) * np.minimum(1, t / .02) * np.clip((d - t) / .5, 0, 1)
def mclk(g): t = tm(.12); return g * _hits(t, [(0, 2400, 160, .7), (.055, 1900, 190, .5)])
def enter(g): t = tm(.16); return g * (_nz(.16, 400, 5000)[:len(t)] * np.exp(-t * 130) * .7 + np.sin(2 * np.pi * 140 * t) * np.exp(-t * 60))
def blip(g): t = tm(.5); return g * np.sin(2 * np.pi * 330 * t) * np.exp(-t * 6) * np.clip((.46 - t) / .04, 0, 1) * np.minimum(1, t / .01)
def chi(g):                                   # 和第二十二集同一声「嗤」，只是被掐断了
    t = tm(.4); return g * (_nz(.4, 2600, 7200)[:len(t)] * np.exp(-t * 15) * np.minimum(1, t / .004) + np.sin(2 * np.pi * 1450 * t) * np.exp(-t * 420) * .5)
def link(g): t = tm(.6); return g * _hits(t, [(0, 880, 12, .6), (.13, 1318, 11, .7)])
def erase(g): t = tm(3.2); return g * _nz(3.2, 300, 2600)[:len(t)] * (.35 + .65 * np.abs(np.sin(2 * np.pi * 1.5 * t))) * _env(t, 3.2, .1, .3)
def chim(g): t = tm(2.6); return g * _hits(t, [(0, 1047, 2.2, .4), (0, 1568, 2.8, .26), (0, 2093, 4, .14)]) * np.minimum(1, t / .01)
def warm(g): return g * _pad(6.0, ((131, .4), (196, .36), (262, .32), (330, .24), (392, .16)), 1.8, 3.2)
def drop(g): t = tm(.5); return g * np.sin(2 * np.pi * (900 * t + 1500 * t * t)) * np.exp(-t * 26) * np.minimum(1, t / .004)
def pop(g): t = tm(.3); return g * np.sin(2 * np.pi * (520 * t - 700 * t * t)) * np.exp(-t * 20)
def fold(g): t = tm(.6); return g * _nz(.6, 900, 5200)[:len(t)] * np.sin(np.pi * t / .6) ** 2
def bin_(g): t = tm(.4); return g * (_hits(t, [(0, 210, 24, .8), (0, 540, 40, .3)]) + _nz(.4, 300, 3000)[:len(t)] * np.exp(-t * 34) * .5)
def hang(g): t = tm(.5); return g * sum(np.where((t > o) & (t < o + .12), np.sin(2 * np.pi * 450 * t), 0) for o in (0, .22))
def ring(g, d): t = tm(d); return g * np.sin(2 * np.pi * 450 * t) * _env(t, d, .015, .02)      # 回铃音 450 赫兹
def pick(g): t = tm(.25); return g * (_nz(.25, 500, 4500)[:len(t)] * np.exp(-t * 55) + np.sin(2 * np.pi * 300 * t) * np.exp(-t * 60) * .5)
def rattle(g): t = tm(1.9); return g * np.tanh(2 * np.sin(2 * np.pi * 60 * t)) * (.6 + .4 * np.sin(2 * np.pi * 13 * t)) * _env(t, 1.9, .1, .5) + g * .3 * _nz(1.9, 300, 2000)[:len(t)] * _env(t, 1.9, .1, .5)
def stair(g): t = tm(.22); return g * (np.sin(2 * np.pi * (118 - 50 * t) * t) * np.exp(-t * 36) + _nz(.22, 500, 3200)[:len(t)] * np.exp(-t * 70) * .4)
def foot(g): t = tm(.2); return g * (np.sin(2 * np.pi * (92 - 30 * t) * t) * np.exp(-t * 34) + _nz(.2, 300, 2400)[:len(t)] * np.exp(-t * 60) * .45)
def pant(g):                                  # 一呼一吸
    t = tm(.78); return g * (_nz(.78, 700, 2600)[:len(t)] * np.sin(np.pi * np.clip(t / .34, 0, 1)) ** 2 + _nz(.78, 1500, 4200)[:len(t)] * np.sin(np.pi * np.clip((t - .42) / .34, 0, 1)) ** 2 * .6)
def gust(g): t = tm(2.6); return g * _nz(2.6, 150, 1100)[:len(t)] * np.sin(np.pi * t / 2.6) ** 2
def curt(g): t = tm(1.1); return g * _nz(1.1, 700, 4200)[:len(t)] * np.abs(np.sin(2 * np.pi * 2.3 * t)) ** .7 * _env(t, 1.1, .05, .6)
def boil(g, d): t = tm(d); return g * (_nz(d, 200, 900)[:len(t)] * .6 + _nz(d, 2500, 7000)[:len(t)] * .25) * (.75 + .25 * np.sin(2 * np.pi * 4.7 * t)) * _env(t, d, 1.2, 4)
def pour(g): t = tm(1.3); return g * _nz(1.3, 500, 2600)[:len(t)] * (.6 + .4 * np.sin(2 * np.pi * (9 + 5 * t) * t)) * _env(t, 1.3, .08, .4)
def lamp(g): t = tm(.14); return g * _hits(t, [(0, 1500, 120, .6), (.02, 420, 70, .7)])
def shut(g): t = tm(.2); return g * np.sin(2 * np.pi * (640 * t - 1100 * t * t)) * np.exp(-t * 22) * np.minimum(1, t / .004)
def note(g): t = tm(1.0); return g * _hits(t, [(0, 784, 6, .5), (.12, 1175, 5, .5)])
def send(g): t = tm(.9); return g * (_nz(.9, 800, 5000)[:len(t)] * np.sin(np.pi * t / .9) ** 2 * .6 + np.sin(2 * np.pi * (500 * t + 420 * t * t)) * np.exp(-t * 5) * .4 * np.minimum(1, t / .02))
def lid(g): t = tm(.25); return g * (np.sin(2 * np.pi * 150 * t) * np.exp(-t * 40) + _nz(.25, 300, 2000)[:len(t)] * np.exp(-t * 70) * .5)
def land(g): t = tm(3.2); return g * _hits(t, [(0, 1568, 1.8, .34), (.05, 2349, 2.4, .2), (.1, 784, 1.5, .24)]) * np.minimum(1, t / .02)
def end(g): return g * _pad(8.4, ((131, .4), (196, .34), (262, .3), (392, .18), (523, .1)), 2.6, 4.2)
_L = {'dawn41': (dawn, .05), 'air41': (air, .04), 'door41': (door, .22), 'brake41': (brake, .05), 'glow41': (glow, .05), 'pluck41': (pluck, .07), 'fire41': (fire, .06), 'close41': (close, .07), 'relay41': (relay, .2), 'boot41': (boot, .05), 'die41': (die, .07),
      'mclk41': (mclk, .2), 'enter41': (enter, .24), 'blip41': (blip, .06), 'chi41': (chi, .2), 'link41': (link, .08), 'erase41': (erase, .06), 'chim41': (chim, .06), 'warm41': (warm, .05), 'drop41': (drop, .1), 'pop41': (pop, .2), 'fold41': (fold, .08), 'bin41': (bin_, .24),
      'hang41': (hang, .05), 'pick41': (pick, .14), 'rattle41': (rattle, .045), 'stair41': (stair, .24), 'foot41': (foot, .24), 'pant41': (pant, .05), 'gust41': (gust, .1), 'curt41': (curt, .08), 'pour41': (pour, .08), 'lamp41': (lamp, .2), 'shut41': (shut, .12), 'note41': (note, .07), 'send41': (send, .08), 'lid41': (lid, .22), 'land41': (land, .07), 'end41': (end, .055)}
K.update({k: (lambda f=f, g=g: f(g)) for k, (f, g) in _L.items()})
# 要按长度生成的几种：事件里的 d 秒数从 events.json 里取，同一种按先后次序发
_D = {'car41': (car, .05), 'hum41': (hum, .04), 'room41': (room, .03), 'ring41': (ring, .05), 'boil41': (boil, .035)}
def _seq(k, f, g):
    L = [e['d'] for e in json.loads((out / 'events.json').read_text('utf-8')) if e['k'] == k]; it = iter(L); return lambda: f(g, next(it))
K.update({k: _seq(k, f, g) for k, (f, g) in _D.items()})
