# 验收：按最终分镜重出全部镜头，与成片逐镜比对，生成总览图。用法：python review.py ch07
import glob, os, re, shutil, subprocess, sys, pathlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.stdout.reconfigure(encoding='utf-8'); c = sys.argv[1]; root = pathlib.Path(__file__).resolve().parent; O = root / 'out' / c
shutil.rmtree(O / 'stills', ignore_errors=True)
r = subprocess.run(['node', str(root / 'render.mjs'), c, '--stills', 'auto', '--workers', '3'], capture_output=True, text=True, encoding='utf-8'); assert r.returncode == 0, r.stderr
F = sorted((O / 'stills').glob('*.png'), key=lambda f: float(f.stem))
for f in glob.glob(str(O / 'review-*.png')): os.remove(f)
def sheet(k):
    L = O / f'review-{k:02d}.txt'; L.write_text(''.join(f"file 'stills/{f.name}'\nduration 1\n" for f in F[k * 30:k * 30 + 30]) + f"file 'stills/{F[min(len(F), k * 30 + 30) - 1].name}'\n", 'utf-8')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', str(L), '-vf', 'fps=1,scale=480:-1,tile=5x6:padding=6:color=0x555555', '-frames:v', '1', str(O / f'review-{k:02d}.png')], check=True); L.unlink()
def px(a): return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', *a, '-frames:v', '1', '-vf', 'scale=320:180', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout, np.uint8).astype(int)
def diff(f):
    a, b = px(['-i', str(f)]), px(['-ss', f.stem, '-i', str(O / f'{c}.mp4')]); return float(f.stem), float(np.abs(a - b).mean()) if len(a) == len(b) else 99.
with ThreadPoolExecutor(5) as e: list(e.map(sheet, range((len(F) + 29) // 30))); R = list(e.map(diff, F))
print(f'{c} 镜头 {len(F)}，总览 {(len(F) + 29) // 30} 张；成片与分镜差异超过 4 的：', [(f'{int(t // 60)}:{t % 60:04.1f}', round(d, 1)) for t, d in R if d > 4])
