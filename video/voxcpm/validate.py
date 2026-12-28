"""Verify the selected voice takes, edit sources, final mix and archive after release.py."""
import argparse
from collections import Counter
import json
from pathlib import Path

from finish import (ALL, VIDEO, OUT, read, still_current, stage_files,
                    stage_inputs, render_inputs, save)
from produce import cached, digest, model_version, plan_jobs, sha
from intonation import verify_edit


def require(valid, info):
    if not valid:
        raise ValueError(info)


def inspect(scene, version, config, archive, release):
    d = OUT / scene
    old = OUT / '首版' / scene
    plan = read(d / 'plan.json')
    records = read(d / 'seg.json')
    orig = read(old / 'seg.json')
    rows, refs = plan_jobs(plan, version)
    require(len(rows) == len(records), (scene, 'group count'))
    require(read(d / 'synth.done')['plan'] == digest(plan), (scene, 'stale synth.done'))
    require(read(d / 'report.json')['plan'] == digest(plan), (scene, 'stale report'))
    cast, replaced, locked = Counter(), Counter(), Counter()
    for row in rows:
        key = str(row['id'])
        who = row['who']
        item = records[key]
        require(cached(d, row, item), (scene, key, who, 'cache or wave mismatch'))
        if 'original_sha256' in item:
            verify_edit(d, row['id'], item)
        cast[who] += 1
        before = orig.get(key, {}).get('sha256')
        if before is None and key in orig:
            before = sha(old / 'seg' / f'{int(key):03d}.wav')
        if before != item['sha256']:
            replaced[who] += 1
        if who in config:
            kw = row['kw']
            require(kw['prompt_wav_path'] == kw['reference_wav_path'] and kw['prompt_text']
                    and row['text'] == ''.join(row['parts']), (scene, key, who, 'prompt'))
            locked[who] += 1
    for key, data in orig.items():
        if 'sha256' in data:
            require(sha(old / 'seg' / f'{int(key):03d}.wav') == data['sha256'],
                    (scene, key, 'first edition modified'))
    film = scene + '.mp4'
    require(sha(OUT / '首版' / 'final' / film) == archive[scene], (scene, 'archive SHA-256'))
    if release is not None:
        for phase, inputs, outputs in [
            ('stage', stage_inputs(scene), stage_files(scene)),
            ('check', render_inputs(scene), [d / 'check.json']),
            ('render', render_inputs(scene), [d / film]),
            ('verify', [d / film, d / 'timeline.js', d / 'voice.wav', d / 'mix.wav',
                        VIDEO / 'verify.py'], [d / 'verify.txt'])
        ]:
            still_current(scene, phase, inputs, outputs)
        require(sha(OUT / 'final' / film) == release[scene], (scene, 'released SHA-256'))
    return dict(scene=scene, groups=len(rows), cast=cast, replaced=replaced, prompted=locked,
                references={Path(k).name: v for k, v in refs.items()})


def countdowns():
    tl = read(OUT / 'ch05/timeline.js')
    first = {x['id']: x['words'][0]['t'] for x in tl['lines'] if x.get('words')}
    result = []
    for ids, want in [(['p37', 'p39'], [0, 10]),
                      (['p44.0', 'p44.1', 'p44.2', 'p44.3', 'p44.4', 'p45'], [0, 6, 14, 23, 31, 35])]:
        actual = [round(first[key] - first[ids[0]], 3) for key in ids]
        require(all(abs(a-b) <= .035 for a, b in zip(actual, want)), ('ch05', actual))
        result.append(actual)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--speech-only', action='store_true')
    p.add_argument('scenes', nargs='*', default=[])
    args = p.parse_args()
    scenes = list(dict.fromkeys(args.scenes)) or ALL
    require(set(scenes) <= set(ALL), scenes)
    config = read(Path(__file__).with_name('voices.json'))
    def hashes(root):
        return {x['scene']: x['sha256'] for x in read(root/'验收.json')['episodes']}
    archive = hashes(OUT/'首版')
    release = None if args.speech_only else hashes(OUT)
    version = model_version()
    episodes = []
    totals = {k: Counter() for k in ('cast', 'replaced', 'prompted')}
    for s in scenes:
        row = inspect(s, version, config, archive, release)
        episodes.append(row)
        for k in totals:
            totals[k].update(row[k])
        print(s, row['groups'], 'groups,', sum(row['replaced'].values()), 'changed', flush=True)
    report = dict(episodes=episodes, **totals)
    if 'ch05' in scenes and release is not None:
        report['countdowns'] = countdowns()
    if scenes == ALL and release is not None:
        save(OUT / '配音校验.json', report)
    print(json.dumps(totals, ensure_ascii=False))


if __name__ == '__main__':
    main()
