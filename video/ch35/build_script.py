import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from narration import build
build(35,
  pre={'第三十五章': 5.6, '南湖冰面': .4, '三月三日那天': .8, '周四下午': 1.0, '赵磊敲完': .4, '四月中旬': 1.2, '大三下学期': .4, '与此同时': 1.0, '唐川拎着': .8, '真正让这个': 1.0, '四月二十二日': .8, '傍晚五点半': 1.0, '当天晚上': 1.1, '两人慢悠悠': .5, '林微走到': .7, '周序回到铁西': 1.2, '趁着屋里': .7, '风向': 1.0, '他合上': 1.0},
  post={'第三十五章': 1.2, '二〇一七年三月': .8, '南湖冰面': .9, '不过对他': .8, '“拉倒吧': 1.0, '四月中旬': .9, '顾宁顿了': 1.0, '南面那排': .7, '宋驰前一天': .9, '唐川拎着': .6, '“快了': 1.1, '自一月十八日': .8, '“嗯': 1.0, '周序接过': .6, '许嘉言哈哈': 1.0, '当天晚上': .7, '林微弯着': 1.6, '趁着屋里': 1.3, '风向': 1.2, '他合上': 5.6})
f = pathlib.Path(__file__).resolve().parent / 'script.json'; L = json.loads(f.read_text('utf-8'))
# 句子中间的停顿：阀门拨过去以后，留一口气看热从屋里走到院外
for s, p in (('唐川拎着一只', 2.1),): hit = [l for l in L if l['text'].startswith(s)]; assert len(hit) == 1, s; hit[0]['post'] = p
f.write_text(json.dumps(L, ensure_ascii=False, indent=1), 'utf-8')
