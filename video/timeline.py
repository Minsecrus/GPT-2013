# 把逐句配音拼成一条音轨，并输出逐词时间轴。用法：python timeline.py <场景目录>
# 输出 out/<场景>/timeline.js 与 voice.wav；silent 的句子不出声，只占时间
import json, sys, wave, difflib, pathlib
import numpy as np
root = pathlib.Path(__file__).resolve().parent; here = root / sys.argv[1]
out = root / 'out' / sys.argv[1]; vo = out / 'voice'; SR = 48000
script = json.loads((here / 'script.json').read_text('utf-8'))
cues = {c['id']: c for c in json.loads((vo / 'cues.json').read_text('utf-8'))}

def load(p):
    with wave.open(str(p)) as w:
        assert w.getsampwidth() == 2 and w.getnchannels() == 1, p
        r = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), '<i2') / 32768
    loud = np.flatnonzero(np.abs(x) > 0.006)
    x = x[:min(len(x), loud[-1] + int(.06 * r))]          # 只裁尾部静音，开头不动，词时间才准
    n = int(len(x) * SR / r)
    return np.interp(np.arange(n) / SR, np.arange(len(x)) / r, x)

def index_map(say, text):                                  # 读音替换后的下标 -> 原文下标
    m = {}
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, say, text, False).get_opcodes():
        for a in range(a0, a1):
            m[a] = min(b0 + (a - a0), max(b1 - 1, b0)) if op != 'delete' else b0
    return m

t, lines, parts = 0.0, [], []
for l in script:
    t += l.get('pre', 0)
    if 'silent' in l:
        lines.append({'id': l['id'], 'text': l['text'], 't0': round(t, 3), 't1': round(t + l['silent'], 3), 'words': [{'a': 0, 't': round(t, 3)}]})
        t += l['silent'] + l['post']; continue
    x = load(vo / f"{l['id']}.wav"); d = len(x) / SR
    m = index_map(cues[l['id']]['say'], l['text'])
    words = [{'a': m.get(c['s'], 0), 't': round(t + c['t'], 3)} for c in cues[l['id']]['cues']]
    lines.append({'id': l['id'], 'text': l['text'], 't0': round(t, 3), 't1': round(t + d, 3), 'words': words})
    parts.append((t, x)); t += d + l['post']
track = np.zeros(int(t * SR) + 1)
for s, x in parts:
    i = int(s * SR); track[i:i + len(x)] += x[:len(track) - i]
track *= 0.8 / np.abs(track).max()
with wave.open(str(out / 'voice.wav'), 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((track * 32767).astype('<i2').tobytes())
(out / 'timeline.js').write_text('window.TL=' + json.dumps({'dur': round(t, 3), 'lines': lines}, ensure_ascii=False), 'utf-8')
sys.stdout.reconfigure(encoding='utf-8')
print('total', round(t, 1), 's')
for l in lines:
    ok = all(p['a'] <= q['a'] and p['t'] <= q['t'] for p, q in zip(l['words'], l['words'][1:]))
    print(f"{l['t0']:7.2f} {l['t1']:7.2f} {len(l['words']):3d} {'ok ' if ok else 'BAD'} {l['id']:4s}{l['text'][:20]}")
