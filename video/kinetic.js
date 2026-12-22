// 动态排版 + TUI 的公用工具。所有绘制只依赖时间 t，任意一帧都能单独渲染。
const W = 1920, H = 1080, S = +(new URLSearchParams(location.search).get('s') || 1);
const C = document.getElementById('c'); C.width = W * S; C.height = H * S;
const g = C.getContext('2d', { alpha: false, willReadFrequently: S < 1 });
const P = { bg: '#0a0a0b', fg: '#ece7db', dim: '#9a958a', faint: '#57544d', red: '#e2483a', amb: '#e3a24f' };
const DARK = { ...P }, PAPER = { ...P, bg: '#efebe1', fg: '#121211', dim: '#6d685f', faint: '#bdb7aa' };
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = x => 1 - Math.pow(1 - clamp(x), 3);
const io = x => (x = clamp(x)) < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
const hash = (x, y = 0) => { const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return s - Math.floor(s); };
const noise = (x, y) => { const i = Math.floor(x), j = Math.floor(y), u = x - i, v = y - j, a = u * u * (3 - 2 * u), b = v * v * (3 - 2 * v);
  return (hash(i, j) * (1 - a) + hash(i + 1, j) * a) * (1 - b) + (hash(i, j + 1) * (1 - a) + hash(i + 1, j + 1) * a) * b; };

const F = 'file:///C:/Windows/Fonts/';
const faces = [['CM', 'CascadiaMono.ttf', '200 700'], ['NS', 'NotoSansSC-VF.ttf', '100 900'], ['SS', 'NotoSerifSC-VF.ttf', '200 900']]
  .map(([n, f, weight]) => new FontFace(n, `url(${F}${f})`, { weight }));
let MONO = 34;                                              // 使等宽字符恰好 20px 宽的字号
window.ready = Promise.all(faces.map(f => f.load().then(x => document.fonts.add(x)))).then(() => {
  wc.clear(); g.font = '400 1000px CM'; MONO = 20 / (g.measureText('M').width / 1000); });

// ---- 旁白时间 ----
const LN = {};
for (const l of TL.lines) { const ws = l.words; l.ct = []; LN[l.id] = l;
  for (let i = 0, k = 0; i < l.text.length; i++) { while (k + 1 < ws.length && ws[k + 1].a <= i) k++;
    const w = ws[k], n = ws[k + 1], end = n ? n.t : l.t1, len = Math.max(1, (n ? n.a : l.text.length) - w.a);
    l.ct.push(i < w.a ? l.t0 : w.t + (i - w.a) * Math.min(.11, (end - w.t) / len)); }
  if (ws.length > 1) for (let i = 1; i < l.text.length; i++) if (/^[\x21-\x7e]{2}$/.test(l.text.slice(i - 1, i + 1))) l.ct[i] = l.ct[i - 1]; }   // 英文单词整个出现
const T = (id, s) => { const l = LN[id]; if (!s) return l.t0; const i = l.text.indexOf(s); if (i < 0) throw Error(`${id} 里没有「${s}」`); return l.ct[i]; };

// ---- 排版 ----
const ascii = ch => /[\x21-\x7e]/.test(ch), wc = new Map();
const setFont = (ch, size, w, mono) => { g.font = mono || ascii(ch) ? `${Math.min(w, 700)} ${size * (mono ? 1 : .9)}px CM, NS` : `${w} ${size}px SS`; };
function widthOf(ch, size, w, mono) { const k = ch + w + (mono ? 'm' : ''); if (!wc.has(k)) { setFont(ch, 200, w, mono); wc.set(k, g.measureText(ch).width / 200); } return wc.get(k) * size; }
function layout(s, size, w, tr = 0, mono = false) { let x = 0; const r = [...s].map(ch => { const o = { ch, x }; x += widthOf(ch, size, w, mono) + tr; return o; }); r.width = x - tr; return r; }
function glyph(ch, x, y, size, w, { mono, c = P.fg, a = 1, outline = 0 } = {}) { if (a <= 0 || ch === ' ') return; setFont(ch, size, w, mono); g.globalAlpha = a;
  if (outline) { g.lineJoin = 'round'; g.lineWidth = outline * 2; g.strokeStyle = c; g.strokeText(ch, x, y); g.fillStyle = P.bg; g.globalAlpha = 1; g.fillText(ch, x, y); }
  else { g.fillStyle = c; g.fillText(ch, x, y); } g.globalAlpha = 1; }
function text(s, x, y, size, o = {}) { const L = layout(s, size, o.w ?? 400, o.tr, o.mono); const x0 = x - (o.al === 'c' ? L.width / 2 : o.al === 'r' ? L.width : 0);
  for (const q of L) glyph(q.ch, x0 + q.x, y, size, o.w ?? 400, o); return x0 + L.width; }
// 旁白：每个字在被念到的瞬间出现
function say(t, id, s, x, y, size, o = {}) { const l = LN[id], i0 = l.text.indexOf(s, o.after ? l.text.indexOf(o.after) : 0); if (i0 < 0) throw Error(`${id} 里没有「${s}」`);
  if (SEEN && x > -2000 && !o.after && l.text.indexOf(s, i0 + 1) >= 0) TWICE.add(`${id} ${s}`);
  const w = o.w ?? 400, L = layout(s, size, w, o.tr, o.mono), x0 = x - (o.al === 'c' ? L.width / 2 : o.al === 'r' ? L.width : 0); let end = x0, i = i0;
  for (const q of L) { const k = i, p = o.cut ? +(t >= l.ct[i] - .03) : ease((t - l.ct[i] + .06) / .3); i += q.ch.length; if (p <= 0) continue; if (SEEN) { const z = SEEN[id] ??= {}; (z[k] ??= [NOW, NOW])[1] = NOW; }
    glyph(q.ch, x0 + q.x, y + (o.cut ? 0 : (1 - p) * size * .22), size, w, { ...o, a: p * (o.a ?? 1) }); end = x0 + q.x + widthOf(q.ch, size, w, o.mono) + (o.tr ?? 0); }
  return end; }
const fit = (s, width, max = 480) => Math.min(max, 100 * width / layout(s, 100, 700, 0, true).width);
const caret = (t, x, y, size, solid, c = P.fg) => { if (solid || t % 1.06 < .53) { g.fillStyle = c; g.fillRect(x, y - size * .8, size * .5, size); } };

// ---- TUI：20×39 的字符格 ----
const CW = 20, CH = 39, wide = ch => /[\u2e80-\u303e\u3041-\u33ff\u3400-\u9fff\uff00-\uff60]/.test(ch);
const cells = s => [...s].reduce((n, ch) => n + (wide(ch) ? 2 : 1), 0);
function tui(col, row, s, { c = P.dim, a = 1, w = 400 } = {}) { if (a <= 0) return; g.font = `${w} ${MONO}px CM, NS`; g.fillStyle = c; g.globalAlpha = a;
  const y = row * CH + 31; if (/^[\x20-\x7e]*$/.test(s)) g.fillText(s, col * CW, y);
  else { let k = col; for (const ch of s) { if (ch !== ' ') g.fillText(ch, k * CW + (wide(ch) ? (2 * CW - MONO) / 2 : 0), y); k += wide(ch) ? 2 : 1; } } g.globalAlpha = 1; }
function box(col, row, w, h, title = '', { dash, dbl, ...o } = {}) { const [tl, tr, bl, br, hz, vt] = dbl ? '╔╗╚╝═║' : dash ? '┌┐└┘╌╎' : '┌┐└┘─│', tt = title ? `┤ ${title} ├` : '';
  tui(col, row, tl + hz + tt + hz.repeat(Math.max(0, w - 3 - cells(tt))) + tr, o); tui(col, row + h - 1, bl + hz.repeat(w - 2) + br, o);
  for (let r = row + 1; r < row + h - 1; r++) { tui(col, r, vt, o); tui(col + w - 1, r, vt, o); } }
const bar = (col, row, w, c, a = 1) => { g.globalAlpha = a; g.fillStyle = c; g.fillRect(col * CW, row * CH, w * CW, CH); g.globalAlpha = 1; };

// ---- 场景 ----
let SEEN = null, NOW = 0; const TWICE = new Set(); const scenes = [], EV = []; window.EVENTS = EV;
const scene = (a, b, f) => scenes.push({ a, b, f });
// 逐帧自检：大字出界，或两个清晰的大字互相压住
window.check = step => { const bad = new Map(), ft = g.fillText.bind(g); let box = [];
  g.fillText = (s, x, y) => { const px = parseFloat(g.font.match(/([\d.]+)px/)[1]); if (px >= 40 && g.globalAlpha > .5 && [...s].length === 1) { const m = g.measureText(s), k = g.getTransform();
      const x0 = (k.a * (x - m.actualBoundingBoxLeft) + k.e) / S, x1 = (k.a * (x + m.actualBoundingBoxRight) + k.e) / S, y0 = (k.d * (y - m.actualBoundingBoxAscent) + k.f) / S, y1 = (k.d * (y + m.actualBoundingBoxDescent) + k.f) / S; if (x1 > -2000) box.push({ s, x0, x1, y0, y1 }); } ft(s, x, y); };
  const note = (k, t) => { const b = bad.get(k); b ? (b[1] = t) : bad.set(k, [t, t]); }; let n = 0; SEEN = {};
  for (let t = 0; t < TL.dur; t += step, n++) { box = []; NOW = t; renderAt(t); for (const b of box) if (b.x0 < 0 || b.x1 > W || b.y0 < 0 || b.y1 > H) note('出界 ' + b.s, t);
    for (let i = 0; i < box.length; i++) for (let j = i + 1; j < box.length; j++) { const a = box[i], b = box[j], w = Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0), h = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0); if (w > 3 && h > 3) note(`重叠 ${a.s}${b.s}`, t); } }
  const lost = [], quick = [], skip = window.BY_HAND ?? /^$/;                   // 漏上画面的字、停留不到 0.4 秒的字
  for (const l of TL.lines) if (!skip.test(l.id)) { let m = '', q = ''; [...l.text].forEach((ch, i) => { if (!/[A-Za-z0-9\u3007\u4e00-\u9fff]/.test(ch)) return; const v = SEEN[l.id]?.[i]; if (!v) m += ch; else if (v[1] - v[0] < .3) q += ch; }); if (m) lost.push(l.id + ' ' + m); if (q) quick.push(l.id + ' ' + q); }
  SEEN = null; g.fillText = ft; return { frames: n, lost, quick, twice: [...TWICE], bad: [...bad].map(([k, v]) => `${k} ${v[0].toFixed(2)}–${v[1].toFixed(2)}`) }; };
// 一段画面的指纹：render.mjs 用小尺寸逐帧算，指纹没变的块不重渲
window.fingerprint = (a, z, fps) => { let h = 0x811c9dc5, q = 0x1b873593; for (let f = a; f < z; f++) { renderAt(f / fps); const d = new Uint32Array(g.getImageData(0, 0, C.width, C.height).data.buffer); for (let i = 0; i < d.length; i++) { h = Math.imul(h ^ d[i], 0x01000193); q = Math.imul(q + d[i] | 0, 0x85ebca6b) ^ (q >>> 13); } } return (h >>> 0).toString(16).padStart(8, '0') + (q >>> 0).toString(16).padStart(8, '0'); };
window.renderAt = t => { Object.assign(P, DARK); g.setTransform(S, 0, 0, S, 0, 0); g.globalAlpha = 1; g.textBaseline = 'alphabetic'; g.fillStyle = P.bg; g.fillRect(0, 0, W, H);
  for (const s of scenes) if (t >= s.a && t < s.b) { g.save(); s.f(t); g.restore(); } return 1; };
