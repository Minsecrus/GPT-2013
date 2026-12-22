# 旁白 + 代码合成的音效 -> out/<场景>/mix.wav（事件来自同目录 events.json）
import json, pathlib, sys, wave
import numpy as np
out = pathlib.Path(__file__).resolve().parent / 'out' / sys.argv[1]; SR = 48000; rng = np.random.default_rng(2013)
with wave.open(str(out / 'voice.wav')) as w: v = np.frombuffer(w.readframes(w.getnframes()), '<i2') / 32768
n = len(v); fx = np.zeros(n + SR * 3); tm = lambda d: np.arange(int(d * SR)) / SR
def key(g):                                   # 键盘：短噪声 + 低频触底
    t = tm(.07); x = rng.standard_normal(len(t)); x = x - np.convolve(x, np.ones(9) / 9, 'same')
    return g * (x * np.exp(-t * 260) * .5 + np.sin(2 * np.pi * (170 + 25 * rng.random()) * t) * np.exp(-t * 85) * .6)
def hit(g): t = tm(1.6); return g * np.sin(2 * np.pi * (46 * t + 5 * (1 - np.exp(-t * 18)))) * np.exp(-t * 3.2)
def fade(g): t = tm(.6); return g * np.sin(2 * np.pi * (520 * t - 260 * t * t)) * np.exp(-t * 7)
def tick(g):                                  # 暖气片：短促的金属声
    t = tm(.35); return g * sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((1870, .5, 38), (2950, .35, 52), (640, .6, 30)))
def win(g):                                   # 胜利音效：三个上行的短音
    t = tm(1.2); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 5), 0) for f, o in ((392, 0), (523, .14), (659, .28)))
def buzz(g):                                  # 手机震动：低频方波，两短一长
    t = tm(1.0); on = ((t < .22) | ((t > .32) & (t < .54)) | (t > .64)).astype(float); on = np.convolve(on, np.ones(480) / 480, 'same')
    return g * on * np.tanh(3 * np.sin(2 * np.pi * 148 * t)) * (.8 + .2 * np.sin(2 * np.pi * 23 * t))
def beep(g): t = tm(.16); return g * np.sin(2 * np.pi * 1950 * t) * np.minimum(1, np.minimum(t, .16 - t) / .006)
def chalk(g): t = tm(.09); return g * (rng.standard_normal(len(t)) * np.exp(-t * 190) * .4 + np.sin(2 * np.pi * 1150 * t) * np.exp(-t * 95) * .6)
def bell(g): t = tm(.9); return g * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 7), 0) for o in (0, .13) for f in (2630, 3950))
def shutter(g): t = tm(.22); return g * sum(np.where(t > o, (rng.standard_normal(len(t)) * .6 + np.sin(2 * np.pi * 2300 * t)) * np.exp(-np.maximum(t - o, 0) * 230), 0) for o in (0, .085))
def crunch(g):                                # 踩雪：成簇的细碎噪声
    t = tm(.28); x = rng.standard_normal(len(t)); x = x - np.convolve(x, np.ones(14) / 14, 'same'); x *= np.repeat(rng.random(len(t) // 90 + 1) > .4, 90)[:len(t)]
    return g * x * (np.exp(-((t - .07) / .045) ** 2) + .7 * np.exp(-((t - .18) / .04) ** 2))
def wind(d):                                  # 持续的风声，d 秒，首尾淡入淡出
    n = int(d * SR); t = np.arange(n) / SR; F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    x = np.fft.irfft(F * (f / (f + 90)) / (1 + (f / 420) ** 2), n); x /= np.abs(x).max()
    return x * (.55 + .3 * np.sin(2 * np.pi * t / 9.3) + .15 * np.sin(2 * np.pi * t / 3.7 + 1)) * np.minimum(1, t / 4) * np.minimum(1, (d - t) / 4)
def whir(d, v):                               # 机箱风扇：d 秒，v 越大转得越尖
    n = int(d * SR); t = np.arange(n) / SR; ph = 2 * np.pi * np.cumsum(170 + 640 * v * (1 - np.exp(-t * 1.6)) + 9 * np.sin(2 * np.pi * 5.3 * t)) / SR
    x = np.convolve(rng.standard_normal(n), np.ones(7) / 7, 'same'); return (.5 * np.sin(ph) + .3 * np.sin(2.01 * ph) + .16 * np.sin(3.02 * ph) + .5 * x) * np.minimum(1, t / .5) * np.minimum(1, (d - t) / .8)
K = {'shutter': lambda: shutter(.22), 'crunch': lambda: crunch(.20), 'buzz': lambda: buzz(.10), 'beep': lambda: beep(.10), 'chalk': lambda: chalk(.30), 'bell': lambda: bell(.035), 'tick': lambda: tick(.22), 'win': lambda: win(.07), 'hit2': lambda: hit(.16), 'key': lambda: key(.16), 'del': lambda: key(.22), 'hit': lambda: hit(.5), 'out': lambda: fade(.07)}
own = out.parent.parent / sys.argv[1] / 'sounds.py'                    # 某一章自己的音效：在 sounds.py 里往 K 加函数即可
if own.exists(): exec(compile(own.read_text('utf-8'), str(own), 'exec'))
ev = json.loads((out / 'events.json').read_text('utf-8'))
for e in ev:
    x = (wind(e['d']) if e['k'] == 'wind' else whir(e['d'], e['v']) if e['k'] == 'whir' else K[e['k']]()) * e.get('g', 1); i = max(0, int(e['t'] * SR)); fx[i:i + len(x)] += x
t = np.arange(n) / SR
bed = .020 * (np.sin(2 * np.pi * 55 * t) + .6 * np.sin(2 * np.pi * 82.5 * t + .6 * np.sin(.31 * t))) * (.75 + .25 * np.sin(2 * np.pi * t / 17))
gate = np.ones(n)                             # 低音在每次重击前和连续删除时让位，留出真正的安静
for e in ev:
    if e['k'] == 'hit': gate[max(0, int((e['t'] - .8) * SR)):int(e['t'] * SR)] = 0
    if e['k'] == 'del': gate[max(0, int((e['t'] - .3) * SR)):int((e['t'] + .5) * SR)] = 0
k = int(.12 * SR); gate = np.convolve(np.pad(gate, (k // 2, k - k // 2 - 1), 'edge'), np.ones(k) / k, 'valid') if n < 1e6 else np.interp(t, t[::480], np.convolve(np.pad(gate[::480], 6, 'edge'), np.ones(13) / 13, 'valid'))
m = v + fx[:n] + bed * gate * np.minimum(1, t / 1.5) * np.minimum(1, (n / SR - t) / 2)
peak = np.abs(m).max(); m *= min(1, .89 / peak)
with wave.open(str(out / 'mix.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((m * 32767).astype('<i2').tobytes())
print(f'mix {n / SR:.1f}s, events {len(ev)}, peak before limit {peak:.2f}')
