import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from narration import build, clean
# 「单个循环（Operator Fusion），」在逗号处断开，英文备注只上画面
TILE = next(q for p in (pathlib.Path(__file__).resolve().parents[2] / 'chapters/15.md').read_text('utf-8').split('\n') if (q := clean(p)).startswith('周序在画布上')); OPF = '（Operator Fusion），'; A26, B26 = TILE.split(OPF)
build(15, common=True,
  say=[('*', ''), ('（Per-Channel Quantization）', '，'), ('（Tile）', ''), ('初代红米（Cortex-A7）跑了', '初代红米跑了'),   # 括号里的英文备注只上画面
       ('vld1.8 连续', '连续'), ('vmull.s8 拓宽', '拓宽'), ('vpadal.s16 折叠', '折叠'),   # 汇编指令名只上画面
       ('BOSS 直聘', 'Boss 直聘'), ('8-bit', '八 bit'), ('im2col', 'I M to col'), ('Caffe', 'Cafe'), ('L1/L2', 'L 一、L 二'), ('L2 缓存', 'L 二缓存'), ('1MB L', '一兆 L'), ('SIMD', 'S I M D'), ('OpenSSL', 'Open S S L'), ('WebGL', 'Web G L'),
       ('5×5', '五乘五'), ('3×3', '三乘三'), ('1×3', '一乘三'), ('3×1', '三乘一'), ('骁龙 800', '骁龙八百'), ('280 毫秒', '两百八十毫秒'), ('30 毫秒', '三十毫秒'), ('1.5%', '百分之一点五'), ('0.31%', '百分之零点三一'),
       ('MT6589T', 'M T 六五八九 T'), ('ARMv7 Cortex-A7', 'Arm V 七 Cortex A 七'), ('Cortex-A7', 'Cortex A 七'), ('ARMv7', 'Arm V 七'), ('ARM ', 'Arm '), ('NEON', 'Neon'), ('四核 A7', '四核 A 七'), ('1G 内存', '一 G 内存'), ('CPU', 'C P U'), ('VGG', 'V G G'), ('GoogLeNet', 'Google Net'), ('arXiv', 'archive'), ('BMVC', 'B M V C'), ('ReLU', 'Re L U'),
       ('INT8', 'int 八'), ('FP32', 'F P 三十二'), ('128 位', '一百二十八位'), ('32 位', '三十二位'), ('8 位', '八位'), ('Xe3', 'X E 三'), ('XMX', 'X M X'), ('Micro-USB', 'Micro U S B'), ('799 元', '七百九十九元'), ('红米 1', '红米一'),
       ('412ms', '四百一十二毫秒'), ('24.6ms', '二十四点六毫秒'), ('15ms', '十五毫秒'), ('13.4 ms', '十三点四毫秒'), ('4.7 寸', '四点七寸'), ('dp 题', 'D P 题'), ('MIT', 'M I T'), ('xv6', 'X V 六'), ('骁龙 8 至尊版', '骁龙八至尊版'),
       # 多音字：换成只有一个读音的同音字，画面仍用原文
       ('重训', '虫训'), ('薄毛衣', '雹毛衣'), ('滴血', '滴谑'), ('一舍', '一设')],
  cut={'周序在画布上': [(A26, None), (OPF, .7), (B26, None)]},
  mute={'Latency: 412.8': 2.2, 'Latency: 24.6': 2.2},   # 程序输出只上画面
  pre={'第十五章': 5.0, '十一月二十日': .4, '“等等': .5, '他没有再纠结': .5, '下午四点': 1.0, '一眼望去': .5, '第二刀是': .7, '光纸上谈兵': .6, '这台来自': .5, '仅仅十二分钟': .6, '顾宁恰好': .6, '周序敲下第二条': .5, '窗外，沈阳': .9, '同一时刻': .5, '屏幕亮起。': .5},
  post={'第十五章': 1.2, '十一月二十日': .8, 'BOSS 直聘的': .8, '沈川没立刻': .7, '微妙的违和感': 1.1, '旁边的陈旭': .8, '办公室里安静了两秒': 1.3, '沈川看着手机': 1.0, '他绝口不提': .8, '“周序同学': 1.2, '下午四点': .8, '对方没有半点': .9, '一眼望去': .9, '第一刀是': .8, '周序在数位板边角': .9, '第二刀是': .8, '周序在画布上': 1.0,
        '这台来自': 1.2, '与此同时': .7, '仅仅十二分钟': 1.2, '五组对照网络': .9, '屏幕上，实时': .5, 'Latency: 412.8': 1.0, '周序敲下第二条': .5, '屏幕一闪': 1.0, '下一秒': .5, 'Latency: 24.6': 1.6, '顾宁手里': .8, '他手指隔着': 1.1, '邮件正文': .7, '“沈博士': 1.3, '窗外，沈阳': 1.1, '屏幕亮起。': .5, '13.4 ms': 1.4, '办公室里安静得': 1.2, '陈旭死死': 1.0, '沈川慢慢': .7, '“这小子': 4.8})
# 改读里两个汉字之间不留空格，否则配音会断开
import json, re
f = pathlib.Path(__file__).resolve().parent / 'script.json'; L = json.loads(f.read_text('utf-8'))
for l in L:
    if 'edge' in l: l['edge'] = re.sub(r'(?<=[\u3007\u4e00-\u9fff]) +(?=[\u3007\u4e00-\u9fff])', '', l['edge'])
f.write_text(json.dumps(L, ensure_ascii=False, indent=1), 'utf-8')
