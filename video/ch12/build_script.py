import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from narration import build, clean, root, split
import json
def parts(head, marks):
    """把一段拆成句子，再在 marks 处切开：{子串: 静默秒数} 单独成句、只上画面；值为 None 则从这里另起一句"""
    p, out = next(c for q in (root.parent / 'chapters/12.md').read_text('utf-8').split('\n') if (c := clean(q)).startswith(head)), []
    for s in split(p):
        for m, sec in marks.items():
            if m not in s: continue
            a, b = s.split(m, 1); out.append((a, None)); s = b if sec else m + b
            if sec: out.append((m, sec))
        out.append((s, None))
    return out
build(12,
  cut={'第一关叫': parts('第一关叫', {'X-NEU-Pioneer: Welcome-2014，': 2.4}), '提交者的名字': parts('提交者的名字', {'精准解释了': None})},
  pre={'第十二章': 4.6, '二〇一四年九月下旬': .5, '周四晚上七点': .8, '他清楚': .5, '晚上九点': .8, '第一关叫': .4, '第二关叫': .5, '第三关叫': .5, '至于最后': .6, '十点整': .7, '推开活动室': .6},
  post={'第十二章': 1.2, '刚结束军训': .8, '此刻，长桌旁': .6, '周序正握着': .8, '去年十一月他刚': 1.0, '没有密密麻麻': .7, '第一关叫': .8, '第二关叫': .8, '第三关叫': .8, '至于最后': .9, '周序只在': .8, '“这道附加题': 1.3,
        '周序靠在': .9, '0 -> 1': 1.7, '屋里的笑声': .7, '周序坐直': .7, '“出这道彩蛋题': 1.1, '活动室里安静': 1.2, '周序盯着': 1.2, '去年十一月，他': 1.5, '“我下楼': 1.0, '推开活动室': .9, '属于他的': 4.6})
f = root / 'ch12/script.json'; L = json.loads(f.read_text('utf-8'))           # 代码不念，念完「边界校验」多停一会儿，让人看清那一行
hit = [l for l in L if l['text'].endswith('边界校验，')]; assert len(hit) == 1; hit[0]['post'] = 1.0
f.write_text(json.dumps(L, ensure_ascii=False, indent=1), 'utf-8')
