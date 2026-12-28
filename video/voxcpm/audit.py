"""Read-only inventory of the original episodes. Rebuild scripts only inside a temporary copy."""
import argparse
import csv
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import wave

VIDEO = Path(__file__).resolve().parents[1]
OUT = VIDEO / 'out'
GIB = 2**30
sys.path.insert(0, str(VIDEO))
from edge_archive import edge_script


def read(path):
    return json.loads(path.read_text('utf8').removeprefix('window.TL='))


def compare_script(n, src, lines):
    # ch05 uses the original line timings when generating two countdowns.
    with tempfile.TemporaryDirectory(prefix='gpt2013-script-') as tmp:
        work = Path(tmp) / 'video'
        chapter = work / src.name
        chapter.mkdir(parents=True)
        (work.parent / 'chapters').mkdir()
        shutil.copy(VIDEO.parent / f'chapters/{n}.md', work.parent / 'chapters')
        shutil.copy(VIDEO / 'narration.py', work)
        script = shutil.copy(src / 'build_script.py', chapter)
        if n == 1:
            (work / 'ch01-delete').mkdir()
            shutil.copy(VIDEO / 'ch01-delete/script.json', work / 'ch01-delete')
        if n == 5:
            shutil.copytree(OUT / src.name / 'voice', work / 'out' / src.name / 'voice')
        run = subprocess.run([sys.executable, '-X', 'utf8', str(script)], cwd=work,
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if run.returncode:
            return 'build failed: ' + run.stderr.decode('utf8', 'replace').strip().splitlines()[-1]
        built = read(chapter / 'script.json')
        if built != lines:
            if [(l['id'], l['text']) for l in lines] != [(l['id'], l['text']) for l in built]:
                return 'changed text or IDs'
            return 'changed settings: ' + ','.join(l['id'] for l, b in zip(lines, built) if l != b)
    return 'ok'


def wav_length(p):
    with wave.open(str(p), 'rb') as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (48000, 1, 2) or not w.getnframes():
            raise ValueError(f'bad PCM format or empty {p}')
        return w.getnframes() / 48000


def inventory(n):
    name = f'ch{n:02d}'
    src, out = VIDEO / name, OUT / name
    voice = out / 'voice'
    lines = read(src / 'script.json')
    spoken = [l for l in lines if 'silent' not in l]
    legacy = [l for l in edge_script(name) if 'silent' not in l]
    spoken_ids = {l['id'] for l in spoken}
    tl, cues = read(out / 'timeline.js'), read(voice / 'cues.json')
    events = read(out / 'events.json')
    mp4 = out / (name + '.mp4')
    streams = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_entries',
        'stream=codec_type,codec_name,width,height,avg_frame_rate,nb_frames,duration,sample_rate',
        '-of', 'json', str(mp4)]))['streams']
    video, = [s for s in streams if s['codec_type'] == 'video']
    audio, = [s for s in streams if s['codec_type'] == 'audio']
    issues = []
    def test(ok, label):
        if not ok:
            issues.append(label)
    built = compare_script(n, src, lines)
    test(built == 'ok', built)
    test(not any('edge' in l for l in lines), 'legacy reading in active script')
    test(len({l['id'] for l in lines}) == len(lines), 'duplicate ID')
    test([(l['id'], l['text']) for l in lines] ==
         [(l['id'], l['text']) for l in tl['lines']], 'timeline text or ID')
    test([(l['id'], l.get('edge', l['text'])) for l in legacy] ==
         [(l['id'], l['say']) for l in cues], 'cue text or ID')
    test(all(c['cues'] for c in cues), 'empty cues')
    test(all(l['words'] and 0 <= l['t0'] < l['t1'] <= tl['dur'] and
             all(a['t'] <= b['t'] and a['a'] <= b['a'] for a, b in zip(l['words'], l['words'][1:]))
             for l in tl['lines']), 'timeline order')
    wavs = [voice / (l['id'] + '.wav') for l in spoken]
    for p in wavs:
        wav_length(p)
    v, m = out / 'voice.wav', out / 'mix.wav'
    test(all(abs(wav_length(p) - tl['dur']) < .001 for p in (v, m)), 'wav duration')
    test(v.stat().st_mtime <= m.stat().st_mtime <= mp4.stat().st_mtime, 'mix timestamp')
    test(int(video['nb_frames']) == int(tl['dur'] * 30 + .5), 'frame count')
    test(all(abs(float(s['duration']) - tl['dur']) <= .05 for s in (video, audio)), 'MP4 duration')
    refs = re.findall(r'<script\s+src=["\x27]([^"\x27]+)', (src / 'index.html').read_text('utf8'))
    test(f'../out/{name}/timeline.js' in refs, 'wrong timeline source')
    for ref in refs:
        test((src / ref).is_file(), 'missing ' + ref)
    log = (out / 'final.log').read_text('utf8', errors='replace') if (out / 'final.log').exists() else ''
    chunks = re.findall(r'共 (\d+) 块，重渲 (\d+) 块\s+frames (\d+)\s+took ([0-9.]+) s', log)
    blocks, rendered, frames, took = chunks[-1] if chunks else ('', '', '', '')
    full = bool(chunks and blocks == rendered and int(frames) == int(video['nb_frames']))
    return dict(scene=name, lines=len(lines), spoken=len(spoken), silent=len(lines)-len(spoken),
                archived_edge=sum('edge' in l for l in legacy), quoted=sum('“' in l['text'] for l in spoken),
                year_zero=sum('〇' in l['text'] for l in spoken),
                latin_digit=sum(bool(re.search('[A-Za-z0-9]', l['text'])) for l in spoken),
                seconds=tl['dur'], silent_seconds=round(sum(l.get('silent', 0) for l in lines), 3),
                talk_seconds=round(sum(l['t1']-l['t0'] for l in tl['lines']
                                      if l['id'] in spoken_ids), 3),
                events=len(events), custom_sounds=int((src / 'sounds.py').exists()),
                assets=' '.join(r for r in refs if '../out/' in r and not r.endswith('/timeline.js')),
                frames=int(video['nb_frames']), size=f"{video['width']}x{video['height']}",
                fps=video['avg_frame_rate'], codecs=video['codec_name'] + '/' + audio['codec_name'],
                mp4_bytes=mp4.stat().st_size, chunks_bytes=sum(p.stat().st_size for p in (out/'chunks').glob('*.mp4')),
                wav_bytes=sum(p.stat().st_size for p in [*wavs, v, m]), blocks=blocks,
                rendered=rendered, render_seconds=took, full_render=int(full), issues=' | '.join(issues))


def main():
    sys.stdout.reconfigure(encoding='utf8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, help='Optional inventory, UTF-8 with BOM')
    args = parser.parse_args()
    rows = []
    for n in range(1, 42):
        try:
            row = inventory(n)
        except (ValueError, OSError, KeyError, subprocess.SubprocessError, wave.Error, EOFError) as err:
            row = dict(scene=f'ch{n:02d}', issues=str(err))
        rows.append(row)
        if row['issues']:
            print(row['scene'], row['issues'])
    if args.csv:
        with args.csv.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, list(dict.fromkeys(k for row in rows for k in row)))
            writer.writeheader()
            writer.writerows(rows)
    complete = [r for r in rows if 'seconds' in r]
    print('Scanned', len(complete), 'episodes. Flagged:', sum(bool(r['issues']) for r in rows))
    for key in ('lines', 'spoken', 'silent', 'archived_edge', 'quoted', 'year_zero', 'latin_digit', 'seconds',
                'silent_seconds', 'talk_seconds', 'events', 'custom_sounds', 'frames',
                'mp4_bytes', 'chunks_bytes', 'wav_bytes'):
        value = sum(r[key] for r in complete)
        print(key, f'{value / GIB:.2f} GiB' if key.endswith('_bytes') else round(value, 3))
    full = [r for r in complete if r['full_render']]
    print('Full runs', len(full), 'render s', round(sum(float(r['render_seconds']) for r in full), 1),
          'video s', round(sum(r['seconds'] for r in full), 1))
    print('Free GiB', round(shutil.disk_usage(VIDEO).free / GIB, 1))
    return int(any(r['issues'] for r in rows))


if __name__ == '__main__':
    sys.exit(main())
