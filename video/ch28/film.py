# 阅读馆的光影序列：列任务 → 叫 Blender 渲染（house.py）→ 打包成 out/ch28/film.js，供分镜按时间取帧
# 用法：python video/ch28/film.py [序列名 …] [--pack]    已有的帧不重渲
import base64, json, pathlib, subprocess, sys
sys.stdout.reconfigure(encoding='utf-8'); here = pathlib.Path(__file__).resolve().parent; out = here.parent / 'out/ch28/film'; out.mkdir(parents=True, exist_ok=True)
def rp(x, T):
    if x <= T[0][0]: return T[0][1]
    for (a, p), (b, q) in zip(T, T[1:]):
        if x <= b: return p + (q - p) * (x - a) / (b - a)
    return T[-1][1]
WE, WW = [(7.4, 1.6), (7.8, .8), (8.6, 0), (10, -.7), (12, -1.1), (14, -.7), (15.5, 0), (16, .9), (16.3, 1.8)], [(8, 4700), (9.5, 5000), (11.5, 5700), (14, 5700), (15.5, 5500)]
ME, MS = [(5, 1.2), (7, .1), (9, -.7), (12, -1), (15, -.7), (17, -.1), (18.2, .6), (18.7, 1.5), (19, 2.6), (19.15, 3)], [(16, 1), (18, .6), (18.6, .6), (19, 1)]
seq = lambda n, a, b, f: [f(a + (b - a) * i / (n - 1), i) for i in range(n)]
win = lambda cam, h, **k: dict(cam=cam, date='12-22', hour=round(h, 4), ev=round(rp(h, WE) + k.pop('de', 0), 3), wb=rp(h, WW), **k)
may = lambda cam, h, **k: dict(cam=cam, date='05-20', hour=round(h, 4), ev=round(rp(h, ME) + k.pop('de', 0), 3), sky=round(rp(h, MS), 3), wb=6400, **k)
Q = {'W': seq(112, 7.5, 16.2, lambda h, i: win('hall', h)),                                     # 冬至一整天，大厅
     'M': seq(100, 5.0, 19.15, lambda h, i: may('hall', h)),                                    # 五月一整天，大厅
     'A': seq(44, 7.95, 9.9, lambda h, i: win('arc', h, de=-.15)),                              # 冬至清晨，拱廊
     'S': seq(28, 10.6, 12.6, lambda h, i: win('shelf', h, de=.1)),                             # 冬至正午，书架
     'T': seq(40, 17.0, 18.75, lambda h, i: may('west', h, de=-.55)),                           # 五月傍晚，二楼西侧长桌
     'H': seq(36, 17.6, 18.85, lambda h, i: may('hall', h)),                                    # 五月傍晚，大厅
     'C': seq(30, 14.5, 15.9, lambda h, i: win('stair', h, de=-.15)),                           # 冬至下午，楼梯
     'D': [win('stair', 15.5, de=-.15, deep=round(.3 * i / 8, 4)) for i in range(9)],            # 百叶从 0.55 米加深到 0.85 米
     'N': [dict(win('hall', 9.0), spp=2 ** i, dn=0, q=92) for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 10)],   # 每像素采样数 1、2、4 … 1024，不降噪
     'V': [dict(win('arc', 15.0), spp=i, dn=0) for i in (1, 2, 3)],                              # 旧笔记本上那张满是噪点的图
     'P': [dict(win('step', 15.5), spp=256, w=1920, h=1080, spot=1), dict(win('stair', 15.5, de=-.15), spp=256, w=1920, h=1080, spot=1), dict(may('hall', 19.05), spp=192, w=1920, h=1080), dict(may('out2', 18.0, de=-1.1), spp=128, w=1920, h=1080), dict(win('out', 9.2, de=-1), spp=128, w=1920, h=1080), dict(may('out', 16.5, de=-1.1), spp=128, w=1920, h=1080), dict(win('arc', 8.6, de=-.15), spp=192, w=1920, h=1080), dict(may('hall', 18.2), spp=192, w=1920, h=1080), dict(win('step', 15.5), spp=192, w=1920, h=1080, deep=.3), dict(may('out2', 19.1, de=-1), spp=128, w=1920, h=1080)]}
names = [a for a in sys.argv[1:] if not a.startswith('--')] or list(Q); jobs = [dict(j, out=str(out / f'{n}{i:03d}.jpg').replace('\\', '/'), spp=j.get('spp', 48)) for n in names for i, j in enumerate(Q[n])]; jobs = [j for j in jobs if not pathlib.Path(j['out']).exists()]
if jobs:
    f = out / '_jobs.json'; f.write_text(json.dumps(jobs), 'utf-8'); print(len(jobs), '帧', flush=True)
    p = subprocess.Popen(['C:/Program Files/Blender Foundation/Blender 5.2/blender.exe', '-b', '--python', str(here / 'house.py'), '--', str(f)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    for l in p.stdout:
        if 'Error' in l and 'cycles  ' not in l or l.startswith(('SPOT', 'Traceback')) : print(l.strip(), flush=True)
if '--pack' in sys.argv:                                 # 转成 WebP 再内嵌：同样清楚，体积小得多，页面打开快
    from io import BytesIO
    from PIL import Image
    def enc(p): b = BytesIO(); Image.open(p).save(b, 'WEBP', quality=72 if p.name[0] in 'NV' else 84, method=4); return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()
    r = {n: [enc(p) for i in range(len(Q[n])) if (p := out / f'{n}{i:03d}.jpg').exists()] for n in Q}
    (out.parent / 'film.js').write_text('window.FILM=' + json.dumps(r) + ';', 'utf-8'); print({n: len(v) for n, v in r.items()}, round((out.parent / 'film.js').stat().st_size / 1e6, 1), 'MB')
