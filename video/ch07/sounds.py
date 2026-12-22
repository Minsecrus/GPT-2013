def heart(g):                                 # 心跳：一重一轻两下低频
    t = tm(.9); f = lambda o, a, h: np.where(t > o, a * np.sin(2 * np.pi * h * (t - o)) * np.exp(-np.maximum(t - o, 0) * 15), 0)
    return g * (f(0, 1, 52) + f(.24, .62, 64)) * np.minimum(1, t / .004)
K['heart'] = lambda: heart(.42)
