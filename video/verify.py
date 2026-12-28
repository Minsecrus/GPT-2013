# 成片核对：帧数、音画同步、有没有带上最新的混音、响度、解码、长黑屏。用法：python verify.py ch05 [ch06 …]
import json, pathlib, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.stdout.reconfigure(encoding='utf-8'); root = pathlib.Path(__file__).resolve().parent / 'out'
if '--vox' in sys.argv:
    root = root / 'vox'
    sys.argv.remove('--vox')
run = lambda *a: subprocess.run(a, capture_output=True)
pcm = lambda p: np.frombuffer(run('ffmpeg', '-v', 'error', '-i', str(p), '-ac', '1', '-ar', '8000', '-f', 's16le', '-').stdout, '<i2').astype(float)
def job(c):
    d = root / c; f = d / f'{c}.mp4'; tl = json.loads((d / 'timeline.js').read_text('utf-8')[len('window.TL='):]); want = int(tl['dur'] * 30 + .5); bad = []
    log = run('ffmpeg', '-hide_banner', '-i', str(f), '-vf', 'scale=320:-1,blackdetect=d=3.5:pix_th=0.06', '-af', 'ebur128=peak=true', '-f', 'null', '-').stderr.decode('utf-8', 'replace')
    got = int(re.sub(r'\D', '', run('ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'stream=nb_frames', '-of', 'csv=p=0', str(f)).stdout.decode()) or 0)
    a, b, off = pcm(f), pcm(d / 'voice.wav'), []
    for s in (20, int(tl['dur'] / 2), int(tl['dur']) - 60):
        x, y = a[s * 8000:(s + 20) * 8000], b[s * 8000:(s + 20) * 8000]; n = len(x) * 2; q = np.fft.irfft(np.fft.rfft(x, n) * np.conj(np.fft.rfft(y, n)), n); k = int(np.argmax(q)); off.append((k - n if k > n // 2 else k) / 8)
    I = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', log)[-1]); pk = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', log)[-1]); err = len(re.findall(r'(?i)error|invalid|corrupt', log)); blk = re.findall(r'black_start:([\d.]+).*?black_duration:([\d.]+)', log)
    if got != want: bad.append('帧数不符')
    if max(map(abs, off)) > 40: bad.append('音画不同步')
    m, v = d / 'mix.wav', d / 'voice.wav'
    if not m.exists() or not v.stat().st_mtime <= m.stat().st_mtime <= f.stat().st_mtime: bad.append('没有带上最新的混音')
    if pk > -.8: bad.append('峰值过高')
    if not -20 < I < -15: bad.append('响度异常')
    if err: bad.append('解码有错')
    return f"{'通过' if not bad else '有问题：' + '、'.join(bad)} {c} | {int(tl['dur'] // 60)}:{int(tl['dur'] % 60):02d} | 帧 {got}/{want} | 偏移 {off} ms | {I} LUFS 峰值 {pk} | 解码错误 {err} | 近黑超过 3.5 秒 {[(round(float(s)), round(float(l), 1)) for s, l in blk]} | {f.stat().st_size >> 20} MB"
with ThreadPoolExecutor(3) as e:
    for r in e.map(job, sys.argv[1:]): print(r)
