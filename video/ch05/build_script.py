import json, pathlib, sys
here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from narration import build
TITLE = '标题：《诚心请教：今晚先锋网抢票系统后端是哪位高人改的？》'
build(5,
  mute={'CentOS 6 / Nginx': 4.0},
  cut={'nginx -t': [('nginx -t', 1.3), ('——语法校验通过。', None)], 'nginx -s reload': [('nginx -s reload', 1.5), ('——工作进程平滑切换，零断连，零报错。', None)], '标题：': [(TITLE, None)], '600、441': [(s, None) for s in ('600、', '441、', '238、', '89、', '14……')]},
  pre={'第五章': 5.2, '七点四十五分': .5, '七点五十分': .9, '墙上的塑料': .7, '七点五十八分': .9, '整个活动室': .5, '黑色的监控': .9, '足足愣了': .5, '不过两分钟': .5, '标题：': .4, '活动室的窗外': .7},
  post={'第五章': 1.2, '七点五十分': .9, '“限流误伤了': .5, '离八点整全校': .9, '六秒后': .8, '七点五十八分': .6, '整个活动室': .9, '八点整。': 1.0, '孙浩眼睛死死': 1.0,
        '0。': 1.6, '墙上的秒针': .7, '三十七秒。': 1.6, '汉卿会堂一楼': .9, '监控面板上': .7, '最终剩余': 1.2, '“发帖的这位': .6, '陈骁收起': .6, '屋里几个大一': .8, '活动室的窗外': 1.1, '他原本只想': 4.6})
# 两段真实时间：「七点五十九分五十秒」到「八点整」正好 10 秒；「600」到「0」正好 35 秒（八点整后第 2 秒到第 37 秒）
# WANT 是每句第一个字该落在的时刻（相对该段第一句），停顿按上一次配音的实际长度算；没有配音时先用默认停顿
import wave, numpy as np
f, vo = here / 'script.json', here.parent / 'out/ch05/voice'; L = json.loads(f.read_text('utf-8')); ids = [l['id'] for l in L]
def heard(i):                                 # 与 timeline.py 的 load 相同的裁尾规则
    with wave.open(str(vo / f'{i}.wav')) as w: r = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), '<i2') / 32768
    return min(len(x), np.flatnonzero(np.abs(x) > .006)[-1] + int(.06 * r)) / r
if (vo / 'cues.json').exists():
    first = {c['id']: c['cues'][0]['t'] for c in json.loads((vo / 'cues.json').read_text('utf-8'))}
    for chain, want in ((['p37', 'p38', 'p39'], [0, None, 10]), (['p44.0', 'p44.1', 'p44.2', 'p44.3', 'p44.4', 'p45'], [0, 6, 14, 23, 31, 35])):
        t0 = first[chain[0]]; t = 0                                   # t：当前句开头相对第一句开头
        for a, b, w in zip(chain, chain[1:], want[1:]):
            l = L[ids.index(a)]
            if w is not None: l['post'] = round(t0 + w - first[b] - t - heard(a), 3); assert l['post'] > .2, (a, l['post'])
            t += heard(a) + l['post']
f.write_text(json.dumps(L, ensure_ascii=False, indent=1), 'utf-8')
