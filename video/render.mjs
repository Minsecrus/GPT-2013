// 逐帧渲染：node render.mjs <场景目录> [--workers 5] [--fps 30] [--stills 1,2.5,...]  只重渲画面有变化的 10 秒块
// 默认让浏览器用显卡直接把画布编码成 H.264（比逐帧导出 JPEG 再交给 x264 快 5 倍以上）；没有硬件编码或要对比时加 --x264
// 页面需提供 window.ready (Promise) 与 window.renderAt(t)，并画在 <canvas id="c"> 上
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.dirname(fileURLToPath(import.meta.url));
const scene = process.argv[2];
const opt = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : process.argv[i + 1]; };
const vox = process.argv.includes('--vox');
if (vox && !/^ch\d{2}$/.test(scene)) throw Error('Expected a numbered episode');
const fps = +opt('fps', 30), workers = +opt('workers', vox ? 3 : 5), out = path.join(root, 'out', vox ? 'vox' : '', scene);
const chrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const entry = path.join(root, vox ? 'out/vox/scenes' : '', scene, 'index.html');
const url = pathToFileURL(entry).href + '?s=' + opt('scale', 1);  // --scale 2 即 4K
// The isolated VOX builds start with a cold cache. Track source inputs instead of drawing
// every frame twice. Any change invalidates that whole episode's picture cache.
function sceneDigest() {
  const html = fs.readFileSync(entry, 'utf8');
  const hash = createHash('sha256').update(html).update(fs.readFileSync(fileURLToPath(import.meta.url)));
  for (const [, src] of html.matchAll(/<script\s+src=["']([^"']+)["']/g))
    hash.update(fs.readFileSync(path.resolve(root, scene, src)));
  for (const file of ['CascadiaMono.ttf', 'NotoSansSC-VF.ttf', 'NotoSerifSC-VF.ttf'])
    hash.update(fs.readFileSync(path.join('C:/Windows/Fonts', file)));
  return hash.update(String(fs.statSync(chrome).mtimeMs)).digest('hex').slice(0, 24);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function open(scale) {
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
  ws.onmessage = e => { const m = JSON.parse(e.data); if (wait.has(m.id)) { wait.get(m.id)[0](m); wait.delete(m.id); } };
  ws.onclose = () => { for (const [, no] of wait.values()) no(new Error('浏览器连接已断开')); wait.clear(); };   // 关浏览器时常常连接先断、回复不来，不处理就会一直等下去
  const send = (method, params = {}) => new Promise((ok, no) => { if (ws.readyState !== 1) return no(new Error('浏览器连接已断开')); wait.set(++id, [ok, no]); ws.send(JSON.stringify({ id, method, params })); });
  const run = async expression => {
    const { result: r } = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result.value;
  };
  await send('Page.navigate', { url: scale ? url.replace(/s=[^&]*$/, 's=' + scale) : url });
  for (let i = 0; !(await run('typeof window.renderAt==="function"&&document.readyState==="complete"').catch(() => false)); i++) {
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
// 在页面里编码第 a 到 z 帧，返回 H.264 裸流。两条路画质、偏色相当，但文件头不同，所以块名里带 -w，不和 x264 的块混拼
const encode = (a, z) => `(async()=>{const c=document.getElementById('c'),out=[];let bad;const e=new VideoEncoder({output:k=>{const b=new Uint8Array(k.byteLength);k.copyTo(b);out.push(b)},error:x=>bad=x});
  e.configure({codec:c.width>1920?'avc1.640033':'avc1.640028',width:c.width,height:c.height,framerate:${fps},bitrate:${opt('scale', 1) > 1 ? 40e6 : 14e6},bitrateMode:'variable',hardwareAcceleration:'prefer-hardware',latencyMode:'quality',avc:{format:'annexb'}});
  for(let f=${a};f<${z};f++){renderAt(f/${fps});const v=new VideoFrame(c,{timestamp:Math.round((f-${a})*1e6/${fps}),duration:Math.round(1e6/${fps})});e.encode(v,{keyFrame:(f-${a})%${fps * 5}===0});v.close();while(e.encodeQueueSize>4&&!bad)await new Promise(r=>setTimeout(r,1));if(bad)throw bad}
  await e.flush();e.close();const u=new Uint8Array(out.reduce((n,b)=>n+b.length,0));let o=0;for(const b of out){u.set(b,o);o+=b.length}let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode(...u.subarray(i,i+32768));return btoa(s)})()`;
const ff = args => spawn('ffmpeg', ['-y', '-v', 'error', ...args], { stdio: ['pipe', 'inherit', 'inherit'] });
const done = async p => { const [c] = await once(p, 'exit'); if (c) throw new Error('ffmpeg 退出码 ' + c); };

// 多个进程排队：占住本机端口当锁，进程退出自动释放。整片渲染同时只有一个，检查和定格图最多三个
async function hold(ports, what) { for (let said = 0; ; said = 1) { for (const p of ports) { const s = net.createServer(); if (await new Promise(r => { s.once('error', () => r(false)); s.listen({ port: p, host: '127.0.0.1', exclusive: true }, () => r(true)); })) { s.unref(); return; } } if (!said) console.log('排队等待：' + what); await sleep(1000); } }
const light = ['--events', '--check', '--stills'].some(k => process.argv.includes(k));
if (vox && !light) await hold([47500 + Number(scene.slice(2))], '同集渲染');
await hold(light ? [47321, 47322, 47323] : vox ? [47311, 47312] : [47311], light ? '检查/定格图' : '整片渲染');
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
  const probe = await open(), total = Math.round(await probe.run('TL.dur') * fps); await probe.close();
  const slow = process.argv.includes('--x264'), size = 10 * fps, n = Math.ceil(total / size), dir = path.join(out, 'chunks'); fs.mkdirSync(dir, { recursive: true });
  const pool = async (list, scale, job) => { const q = [...list]; await Promise.all(Array.from({ length: Math.min(workers, q.length) }, async () => { const b = await open(scale); try { while (q.length) await job(b, q.shift()); } finally { await b.close(); } })); };
  const span = c => [c * size, Math.min(total, (c + 1) * size)], all = [...Array(n).keys()], name = [];
  const version = vox ? sceneDigest() : null;
  if (vox) {
    const wav = path.join(out, 'mix.wav');
    if (!fs.existsSync(wav) || ['voice.wav', 'timeline.js', 'events.json'].some(f => fs.statSync(path.join(out, f)).mtimeMs > fs.statSync(wav).mtimeMs)) throw Error('请先重新生成新版混音');
    for (const c of all) {
      const [a, z] = span(c);
      name[c] = path.join(dir, `${version}-${a}-${opt('scale', 1)}x${fps}-${z-a}${slow ? '' : '-w'}.mp4`);
    }
  } else await pool(all, .5, async (b, c) => { const [a, z] = span(c); name[c] = path.join(dir, `${await b.run(`fingerprint(${a},${z},${fps})`)}-${opt('scale', 1)}x${fps}-${z - a}${slow ? '' : '-w'}.mp4`); });
  const need = all.filter(c => !fs.existsSync(name[c]) && name.indexOf(name[c]) === c); console.log(`共 ${n} 块，重渲 ${need.length} 块`);
  await pool(need, undefined, async (b, c) => { const [a, z] = span(c), tmp = name[c].replace('.mp4', '.part.mp4');
    if (!slow) { const e = ff(['-f', 'h264', '-r', fps, '-i', '-', '-c', 'copy', tmp]), end = done(e); e.stdin.end(Buffer.from(await b.run(encode(a, z)), 'base64')); await end; fs.renameSync(tmp, name[c]); return; }
    const e = ff(['-f', 'image2pipe', '-c:v', 'mjpeg', '-r', fps, '-i', '-', '-c:v', 'libx264', '-threads', '2', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p', '-r', fps, tmp]), end = done(e);
    try { for (let f = a; f < z; f++) if (!e.stdin.write(await shot(b, f / fps, 'jpeg', .96))) await once(e.stdin, 'drain'); } finally { e.stdin.end(); }
    await end; fs.renameSync(tmp, name[c]); });
  fs.writeFileSync(path.join(out, 'segs.txt'), name.map(s => `file '${s.replaceAll('\\', '/')}'`).join('\n'));
  const mix = path.join(out, 'mix.wav'), wav = fs.existsSync(mix) ? mix : path.join(out, 'voice.wav');
  const final = path.join(out, scene + '.mp4'), target = vox ? path.join(out, scene + '.part.mp4') : final;
  if (vox && version !== sceneDigest()) throw Error('渲染期间画面来源发生变化');
  await done(ff(['-f', 'concat', '-safe', '0', '-i', path.join(out, 'segs.txt'), '-i', wav, '-map', '0:v', '-map', '1:a',
    '-c:v', 'copy', '-af', 'volume=5dB,aresample=192000,alimiter=limit=0.76:level=false,aresample=48000', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', target]));
  if (vox) fs.renameSync(target, final);
  for (const f of fs.readdirSync(dir)) if (!name.includes(path.join(dir, f))) fs.rmSync(path.join(dir, f));
  console.log('frames', total);
}
console.log('took', ((Date.now() - began) / 1000).toFixed(1), 's');
