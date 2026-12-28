# 由正文生成朗读稿。各章的 build_script.py 只写自己的特例，段落一律按开头文字定位，不写死序号
import json, pathlib, re, sys
sys.stdout.reconfigure(encoding='utf-8')
root = pathlib.Path(__file__).resolve().parent
clean = lambda p: '' if re.fullmatch(r'-{3,}', p.strip()) else re.sub(r'^(#+|>\s*\*|>|\*)\s*', '', p.strip().strip('`').replace('**', '')).replace('`', '').strip()   # 分隔线丢弃，粗体标记去掉
split = lambda p: [s for s in re.findall(r'.+?(?:[。！？]+[”）]*|$)', p) if s.strip()]
norm = lambda s: re.sub(r'\s', '', s)
units = lambda s: len(re.findall(r'[\u3007\u4e00-\u9fff]', s)) + 2 * len(re.findall(r'[A-Za-z]+|\d+(?:\.\d+)?', s))

def build(num, cut={}, mute={}, post={}, pre={}):
    """cut 拆句 {段首: [(文本, 静默秒数或 None)]}；mute 只上画面 {段首: 秒}；post/pre 段后段前停顿"""
    P = [c for p in (root.parent / f'chapters/{num}.md').read_text('utf-8').split('\n') if (c := clean(p))]
    def key(d):
        r = {}
        for s, v in d.items():
            hit = [i for i, p in enumerate(P) if p.startswith(s)]
            assert len(hit) == 1, f'段首「{s}」匹配到 {len(hit)} 段'; r[hit[0]] = v
        return r
    cut, mute, post, pre = map(key, (cut, mute, post, pre)); out = []
    for i, p in enumerate(P):
        segs = cut.get(i) or [(s, mute.get(i)) for s in ([p] if i in mute else split(p))]
        for k, (s, m) in enumerate(segs):
            l = {'id': f'p{i:02d}' + (f'.{k}' if len(segs) > 1 else ''), 'text': s, 'post': .22 if k < len(segs) - 1 else post.get(i, .48)}
            if k == 0 and i in pre: l['pre'] = pre[i]
            if m: l['silent'] = m
            out.append(l)
    assert norm(''.join(P)) == norm(''.join(l['text'] for l in out)), '朗读稿与正文不一致'
    (root / f'ch{num:02d}/script.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), 'utf-8')
    rd = [l for l in out if 'silent' not in l]
    sec = sum(units(l['text']) for l in rd) / 260 * 60 + sum(l['post'] + l.get('pre', 0) + l.get('silent', 0) for l in out)
    print(f'正文逐字一致；{len(out)} 句，念 {len(rd)}，只上画面 {len(out) - len(rd)}，预计 {sec / 60:.1f} 分钟')
    for l in out:
        if 'silent' in l: print(f"  不念 {l['id']:7s}{l['text'][:50]}")
