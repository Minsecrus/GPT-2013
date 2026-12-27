// 各章共用的分镜工具与实物。at(句子, 从哪几个字开始, 画法)：每一镜持续到下一镜开始
// 各章自己定义 X（左边距）、window.CHAP（章名）、window.PLACE（默认日期地点）、window.BY_HAND（自检时跳过的句子）
const SH = [], at = (id, s, f) => SH.push([id, s, f]); window.SHOTS = [];
const flush = end => { SH.forEach(([id, s, f], i) => { const n = SH[i + 1], a = T(id, s) - .05, b = n ? T(n[0], n[1]) - .05 : end; if (b - a < .3) throw Error(`镜头太短 ${id} ${s}`); SHOTS.push(+(b - .08).toFixed(2)); scene(a, b, t => f(t, t - a)); }); SH.length = 0; };
// 旁白竖排成组并自动垂直居中：小字交代，大字落重音
function put(t, id, rows, { x = X, y, width = 1440, al } = {}) { const R = rows.map(([s, z, o = {}]) => { const w = o.w ?? (z >= 140 ? 900 : z >= 72 ? 400 : 300); return { s, o, w, z: Math.min(z, 100 * width / layout(s, 100, w, 0).width) }; });
  const lead = r => r.z * (r.z >= 140 ? 1.2 : 1.42) + (r.o.gap ?? 0); let k = y ?? (1060 - R.reduce((n, r) => n + lead(r), 0)) / 2, e = x;
  for (const r of R) { k += r.o.gap ?? 0; e = say(t, r.o.id ?? id, r.s, x + (r.o.dx ?? 0), k + r.z * .95, r.z, { al, c: r.z <= 60 ? P.dim : P.fg, ...r.o, w: r.w }); k += lead(r) - (r.o.gap ?? 0); } return e; }
const L8 = { width: 800 };                                             // 右侧有画面时，左栏的宽度
const foot = (s = window.PLACE) => { g.save(); g.translate(0, 1000); g.scale(.8, .8); tui(15, 0, window.CHAP, { a: .7 }); tui(105 - cells(s), 0, s, { a: .7 }); g.restore(); };
const art = (c, r, rows, o) => rows.forEach((s, i) => tui(c, r + i, s, o));
const wipe = (c, r, w, h) => { g.globalAlpha = 1; g.fillStyle = P.bg; g.fillRect(c * CW, r * CH, w * CW, h * CH); };
const typed = (s, u, cps = 24) => s.slice(0, Math.max(0, Math.floor(u * cps)));
const keys = (t, n, cps = 24, k = 'key') => { for (let i = 0; i < n; i++) EV.push({ t: t + i / cps, k }); };
const shift = (x, y, f, k = 1, r = 0) => { g.save(); g.translate(x, y); g.rotate(r); g.scale(k, k); f(); g.restore(); };
P.ice = DARK.ice = '#8fb4e6'; PAPER.ice = '#35588f';

const flakes = (t, n, { x0 = 0, x1 = W, y0 = 0, y1 = H, melt = 0, v = 90, dr = 30, a = .8 } = {}) => { const h = y1 - y0; for (let i = 0; i < n; i++) { const y = (hash(i, 2) * h + t * v * (.6 + .7 * hash(i, 3))) % h, x = x0 + ((hash(i) * (x1 - x0) + Math.sin(t * .8 + i) * 14 + t * dr) % (x1 - x0));
  tui(x / CW, (y0 + y) / CH, '.·*'[hash(i, 5) * 3 | 0], { c: P.fg, a: a * (.35 + .65 * hash(i, 4)) * (melt ? clamp((h - y) / melt) : 1) }); } };
const gale = (t, a = .4, v = 1) => { for (let i = 0; i < 16; i++) { const n = 8 + hash(i, 1) * 26 | 0; tui(((hash(i) * 3000 + t * 900 * v * (.5 + hash(i, 2))) % 2900 - 700) / CW, 1 + i * 1.45, (hash(i, 6) > .5 ? '─' : '╌').repeat(n), { c: P.dim, a: a * (.4 + .6 * hash(i, 4)) }); } };
const TREE = [' \\    \\   |   /     /  ', '  \\ \\  \\  |  /  / /   ', ' __\\ \\  \\ | /  / /__  ', '    \\ \\  \\|/  / /     ', "     '.\\  |  /.'      ", '  ___  \\\\ | //  ___   ', '     \\__\\\\|//__/      ', '         \\|/          ', '          |           ', '          |           ', '          |           ', '          |           ', '         /|\\          '];
const tree = (t, c, r, a = 1, k = 1) => TREE.forEach((s, i) => tui(c + Math.sin(t * 3.1 + i * .22) * (TREE.length - 1 - i) * .055 * k, r + i, s, { c: P.fg, a }));
const steam = (t, c, r, a = 1) => { for (let i = 0; i < 4; i++) tui(c + Math.sin(t * 1.6 + i), r - i, i % 2 ? ')  )' : '(  (', { a: a * (1 - i / 5) }); };
const mug = (c, r, o = {}) => art(c, r, ['╭───────╮', '│       ├─╮', '│       ├─╯', '╰───────╯'], { c: P.fg, ...o });
const radiator = (t, c, r, n, kick = 0, flow = 0) => shift(kick * 7, 0, () => { for (let i = 0; i < n; i++) { art(c + i * 4, r, ['╭──╮', ...Array(11).fill('│  │'), '╰──╯'], { c: P.amb, a: .8 + .2 * Math.sin(t * 1.3 + i) }); if (flow) tui(c + i * 4 + 1, r + 1 + (t * 3 + i * 1.7) % 11, '~~', { c: P.ice, a: flow }); } tui(c - 2, r + 13, '═'.repeat(n * 4 + 4), {}); });
const frame = (t, c, r, w, h, k) => { box(c, r, w, h, '', { c: P.fg }); for (let i = 1; i < h - 1; i++) tui(c + (w >> 1), r + i, '║', {}); const m = r + (h >> 1) - 2; wipe(c + 1, m, w - 2, 1); tui(c + 1, m, '─'.repeat((w >> 1) - 1) + '╫' + '─'.repeat(w - 3 - (w >> 1) + 1 - 1), {});
  for (let i = 0; i < 7; i++) for (let q = 0; q < 13 - 2 * i; q++) for (const [x, y, z] of [[c + 1 + q, r + h - 2 - i, 1], [c + w - 2 - q, r + h - 2 - i, 2], [c + 1 + q, r + 1 + i, 3], [c + w - 2 - q, r + 1 + i, 4]]) if (hash(q + z * 20, i) > .38 && (i + q * .5) / 7 < k) tui(x, y, '*·.'[hash(i, q + z) * 3 | 0], { c: P.fg, a: .8 }); };
const laptop = (c, r, w, h, o = {}) => { box(c, r, w, h, '', { c: P.fg, ...o }); tui(c - 2, r + h, '╘' + '═'.repeat(w + 2) + '╛', { c: P.fg, ...o }); };
// 宿舍平面图：谁在说话，谁亮
const SEAT = { 周序: [71, 9], 赵磊: [79, 14], 李航: [79, 20] };
const plan = (on = [], move = {}) => { box(60, 3, 32, 21, '一舍四楼'); wipe(76, 3, 10, 1); tui(76, 3, '══════════', { c: P.ice }); tui(77, 4, '╫╫╫╫╫╫╫╫', { c: P.amb }); wipe(62, 23, 6, 1); tui(62, 23, '╴    ╶', {}); [[62, 6], [62, 13], [83, 6]].forEach(([c, r]) => { box(c, r, 7, 5, '', { c: P.faint }); });
  for (const n in SEAT) { const [c, r] = move[n] ?? SEAT[n], y = on.includes(n); tui(c, r, (y ? '■ ' : '□ ') + n, { c: y ? window.WHO?.(n) ?? P.amb : P.dim, w: y ? 700 : 400 }); } };
const ptr = (x, y, k = .55) => shift(x, y, () => { g.beginPath(); [[0, 0], [0, 118], [27, 93], [47, 139], [70, 129], [50, 84], [86, 84]].forEach(([a, b]) => g.lineTo(a, b)); g.closePath(); g.lineJoin = 'round'; g.lineWidth = 9; g.strokeStyle = P.bg; g.stroke(); g.fillStyle = P.fg; g.fill(); }, k);
const jit = (t, a) => (hash(Math.floor(t * 30)) - .5) * a;
const rbox = (c, r, w, h, o) => { tui(c, r, '╭' + '─'.repeat(w - 2) + '╮', o); tui(c, r + h - 1, '╰' + '─'.repeat(w - 2) + '╯', o); for (let i = 1; i < h - 1; i++) { tui(c, r + i, '│', o); tui(c + w - 1, r + i, '│', o); } };
const man = (c, r, step, o = {}) => art(c, r, [' o ', '/█\\', step ? '/ \\' : ' │ '], { c: P.dim, ...o });
