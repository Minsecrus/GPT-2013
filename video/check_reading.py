# 检查多音字在成片配音里实际念了哪个音：把该字分别换成两个同音字各合成一遍，看原配音更接近哪个
# 用法：python check_reading.py 行 航 形 --skip 自行车,运行,行程 ch01 ch02 …   （先写该念的音，再写容易错成的音）
import argparse, asyncio, hashlib, json, pathlib, re, subprocess, sys
import edge_tts
import numpy as np
import locks
sys.stdout.reconfigure(encoding='utf-8')
ap = argparse.ArgumentParser(); ap.add_argument('char'); ap.add_argument('good'); ap.add_argument('wrong'); ap.add_argument('scenes', nargs='+')
ap.add_argument('--skip', default=''); ap.add_argument('--only', default='', help='只查这些词里的该字，逗号分隔'); ap.add_argument('--voice', default='zh-CN-YunjianNeural'); ap.add_argument('--rate', default='-4%')
A = ap.parse_args(); here = pathlib.Path(__file__).resolve().parent; cache = here / 'out/tts-cache'; cache.mkdir(parents=True, exist_ok=True)
skip = [w for w in A.skip.split(',') if w]; only = [w for w in A.only.split(',') if w]; gate = asyncio.Semaphore(6)

async def synth(say):                         # 与 tts_edge.py 共用缓存
    key = hashlib.sha1(f'{A.voice}|{A.rate}|{say}'.encode()).hexdigest()[:16]; mp3, meta = cache / f'{key}.mp3', cache / f'{key}.json'
    if not (mp3.exists() and meta.exists()):
        async with gate:
            for k in range(5):
                try:
                    audio, words = b'', []
                    async for c in edge_tts.Communicate(say, A.voice, rate=A.rate, boundary='WordBoundary').stream():
                        if c['type'] == 'audio': audio += c['data']
                        elif c['type'] == 'WordBoundary': words.append([c['offset'] / 1e7, c['text']])
                    if audio and words: break
                    raise RuntimeError('返回为空')
                except Exception:
                    if k == 4: raise
                    await asyncio.sleep(2 ** k)
        mp3.write_bytes(audio); meta.write_text(json.dumps(words, ensure_ascii=False), 'utf-8')
    at, starts = 0, []
    for t, w in json.loads(meta.read_text('utf-8')):
        i = say.find(w, at)
        if i >= 0: starts.append((i, t)); at = i + len(w)
    x = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', str(mp3), '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True).stdout, '<i2') / 32768
    return x, starts

def feat(x, starts, i):                       # 该字所在的词，前 0.12 秒到后 0.6 秒
    t = max((t for a, t in starts if a <= i), default=0); s = x[max(0, int((t - .12) * 16000)):int((t + .6) * 16000)]
    p = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(np.pad(s, 200), 400)[::160] * np.hanning(400), 512)) ** 2
    e = np.unique((np.geomspace(100, 7600, 27) / 16000 * 512).astype(int)); m = np.log(np.stack([p[:, a:b].mean(1) for a, b in zip(e, e[1:])], 1) + 1e-6)
    return (m - m.mean(0)) / (m.std(0) + 1e-6)
def dtw(a, b):
    d = np.linalg.norm(a[:, None] - b[None], axis=2); D = np.full((len(a) + 1, len(b) + 1), np.inf); D[0, 0] = 0
    for i in range(len(a)):
        for j in range(len(b)): D[i + 1, j + 1] = d[i, j] + min(D[i, j], D[i, j + 1], D[i + 1, j])
    return D[-1, -1] / (len(a) + len(b))

async def one(sc, l, i, t0):
    say = l.get('edge', l['text']); swap = lambda c: say[:i] + c + say[i + 1:]
    (x, s), (g, gs), (w, ws) = await asyncio.gather(synth(say), synth(swap(A.good)), synth(swap(A.wrong)))
    f = feat(x, s, i); a, b = dtw(f, feat(g, gs, i)), dtw(f, feat(w, ws, i)); t = t0 + max((t for q, t in s if q <= i), default=0)
    return sc, t, l['id'], say[max(0, i - 7):i + 7].strip(), a, b
async def main():
    jobs = []
    for sc in A.scenes:
        tl = {l['id']: l['t0'] for l in json.loads((here / 'out' / sc / 'timeline.js').read_text('utf-8')[len('window.TL='):])['lines']}
        for l in json.loads((here / sc / 'script.json').read_text('utf-8')):
            if 'silent' in l: continue
            say = l.get('edge', l['text']); no = {k for w in skip for m in re.finditer(re.escape(w), say) for k in range(*m.span())}
            ok = {k for w in only for m in re.finditer(re.escape(w), say) for k in range(*m.span())}
            jobs += [one(sc, l, m.start(), tl[l['id']]) for m in re.finditer(A.char, say) if m.start() not in no and (not only or m.start() in ok)]
    for sc, t, i, ctx, a, b in await asyncio.gather(*jobs):
        v = '念对' if a < b * .97 else '念错' if b < a * .97 else '拿不准'
        print(f'{v} {sc} {int(t // 60)}:{int(t % 60):02d} {i:6s} {ctx}   {A.good} {a:.2f} / {A.wrong} {b:.2f}')
queue = locks.hold(locks.TTS, '配音接口')
asyncio.run(asyncio.wait_for(main(), 115))
