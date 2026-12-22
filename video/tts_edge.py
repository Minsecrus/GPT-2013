# 用 edge-tts 逐句配音（正文会发送到微软的在线语音服务）
# 用法：python tts_edge.py <场景目录> [--voice zh-CN-YunjianNeural] [--rate -4%]
# 输出 out/<场景>/voice/<id>.wav 与 cues.json；按「声音+语速+文本」缓存，改稿只重配改过的句子
import argparse, asyncio, hashlib, json, pathlib, subprocess, sys, time
import edge_tts
import locks
sys.stdout.reconfigure(encoding='utf-8')
ap = argparse.ArgumentParser(); ap.add_argument('scene'); ap.add_argument('--voice', default='zh-CN-YunjianNeural'); ap.add_argument('--rate', default='-4%')
A = ap.parse_args(); here = pathlib.Path(__file__).resolve().parent
vo, cache = here / 'out' / A.scene / 'voice', here / 'out/tts-cache'; vo.mkdir(parents=True, exist_ok=True); cache.mkdir(parents=True, exist_ok=True)
lines = [l for l in json.loads((here / A.scene / 'script.json').read_text('utf-8')) if 'silent' not in l]; gate = asyncio.Semaphore(6)

async def one(l):
    say = l.get('edge', l['text']); key = hashlib.sha1(f'{A.voice}|{A.rate}|{say}'.encode()).hexdigest()[:16]
    mp3, meta = cache / f'{key}.mp3', cache / f'{key}.json'; hit = mp3.exists() and meta.exists()
    if not hit:
        async with gate:
            for k in range(5):
                try:
                    audio, words = b'', []
                    async for c in edge_tts.Communicate(say, A.voice, rate=A.rate, boundary='WordBoundary').stream():
                        if c['type'] == 'audio': audio += c['data']
                        elif c['type'] == 'WordBoundary': words.append([c['offset'] / 1e7, c['text']])
                    if not audio or not words: raise RuntimeError('返回为空')
                    break
                except Exception:
                    if k == 4: raise
                    await asyncio.sleep(2 ** k)
        mp3.write_bytes(audio); meta.write_text(json.dumps(words, ensure_ascii=False), 'utf-8')
    cues, at, miss = [], 0, []
    for t, w in json.loads(meta.read_text('utf-8')):
        i = say.find(w, at)
        if i < 0: miss.append(w); continue
        cues.append({'t': t, 's': i, 'e': i + len(w) - 1, 'w': w}); at = i + len(w)
    p = await asyncio.create_subprocess_exec('ffmpeg', '-y', '-v', 'error', '-i', str(mp3), '-ac', '1', '-ar', '48000', '-c:a', 'pcm_s16le', str(vo / f"{l['id']}.wav"))
    if await p.wait(): raise RuntimeError('ffmpeg 转换失败 ' + l['id'])
    return {'id': l['id'], 'say': say, 'cues': cues}, hit, miss

async def main():
    b = time.time(); r = await asyncio.gather(*(one(l) for l in lines))
    (vo / 'cues.json').write_text(json.dumps([x[0] for x in r], ensure_ascii=False), 'utf-8')
    print(f'{A.voice} {A.rate}: {len(r)} 句，缓存命中 {sum(x[1] for x in r)}，词 {sum(len(x[0]["cues"]) for x in r)}，{time.time() - b:.1f}s')
    for x in r:
        if x[2]: print('  未对上的词', x[0]['id'], x[2])
queue = locks.hold(locks.TTS, '配音接口') if any(not (cache / (hashlib.sha1(f"{A.voice}|{A.rate}|{l.get('edge', l['text'])}".encode()).hexdigest()[:16] + '.json')).exists() for l in lines) else None
asyncio.run(asyncio.wait_for(main(), 170))
