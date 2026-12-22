// 第一章专用
window.CHAP = '第一章'; window.PLACE = '2013-11-19  沈阳 · 一舍四楼';
window.BY_HAND = /^(w\d+|[ghi]1|cv)$/;
const MAIL = ['北京', '北京', '北京', '杭州', '深圳', '深圳', '沈阳'].map((s, i) => [s, '▆'.repeat(4 + (hash(i, 8) * 5 | 0)) + '@' + '▆'.repeat(5 + (hash(i, 9) * 5 | 0)) + '.com']);
const mail = (t, { n = 7, file = 1, body = 0, send = 0, a = 1 } = {}) => { box(50, 2, 42, 22, '新邮件', { c: P.dim, a }); tui(52, 4, '收件人', { a }); for (let i = 0; i < n; i++) tui(60, 4 + i, MAIL[i][1], { c: P.fg, a: a * .85 }); tui(51, 11.5, '─'.repeat(40), { c: P.faint, a });
  for (let i = 0; i < body; i++) tui(52, 13 + i * 1.5, '━'.repeat([22, 30][i]), { c: P.dim, a }); if (file > 0) tui(52 + 30 * (1 - ease(file)), 18, '[ resume_2013.pdf ]', { c: P.amb, a: a * clamp(file * 2) }); box(80, 20, 10, 3, '', { c: send ? P.fg : P.dim, a }); tui(83, 21, '发送', { c: send ? P.fg : P.dim, a, w: 700 }); };
// 简历全文
const CV = LN.cv.text.split('\n').filter(Boolean), wrap = (s, z, width) => { const r = ['']; let n = 0; for (const ch of s) { const w = widthOf(ch, z, 400); if (n + w > width && !/[；，。、）]/.test(ch)) { r.push(''); n = 0; } r[r.length - 1] += ch; n += w; } return r.map(x => x.trim()); };
const resume = (n = 1e9) => { text(CV[0], X, 135, 68, { w: 900 }); text(CV[1], X, 205, 32, { c: P.dim }); g.fillStyle = P.fg; g.fillRect(X, 240, 1440, 3); text(CV[2], X, 300, 34, { w: 700 }); let y = 372; for (const s of CV.slice(3)) { const k = s.indexOf('：'); text(s.slice(0, k), X, y, 46, { w: 900 }); y += 48; for (const l of wrap(s.slice(k + 1), 29, 1440)) { if (n > 0) text(l.slice(0, n), X, y, 29, { c: P.dim }); n -= l.length; y += 43; } y += 34; } return y; };
