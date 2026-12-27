# 从 chapters/1.md 生成朗读稿 script.json。正文改了就重跑；silent 的句子只上画面不念
import json, pathlib, re, sys
sys.stdout.reconfigure(encoding='utf-8')
here = pathlib.Path(__file__).resolve().parent; root = here.parent.parent
paras = [p for p in (root / 'chapters/1.md').read_text('utf-8').split('\n') if p.strip()]
clean = lambda p: re.sub(r'^(#+|>\s*\*|>|\*)\s*', '', p.strip().strip('`')).replace('`', '').strip()
P = [clean(p) for p in paras]
at = lambda s: next(i for i, p in enumerate(P) if p.startswith(s))      # 按开头定位段落，不写死序号
SAY = [('Ctrl+C', 'Control C'), ('VC++ 6.0', 'VC 加加 6.0'), ('（谭浩强 著）', ''), (' ~/archive/ 目录', '归档目录'), ('推开一舍', '推开一设'), ('S3', 'S 三'),
       ('摘下耳机长舒', '摘下耳机，长舒')]                                # 不断开会念成「机长」
split = lambda p: [s for s in re.findall(r'.+?(?:[。！？]+[”）]*|$)', p) if s.strip()]

sys.path.insert(0, str(here.parent)); from narration import hang
sample = json.loads((here.parent / 'ch01-delete/script.json').read_text('utf-8'))
for l in sample:
    l.pop('say', None)                                                  # say 是给本机语音用的读音
    if hang(l['text']) != l['text']: l['edge'] = hang(l['text'])
sample[-1]['post'] = .6
a, b = at('光标微闪'), at('像潮水缓缓退去后'); cv0, cv1 = at('周序从头到尾') - 9, at('周序从头到尾')
assert P[cv0] == '周序', P[cv0]
silent = lambda i, text, dur, post=.4: {'id': i, 'text': text, 'silent': dur, 'post': post}
CUT = {                                                                 # 需要拆开的段落：(文本, 静默秒数或 None)
  at('周序在终端里敲下'): [('周序在终端里敲下 ', None), ('vim resume_2013.tex', 1.5), ('，新建了一页空白。', None)],
  at('简历已归档'): [('简历已归档，邮件未发送。', None), ('需要我今晚在本地搭一套隔离交叉编译环境吗？', None), ('目标基线：CentOS 6.4，glibc 2.12，GCC 4.4.7。', 2.4)]}
MUTE = {at('Intel Core Ultra'): 3.2, at('tunnel://'): 2.0, at('y') if 'y' in P else -1: 3.5}
POST = {0: 1.4, at('然后呢'): 2.0, at('当然，最荒诞'): .9, at('“嗯。”'): .8, at('鼠标指针在'): 1.2, at('周序的手指在触控板'): 1.0}
PRE = {0: 5.5, at('然后呢'): .8}
out, i = [], 0
while i < len(P):
    if i == a: out += sample; i = b + 1; continue
    if i == cv0: out.append(silent('cv', '\n'.join(P[cv0:cv1]), 11, .6)); i = cv1; continue
    if P[i]:
        segs = CUT.get(i) or [(s, MUTE.get(i)) for s in ([P[i]] if i in MUTE else split(P[i]))]
        for k, (s, mute) in enumerate(segs):
            l = {'id': f'p{i:02d}' + (f'.{k}' if len(segs) > 1 else ''), 'text': s, 'post': .22}
            if k == len(segs) - 1: l['post'] = POST.get(i, .48)
            if '~/archive/' in s: l['post'] = .9                        # 路径不念，多留一会儿让人看清
            if k == 0 and i in PRE: l['pre'] = PRE[i]
            if mute: l['silent'] = mute
            else:
                e = s
                for x, y in SAY: e = e.replace(x, y)
                e = hang(e)
                if e != s: l['edge'] = e
            out.append(l)
    i += 1
norm = lambda s: re.sub(r'\s', '', s)
want, got = norm(''.join(P)), norm(''.join(l['text'] for l in out))
if want != got:
    k = next((k for k, (x, y) in enumerate(zip(want, got)) if x != y), min(len(want), len(got)))
    sys.exit(f'朗读稿与正文不一致：…{want[k-10:k+20]}… / …{got[k-10:k+20]}…')
assert len({l['id'] for l in out}) == len(out), '句子编号重复'
(here / 'script.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), 'utf-8')
u = lambda s: len(re.findall(r'[\u3007\u4e00-\u9fff]', s)) + 2 * len(re.findall(r'[A-Za-z]+|\d+(?:\.\d+)?', s))
rd = [l for l in out if 'silent' not in l]; sec = sum(u(l.get('edge', l['text'])) for l in rd) / 260 * 60
sec += sum(l['post'] + l.get('pre', 0) + l.get('silent', 0) for l in out)
print(f'正文逐字一致；{len(out)} 句，念 {len(rd)}，只上画面 {len(out) - len(rd)}，预计 {sec / 60:.1f} 分钟')
for l in out:
    if 'silent' in l: print(f"  不念 {l['id']:7s}{l['silent']:>5}s  {l['text'][:46]!r}")
    if 'edge' in l: print(f"  改读 {l['id']:7s}{l['edge'][:60]}")
print('最长的句子：', sorted(((u(l['text']), l['id']) for l in rd), reverse=True)[:6])
