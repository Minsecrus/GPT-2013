// 第一章专用
window.CHAP = '第一章'; window.PLACE = '2013-11-19  沈阳 · 一舍四楼';
window.BY_HAND = /^(w\d+|[ghi]1|cv)$/;
// 简历全文
const CV = LN.cv.text.split('\n').filter(Boolean), wrap = (s, z, width) => { const r = ['']; let n = 0; for (const ch of s) { const w = widthOf(ch, z, 400); if (n + w > width && !/[；，。、）]/.test(ch)) { r.push(''); n = 0; } r[r.length - 1] += ch; n += w; } return r.map(x => x.trim()); };
const resume = (n = 1e9) => { text(CV[0], X, 135, 68, { w: 900 }); text(CV[1], X, 205, 32, { c: P.dim }); g.fillStyle = P.fg; g.fillRect(X, 240, 1440, 3); text(CV[2], X, 300, 34, { w: 700 }); let y = 372; for (const s of CV.slice(3)) { const k = s.indexOf('：'); text(s.slice(0, k), X, y, 46, { w: 900 }); y += 48; for (const l of wrap(s.slice(k + 1), 29, 1440)) { if (n > 0) text(l.slice(0, n), X, y, 29, { c: P.dim }); n -= l.length; y += 43; } y += 34; } return y; };
