"""Offline resumable VoxCPM2 generation. From video/ run voxcpm/produce.py ch01 ch02 ..."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
import time
import traceback


def offline(event, args):
    # Also prevent optional analytics and automatic downloads in third-party packages.
    if event in ('socket.connect', 'socket.sendto', 'socket.getaddrinfo', 'socket.gethostbyname'):
        target = args[0] if event.startswith('socket.get') else args[1]
        host = target[0] if isinstance(target, tuple) else target
        if host not in (None, 'localhost', '::1', '127.0.0.1'):
            raise PermissionError('Speech production is offline')


if __name__ == '__main__':
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      HF_HUB_DISABLE_TELEMETRY='1', OPENVINO_TELEMETRY_DISABLED='1')
    sys.addaudithook(offline)

import numpy as np
import psutil
import soundfile as sf

from run import ROOT, GIB, Asr, check, clock, job, memory, save, v
from batch import BatchModel

OUT = ROOT.parent / 'vox'
BATCH = 8
SEEDS = (2013, 7, 42)
HERE = Path(__file__).resolve().parent


def condition(row, voices, prompts):
    """Use the actual spoken words of the reference. Style instructions can change the voice."""
    who = row['who']
    if who == 'n' or who not in voices:
        return
    spec = voices[who]
    path = str(ROOT / spec['wav']) if 'wav' in spec else row['kw']['reference_wav_path']
    prompt = spec.get('text', prompts[who])
    if not prompt or not Path(path).is_file():
        raise ValueError(f'Missing voice reference for {who}')
    row['kw'].update(reference_wav_path=path, prompt_wav_path=path, prompt_text=prompt)
    row['text'] = ''.join(row['parts'])


def select_take(row, takes):
    # A very short answer can drift even with the correct prompt.
    who = row['who']
    first = takes.get(who, {}).get(''.join(row['parts']), SEEDS[0])
    if not isinstance(first, int) or not 0 <= first < 2**32:
        raise ValueError(f'Invalid take for {who}')
    row['seeds'] = (first, *(n for n in SEEDS if n != first))[:len(SEEDS)]


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def model_version():
    paths = [*sorted((ROOT / 'ov').glob('*')), *sorted((ROOT / 'model/SenseVoiceSmall').glob('*')),
             ROOT / 'batch/models/solver-b8.xml', ROOT / 'batch/models/solver-b8.bin',
             ROOT / 'scripts/asr.py', ROOT / 'ref/voxcpm2_tts_helper.py',
             Path(__file__).with_name('batch.py'), Path(__file__).with_name('run.py')]
    return digest([(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in paths if not p.is_dir()])


def wait_memory(minimum):
    last = -1e9
    while (available := psutil.virtual_memory().available / GIB) < minimum:
        if clock() - last >= 30:
            print(f'Waiting for memory: {available:.2f} GiB available, need {minimum:.1f}', flush=True)
            last = clock()
        time.sleep(3)


def plan_jobs(plan, version):
    if not isinstance(plan, list) or not plan:
        raise ValueError('Empty or invalid plan')
    rows, refs = [], {}
    voices = json.loads((HERE / 'voices.json').read_text('utf8'))
    prompts = json.loads((HERE / 'prompts.json').read_text('utf8'))
    takes = json.loads((HERE / 'takes.json').read_text('utf8'))
    for i, group in enumerate(plan):
        row = job(i, group, SEEDS[0])
        condition(row, voices, prompts)
        select_take(row, takes)
        if not re.fullmatch(r'[\w-]+', row['who']) or any(p['who'] != row['who'] for p in group):
            raise ValueError(f'Invalid or mixed speakers in group {i}')
        for part, text in zip(group, row['parts']):
            if not re.search(r'[A-Za-z\u3007\u4e00-\u9fff]', text):
                raise ValueError(f'No alignable words in group {i} {part["id"]}: {text!r}')
        path = row['kw']['reference_wav_path']
        if path not in refs:
            refs[path] = sha(Path(path))
        row['signature'] = digest([version, BATCH, row.get('seeds', SEEDS), row['key'], row['parts'],
                                   row['kw'].get('prompt_text'), refs[path]])
        rows.append(row)
    return sorted(rows, key=lambda r: (r['who'] != 'n', sum(map(len, r['parts'])))), refs


def aligned(item):
    offsets = set()
    bound = len(''.join(item['parts']))
    last = -1
    for p, t, confidence in item['align']:
        if t is None:
            continue
        if not (0 <= p < bound and 0 <= t <= item['seconds'] and t >= last and math.isfinite(confidence)):
            return False
        offsets.add(p)
        last = t
    start = 0
    for part in item['parts']:
        if not any(k in offsets for k in range(start, start + len(part))):
            return False
        start += len(part)
    return True


def cached(dest, row, item):
    if not isinstance(item, dict) or item.get('signature') != row['signature']:
        return False
    wav = dest / 'seg' / f"{row['id']:03d}.wav"
    try:
        if (item['key'] != row['key'] or item['parts'] != row['parts'] or item['limit_hit']
                or not 1 <= item['tried'] <= len(SEEDS)
                or item['seed'] not in row.get('seeds', SEEDS)[:item['tried']]
                or not math.isfinite(item['score']) or not isinstance(item['retry'], bool)
                or not aligned(item) or sha(wav) != item['sha256']):
            return False
        info = sf.info(wav)
        return (info.channels == 1 and info.samplerate == 48000 and info.subtype == 'PCM_16'
                and info.frames == round(48000 * item['seconds']) > 0)
    except (OSError, RuntimeError, KeyError, TypeError, ValueError, OverflowError):
        return False


def candidate(dest, asr, row, audio, old):
    # Keep the best *usable* recording. A later throwaway attempt never overwrites it.
    if not len(audio) or not np.isfinite(audio).all() or np.max(np.abs(audio)) <= .01:
        raise ValueError('Empty or invalid wave')
    result = check(asr, row, audio)
    if result['limit_hit'] or not aligned(result) or not math.isfinite(result['score']):
        raise ValueError('Truncated output or missing alignment')
    latin = re.search('[A-Za-z]', ''.join(row['parts']))
    if latin and not result['lost'] and not result['sub']:
        # English names are often transcribed as extra Chinese syllables.
        result['retry'] = False
    if old and (old['retry'], old['score']) <= (result['retry'], result['score']):
        return old
    dest_wav = dest / 'seg' / f"{row['id']:03d}.wav"
    tmp = dest_wav.with_suffix('.tmp.wav')
    sf.write(tmp, audio * min(1, .95 / np.abs(audio).max()), 48000, 'PCM_16')
    result.update(signature=row['signature'], sha256=sha(tmp))
    tmp.replace(dest_wav)
    return result


class Engine:
    model = asr = None

    def load(self):
        if self.model is not None:
            return 0.
        wait_memory(10)
        start = clock()
        model = BatchModel(ROOT, BATCH)
        self.asr = Asr()
        self.model = model
        return clock() - start


def read_cache(path):
    try:
        data = json.loads(path.read_text('utf8'))
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except ValueError:
        print(f'{path} contains invalid JSON, rebuilding', flush=True)
        return {}


def produce(scene, version, engine):
    dest = OUT / scene
    done, meta, log = dest / 'synth.done', dest / 'seg.json', dest / 'report.json'
    plan_path = dest / 'plan.json'
    plan = json.loads(plan_path.read_text('utf-8-sig'))
    rows, refs = plan_jobs(plan, version)
    plan_id = digest(plan)
    previous = read_cache(meta)
    out = {}
    for row in rows:
        key = str(row['id'])
        if cached(dest, row, previous.get(key)):
            out[key] = previous[key]
    hits = len(out)
    print(f'{scene} cache {hits}/{len(rows)}', flush=True)
    pending = {str(r['id']): out.get(str(r['id']), {}).get('tried', 0) for r in rows
               if str(r['id']) not in out or out[str(r['id'])]['retry']}
    if (hits == len(rows) and len(previous) == hits and all(i == len(SEEDS) for i in pending.values())
            and read_cache(done).get('plan') == plan_id and read_cache(log).get('plan') == plan_id):
        print(f'{scene} already complete', flush=True)
        return
    done.unlink(missing_ok=True)
    (dest / 'seg').mkdir(exist_ok=True)
    save(meta, out)
    # Avoid stale voice features when replacing a reference between episodes.
    if engine.model is not None:
        engine.model.references.clear()
    free = psutil.virtual_memory().available
    groups, mem, stop = [], [], threading.Event()
    watcher = threading.Thread(target=memory, args=(mem, stop), daemon=True)
    watcher.start()
    load = 0.
    start = clock()
    try:
        for attempt in range(len(SEEDS)):
            todo = [dict(r, seed=r.get('seeds', SEEDS)[attempt])
                    for r in rows if pending.get(str(r['id'])) == attempt]
            if todo:
                load += engine.load()
            for offset in range(0, len(todo), BATCH):
                wait_memory(3.5)
                group = todo[offset:offset+BATCH]
                t = clock()
                audio = engine.model.generate_rows(group)
                elapsed = clock() - t
                a = clock()
                for row, wave in zip(group, audio, strict=True):
                    key = str(row['id'])
                    try:
                        out[key] = candidate(dest, engine.asr, row, wave, out.get(key))
                    except (ValueError, AssertionError, IndexError) as err:
                        print(f"{scene} {key} seed {row['seed']}: {err}", flush=True)
                    if key in out:
                        out[key]['tried'] = attempt + 1
                    if key in out and not out[key]['retry']:
                        pending.pop(key)
                    else:
                        pending[key] = attempt + 1
                save(meta, out)
                length = sum(map(len, audio))
                groups.append(dict(ids=[r['id'] for r in group], attempt=attempt, synth=elapsed,
                                   check_write=clock()-a, seconds=length/48000,
                                   slots_used=length / (BATCH * max(1, max(map(len, audio))))))
                print(f'{scene} {len(out)}/{len(rows)} pass {attempt+1} '
                      f'{offset+len(group)}/{len(todo)} retry {sum(i == attempt+1 for i in pending.values())} '
                      f'TTS {elapsed:.2f}s for {length/48000:.2f}s, '
                      f'free {psutil.virtual_memory().available/GIB:.2f} GiB', flush=True)
    finally:
        stop.set()
        watcher.join()
    if len(out) != len(rows):
        missing = [r['id'] for r in rows if str(r['id']) not in out]
        raise RuntimeError(f'No usable speech after {len(SEEDS)} attempts for {missing}')
    if digest(json.loads(plan_path.read_text('utf-8-sig'))) != plan_id or any(
            sha(Path(p)) != checksum for p, checksum in refs.items()):
        raise RuntimeError('Plan or reference changed during synthesis. Restart to pick up changes.')
    invalid = [r['id'] for r in rows if not cached(dest, r, out[str(r['id'])])]
    if invalid:
        raise RuntimeError(f'Failed final cache validation for {invalid}')
    synth = sum(g['synth'] for g in groups)
    seconds = sum(item['seconds'] for item in out.values())
    report = dict(batch=BATCH, seed=SEEDS[0], ids=list(range(len(rows))), plan=plan_id,
                  device=v.core.get_property('GPU', 'FULL_DEVICE_NAME'), openvino=v.ov.__version__,
                  load=load, warmup=0, total=clock()-start-load, tts=synth, sorted=True, cached=hits,
                  attempts=sum(len(g['ids']) for g in groups), flagged=[k for k, x in out.items() if x['retry']],
                  seconds=seconds, rtf=synth/seconds,
                  rss_peak=max((m[1] for m in mem), default=0)/GIB,
                  ov_gpu_peak=max((m[2] for m in mem), default=0)/GIB,
                  min_available=min((m[3] for m in mem), default=free)/GIB, available_before=free/GIB,
                  samples=len(mem), gpu_stats=v.core.get_property('GPU', 'GPU_MEMORY_STATISTICS'), groups=groups)
    save(log, report)
    save(done, dict(plan=plan_id, segments=len(out), seconds=seconds, flagged=report['flagged']))
    print(f"{scene} done: {seconds:.2f}s audio, {report['total']:.1f}s processing, "
          f"review {report['flagged']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenes', nargs='+')
    scenes = parser.parse_args().scenes
    if not set(scenes) <= {f'ch{i:02d}' for i in range(1, 42)}:
        parser.error('Use scene names from ch01 to ch41')
    # A concurrent finisher should wait for a new result when rerunning failures.
    for scene in set(scenes):
        (OUT / scene / 'synth.error').unlink(missing_ok=True)
    version = model_version()
    engine = Engine()
    failed = []
    for scene in dict.fromkeys(scenes):
        dest = OUT / scene
        try:
            produce(scene, version, engine)
        except Exception:
            failed.append(scene)
            error = traceback.format_exc()
            print(f'{scene} failed:\n{error}', flush=True)
            if dest.is_dir():
                (dest / 'synth.done').unlink(missing_ok=True)
                save(dest / 'synth.error', dict(error=error))
        else:
            (dest / 'synth.error').unlink(missing_ok=True)
    if failed:
        print('Failed scenes:', *failed, flush=True)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
