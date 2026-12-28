"""Run a separate VoxCPM2 generation and ASR check. The normal ch37 voices are read-only."""
import argparse
import json
import re
import sys
import threading
import time
from pathlib import Path

import numpy as np
import psutil
import soundfile as sf
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parents[1] / 'out' / 'tts-trial'
sys.path[:0] = [str(ROOT / 'ref'), str(ROOT / 'scripts')]
import voxcpm2_tts_helper as v
from asr import Asr, diff

# Short narration, long narration and dialogue in eight different voices.
SAMPLE = [6, 19, 53, 1, 7, 8, 59, 39, 2, 4, 13, 24, 129, 26, 68, 17,
          34, 119, 9, 71, 113, 65, 102, 73]
PROMPT = json.loads((ROOT / 'scripts/lines.json').read_text('utf8'))[0]['say']
GIB = 2 ** 30
clock = time.perf_counter


def memory(log, end):
    proc = psutil.Process()
    while not end.is_set():
        stats = v.core.get_property('GPU', 'GPU_MEMORY_STATISTICS')
        gpu = sum(stats.get(k, 0) for k in ('usm_host', 'usm_shared', 'usm_device', 'cl_mem', 'unknown'))
        log.append((clock(), proc.memory_info().rss, gpu, psutil.virtual_memory().available))
        end.wait(.25)


def job(i, group, seed):
    def tidy(s):
        return re.sub(r'(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])', '', s).replace('“', '').replace('”', '').strip()
    parts = [tidy(s['say']) for s in group]
    text = ''.join(parts)
    who, style = group[0]['who'], group[0]['style']
    if who == 'n':
        ref = str(ROOT / 'wav/ref-m2.wav')
        kw = dict(reference_wav_path=ref, prompt_wav_path=ref, prompt_text=PROMPT)
    else:
        kw = dict(reference_wav_path=str(ROOT / f'wav/cast-ref-{who}.wav'))
    return dict(id=i, who=who, parts=parts, key=f'{who}|{style}|{text}', seed=seed,
                text=text if who == 'n' else f'({style}){text}', kw=kw,
                limit=min(700, 40 + 5 * len(text)))


def serial(model, rows):
    row, = rows
    np.random.seed(row['seed'])
    return [np.concatenate(list(model.generate_streaming(row['text'], **row['kw'], max_len=row['limit'])))]


def check(asr, row, wave):
    text = ''.join(row['parts'])
    assert np.isfinite(wave).all() and np.max(np.abs(wave)) > .01
    lp = asr.logp(resample_poly(wave, 1, 3))
    got = asr.text(lp)
    lost, more, sub = diff(text, got)
    # Match the trial's retry policy. The recognizer may spell English words in Chinese.
    latin = bool(re.search('[A-Za-z]', text))
    missing = sum(len(x.split('→')[0]) for x in lost)
    extra = sum(len(x.split('→')[-1]) for x in more)
    different = sum(len(x.split('→')[-1]) for x in sub)
    score = missing + (.1 if latin else 1) * extra + .2 * different
    limit = len(wave) >= row['limit'] * 7680
    return dict(key=row['key'], seed=row['seed'], parts=row['parts'], align=asr.align(lp, text),
                lost=lost, more=more, sub=sub, got=got, seconds=len(wave)/48000,
                score=score + 1000*limit, retry=bool(limit or missing or (not latin and extra) or score>1),
                limit_hit=limit)


def save(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), 'utf8')
    tmp.replace(path)


def main(args):
    b = args.batch
    plan = json.loads(args.plan.read_text('utf8'))
    ids = list(range(len(plan))) if args.ids == 'all' else SAMPLE if args.ids == 'sample' else [
        int(i) for i in args.ids.split(',')]
    if len(ids) != len(set(ids)) or any(not 0 <= i < len(plan) for i in ids):
        raise ValueError('Check segment IDs')
    rows = [job(i, plan[i], args.seed) for i in ids]
    if args.sort:
        rows.sort(key=lambda r: (r['who'] != 'n', sum(map(len, r['parts']))))
    dest = ROOT / 'batch' / args.name / f'b{b}'
    (dest / 'seg').mkdir(parents=True, exist_ok=True)
    print('Output', dest, 'segments', ids, flush=True)
    free = psutil.virtual_memory().available
    mem, event = [], threading.Event()
    watcher = threading.Thread(target=memory, args=(mem, event), daemon=True)
    watcher.start()
    t0 = clock()
    if b == 1:
        model = v.OVVoxCPM2Model(str(ROOT / 'ov'), device='GPU', cache_dir=str(ROOT / 'cache'))
        generate = serial
    else:
        from batch import BatchModel
        model = BatchModel(ROOT, b)
        generate = BatchModel.generate_rows
    asr = Asr()
    t1 = clock()
    warm = [job(25, plan[25], args.seed) for _ in range(b)] if len(plan)>25 else rows[:b]
    check(asr, warm[0], generate(model, warm)[0])
    print('Load %.2fs, warmup %.2fs' % (t1-t0, clock()-t1), flush=True)
    out, groups = {}, []
    seeds = [args.seed] + ([s for s in [7, 42, 99, 1234] if s != args.seed] if args.retry else [])
    pending = [rows]
    start = clock()
    def batches():
        for attempt, seed in enumerate(seeds):
            todo = pending[-1]
            if not todo:
                break
            pending.append([])
            for off in range(0, len(todo), b):
                yield attempt, [dict(r, seed=seed) for r in todo[off:off+b]]

    for attempt, group in batches():
        if psutil.virtual_memory().available < 3*GIB:
            raise MemoryError('Less than 3 GiB available. See partial results.')
        t = clock()
        audio = generate(model, group)
        elapsed = clock()-t
        assert len(audio) == len(group)
        a = clock()
        for row, x in zip(group, audio):
            item = check(asr, row, x)
            key = str(row['id'])
            if key not in out or (item['retry'],item['score']) < (out[key]['retry'],out[key]['score']):
                out[key] = item
                sf.write(dest / 'seg' / f"{row['id']:03d}.wav", x*min(1, .95/np.abs(x).max()), 48000, 'PCM_16')
            if out[key]['retry']:
                pending[-1].append(row)
        seconds = sum(len(x) for x in audio) / 48000
        groups.append(dict(ids=[r['id'] for r in group], attempt=attempt, synth=elapsed, check_write=clock()-a,
                           seconds=seconds, slots_used=seconds*48000/(b*max(map(len,audio)))))
        save(dest / 'seg.json', out)
        print(f"{len(out)}/{len(rows)} pass {attempt+1} retry {len(pending[-1])} TTS {elapsed:.2f}s for {seconds:.2f}s, RSS {mem[-1][1]/GIB:.2f} GPU {mem[-1][2]/GIB:.2f} free {mem[-1][3]/GIB:.2f}", flush=True)
    elapsed = clock()-start
    event.set()
    watcher.join()
    synth = sum(g['synth'] for g in groups)
    duration = sum(x['seconds'] for x in out.values())
    report = dict(batch=b, seed=args.seed, ids=ids, device=v.core.get_property('GPU','FULL_DEVICE_NAME'),
                  openvino=v.ov.__version__, load=t1-t0, warmup=start-t1, total=elapsed, tts=synth,
                  sorted=args.sort, attempts=sum(len(g['ids']) for g in groups),
                  flagged=[i for i,x in out.items() if x['retry']],
                  seconds=duration, rtf=synth/duration, rss_peak=max(m[1] for m in mem)/GIB,
                  ov_gpu_peak=max(m[2] for m in mem)/GIB, available_before=free/GIB,
                  min_available=min(m[3] for m in mem)/GIB, samples=len(mem),
                  gpu_stats=v.core.get_property('GPU','GPU_MEMORY_STATISTICS'))
    save(dest / 'seg.json', out)
    save(dest / 'report.json', dict(report, groups=groups))
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--batch', type=int, required=True, choices=[1, 2, 4, 8, 16])
    p.add_argument('--ids', default='sample', help='sample, all or comma-separated zero-based indices')
    p.add_argument('--name', default='test', type=lambda x: x if re.fullmatch(r'[\w-]+', x) else p.error('Invalid name'))
    p.add_argument('--plan', type=Path, default=ROOT/'ch37/plan.json')
    p.add_argument('--seed', type=int, default=2013)
    p.add_argument('--sort', action='store_true', help='Group similar lengths, narration first')
    p.add_argument('--retry', action='store_true', help='Retry ASR flags with the four trial seeds')
    main(p.parse_args())
