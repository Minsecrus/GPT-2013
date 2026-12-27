# 第四十章音效。持续的雨、水泵按事件名里的秒数生成（rain_ 外面的雨，rainF 隔着双层门的雨，pump 水泵，dawnb 清晨的鸟和滴水）
# 重点：thunder 贴着避雷针的炸雷；press 空间被按下去；tray 六十多公斤落在钢轨上；brkL 主断路器合闸；amp1–3、row0–16 电流和显存一级一级往上
def _bn(d, lo, hi):
    n = int(d * SR); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * (f / (f + lo)) / (1 + (f / hi) ** 2), n); return x / np.abs(x).max()
def _ev(t, d, a, r): return np.minimum(1, t / a) * np.clip((d - t) / r, 0, 1)
def _ht(t, L): return sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, f, k, a in L)
def _rain(d, lo, hi, g):                                   # 长雨声：十二秒一段循环，接头交叠，省内存
    L = int(12 * SR); x = _bn(13, lo, hi); f = int(SR); y = x[:L].copy(); k = np.linspace(0, 1, f); y[:f] = y[:f] * np.sqrt(k) + x[L:L + f] * np.sqrt(1 - k)
    n = int(d * SR); t = np.arange(n) / SR; z = np.tile(y, n // L + 1)[:n]; return g * z * (.85 + .15 * np.sin(2 * np.pi * t / 7.3)) * _ev(t, d, min(1.5, d / 4), min(1.4, d / 4))
def _pump(d, g):
    t = np.arange(int(d * SR)) / SR; return g * ((np.sin(2 * np.pi * 73 * t) * .6 + np.sin(2 * np.pi * 146 * t) * .28 + np.sin(2 * np.pi * 219 * t) * .1) * (.86 + .14 * np.sin(2 * np.pi * .9 * t)) + _rain(d, 200, 900, .16)) * _ev(t, d, 2.5, 4)
def _dawn(d, g):
    n = int(d * SR); x = np.zeros(n + SR); q = np.random.default_rng(40)
    for o in np.sort(q.uniform(1, d - 2, int(d / 3.4))):
        f = q.uniform(2600, 4200); u = tm(.42); s = sum(np.where((u > b) & (u < b + .1), np.sin(2 * np.pi * (f * (1 + .1 * j) * (u - b) + 1800 * (u - b) ** 2)) * np.sin(np.pi * np.clip((u - b) / .1, 0, 1)) ** 2, 0) for j, b in enumerate((0, .13, .27))); i = int(o * SR); x[i:i + len(s)] += s * q.uniform(.3, 1)
    t = np.arange(n) / SR; return g * x[:n] * _ev(t, d, 1, 3)
for _e in json.loads((out / 'events.json').read_text('utf-8')):
    _k = _e['k']
    if '_' in _k:
        _n, _s = _k.rsplit('_', 1); _d = float(_s); K[_k] = {'rain': lambda d=_d: _rain(d, 600, 4600, .036), 'rainF': lambda d=_d: _rain(d, 90, 480, .040), 'pump': lambda d=_d: _pump(d, .020), 'dawnb': lambda d=_d: _dawn(d, .016)}[_n]
def far(g, d=3.6): t = tm(d); return g * (_bn(d, 20, 95) * np.exp(-((t - .5) / .55) ** 2) + .55 * _bn(d, 20, 70) * np.exp(-((t - 1.8) / .8) ** 2))
def thunder(g, d=8.0):                                     # 比第二十一集那一声更近更重：先一记撕裂，再压下来的低频
    t = tm(d); x = rng.standard_normal(len(t)); c = sum(np.where(t > o, x * np.exp(-np.maximum(t - o, 0) * k) * a, 0) for o, a, k in ((0, 1.2, 30), (.04, .9, 20), (.1, 1, 12), (.21, .6, 8), (.4, .35, 6)))
    return g * (np.convolve(c, np.ones(5) / 5, 'same') * 1.2 + _bn(d, 16, 80) * np.exp(-t * .6) * np.minimum(1, t / .03) * 2.1 + np.sin(2 * np.pi * (46 * t - 5 * t * t)) * np.exp(-t * 2.4) * .8 + .6 * _bn(d, 18, 60) * np.exp(-((t - 2.6) / 1) ** 2)) * np.clip((d - t) / 2, 0, 1)
def press(g, d=1.5): t = tm(d); return g * (np.sin(2 * np.pi * (70 * t - 17 * t * t)) * .8 + _bn(d, 20, 120) * .6) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5
def tray(g, d=4.6):                                        # 重物落在承重导轨上：闷的一下，然后整座钢架低低地响很久
    t = tm(d); return g * (np.sin(2 * np.pi * (62 * t - 22 * np.minimum(t, .6) ** 2)) * np.exp(-t * 6) * 1.1 + _bn(d, 60, 700) * np.exp(-t * 26) * .9 + _ht(t, [(0, 87, 1.5, .42), (0, 131, 1.7, .3), (0, 196.5, 2.1, .2), (.01, 311, 2.8, .13), (.01, 467, 3.6, .07), (.02, 742, 5, .04)])) * np.minimum(1, t / .003) * np.clip((d - t) / 1.4, 0, 1)
def brkL(g): t = tm(1.6); return g * (_bn(1.6, 300, 4200) * np.exp(-t * 70) * 1.1 + np.sin(2 * np.pi * (96 * t - 50 * np.minimum(t, .4) ** 2)) * np.exp(-t * 11) + _ht(t, [(.02, 182, 9, .4), (.02, 410, 14, .22), (.045, 1240, 40, .3), (.05, 88, 6, .4)]))
def brk(g): t = tm(.5); return g * (_ht(t, [(0, 120, 26, 1), (0, 860, 60, .4), (.035, 95, 24, .8)]) + _bn(.5, 500, 4000) * np.exp(-t * 90) * .7)
def latch(g): t = tm(1.4); return g * (_ht(t, [(-.0, 1500, 60, .5), (.0, 260, 9, .7), (.004, 622, 7, .35), (.004, 1046, 9, .22), (.01, 131, 7, .7), (.05, 1870, 40, .2)]) + _bn(1.4, 400, 3800) * np.exp(-t * 60) * .8)
def clk(g): t = tm(.2); return g * _ht(t, [(0, 1500, 80, .7), (.045, 980, 70, .8)])
def clk2(g): t = tm(.5); return g * (_ht(t, [(0, 1650, 70, .7), (.05, 720, 30, .8), (.052, 1980, 60, .4), (.05, 240, 22, .5)]))
def relay(g): t = tm(.25); return g * (_ht(t, [(0, 210, 30, .8), (.012, 1300, 80, .4)]) + _bn(.25, 500, 3000) * np.exp(-t * 110) * .5)
def jit(g): t = tm(.22); return g * np.sin(2 * np.pi * (720 * t + 26 * np.sin(2 * np.pi * 31 * t))) * np.exp(-t * 15)
def flat(g, d=.8): t = tm(d); return g * np.sin(2 * np.pi * 740 * t) * np.minimum(1, t / .01) * np.clip((d - t) / .02, 0, 1)
def cold(g, d=5.0): t = tm(d); return g * (_bn(d, 500, 3200) * .7 + _bn(d, 90, 500) * .5) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.3
def gust(g, d=3.2): t = tm(d); return g * _bn(d, 120, 760) * np.sin(np.pi * t / d) ** 2
def ice(g): t = tm(1.4); return g * sum(np.sin(2 * np.pi * f * t) * a for f, a in ((784, .4), (1175, .3), (1760, .15))) * np.minimum(1, t / .05) * np.exp(-t * 3)
def new(g, d=2.4): t = tm(d); return g * sum(np.sin(2 * np.pi * f * t + 1.5 * np.sin(2 * np.pi * 5 * t) * np.exp(-t * 2)) * a for f, a in ((587, .35), (880, .3), (1319, .18), (1976, .08))) * np.minimum(1, t / .35) * np.clip((d - t) / 1.5, 0, 1)
def gong(g): t = tm(4.0); return g * sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * k) for f, a, k in ((98, .6, 1), (196, .5, 1.3), (392, .3, 1.9), (523, .18, 2.4))) * np.minimum(1, t / .012)
def coin(g): t = tm(.5); return g * _ht(t, [(0, 2093, 14, .5), (0, 3136, 18, .35), (.09, 2637, 14, .5), (.09, 3951, 20, .3)])
def stamp(g): t = tm(.3); return g * (np.sin(2 * np.pi * (140 * t - 90 * t * t)) * np.exp(-t * 24) + _bn(.3, 200, 1800) * np.exp(-t * 70))
def setx(g): t = tm(.3); return g * (np.sin(2 * np.pi * (170 * t - 90 * t * t)) * np.exp(-t * 28) + _bn(.3, 300, 2200) * np.exp(-t * 80) * .7)
def slide(g, d=1.1): t = tm(d); return g * _bn(d, 500, 2600) * _ev(t, d, .15, .3) * (.7 + .3 * np.sin(2 * np.pi * 23 * t))
def slideL(g, d=3.0): t = tm(d); return g * (_bn(d, 180, 900) * .8 + np.sin(2 * np.pi * (94 * t + 5 * t * t)) * .25) * _ev(t, d, .4, .8)
def strain(g, d=1.0): t = tm(d); return g * np.tanh(2 * np.sin(2 * np.pi * (118 * t + 8 * np.sin(2 * np.pi * 7 * t)))) * _ev(t, d, .2, .4)
def cloth(g, d=.7): t = tm(d); return g * _bn(d, 700, 3600) * np.sin(np.pi * t / d) ** 2
def wipe(g, d=1.8): t = tm(d); return g * _bn(d, 900, 5200) * np.sin(np.pi * t / d) ** 1.2 * (.7 + .3 * np.sin(2 * np.pi * 2.3 * t))
def frost(g, d=2.6): t = tm(d); return g * _bn(d, 3000, 9000) * np.repeat(rng.random(len(t) // 700 + 1) ** 3, 700)[:len(t)] * np.sin(np.pi * t / d)
def puff(g, d=.45): t = tm(d); return g * _bn(d, 1500, 7500) * np.minimum(1, t / .008) * np.exp(-t * 11)
def hiss1(g, d=.7): t = tm(d); return g * _bn(d, 2200, 8000) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.4
def hiss(g, d=2.2): t = tm(d); return g * _bn(d, 900, 5000) * _ev(t, d, .2, .5)
def steamL(g, d=5.0): t = tm(d); return g * _bn(d, 900, 4200) * np.sin(np.pi * t / d) ** 1.6
def fill(g, d=2.8): t = tm(d); return g * _bn(d, 180, 1000) * (.6 + .4 * np.sin(2 * np.pi * (3 * t + 1.6 * t * t))) * _ev(t, d, .3, .8)
def valve(g): t = tm(.9); return g * (_bn(.9, 600, 2600) * np.sin(np.pi * np.clip(t / .55, 0, 1)) ** 2 * .5 + _ht(t, [(.55, 330, 22, .8), (.55, 1100, 40, .3)]))
def string(g): t = tm(3.0); return g * sum(np.sin(2 * np.pi * 73.4 * k * t) * np.exp(-t * (.9 + .35 * k)) / k for k in range(1, 9)) * np.minimum(1, t / .004)
def alarm(g): t = tm(1.0); return g * np.sin(2 * np.pi * 880 * t) * ((t % .33) < .2) * np.clip((1 - t) / .1, 0, 1)
def alert(g): t = tm(.9); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 9), 0) for o, f in ((0, 988), (.18, 740), (.36, 988)))
def tick2(g): t = tm(.12); return g * np.sin(2 * np.pi * 1400 * t) * np.exp(-t * 60)
def door(g): t = tm(.5); return g * (_bn(.5, 150, 1100) * np.exp(-t * 14) + _ht(t, [(0, 190, 26, .6)]))
def umb(g): t = tm(.4); return g * (_bn(.4, 300, 2600) * np.exp(-((t - .07) / .05) ** 2) + _ht(t, [(.1, 420, 40, .4)]))
def wiper(g, d=5.5): t = tm(d); return g * _bn(d, 300, 1500) * np.abs(np.sin(2 * np.pi * .6 * t)) ** 3 * _ev(t, d, .3, .8)
def truck(g, d=4.5): t = tm(d); return g * (np.tanh(2 * np.sin(2 * np.pi * 41 * t)) * .5 + _bn(d, 50, 420) * .8) * np.sin(np.pi * t / d) ** 2
def car(g, d=2.4): t = tm(d); return g * (np.tanh(2 * np.sin(2 * np.pi * (52 * t + 7 * t * t))) * .5 + _bn(d, 60, 500) * .6) * _ev(t, d, .4, 1.2)
def bolt(g): t = tm(.5); return g * (_ht(t, [(0, 700, 40, .4), (.13, 210, 22, .9), (.13, 1300, 60, .3)]) + _bn(.5, 300, 2000) * np.exp(-t * 40) * .5)
def gateL(g): t = tm(1.6); return g * (_ht(t, [(0, 74, 9, 1), (.02, 148, 12, .4), (.22, 1350, 60, .4), (.25, 230, 20, .6)]) + _bn(1.6, 80, 600) * np.exp(-t * 14) * .8)
def gateO(g, d=1.4): t = tm(d); return g * (_bn(d, 110, 700) * np.sin(np.pi * t / d) ** 2 * .7 + _ht(t, [(0, 900, 60, .4)]))
def beepc(g): t = tm(.3); return g * _ht(t, [(0, 1760, 14, .6), (.09, 2349, 14, .6)])
def thump(g): t = tm(1.0); return g * (np.sin(2 * np.pi * (56 * t - 14 * t * t)) * np.exp(-t * 11) + np.where(t > .26, np.sin(2 * np.pi * 46 * (t - .26)) * np.exp(-np.maximum(t - .26, 0) * 14), 0) * .7)
def step(g): t = tm(.2); return g * (_bn(.2, 120, 900) * np.exp(-t * 38) + np.sin(2 * np.pi * 88 * t) * np.exp(-t * 40) * .6)
def tap(g): t = tm(.2); return g * _ht(t, [(0, 2400, 60, .5), (0, 900, 50, .5)])
def lathe(g, d=3.0): t = tm(d); return g * (np.sin(2 * np.pi * 240 * t + 2 * np.sin(2 * np.pi * 8 * t)) * .3 + _bn(d, 1800, 6000) * (.6 + .4 * np.sin(2 * np.pi * 8 * t)) * .7) * _ev(t, d, .4, .7)
def breath(g, d=2.0): t = tm(d); return g * _bn(d, 400, 1900) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5
def rubber(g): t = tm(.5); return g * (_bn(.5, 200, 1400) * np.sin(np.pi * t / .5) ** 2 + _ht(t, [(.36, 310, 34, .6)]))
def whirS(g, d=2.6): t = tm(d); return g * (np.sin(2 * np.pi * 330 * t + 3 * np.sin(2 * np.pi * 9 * t)) * .3 + _bn(d, 500, 2600) * .8) * _ev(t, d, .5, .8)
def amp(g, f0, d=1.2): t = tm(d); q = 1 - np.exp(-t * 5); return g * (np.sin(2 * np.pi * (f0 * t + f0 * .5 * (t - q / 5))) * .6 + np.sin(4 * np.pi * (f0 * t + f0 * .5 * (t - q / 5))) * .2) * np.minimum(1, t / .02) * np.clip((d - t) / .6, 0, 1)
def surge(g, d=9.0): t = tm(d); q = np.minimum(1, t / 7); return g * (np.sin(2 * np.pi * np.cumsum(44 + 46 * q ** 2) / SR) * .8 + np.sin(4 * np.pi * np.cumsum(44 + 46 * q ** 2) / SR) * .3 + _bn(d, 40, 260) * .4) * np.minimum(1, t / 1.2) * np.clip((d - t) / 1.8, 0, 1) * (.35 + .65 * q)
def rowx(g, i): t = tm(.5); return g * _ht(t, [(0, 261.6 * 2 ** (i / 8), 9, .7), (0, 523.2 * 2 ** (i / 8), 14, .3)])
def gpux(g): t = tm(.45); return g * _ht(t, [(0, 659, 12, .6), (0, 1319, 18, .3), (0, 110, 14, .5)])
def echo(g): t = tm(.05); return g * np.sin(2 * np.pi * 1900 * t) * np.exp(-t * 120)
def prompt(g): t = tm(.9); return g * _ht(t, [(0, 880, 7, .5), (.1, 1319, 6, .5)])
def enter(g): t = tm(.4); return g * (_bn(.4, 300, 3000) * np.exp(-t * 90) + np.sin(2 * np.pi * (130 * t - 60 * t * t)) * np.exp(-t * 18) + np.where(t > .11, _bn(.4, 600, 4000) * np.exp(-np.maximum(t - .11, 0) * 120), 0) * .5)
def down(g, d=2.0): t = tm(d); return g * np.sin(2 * np.pi * np.cumsum(90 - 22 * t) / SR) * _ev(t, d, .1, 1.2)
def drop(g): t = tm(.35); return g * np.sin(2 * np.pi * (700 * t + 900 * t * t)) * np.exp(-t * 16)
def pencil(g): t = tm(.5); return g * _bn(.5, 1800, 5200) * np.abs(np.sin(2 * np.pi * 4 * t)) * np.sin(np.pi * t / .5)
def swell(g, d=5.6): t = tm(d); return g * (_bn(d, 24, 130) + .5 * _bn(d, 200, 900)) * np.sin(np.pi * t / d) ** 1.6
def lake(g, d=7.0): t = tm(d); return g * _bn(d, 260, 1300) * (.6 + .4 * np.sin(2 * np.pi * .28 * t)) * _ev(t, d, 1.2, 3)
for _k, _g in dict(far=.15, thunder=.46, press=.15, tray=.62, brkL=.52, brk=.14, latch=.42, clk=.10, clk2=.24, relay=.14, jit=.045, flat=.03, cold=.075, gust=.06, ice=.04, new=.07, gong=.12, coin=.045, stamp=.15, slide=.05, slideL=.07, strain=.045, cloth=.07, wipe=.05, frost=.05, puff=.10, hiss1=.05, hiss=.035, steamL=.045, fill=.06, valve=.08, string=.07, alarm=.035, alert=.055, door=.12, umb=.10, wiper=.035, truck=.06, car=.055, bolt=.12, gateL=.15, gateO=.08, beepc=.045, thump=.24, step=.10, tap=.05, lathe=.03, breath=.05, rubber=.08, whirS=.04, surge=.06, echo=.022, prompt=.055, enter=.13, down=.08, drop=.05, pencil=.05, swell=.13, lake=.045).items():
    K[_k] = (lambda f=globals()[_k], g=_g: f(g))
# 四声重的自己限幅：混音按全片最高的一点整体压低，单独一声太高会把人声一起压小
def _sat(x, c): return c * np.tanh(x / c)
K.update({'thunder': lambda: _sat(np.convolve(thunder(.44), np.ones(9) / 9, 'same'), .26), 'tray': lambda: _sat(tray(.74), .50), 'brkL': lambda: _sat(brkL(.56), .36), 'latch': lambda: _sat(latch(.42), .30)})
K.update({'set': lambda: setx(.13), 'tick': lambda: tick2(.07), 'alarmS': lambda: alarm(.03), 'relayS': lambda: relay(.055), 'brkS': lambda: brk(.15), 'latchS': lambda: latch(.09), 'gpu': lambda: gpux(.075), 'ledt': lambda: tick2(.05), 'amp1': lambda: amp(.06, 98), 'amp2': lambda: amp(.07, 131), 'amp3': lambda: amp(.085, 165, 1.8)})
for _i in range(17): K[f'row{_i}'] = lambda i=_i: rowx(.05, i)
