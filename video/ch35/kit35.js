// 第三十五章的画法（一）：切镜、底色、页脚那根枝条、分镜写法、人物包装
// 厂房、水路用 ../cabin.js，人物、隧道、新字用 ../dawn.js；这里的名字都以 35 结尾
const k35 = (t, id, s, d = .5, o = 0) => ease((t - T(id, s) + o) / d), l35 = (t, id, s, d = .5, o = 0) => clamp((t - T(id, s) + o) / d);
const g35 = (x, y, r, rgb = '255,206,130', a = 1, ry = r) => gloD(x, y, r, rgb, a, ry), PN35 = [1090, 90, 790, 830], pan35 = (f, r = 12, [x, y, w, h] = PN35) => clipM(x, y, w, h, f, r);
const cv35 = (p0, p1, p2, p3, n = 30) => Array.from({ length: n + 1 }, (_, i) => { const v = i / n, w = 1 - v; return [0, 1].map(j => w * w * w * p0[j] + 3 * w * w * v * p1[j] + 3 * w * v * v * p2[j] + v * v * v * p3[j]); });
// 句子中间的切镜晚一点：下一镜头一个字出来 .05 秒之后，而且前一镜最后一个字至少停 .36 秒
const cut35 = (id, s) => { if (!s) return T(id, '') - .05; const x = LN[id].text; let i = x.indexOf(s); if (i < 0) throw Error(`${id} 里没有「${s}」`); const no = c => /[^A-Za-z0-9\u3007\u4e00-\u9fff]/.test(c); while (no(x[i])) i++; let j = x.indexOf(s) - 1; while (j >= 0 && no(x[j])) j--; return Math.max(LN[id].ct[i] + .05, j < 0 ? 0 : LN[id].ct[j] + .36); };

// ---- 底色：冰、屋里的亮、春天的纸、机房午后、厂房、黄昏的实验室、夜、试验舱 ----
const INK35 = { fg: '#1b1e22', dim: '#5f666c', faint: '#a9afb2', amb: '#a8611a', ice: '#2f5f95', red: '#b23a2a', grn: '#3f7550', teal: '#12857f', gold: '#8a6a1c', blue: '#2f64a3', pink: '#a34a64', brz: '#7a5a30' };
const BG35 = { n: '#0a0a0b', ice: '#c9d5dc', lit: '#dcdedd', spr: '#f3eedb', sun: '#17120c', stl: '#0c1013', dsk: '#1a120c', ngt: '#0b0f1c', alt: '#060709', deep: '#05070c' }, LT35 = { ice: 1, lit: 1, spr: 1 };
const lit35 = () => P.bg[1] > '9', md35 = m => { if (LT35[m]) Object.assign(P, INK35); P.bg = BG35[m]; g.fillStyle = P.bg; g.fillRect(0, 0, W, H); };
let CM35 = 'n', CP35 = ''; const set35 = (m, pl) => { CM35 = m; if (pl) CP35 = pl; };

// ---- 页脚：一根迎春枝。三月是裹紧的芽，四月中旬一口气开花，花落以后冒出绿叶，一直绿到最后一句 ----
const TW35 = Array.from({ length: 19 }, (_, i) => { const x = 486 + i * 29.6; return [x, 1017 + Math.sin(i * .62) * 5]; });
const br35 = t => { const L = lit35(), A = T('p10', '迎春'), z = clamp((t - T('p16.0', '院子')) / (TL.dur - 12 - T('p16.0', '院子'))); limM(TW35, L ? '#8a7350' : '#6f5a40', 4.5); TW35.forEach(([x, y], i) => { if (!i) return; const d = i % 2 ? -1 : 1, X1 = x, Y1 = y + d * 9; line(x, y, X1 + 2, Y1, L ? '#8a7350' : '#6f5a40', 2.5); const sw = clamp((t - i * 9.5) / 30), fl = ease((t - A - i * .16) / .6), gone = ease((t - T('p16.0', '院子') - i * 1.3) / 2), lf = ease(z * 21 - i);
  if (lf > 0) for (const q of [-.75, .75]) ellM(X1 + Math.sin(q) * 8 * lf + 2, Y1 + d * 6 * lf, 9.5 * lf, 4.4 * lf, L ? '#4f8a4a' : ['#7fb35a', '#97c46a'][i % 2], { r: d * (1.57 - q) }); if (fl > 0 && gone < 1) for (let k = 0; k < 5; k++) { const e = k * 1.2566 + i; ellM(X1 + 2 + Math.cos(e) * 5.4 * fl, Y1 + d * 2 + Math.sin(e) * 5.4 * fl + 16 * gone, 5.2 * fl, 3 * fl, L ? '#d09a12' : '#f0c02e', { r: e, a: 1 - gone }); } else if (lf <= .3) ellM(X1 + 2, Y1 + d * 2, 3 + 1.8 * sw, 4.5 + 1.6 * sw, mx33(L ? '#8a7350' : '#7d6648', '#a7b45a', sw), { r: d * .3 }); }); };
window.CHAP = '第三十五章'; window.PLACE = '2017 年 3 月  沈阳';
const fo35 = (t, s) => { foot(s ?? window.PLACE); br35(t); };

// ---- 分镜：行首的引号往左悬挂；k 写颜色键或人名；o.pre 满屏的景；o.nf 不画页脚；o.gone 之后左栏淡出 ----
const KC35 = { ind: '#93a4f0', cu: '#e39a63', yel: '#f2c53a', bud: '#a9cf6e', lcd: '#8fe0a0', warm: '#ffd694', 林微: LW, 宋驰: '#a98be0' }, KL35 = { ind: '#33479c', cu: '#a4552a', yel: '#b98408', bud: '#4f7d2e', lcd: '#3f7550', warm: '#a8611a', 林微: '#8d5f30', 宋驰: '#6d4fb0' };
const col35 = k => (lit35() ? KL35 : KC35)[k] ?? P[k] ?? ({ 周序: 1, 顾宁: 1, 许嘉言: 1, 唐川: 1, 孟瑶: 1, 赵磊: 1, 李航: 1, 老刘: 1 }[k] ? who(k) : k);
const hang35 = L => L.map(([s, z, q]) => [s, z, /^[“《]/.test(s) ? { dx: -z * .5, ...q } : q]);
const s35 = (id, s, rw, f, o = N8) => { let L; const m = o.m ?? CM35, pl = o.pl ?? CP35, w = { ...N8, ...o }; at(id, s, (t, u) => { md35(m); o.pre?.(t, u); if (!o.nf) fo35(t, pl); f?.(t, u); L ??= hang35(fitH(rw, w)); const a = o.gone ? 1 - ease((t - o.gone) / .6) : 1; if (a > 0) put(t, id, L.map(([z0, z, q]) => [z0, z, { ...q, a: a * (q.a ?? 1), ...(q.k ? { c: col35(q.k) } : {}) }]), w); }); };
const flush35 = end => { SH.forEach(([id, s, f], i) => { const n = SH[i + 1], a = cut35(id, s), b = n ? cut35(n[0], n[1]) : end; if (b - a < .6) throw Error(`镜头太短 ${id} ${s} ${(b - a).toFixed(2)}`); SHOTS.push(+(b - .08).toFixed(2)); scene(a, b, t => f(t, t - a)); }); SH.length = 0; };
// 左边压暗，满屏的景上才看得清字
const veil35 = (a = 1, c = '5,7,12', w = 1250) => gr33(0, 0, w, H, [[0, `rgba(${c},${.86 * a})`], [.6, `rgba(${c},${.6 * a})`], [1, `rgba(${c},0)`]], 1, 1);
const base35 = (a = .85, c = '5,7,12') => gr33(0, 930, W, 150, [[0, `rgba(${c},0)`], [.45, `rgba(${c},${a})`], [1, `rgba(${c},${a})`]]);
const gnd35 = (y = 888, x0 = 1100, x1 = 1870, c) => line(x0, y, x1, y, c ?? P.dim, 5);

// ---- 人物。林微这一集是白衬衫（袖口白、领口白），裙子同 'dress'；许嘉言头发长了些；其余直接用 palD ----
const HR35 = '#5b4636', SK35 = '#e9d6b8', WS35 = '#f3f1ea';
// 白衬衫的林微：参数同 fig；pod 耳朵里一点白；hair 0–1 一缕碎发被风吹到领口
const lw35 = (t, x, y, k = 3, { arm, arm2, step = 0, face = 1, a = 1, tilt = 0, pod = 0, hair = 0, watch = 0 } = {}) => shift(x, y, () => { g.scale(face, 1); g.translate(0, -8); const s = Math.sin(step * 6.2832) * 13, low = '#e4d6b6', E = '#b7b2a4'; limM([[-9, -40], [-9 - s, 2]], SK35, 12, a); limM([[9, -40], [9 + s, 2]], SK35, 12, a); for (const d of [-1, 1]) rect(d * 9 + d * s - 9, 0, 20, 9, '#d8d0c0', { f: 1, r: 4, a });
  curM([[-18, -160], [-31, -128], [-25, -92]], HR35, 18, a); poly([[-20, -80], [20, -80], [34, -34], [-34, -34]], low, a); for (const q of [-9, 4, 15]) line(q * .8, -72, q * 1.6, -37, '#c6b58e', 2, .7 * a); rect(-23, -118, 46, 48, WS35, { f: 1, r: 12, a }); line(0, -100, 0, -74, E, 2, a); poly([[-12, -118], [12, -118], [0, -102]], SK35, a); limM([[-13, -118], [0, -101], [13, -118]], E, 2.4, a);
  disc(0, -150, 25, HR35, a); ellM(7, -146, 17, 20, SK35, { a }); poly([[-24, -152], [-8, -177], [18, -173], [25, -154], [8, -165]], HR35, a); if (hair) curM([[-14, -134], [-4 + 5 * hair, -122], [10 + 7 * hair, -112 + Math.sin(t * 3) * 1.5]], HR35, 3.4, a * clamp(hair * 3)); if (pod) { glowR(-7, -140, 13, '255,255,255', .5 * pod * a); ellM(-7, -145, 4, 4.4, '#ffffff', { a: pod * a }); rect(-9, -144, 4, 12, '#ffffff', { f: 1, r: 2, a: pod * a }); }
  for (const [i, q] of [arm, arm2].entries()) if (q) { limM(q, E, 15.5, a); limM(q, WS35, 12.5, a); disc(...q.at(-1), 7.5, SK35, a); if (watch && !i) { const [u, v] = q.at(-1); disc(u - 7, v + 5, 5, '#4a3122', a); disc(u - 7, v + 5, 3.4, '#f2efe6', a); } } }, k, tilt);
const xj35 = (t, x, y, k = 3, o = {}) => { palD(t, '许嘉言', x, y, k, { wear: 'knit', ...o }); shift(x, y, () => { g.scale(o.face ?? 1, 1); g.translate(0, -8); const a = o.a ?? 1, H1 = '#2c4668'; g.save(); g.globalAlpha = a; g.fillStyle = H1; g.beginPath(); g.arc(0, -152, 27.5, 2.75, 5.95); g.quadraticCurveTo(4, -168, -14, -158); g.quadraticCurveTo(-18, -146, -20, -128); g.quadraticCurveTo(-30, -134, -26, -146); g.fill(); g.restore(); for (let i = 0; i < 3; i++) curM([[-8 + i * 9, -176 + i], [2 + i * 9, -171 + i * 2], [9 + i * 6, -162 + i * 3]], H1, 6, a); }, k, o.tilt ?? 0); };
// 桌后的人：y 是桌面，桌面以下剪掉；桌子有前挡板（dsk35），所以看不见腿
const bst35 = (t, n, x, y, k = 2.6, o = {}) => clipM(x - 300, y - 900, 600, 900, () => (n === '许嘉言' ? xj35 : n === '林微' ? lw35 : (t, x, y, k, o) => palD(t, n, x, y, k, o))(t, x, y + 54 * k, k, o));
const dsk35 = (y, { x = 1100, w = 780, c = '#5a4632', h = 24, to = 900 } = {}) => { rect(x + 14, y + h, w - 28, to - y - h, mx33(c, '#000000', .38), { f: 1 }); gr33(x + 14, y + h, w - 28, 60, [[0, 'rgba(0,0,0,.35)'], [1, 'rgba(0,0,0,0)']]); rect(x, y, w, h, c, { f: 1, r: 5 }); rect(x, y, w, 6, '#ffffff', { f: 1, a: .14, r: 3 }); };
// 周序和白衬衫的林微牵手走：同 duoD 的比例
const duo35 = (t, x, y, k = 3, { walk = 1, hold = 1, a = 1, pod = 0 } = {}) => { const p = walk ? t * .9 : 0, h = ease(hold), b = walk ? Math.abs(Math.sin(p * 6.2832)) * 4 : 0; palD(t, '周序', x - 42 * k, y - b, k, { step: p, a }); lw35(t, x + 42 * k, y - b, k, { step: p + .5, a, pod }); shift(x, y - b, () => { limM([[-20, -104], [-12 - 8 * (1 - h), -80], [-1 - 17 * (1 - h), -58]], P.amb, 13, a); const B = [[21, -104], [13 + 8 * (1 - h), -80], [1 + 17 * (1 - h), -58]]; limM(B, '#b7b2a4', 15, a); limM(B, WS35, 12, a); disc(0, -57, 8, SK35, a * h); }, k); };
// 浅底上画深色的机器：里面的字和灯仍用深底那套颜色
const dk35 = f => { const q = { ...P }; Object.assign(P, DARK); f(); Object.assign(P, q); };
// 有节拍的声音对准动作：周期 per、相位 ph（秒），从 a 到 b 每一下推一个事件
const tk35 = (a, b, per, ph, k, g, fall = 0) => { for (let n = Math.ceil((a - ph) / per), i = 0; ph + n * per < b; n++, i++) EV.push({ t: ph + n * per, k, g: Math.max(.08, g - fall * i) }); };
const STP35 = [.5 / .9, .25 / .9];                                         // 走路 step: t * .9 的落脚周期和相位
// 鼠标指针：普通的斜箭头
const cur35 = (x, y, k = 1) => shift(x, y, () => { const p = [[0, 0], [0, 47], [11, 37], [19, 55], [28, 51], [20, 34], [35, 33]]; poly(p, '#ffffff'); ol33(p, '#23262b', 4); }, k);
const nm35 = (s, x, y, c, z = 1) => L33(s, x, y, z, c ?? col35(s), B7);
