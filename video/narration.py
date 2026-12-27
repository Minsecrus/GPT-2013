# 由正文生成朗读稿。各章的 build_script.py 只写自己的特例，段落一律按开头文字定位，不写死序号
import json, pathlib, re, sys
sys.stdout.reconfigure(encoding='utf-8')
root = pathlib.Path(__file__).resolve().parent
clean = lambda p: '' if re.fullmatch(r'-{3,}', p.strip()) else re.sub(r'^(#+|>\s*\*|>|\*)\s*', '', p.strip().strip('`').replace('**', '')).replace('`', '').strip()   # 分隔线丢弃，粗体标记去掉
split = lambda p: [s for s in re.findall(r'.+?(?:[。！？]+[”）]*|$)', p) if s.strip()]
norm = lambda s: re.sub(r'\s', '', s)
units = lambda s: len(re.findall(r'[\u3007\u4e00-\u9fff]', s)) + 2 * len(re.findall(r'[A-Za-z]+|\d+(?:\.\d+)?', s))

# 配音常念错的多音字：换成只有一个读音的同音字交给它，画面仍用原文
# 行（一行、那行、行锁）念 háng；重新念 chóng；倔强念 jué jiàng
HANG = re.compile(r'(?<=[一几两])行行|(?<=[〇一二三四五六七八九十百千万两几那这每整逐首余来多0-9])行(?![人驶动走程李云为])|行(?=[字号锁距业列间情])|(?<=命令)行|(?<=缓存)行|(?<=[银建])行')
hang = lambda s: HANG.sub(lambda m: '航' * len(m[0]), s).replace('重新', '虫新').replace('倔强', '决酱')

# 第五章起默认套用的读法（common=True 打开）
COMMON = [('REDMI K90 Ultra', 'Redmi K 九十 Ultra'), ('K90 Ultra', 'K 九十 Ultra'), ('GPT-6.3', 'GPT 6.3'), ('20000mAh', '两万毫安时'), ('一二·九', '一二九'), ('408', '四零八'),
          ('酷态科充电宝', '酷态科 充电宝'), ('深灰笔记本', '深灰 笔记本'), ('55 克', '五十五克'), ('Ctrl+C', 'Control C')]

def build(num, say=(), cut={}, mute={}, post={}, pre={}, common=False):
    """say 改读 [(原文, 念法)]；cut 拆句 {段首: [(文本, 静默秒数或 None)]}；mute 只上画面 {段首: 秒}；post/pre 段后段前停顿"""
    P = [c for p in (root.parent / f'chapters/{num}.md').read_text('utf-8').split('\n') if (c := clean(p))]
    def key(d):
        r = {}
        for s, v in d.items():
            hit = [i for i, p in enumerate(P) if p.startswith(s)]
            assert len(hit) == 1, f'段首「{s}」匹配到 {len(hit)} 段'; r[hit[0]] = v
        return r
    cut, mute, post, pre = map(key, (cut, mute, post, pre)); out, used = [], set()
    for i, p in enumerate(P):
        segs = cut.get(i) or [(s, mute.get(i)) for s in ([p] if i in mute else split(p))]
        for k, (s, m) in enumerate(segs):
            l = {'id': f'p{i:02d}' + (f'.{k}' if len(segs) > 1 else ''), 'text': s, 'post': .22 if k < len(segs) - 1 else post.get(i, .48)}
            if k == 0 and i in pre: l['pre'] = pre[i]
            if m: l['silent'] = m
            else:
                e = s
                for a, b in [*say, *(COMMON if common else ())]:
                    if a in e: used.add(a); e = e.replace(a, b)
                e = hang(e)
                if e != s: l['edge'] = e
            out.append(l)
    assert norm(''.join(P)) == norm(''.join(l['text'] for l in out)), '朗读稿与正文不一致'
    if miss := [a for a, _ in say if a not in used]: print('没用上的改读：', miss)          # 只看本章自己写的，COMMON 里的不算
    (root / f'ch{num:02d}/script.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), 'utf-8')
    rd = [l for l in out if 'silent' not in l]
    sec = sum(units(l.get('edge', l['text'])) for l in rd) / 260 * 60 + sum(l['post'] + l.get('pre', 0) + l.get('silent', 0) for l in out)
    print(f'正文逐字一致；{len(out)} 句，念 {len(rd)}，只上画面 {len(out) - len(rd)}，预计 {sec / 60:.1f} 分钟')
    for l in out:
        if 'silent' in l: print(f"  不念 {l['id']:7s}{l['text'][:50]}")
        if 'edge' in l: print(f"  改读 {l['id']:7s}{l['edge'][:80]}")
