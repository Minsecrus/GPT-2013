"""Finish new dubs in their own work area. Can run during produce.py or after it."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback

import psutil

HERE = Path(__file__).resolve().parent
VIDEO = HERE.parent
OUT = VIDEO / 'out/vox'
FINAL = OUT / 'final'
PY = sys.executable
ALL = [f'ch{i:02d}' for i in range(1, 42)]
CHROME = Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
FONTS = [Path('C:/Windows/Fonts') / f for f in
         ('CascadiaMono.ttf', 'NotoSansSC-VF.ttf', 'NotoSerifSC-VF.ttf')]


def read(path):
    return json.loads(path.read_text('utf8').removeprefix('window.TL='))


def save(path, obj):
    tmp = path.with_suffix(f'.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), 'utf8')
    # Windows readers can briefly hold the previous snapshot without delete sharing.
    for i in range(30):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if i == 29:
                raise
            time.sleep(.1)


def emit(*message):
    print(time.strftime('%H:%M:%S'), *message, flush=True)


def status_path(selected):
    if not selected:
        return OUT / 'queue-status.json'
    key = '-'.join(sorted(set(selected)))
    if len(key) > 80:
        key = hashlib.sha256(key.encode()).hexdigest()[:16]
    return OUT / f'queue-status-{key}.json'


def lock(name):
    """The OS releases this advisory lock on close or process exit, even after a crash."""
    path = OUT / '.locks' / (name + '.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    f = path.open('a+b')
    try:
        f.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def run(folder, log, args, timeout=1600):
    emit(folder.name, log, 'start')
    with (folder / log).open('wb') as f:
        p = subprocess.Popen(args, cwd=VIDEO, stdout=f, stderr=subprocess.STDOUT)
        try:
            if p.wait(timeout=timeout):
                raise RuntimeError(f'Error in {log}')
        except subprocess.TimeoutExpired:
            for proc in psutil.Process(p.pid).children(recursive=True):
                try:
                    proc.terminate()
                except psutil.NoSuchProcess:
                    pass
            p.kill()
            p.wait()
            raise


def newer(target, *inputs):
    return target.is_file() and all(path.exists() and target.stat().st_mtime_ns >= path.stat().st_mtime_ns
                                    for path in inputs)


def stamp(paths):
    """Hash editable text, track large binary media by identity, size and modification time."""
    h = hashlib.sha256()
    last = 0
    for p in paths:
        st = p.stat()
        last = max(last, st.st_mtime_ns)
        h.update(json.dumps([str(p), st.st_ino, st.st_size, st.st_mtime_ns]).encode())
        if p.suffix in {'.js', '.html', '.py', '.json', '.txt', '.done'}:
            with p.open('rb') as f:
                h.update(hashlib.file_digest(f, 'sha256').digest())
    return h.hexdigest(), last


def stage_inputs(scene):
    src, d = VIDEO / scene, OUT / scene
    html = src / 'index.html'
    paths = [d / 'synth.done', d / 'plan.json', d / 'seg.json', src / 'script.json',
             HERE / 'stage.py', VIDEO / 'timeline.py', VIDEO / 'mix.py', html]
    if (src / 'sounds.py').exists():
        paths.append(src / 'sounds.py')
    for script in re.findall(r"""<script\s+src=["']([^"']+)["']""", html.read_text('utf8')):
        if script != f'../out/{scene}/timeline.js':
            paths.append((src / script).resolve())
    paths.extend(d / 'seg' / f'{i:03d}.wav' for i in range(len(read(d / 'plan.json'))))
    return paths


def stage_files(scene):
    d = OUT / scene
    return [d / 'stage.json', d / 'mix.wav', d / 'voice.wav', d / 'timeline.js',
            d / 'events.json', OUT / 'scenes' / scene / 'index.html']


def render_inputs(scene):
    return [*stage_files(scene), VIDEO / 'render.mjs', CHROME, *FONTS]


def cache(scene, phase, inputs, outputs, action, valid=lambda: True, *, force=False):
    """Adopt complete, fresh legacy outputs once. Commit the signature only on success."""
    state = OUT / scene / 'finish-cache.json'
    try:
        records = read(state)
        if not isinstance(records, dict):
            raise ValueError('Invalid cache manifest')
    except FileNotFoundError:
        records = {}
    except ValueError:
        records = dict.fromkeys(('stage', 'check', 'render', 'verify'))
    before, newest = stamp(inputs)
    if not force and all(p.is_file() and p.stat().st_size for p in outputs):
        old = records.get(phase)
        matches = (old == [before, stamp(outputs)[0]] if phase in records
                   else outputs[0].stat().st_mtime_ns >= newest)
        if matches and valid():
            if phase not in records:
                records[phase] = [before, stamp(outputs)[0]]
                save(state, records)
            return
    # Never adopt a truncated log or a half-written set of outputs after an interrupted run.
    records[phase] = None
    save(state, records)
    action()
    if not valid():
        raise RuntimeError(f'{scene} failed {phase} check, inspect {outputs[0].name}')
    if before != stamp(inputs)[0]:
        raise RuntimeError(f'{scene} inputs changed during {phase}, rerun')
    records[phase] = [before, stamp(outputs)[0]]
    save(state, records)


def check_ok(path):
    try:
        report = read(path)
        return report['frames'] > 0 and report['lost'] == [] and report['bad'] == []
    except (ValueError, KeyError, TypeError):
        return False


def prepare(scene):
    d = OUT / scene
    cache(scene, 'stage', stage_inputs(scene), stage_files(scene),
          lambda: run(d, 'stage.log', [PY, '-X', 'utf8', '-u', str(HERE / 'stage.py'), scene], 360))

    def check():
        run(d, 'check.log', ['node', 'render.mjs', scene, '--vox', '--check', '--fps', '30'], 420)
        text = (d / 'check.log').read_text('utf8')
        report, _ = json.JSONDecoder().raw_decode(text[text.index('{'):])
        save(d / 'check.json', report)
        emit(scene, 'frames checked', report['frames'], 'lost', report['lost'][:5], 'bad', report['bad'][:5])

    cache(scene, 'check', render_inputs(scene), [d / 'check.json'], check, lambda: check_ok(d / 'check.json'))
    return scene


def still_current(scene, phase, inputs, outputs):
    saved = read(OUT / scene / 'finish-cache.json')[phase]
    if saved != [stamp(inputs)[0], stamp(outputs)[0]]:
        raise RuntimeError(f'{scene} changed after {phase}, rerun before publishing')


def render(scene):
    d = OUT / scene
    still_current(scene, 'stage', stage_inputs(scene), stage_files(scene))
    still_current(scene, 'check', render_inputs(scene), [d / 'check.json'])
    cache(scene, 'render', render_inputs(scene), [d / f'{scene}.mp4'],
          lambda: run(d, 'final.log', ['node', 'render.mjs', scene, '--vox', '--fps', '30',
                                     '--workers', '3'], 3000))
    return scene


def relevel(scene, path, log):
    """Only retry an isolated loudness/peak failure, using the original PCM mix."""
    if not newer(log, path):
        return False
    text = log.read_text('utf8', errors='replace').strip()
    problem = re.match(r'有问题：([^ ]+) ' + scene + r' \|', text)
    measured = re.search(r'([-0-9.]+) LUFS 峰值 ([-0-9.]+)', text)
    if not problem or not measured or not set(problem[1].split('、')) <= {'峰值过高', '响度异常'}:
        return False
    loudness, peak = map(float, measured.groups())
    gain = round(5 + max(-4., min(4., -18.2 - loudness)), 2)
    limit = .60 if peak > -.8 else .70
    d = path.parent
    tmp = path.with_suffix('.level.mp4')
    still_current(scene, 'render', render_inputs(scene), [path])

    def remux():
        (d / 'verify-before-level.txt').write_text(text, 'utf8')
        af = f'volume={gain}dB,aresample=192000,alimiter=limit={limit}:level=false,aresample=48000'
        emit(scene, 're-encode audio only', af)
        run(d, 'level.log', ['ffmpeg', '-v', 'error', '-y', '-i', str(path), '-i', str(d / 'mix.wav'),
                             '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', af, '-c:a', 'aac',
                             '-b:a', '256k', '-movflags', '+faststart', str(tmp)], 600)
        tmp.replace(path)
    cache(scene, 'render', render_inputs(scene), [path], remux, force=True)
    return True


def verify(scene):
    d = OUT / scene
    f = d / (scene + '.mp4')
    log = d / 'verify.txt'
    adjusted = relevel(scene, f, log)
    try:
        return verify_file(scene, d, f, log)
    except RuntimeError:
        if adjusted or not relevel(scene, f, log):
            raise
        return verify_file(scene, d, f, log)


def verify_file(scene, d, f, log):
    streams = json.loads(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-of', 'json', '-show_streams', str(f)], timeout=60))['streams']
    v, a = streams
    duration = read(d / 'timeline.js')['dur']
    if ((v['width'], v['height'], v['avg_frame_rate'], v['codec_name'], a['codec_name'])
            != (1920, 1080, '30/1', 'h264', 'aac')
            or any(abs(float(s['duration']) - duration) > .05 for s in streams)):
        raise ValueError('Unexpected format or duration')
    cache(scene, 'verify', [f, d / 'timeline.js', d / 'voice.wav', d / 'mix.wav', VIDEO / 'verify.py'], [log],
          lambda: run(d, 'verify.txt', [PY, '-X', 'utf8', 'verify.py', '--vox', scene], 800),
          lambda: log.read_text('utf8', errors='replace').strip().startswith(f'通过 {scene} |'))
    emit(log.read_text('utf8').strip())
    still_current(scene, 'stage', stage_inputs(scene), stage_files(scene))
    still_current(scene, 'check', render_inputs(scene), [d / 'check.json'])
    still_current(scene, 'render', render_inputs(scene), [f])
    target = FINAL / f.name
    if not target.exists() or not os.path.samefile(f, target):
        tmp = target.with_suffix('.link.tmp')
        tmp.unlink(missing_ok=True)
        try:
            os.link(f, tmp)
        except OSError:
            shutil.copyfile(f, tmp)
        tmp.replace(target)
    return scene


def external_status(d, deadline):
    log = d / 'final.log'
    text = log.read_text('utf8', errors='replace') if log.is_file() else ''
    if 'Error' in text:
        raise RuntimeError('External renderer failed, inspect final.log')
    if newer(d / f'{d.name}.mp4', *stage_files(d.name)) and (not log.exists() or 'frames ' in text):
        # Pass through the normal cache adoption and source checks before publishing.
        return 'staging'
    if time.monotonic() >= deadline:
        raise TimeoutError('External renderer timed out, retry without --watch-37')
    return 'external'


def queue(args, stack):
    scenes = list(dict.fromkeys(args.scenes or ALL))
    status = status_path(args.scenes)
    guard = lock(status.stem)
    if guard is None:
        raise RuntimeError(f'An existing job owns {status.name}')
    stack.enter_context(guard)
    emit('status', status.name)
    work = {s: 'pending' for s in scenes}
    tasks, owners = {}, {}
    started = time.time_ns()
    deadline = time.monotonic() + args.watch_timeout
    idle = time.monotonic() + args.wait_timeout
    if args.watch_37 and 'ch37' in work:
        work['ch37'] = 'external'

    def fail(scene):
        work[scene] = 'error'
        msg = traceback.format_exc()
        if (OUT / scene).is_dir():
            (OUT / scene / 'finish.error').write_text(msg, 'utf8')
        emit(scene, msg[-350:])

    with ThreadPoolExecutor(max_workers=4) as pool:
        while True:
            free = psutil.virtual_memory().available / 2**30
            for fut, (s, phase) in list(tasks.items()):
                if not fut.done():
                    continue
                del tasks[fut]
                try:
                    fut.result()
                    work[s] = {'prepare': 'ready', 'render': 'verify', 'verify': 'done'}[phase]
                    (OUT / s / 'finish.error').unlink(missing_ok=True)
                except Exception:
                    fail(s)
                if work[s] in ('done', 'error'):
                    owners.pop(s).close()
            for scene in scenes:
                d = OUT / scene
                if work[scene] == 'external':
                    try:
                        work[scene] = external_status(d, deadline)
                    except Exception:
                        fail(scene)
                if work[scene] == 'pending':
                    err = d / 'synth.error'
                    if (d / 'synth.done').exists():
                        work[scene] = 'staging'
                        idle = time.monotonic() + args.wait_timeout
                    elif err.exists() and (not args.wait or err.stat().st_mtime_ns >= started):
                        work[scene] = 'error'
                    elif not args.wait:
                        work[scene] = 'skipped'
                    elif time.monotonic() >= idle:
                        emit(scene, 'timed out waiting for synth.done')
                        work[scene] = 'error'
            save(status, dict(at=time.strftime('%H:%M:%S'), pid=os.getpid(), free=round(free, 2), work=work))
            if all(s in ('done', 'error', 'skipped') for s in work.values()):
                break
            busy = any(s in ('pending', 'external') for s in work.values())
            volume = 1 if args.single or busy else 2
            for phase, label, cap, need in [('verify', 'verify', 1, 3.8), ('prepare', 'staging', 1, 5.2),
                                            ('render', 'ready', volume, 6)]:
                if sum(x[1] == phase for x in tasks.values()) >= cap or free < need:
                    continue
                for s in scenes:
                    if work[s] != label:
                        continue
                    if phase == 'prepare':
                        # Hold this episode from the start of staging through final publication.
                        guard = lock(s)
                        if guard is None:
                            continue
                        owners[s] = stack.enter_context(guard)
                    work[s] = 'running_' + phase
                    tasks[pool.submit(dict(prepare=prepare, render=render, verify=verify)[phase], s)] = (s, phase)
                    free -= 2.2
                    break
            time.sleep(2)
    emit('finished', work)
    return int('error' in work.values())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('scenes', nargs='*')
    cli.add_argument('--single', action='store_true')
    cli.add_argument('--wait', action='store_true')
    cli.add_argument('--watch-37', action='store_true', help='An existing separate job is rendering ch37')
    cli.add_argument('--watch-timeout', type=int, default=3300, help='Maximum seconds to wait for external ch37')
    cli.add_argument('--wait-timeout', type=int, default=3600, help='Max idle seconds between new synth.done files')
    args = cli.parse_args()
    if not set(args.scenes) <= set(ALL) or min(args.watch_timeout, args.wait_timeout) <= 0:
        cli.error('Use scenes ch01..ch41 and positive timeouts')
    FINAL.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        return queue(args, stack)


if __name__ == '__main__':
    sys.exit(main())
