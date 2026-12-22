// 逐帧渲染：node render.mjs <场景目录> [--workers 5] [--fps 30] [--from s --to s] [--stills 1,2.5,...]
// 页面需提供 window.ready (Promise) 与 window.renderAt(t)，并画在 <canvas id="c"> 上
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.dirname(fileURLToPath(import.meta.url));
const scene = process.argv[2];
const opt = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : process.argv[i + 1]; };
const fps = +opt('fps', 30), workers = +opt('workers', 5), out = path.join(root, 'out', scene);
const chrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const url = pathToFileURL(path.join(root, scene, 'index.html')).href + '?s=' + opt('scale', 1);  // --scale 2 即 4K
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function open() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gpt2013-render-'));
  const p = spawn(chrome, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${dir}`, '--no-first-run',
    '--allow-file-access-from-files', '--force-device-scale-factor=1', '--window-size=1920,1080', 'about:blank'], { stdio: 'ignore' });
  const portFile = path.join(dir, 'DevToolsActivePort');
  for (let i = 0; !fs.existsSync(portFile) || !fs.readFileSync(portFile, 'utf8').includes('\n'); i++) {
    if (i > 150) throw new Error('Chrome 没有启动'); await sleep(100);
  }
  const port = fs.readFileSync(portFile, 'utf8').split('\n')[0];
  const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(x => x.type === 'page');
  const ws = new WebSocket(page.webSocketDebuggerUrl); await once(ws, 'open');
  let id = 0; const wait = new Map();
  ws.onmessage = e => { const m = JSON.parse(e.data); if (wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); } };
  const send = (method, params = {}) => new Promise(r => { wait.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
  const run = async expression => {
    const { result: r } = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result.value;
  };
  await send('Page.navigate', { url });
  for (let i = 0; !(await run('typeof window.renderAt==="function"').catch(() => false)); i++) {
    if (i > 100) throw new Error('页面没有加载出 renderAt'); await sleep(100);
  }
  await run('window.ready.then(()=>1)');
  const close = async () => { await send('Browser.close').catch(() => {}); ws.close();
    if (p.exitCode === null) await Promise.race([once(p, 'exit'), sleep(4000)]);
    try { fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch {} };
  return { run, close };
}
const shot = async (b, t, type, q) => Buffer.from((await b.run(
  `renderAt(${t}),document.getElementById('c').toDataURL('image/${type}',${q})`)).split(',')[1], 'base64');
const ff = args => spawn('ffmpeg', ['-y', '-v', 'error', ...args], { stdio: ['pipe', 'inherit', 'inherit'] });
const done = async p => { const [c] = await once(p, 'exit'); if (c) throw new Error('ffmpeg 退出码 ' + c); };

const began = Date.now(), stills = opt('stills', '');
if (process.argv.includes('--events')) {
  const b = await open(); fs.writeFileSync(path.join(out, 'events.json'), JSON.stringify(await b.run('EVENTS'))); await b.close();
} else if (process.argv.includes('--check')) {
  const b = await open(); console.log(JSON.stringify(await b.run(`check(${1 / fps})`), null, 1)); await b.close();
} else if (stills) {
  const ts = stills === 'auto' ? await (async () => { const b = await open(); try { return await b.run('SHOTS'); } finally { await b.close(); } })() : stills.split(',').map(Number), dir = path.join(out, 'stills'); fs.mkdirSync(dir, { recursive: true });
  const n = Math.min(workers, ts.length);
  await Promise.all([...Array(n).keys()].map(async w => { const b = await open();
    try { for (let i = w; i < ts.length; i += n) fs.writeFileSync(path.join(dir, `${ts[i].toFixed(2).padStart(6, '0')}.png`), await shot(b, ts[i], 'png', 1)); }
    finally { await b.close(); } }));
} else {
  const only = opt('only', '') && opt('only', '').split(',').map(Number);   // 只重渲指定分段，其余沿用上次全片渲染的（workers 必须相同）
  const probe = await open(), dur = await probe.run('TL.dur'); await probe.close();
  const f0 = Math.round(+opt('from', 0) * fps), f1 = Math.round(Math.min(+opt('to', dur), dur) * fps), segs = [];
  await Promise.all([...Array(workers).keys()].map(async w => {
    const a = f0 + Math.floor((f1 - f0) * w / workers), z = f0 + Math.floor((f1 - f0) * (w + 1) / workers);
    const file = segs[w] = path.join(out, `seg${w}.mp4`); if (only && !only.includes(w)) return; const b = await open();
    const e = ff(['-f', 'image2pipe', '-c:v', 'mjpeg', '-r', fps, '-i', '-', '-c:v', 'libx264', '-threads', '2', '-preset', 'medium',
      '-crf', '16', '-pix_fmt', 'yuv420p', '-r', fps, file]), end = done(e);
    try { for (let f = a; f < z; f++) if (!e.stdin.write(await shot(b, f / fps, 'jpeg', .96))) await once(e.stdin, 'drain'); }
    finally { e.stdin.end(); await b.close(); }
    await end;
  }));
  fs.writeFileSync(path.join(out, 'segs.txt'), segs.map(s => `file '${s.replaceAll('\\', '/')}'`).join('\n'));
  const mix = path.join(out, 'mix.wav'), wav = fs.existsSync(mix) ? mix : path.join(out, 'voice.wav');
  await done(ff(['-f', 'concat', '-safe', '0', '-i', path.join(out, 'segs.txt'), '-ss', f0 / fps, '-t', (f1 - f0) / fps, '-i', wav,
    '-c:v', 'copy', '-af', 'volume=5dB,aresample=192000,alimiter=limit=0.76:level=false,aresample=48000', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', path.join(out, scene + '.mp4')]));
  console.log('frames', f1 - f0);
}
console.log('took', ((Date.now() - began) / 1000).toFixed(1), 's');
