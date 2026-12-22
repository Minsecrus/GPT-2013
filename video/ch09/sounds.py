# 第九章的音效：水滴（涟漪）、远处的烟花、翻书、合上笔记本、拍门
def drop(g): t = tm(.9); return g * np.sin(2 * np.pi * (430 * t + 26 * (1 - np.exp(-t * 22)))) * np.exp(-t * 6.5) * np.minimum(1, t / .004)
def boom(g):                                  # 隔着玻璃的闷响：低频一沉，后面跟一点散开的细碎声
    t = tm(2.2); x = rng.standard_normal(len(t)); x = np.convolve(x, np.ones(60) / 60, 'same'); return g * (np.sin(2 * np.pi * (52 * t + 3 * (1 - np.exp(-t * 14)))) * np.exp(-t * 4) + 1.6 * x * np.exp(-t * 5) + .5 * x * np.exp(-((t - .75) / .3) ** 2))
def leaf(g):                                  # 翻书页
    t = tm(.42); x = rng.standard_normal(len(t)); x = x - np.convolve(x, np.ones(10) / 10, 'same'); return g * x * (np.exp(-((t - .1) / .06) ** 2) + .6 * np.exp(-((t - .27) / .05) ** 2))
def lid(g): t = tm(.25); return g * (np.sin(2 * np.pi * 120 * t) * np.exp(-t * 40) + .25 * rng.standard_normal(len(t)) * np.exp(-t * 90))
def knock(g): t = tm(.3); return g * (np.sin(2 * np.pi * 105 * t) * np.exp(-t * 30) + .3 * np.sin(2 * np.pi * 260 * t) * np.exp(-t * 55))
K.update({'drop': lambda: drop(.10), 'boom': lambda: boom(.20), 'leaf': lambda: leaf(.10), 'lid': lambda: lid(.25), 'knock': lambda: knock(.22)})
