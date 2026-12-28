"""Stage one VoxCPM episode for rendering, with all output under video/out/vox/chNN."""
import argparse
import ast
import difflib
from itertools import groupby
import json
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
from scipy.ndimage import uniform_filter1d
import soundfile as sf

VIDEO = Path(__file__).resolve().parents[1]
ROOT = VIDEO / 'out/vox'
SR = 48000
BIAS = .09  # SenseVoice onsets in the chapter 37 trial lagged the sound by 90 ms.
CHAINS = (
    (('p37', 'p38', 'p39'), (0, None, 10)),
    (('p44.0', 'p44.1', 'p44.2', 'p44.3', 'p44.4', 'p45'), (0, 6, 14, 23, 31, 35)),
)


def read(path):
    return json.loads(path.read_text('utf8').removeprefix('window.TL='))


def save(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False), 'utf8')
    tmp.replace(path)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def tidy(s):
    return re.sub(r'(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])', '', s).replace('“', '').replace('”', '').strip()


def split_group(folder, idx, group, rec, warnings):
    """Split a single take at local energy minima between forced-alignment anchors."""
    tag = f'{folder.name} seg {idx:03d}'
    parts = rec['parts']
    require(parts and len(parts) == len(group) and all(parts), f'{tag}: incomplete parts')
    expected = [tidy(s['say']) for s in group]
    key = f"{group[0]['who']}|{group[0]['style']}|{''.join(expected)}"
    require(parts == expected and rec['key'] == key, f'{tag}: stale audio, text or cast changed')
    require(not rec.get('limit_hit'), f'{tag}: truncated generation, resynthesize this group')
    x, rate = sf.read(folder / f'seg/{idx:03d}.wav')
    require(rate == SR and x.ndim == 1 and len(x) and np.isfinite(x).all(), f'{tag}: invalid audio')
    require(abs(len(x) / SR - rec.get('seconds', len(x) / SR)) <= .002, f'{tag}: wav length changed')
    e = np.sqrt(np.maximum(0, uniform_filter1d(x*x, 2400, mode='constant')))
    peak = e.max()
    require(peak > 1e-5 and np.abs(x).max() > .006, f'{tag}: silent audio')
    on = e > peak*.06
    x *= min(.075 / np.sqrt((x[on]**2).mean()), .92 / np.abs(x).max())
    sound = np.flatnonzero(e > peak*.025)
    a0 = max(0, int(sound[0]) - int(.03*SR))
    # A quiet final vowel can be 35-45 dB below the loudest consonant.
    # Look only in the immediate tail, never beyond the split into the next line.
    def release(last, end):
        bound = min(end, last + int(.18*SR))
        quiet = np.flatnonzero(e[last:bound] > peak*.004)
        if len(quiet) and quiet[-1] >= .035*SR:
            last += int(quiet[-1])
        return min(end, last + int(.05*SR))
    z0 = release(int(sound[-1]), len(x))
    starts = np.cumsum([0] + list(map(len, parts))).tolist()
    aligned = [(p, max(0., t-BIAS)) for p, t, _ in rec['align'] if t is not None]
    require(all(0 <= p < starts[-1] and np.isfinite(t) for p, t in aligned)
            and all(p < q and t <= u for (p, t), (q, u) in zip(aligned, aligned[1:])),
            f'{tag}: invalid alignment')
    if rec.get('retry'):
        warnings.append(f'{tag}: ASR flagged after retries')
    if not rec.get('got', '').strip():
        warnings.append(f'{tag}: no recognized transcript')
    # Missing anchors occasionally occur for tiny interjections or English labels.
    # Interpolate only for a part with no valid timestamp at all.
    anchors = []
    for k, text in enumerate(parts):
        a, z = starts[k:k+2]
        entries = [(p, t) for p, t in aligned if a <= p < z]
        if not entries:
            warnings.append(f"{tag} {group[k]['id']}: estimated timing (no alignment)")
            p = next((a+j for j, ch in enumerate(text) if ch.isalnum()), a)
            left = max(((q, t) for q, t in aligned if q < a), default=(-1, a0/SR))
            right = min(((q, t) for q, t in aligned if q >= z), default=(starts[-1], z0/SR))
            frac = (p-left[0])/(right[0]-left[0])
            entries = [(p, left[1]+(right[1]-left[1])*frac)]
        anchors.append(entries)

    cuts = [a0]
    min_len = int(.025*SR)
    require(z0 - a0 > len(parts)*min_len, f'{tag}: insufficient audio for {len(parts)} parts')
    for k in range(1, len(parts)):
        left = anchors[k-1][-1][1]
        right = anchors[k][0][1]
        low, high = cuts[-1]+min_len, z0-(len(parts)-k)*min_len
        i = max(low, int((left+.12)*SR))
        j = min(high+1, int(max(left+.17, right+.05)*SR))
        if i >= j or right-left < .09:
            warnings.append(f"{tag} {group[k]['id']}: narrow cut between words")
            mid = min(high, max(low, int((left+right)*.5*SR)))
            i, j = max(low, mid-480), min(high+1, mid+481)
        cuts.append(i + int(np.argmin(e[i:j])))
    cuts.append(z0)
    for k, part in enumerate(group):
        a, z = cuts[k:k+2]
        active = np.flatnonzero(e[a:z] > peak*.025)
        if len(active):
            start = max(a, a+int(active[0])-int(.03*SR))
            stop = release(a+int(active[-1]), z)
        else:
            start, stop = a, z
        y = x[start:stop].copy()
        fade = min(240, len(y)//4)
        if fade:
            y[:fade] *= np.linspace(0, 1, fade)
            y[-fade:] *= np.linspace(1, 0, fade)
        require(len(y) and np.abs(y).max() > .006, f"{tag} {part['id']}: empty cut {k}")
        cues = [(p-starts[k], min((len(y)-1)/SR, max(0., t-start/SR))) for p, t in anchors[k]]
        yield part, parts[k], y, cues


def collect(folder, warnings):
    plan = read(folder / 'plan.json')
    records = read(folder / 'seg.json')
    missing = set(map(str, range(len(plan)))) - records.keys()
    require(plan and not missing and len(plan) == len(records),
            f'{folder.name}: invalid segment set, missing {sorted(missing)}')
    for i, group in enumerate(plan):
        yield from split_group(folder, i, group, records[str(i)], warnings)


def text_indices(say, text):
    """As in timeline.py, needed only when some parts have offsets and some don't."""
    indices = []
    for op, a, b, c, d in difflib.SequenceMatcher(None, say, text, False).get_opcodes():
        indices.extend(min(len(text)-1, c if op == 'delete' else min(c+i-a, max(d-1, c)))
                       for i in range(a, b))
    return indices


def build_line(voice, line, parts):
    idx = line['id']
    audio = [np.zeros(int(.05*SR))]
    chars = []
    say = ''
    explicit = any('offsets' in p for p, *_ in parts)
    for k, (p, text, y, cues) in enumerate(parts):
        if k:
            audio.append(np.zeros(int((.30 if p['who'] != 'n' else .26)*SR)))
        off = sum(map(len, audio))/SR
        if explicit:
            if 'offsets' in p:
                positions = p['offsets']
            else:
                positions = [i+p['a'] for i in text_indices(text, line['text'][p['a']:p['b']])]
            require(len(positions) == len(text)
                    and all(isinstance(i, int) and 0 <= i < len(line['text']) for i in positions),
                    f'{idx} part {k}: offsets outside original text')
        for pos, t in cues:
            i = positions[pos] if explicit else len(say)+pos
            w = line['text'][i] if explicit else text[pos]
            # Match the existing trial's NumPy millisecond rounding at half samples.
            chars.append(dict(t=float(np.round(off+t, 3)), s=i, e=i, w=w))
        say += text
        audio.append(y)
    require(chars and all(a['s'] <= b['s'] and a['t'] <= b['t'] for a, b in zip(chars, chars[1:])),
            f'{idx}: empty or non-monotonic line cues')
    path = voice / f'{idx}.wav'
    sf.write(path, np.concatenate(audio), SR, 'PCM_16')
    return dict(id=idx, say=line['text'] if explicit else say, cues=chars)


def heard(path):
    """Match timeline.py's trailing silence removal."""
    x, rate = sf.read(path)
    nonzero = np.flatnonzero(np.abs(x) > .001)
    require(len(nonzero) and rate == SR, f'{path}: no usable voice')
    return min(len(x), nonzero[-1]+int(.06*SR))/SR


def sync_ch05(script, cues, voice, warnings):
    lines = {l['id']: l for l in script}
    by_id = {c['id']: c['cues'] for c in cues}
    for chain, targets in CHAINS:
        first = by_id[chain[0]][0]['t']
        elapsed = 0.
        for a, b, target in zip(chain, chain[1:], targets[1:]):
            path = voice / f'{a}.wav'
            duration = heard(path)
            if target is not None:
                budget = first + target - by_id[b][0]['t'] - elapsed - lines[b].get('pre', 0)
                if budget-duration < .20:
                    # Keep the spoken words intact if a new reading overruns the fixed interval.
                    require(budget > .35, f'ch05 {a}: no time left in countdown')
                    factor = duration/(budget-.28)
                    require(factor <= 1.35, f'ch05 {a}: needs a shorter take, tempo {factor:.3f}')
                    tmp = path.with_suffix('.tempo.wav')
                    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(path), '-af',
                                    f'atempo={factor}', '-c:a', 'pcm_s16le', str(tmp)], check=True)
                    tmp.replace(path)
                    for c in by_id[a]:
                        c['t'] = round(c['t']/factor, 3)
                    if a == chain[0]:
                        first = by_id[a][0]['t']
                        budget = first + target - by_id[b][0]['t'] - elapsed - lines[b].get('pre', 0)
                    duration = heard(path)
                    warnings.append(f'ch05 {a}: adjusted tempo to {factor:.3f} for countdown')
                lines[a]['post'] = float(budget-duration)
                require(lines[a]['post'] > .1, f'ch05 {a}: countdown overlap')
            elapsed += duration + lines[a]['post'] + lines[b].get('pre', 0)


def stage_voice(scene, folder, warnings):
    script = read(VIDEO / scene / 'script.json')
    voice = folder / 'voice'
    voice.mkdir(exist_ok=True)
    spoken = [l for l in script if 'silent' not in l]
    groups = groupby(collect(folder, warnings), key=lambda row: row[0]['id'])
    cues = []
    for line, (idx, parts) in zip(spoken, groups, strict=True):
        require(line['id'] == idx, f"{scene}: expected {line['id']} but got {idx}")
        cues.append(build_line(voice, line, list(parts)))
    if scene == 'ch05':
        sync_ch05(script, cues, voice, warnings)
    save(voice / 'cues.json', cues)
    save(folder / 'script.json', script)
    with (folder / 'timeline.txt').open('w', encoding='utf8') as f:
        subprocess.run([sys.executable, str(VIDEO / 'timeline.py'), str(folder), '--take', str(folder), '--soft-tails'],
                       check=True, stdout=f)
    timeline = read(folder / 'timeline.js')
    lines = {l['id']: l for l in timeline['lines']}
    for line in lines.values():
        words = line['words']
        require(words and all(a['a'] <= b['a'] and a['t'] <= b['t'] for a, b in zip(words, words[1:])),
                f"{scene} {line['id']}: invalid timeline")
        require(line['t0'] <= words[0]['t'] and words[-1]['t'] <= line['t1']+.002,
                f"{scene} {line['id']}: cue outside line")
    if scene == 'ch05':
        for chain, targets in CHAINS:
            first = lines[chain[0]]['words'][0]['t']
            for idx, target in zip(chain, targets):
                if target is not None:
                    require(abs(lines[idx]['words'][0]['t']-first-target) < .0011,
                            f'ch05 {idx}: countdown out of sync')
    print(f"{scene}: {len(cues)} spoken, {len(script)-len(cues)} silent, {timeline['dur']:.3f}s",
          flush=True)
    return timeline


def mix(scene, folder):
    """Reuse the production sound recipes and mix in blocks to limit peak memory."""
    src = VIDEO / 'mix.py'
    tree = ast.parse(src.read_text('utf8'))
    # mix.py is a top-level executable. Select just its sound generators, without
    # loading the old tracks or running its output code against the old folder.
    defs = []
    for statement in tree.body:
        if isinstance(statement, ast.FunctionDef):
            defs.append(statement)
        elif isinstance(statement, ast.Assign) and isinstance(statement.targets[0], ast.Name):
            name = statement.targets[0].id
            if name in ('rng', 'tm', 'K'):
                defs.append(statement)
            if name == 'bed':
                bed_expr = compile(ast.Expression(statement.value), str(src), 'eval')
    own = VIDEO / scene / 'sounds.py'
    ns = dict(np=np, json=json, SR=SR, out=folder, own=own)
    if scene == 'ch30':
        # The long rain effect ducks according to the actual voice waveform.
        ns['v'] = sf.read(folder / 'voice.wav', dtype='float32')[0]
    exec(compile(ast.Module(defs, type_ignores=[]), str(src), 'exec'), ns)
    if own.is_file():
        exec(compile(own.read_text('utf8'), str(own), 'exec'), ns)
    events = read(folder / 'events.json')
    timeline = read(folder / 'timeline.js')
    v = sf.info(folder / 'voice.wav')
    n = v.frames
    require(v.channels == 1 and v.samplerate == SR and abs(n/SR-timeline['dur']) < .001,
            f'{scene}: mismatched voice.wav and timeline')
    fx = np.zeros(n)
    # Same 10 ms gate grid as mix.py. Never allocate long full-rate gate or bed arrays.
    grid = np.arange(0, n, 480)
    gate = np.ones(len(grid))
    for e in events:
        name = e['k']
        if name == 'wind':
            x = ns[name](e['d'])
        elif name == 'whir':
            x = ns[name](e['d'], e['v'])
        else:
            x = ns['K'][name]()
        pos = max(0, int(e['t']*SR))
        require(pos < n and np.isfinite(x).all(), f'{scene}: invalid sound event {e}')
        fx[pos:pos+len(x)] += x[:n-pos] * e.get('g', 1)
        del x
        if name in ('hit', 'del'):
            left, right = (-.8, 0.) if name == 'hit' else (-.3, .5)
            start, stop = np.searchsorted(grid, [int((e['t']+d)*SR) for d in (left, right)])
            gate[start:stop] = 0
    envelope = np.convolve(np.pad(gate, 6, 'edge'), np.ones(13)/13, 'valid')
    grid = grid/SR
    block = 10*SR
    peak = 0.
    with sf.SoundFile(folder / 'voice.wav') as voice:
        for start in range(0, n, block):
            end = min(n, start+block)
            t = np.arange(start, end)/SR
            bed = eval(bed_expr, dict(np=np, t=t))
            bed *= np.interp(t, grid, envelope)*np.minimum(1, t/1.5)*np.minimum(1, (n/SR-t)/2)
            chunk = fx[start:end]
            chunk += voice.read(end-start)
            chunk += bed
            peak = max(peak, float(np.abs(chunk).max()))
    require(peak > .01 and np.isfinite(peak), f'{scene}: invalid mix peak')
    gain = min(1, .89/peak)
    tmp = folder / 'mix.part.wav'
    with sf.SoundFile(tmp, 'w', SR, 1, subtype='PCM_16') as dest:
        for start in range(0, n, block):
            dest.write((fx[start:start+block]*gain*32767).astype('<i2'))
    tmp.replace(folder / 'mix.wav')
    print(f'{scene}: mixed {n/SR:.3f}s, {len(events)} events, peak before limit {peak:.3f}', flush=True)
    return dict(seconds=timeline['dur'], events=len(events), peak=peak, gain=gain)


def main():
    sys.stdout.reconfigure(encoding='utf8')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('scene', choices=[f'ch{i:02d}' for i in range(1, 42)])
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--voice-only', action='store_true', help='Stop after voice.wav and timeline.js')
    mode.add_argument('--mix-only', action='store_true', help='Rebuild events and mix from the staged timeline')
    args = cli.parse_args()
    scene = args.scene
    folder = ROOT / scene
    warnings = []
    if not args.mix_only:
        stage_voice(scene, folder, warnings)
        save(folder / 'voice-warnings.json', warnings)
    elif (folder / 'voice-warnings.json').exists():
        warnings = read(folder / 'voice-warnings.json')
    for note in warnings:
        print('Warning:', note, flush=True)
    if not args.voice_only:
        entry = ROOT / 'scenes' / scene / 'index.html'
        entry.parent.mkdir(exist_ok=True, parents=True)
        source = (VIDEO / scene / 'index.html').read_text('utf8')
        require(source.count(f'../out/{scene}/timeline.js') == 1, 'Unexpected timeline source')
        html = source.replace('<title>', f'<base href="../../../../{scene}/"><title>', 1)
        require('<base href=' in html, 'Missing scene base')
        entry.write_text(html.replace(f'../out/{scene}/timeline.js', f'../out/vox/{scene}/timeline.js'), 'utf8')
        subprocess.run(['node', str(VIDEO / 'render.mjs'), scene, '--vox', '--events'], cwd=VIDEO, check=True)
        report = mix(scene, folder)
        save(folder / 'stage.json', dict(scene=scene, warnings=warnings, **report))


if __name__ == '__main__':
    main()
