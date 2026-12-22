# 本章音效：倒水、水磨石上的脚步、门禁卡铁环、指节敲桌
def _pour(d=3.2):                              # 往纸杯里冲水：水面越高，共鸣越尖
    n = int(d * SR); t = np.arange(n) / SR; x = rng.standard_normal(n); lo = np.convolve(x, np.ones(24) / 24, 'same')
    ph = 2 * np.pi * np.cumsum(420 + 520 * (t / d) ** 1.6) / SR; w = np.convolve(rng.standard_normal(n), np.ones(900) / 900, 'same') * 30
    return .16 * (lo * 1.6 + .5 * lo * np.sin(ph) * 3 + .10 * np.sin(ph) * w) * np.minimum(1, t / .25) * np.minimum(1, (d - t) / .5)
def _step():                                   # 鞋底叩水磨石，带一点楼道回响
    t = tm(.7); hit1 = np.sin(2 * np.pi * 210 * t) * np.exp(-t * 60) + rng.standard_normal(len(t)) * np.exp(-t * 300) * .5; e = int(.11 * SR); r = np.zeros(len(t)); r[e:] = hit1[:-e] * .28; e2 = int(.23 * SR); r[e2:] += hit1[:-e2] * .12
    return .13 * (hit1 + r)
def _ring():                                   # 铁环碰卡片
    t = tm(.8); return .035 * sum(np.where(t > o, np.sin(2 * np.pi * f * (t - o)) * np.exp(-np.maximum(t - o, 0) * 16), 0) for o, f in ((0, 4100), (.07, 5250), (.16, 3700), (.29, 4700)))
def _knock():                                  # 指节敲桌面，两下
    t = tm(.5); return .30 * sum(np.where(t > o, (np.sin(2 * np.pi * 165 * (t - o)) + .4 * np.sin(2 * np.pi * 390 * (t - o))) * np.exp(-np.maximum(t - o, 0) * 55), 0) for o in (0, .17))
K.update(pour=_pour, step=_step, ring=_ring, knock=_knock)
