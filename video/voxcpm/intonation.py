"""Reapply six listening edits to the exact source takes, without retiming the dialogue."""
import argparse
import hashlib
import shutil

import numpy as np
import soundfile as sf

from finish import OUT, lock, read, save

RATE = 48000
# Each entry names the original recording. Never apply fixed time offsets to a new take.
SOURCES = {
    ('ch05', 95): '6193f82f6acadda5be9faceabf8c15f7676acf12e78a45d75ff5a94651f97be1',
    ('ch20', 25): '59501e1e13c87ebdf3bd247f2e548cb0a7ccc95c52ac3ed5a9db90e1b3e23410',
    ('ch28', 63): '42f1f4c610e06f8ceed56cd7ba518aceac9f157ce02465a6c7cae405d0c9132b',
    ('ch31', 66): 'df49544dfe63fc92e288968005ee5cd24e8c05a66c5c4c78431221c53256e71e',
    ('ch41', 106): '0d9537a050535b2594146fb785c21a4c61f627b378aec49053eb831a4a20016f',
    ('ch41', 134): '54674d6b339048986a06c80fc72c6e02fefcd56c082b94cbc13178f34bfc5761',
}
YIN = '0ec6973181060e9cfae2ac0847094350ebabcc0b2542902fe180efe8307b6241'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path, expected):
    if sha(path) != expected:
        raise ValueError(f'{path} is a different take. Check the new recording by ear.')
    x, rate = sf.read(path)
    if rate != RATE or x.ndim != 1:
        raise ValueError(path)
    return x


def pitch(x, grid, original, target, gain=.94):
    """Pitch-synchronous overlap-add. Grid in ms, measured and desired frequencies in Hz."""
    pos = np.arange(grid[0] * 48, grid[-1] * 48)
    before = np.cumsum(np.interp(pos / 48, grid, original)) / RATE
    after = np.cumsum(np.interp(pos / 48, grid, target)) / RATE
    center = pos[len(pos) // 2]
    radius = round(RATE / np.mean(original))
    pivot = center - radius // 2 + np.argmax(abs(x[center-radius//2:center+radius//2]))
    phase = np.interp(pivot, pos, before) % 1
    out = np.zeros(len(x))
    weight = out.copy()
    for cycle in np.arange(phase, after[-1], 1):
        dest = round(np.interp(cycle, after, pos))
        index = round(np.interp(dest, pos, before) - phase) + phase
        src = round(np.interp(index, before, pos))
        r = round(RATE / np.interp(src / 48, grid, original) * 1.08)
        window = np.hanning(2*r + 1)
        out[dest-r:dest+r+1] += window * x[src-r:src+r+1]
        weight[dest-r:dest+r+1] += window
    weight = weight[pos]
    fade = np.interp(pos, [pos[0], pos[0]+600, pos[-1]-600, pos[-1]], [0, 1, 1, 0])
    alpha = fade * np.clip(weight * 3, 0, 1)
    y = x.copy()
    y[pos] = x[pos]*(1-alpha) + alpha*out[pos]/np.maximum(weight, .0001)*gain
    return y


def edit(key, x):
    if key == ('ch05', 95):  # 抢着了
        return pitch(x, [3094, 3120, 3150, 3180, 3240, 3310, 3350, 3370],
                     [340, 364, 378, 384, 400, 421, 410, 387], [329, 312, 292, 310, 362, 441, 439, 386])
    if key == ('ch20', 25):  # 捡着你
        return pitch(x, [5248, 5285, 5310, 5345, 5380, 5400, 5420],
                     [185, 187, 193, 209, 216, 211, 204], [166, 155, 162, 199, 235, 226, 206])
    if key == ('ch28', 63):  # 烫着
        return pitch(x, [2300, 2330, 2350, 2385, 2408], [162, 157, 159, 164, 155], [136, 114, 126, 193, 206])
    if key == ('ch31', 66):  # 卡壳
        x = pitch(x, [15101, 15125, 15154, 15177, 15198, 15215],
                  [182, 183, 191, 198, 200, 198], [151, 128, 104, 94, 110, 126], 1.12)
        return pitch(x, [15280, 15301, 15331, 15347], [146, 129, 121, 113], [133, 135, 175, 134], 1)
    # Keep the q and b onsets. Borrow the falling -in from 印章 in the same narrator's voice.
    if key == ('ch41', 106):  # 沁出
        a, b = 1707*48, 1821*48
    elif key == ('ch41', 134):  # 鬓发
        x = pitch(x, [1321, 1343, 1380, 1430, 1461], [201, 194, 185, 163, 155], [208, 223, 193, 129, 115])
        x = pitch(x, [1480, 1510, 1538, 1578, 1598, 1626],
                  [195, 172, 164, 166, 175, 184], [210, 221, 190, 120, 124, 187], 1.08)
        a, b = 1346*48, 1459*48
    else:
        raise ValueError(key)
    donor = load(OUT / 'ch41/seg/013.wav', YIN)[9490*48:9606*48]
    span = np.arange(b-a)
    vowel = np.interp(span / (b-a) * len(donor), np.arange(len(donor)), donor)
    fade = np.interp(span, [0, 450, len(span)-500, len(span)-1], [0, 1, 1, 0])
    y = x.copy()
    y[a:b] += (vowel-x[a:b])*fade
    return y


def verify_edit(folder, i, item):
    key = folder.name, i
    original = item['original_sha256']
    if SOURCES.get(key) != original:
        raise ValueError(f'Unexpected source take for {key}')
    raw = load(folder / 'original' / f'{i:03}.wav', original)
    current = load(folder / 'seg' / f'{i:03}.wav', item['sha256'])
    expected = edit(key, raw)
    if current.shape != expected.shape or np.max(abs(expected - current)) > 1 / 32768:
        raise ValueError(f'Edit does not match the listening notes for {key}')


def process(scene, apply):
    folder = OUT / scene
    records = read(folder / 'seg.json')
    changes = []
    for key, source in SOURCES.items():
        name, i = key
        if name != scene:
            continue
        item = records[str(i)]
        path = folder / f'seg/{i:03}.wav'
        backup = folder / 'original' / path.name
        if item.get('original_sha256') == source:
            verify_edit(folder, i, item)
            print(scene, i, 'already edited')
            continue
        x = load(path, source)
        if item['sha256'] != source or item['seconds'] != len(x) / RATE:
            raise ValueError(f'Stale segment record for {key}')
        y = edit(key, x)
        if y.shape != x.shape or not np.isfinite(y).all() or abs(y).max() >= 1:
            raise ValueError(f'Invalid edited wave for {key}')
        tmp = path.with_suffix('.edit.wav')
        sf.write(tmp, y, RATE, 'PCM_16')
        changes.append((path, backup, tmp, item))
        print(scene, i, sha(tmp), 'apply' if apply else 'preview')
    if not apply or not changes:
        return
    for path, backup, tmp, item in changes:
        backup.parent.mkdir(exist_ok=True)
        if not backup.exists():
            shutil.copyfile(path, backup.with_suffix('.tmp'))
            backup.with_suffix('.tmp').replace(backup)
        load(backup, item['sha256'])
        if sha(path) != item['sha256']:
            raise ValueError(f'{path} changed during editing')
    done = folder / 'synth.done'
    marker = read(done)
    done.unlink()
    for path, backup, tmp, item in changes:
        item.update(original_sha256=item['sha256'], sha256=sha(tmp))
        tmp.replace(path)
    save(folder / 'seg.json', records)
    save(done, marker)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Install edits and keep the original recordings')
    args = parser.parse_args()
    for scene in sorted({s for s, i in SOURCES}):
        guard = lock(scene)
        if guard is None:
            raise RuntimeError(f'{scene} is being rendered')
        with guard:
            process(scene, args.apply)
