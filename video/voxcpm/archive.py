"""Freeze the first verified cut before changing any readings. Run after release.py."""
import os
from pathlib import Path
import shutil

from release import OUT, SCENES, digest, read


def preserve(src, dest, link=False):
    dest.parent.mkdir(exist_ok=True, parents=True)
    if dest.exists():
        if not src.samefile(dest) and digest(src) != digest(dest):
            raise RuntimeError(f'Existing first cut differs: {dest}')
        return
    if link:
        # produce.py and render.mjs replace their finished files by atomic rename.
        # Never link tracks such as voice.wav which the timeline writer truncates.
        try:
            os.link(src, dest)
            return
        except OSError:
            pass
    tmp = dest.with_name(dest.name + '.copying')
    shutil.copy2(src, tmp)
    if digest(tmp) != digest(src):
        raise RuntimeError(f'Copy failed: {dest}')
    tmp.replace(dest)


def freeze():
    dest = OUT / '首版'
    report = read(OUT / '验收.json')
    if [x['scene'] for x in report['episodes']] != SCENES:
        raise RuntimeError('First run release.py on all 41 episodes')
    if (dest / '验收.json').exists():
        if report != read(dest / '验收.json'):
            raise RuntimeError('The first cut is already archived. Refusing to overwrite it.')
        print('First cut already archived')
        return
    for row in report['episodes']:
        scene = row['scene']
        movie = Path('final') / (scene + '.mp4')
        if not row['sha256'] or digest(OUT / movie) != row['sha256']:
            raise RuntimeError(f'{movie} changed since verification')
        preserve(OUT / movie, dest / movie, link=True)
        for name in ('seg.json', 'plan.json', 'report.json', 'synth.done', 'stage.json',
                     'timeline.js', 'script.json', 'check.json', 'verify.txt', 'events.json',
                     'voice/cues.json', 'voice.wav', 'voice-warnings.json'):
            preserve(OUT / scene / name, dest / scene / name)
        for i in range(row['groups']):
            name = f'seg/{i:03d}.wav'
            preserve(OUT / scene / name, dest / scene / name, link=True)
        print(scene, row['groups'], row['sha256'][:12], flush=True)
    for name in ('播放.html', '全集.m3u8', '复听.html', '验收.csv', '验收.json'):
        preserve(OUT / name, dest / name)


if __name__ == '__main__':
    freeze()
