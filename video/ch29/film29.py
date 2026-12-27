# 从第 28 集渲染好的阅读馆短片里挑几帧，缩小后打包成 out/ch29/film29.js（笔记本屏幕和整格播放用）。用法：python video/ch29/film29.py
import base64, json, pathlib, subprocess, sys
here = pathlib.Path(__file__).resolve().parent; src = here.parent / 'out/ch28/film'
STEP = {'W': 6, 'M': 6, 'A': 3, 'S': 3, 'D': 2}; R = {}
for s, k in STEP.items():
    F = sorted(src.glob(s + '[0-9][0-9][0-9].jpg'))[::k]
    R[s] = ['data:image/jpeg;base64,' + base64.b64encode(subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f), '-vf', 'scale=1280:-2' if s in 'ASD' else 'scale=960:-2', '-q:v', '5', '-f', 'mjpeg', '-'], capture_output=True, check=True).stdout).decode() for f in F]
(here.parent / 'out/ch29/film29.js').write_text('// 由 film29.py 生成：第 28 集《南湖光廊》短片的抽帧\nconst FSRC29 = ' + json.dumps({k: v for k, v in R.items() if v}) + ';\nwindow.FILM29 = {}; window.ready = Promise.all([window.ready, ...Object.entries(FSRC29).map(([k, L]) => Promise.all(L.map(s => { const m = new Image(); m.src = s; return m.decode().then(() => m); })).then(a => { window.FILM29[k] = a; }))]);\n', 'utf-8')
print({k: len(v) for k, v in R.items()}, round((here.parent / 'out/ch29/film29.js').stat().st_size / 1e6, 1), 'MB')
