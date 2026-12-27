# 第一集自己的音效：shuf 塑料拖鞋蹭着水泥地走一步（11:59 李航过来、12:38 晃回去）
def shuf(g):
    t = tm(.42); n = len(t); F = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); x = np.fft.irfft(F * ((f > 260) & (f < 2600)), n); x /= np.abs(x).max()
    e = np.sin(np.pi * np.clip(t / .3, 0, 1)) ** 1.6 * (.75 + .25 * np.sin(2 * np.pi * 31 * t))                     # 蹭过去
    tap = np.where(t > .3, np.sin(2 * np.pi * 150 * (t - .3)) * np.exp(-np.maximum(t - .3, 0) * 70), 0)              # 后跟落地
    return g * (x * e + .8 * tap)
K.update({'shuf': lambda: shuf(.16)})
