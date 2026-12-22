const WORDS = ['Kubernetes', 'Rust 1.0', 'PyTorch', 'Transformer', 'Spring Boot', 'Vue', 'Swift', 'GraphQL', 'WebAssembly', '分布式多模态推理引擎', '异构计算图编译'];
const ASC = WORDS.slice(0, 9), X = 240, PC = 48, PW = 45;           // 右半屏面板：第 48 列起，宽 45 格
const status = (a = 1) => { g.save(); g.translate(0, 1000); g.scale(.8, .8); tui(15, 0, 'resume_2013.tex', { c: P.dim, a: a * .7 });
  const s = '2013-11-19  沈阳 · 一舍四楼'; tui(105 - cells(s), 0, s, { c: P.dim, a: a * .7 }); g.restore(); };
function list({ n = 11, hot = -1, off = [], a = 1, c = P.fg, title = 'resume_2013.tex' } = {}) { box(PC, 1, PW, 24, title, { c: P.faint, a });
  for (let i = 0; i < n; i++) { const r = 3 + 2 * i, dx = off.includes(i) ? -2 : 0, on = i === hot || off.includes(i);
    if (on) bar(PC + 2 + dx, r, PW - 4, P.fg, a); tui(PC + 3 + dx, r, String(i + 1).padStart(2, '0'), { c: on ? P.bg : P.faint, a }); tui(PC + 7 + dx, r, WORDS[i], { c: on ? P.bg : c, a, w: on ? 700 : 400 }); } }

// 1 光标与暗河
scene(Math.max(0, T('a') - 1.65), T('b') - .1, t => { const t1 = T('a', '没有'), t2 = T('a', '文字');
  if (t < t1 - .05) { const x = say(t, 'a', '光标微闪', X, 580, 120, { w: 300, cut: 1 }); caret(t, t < T('a') ? X : x + 14, 580, 120, t > T('a') && t < T('a') + .9); }
  else if (t < t2 - .05) { const x = say(t, 'a', '没有多余的寒暄', X, 580, 44, { w: 300, tr: 6, c: P.dim }); caret(t, x + 10, 580, 44, 1); }
  else { const k = clamp((t - t2) / 1.8), run = Array.from({ length: 60 }, (_, i) => ASC[Math.floor(hash(i, 3) * 9)]).join('    ');
    for (let i = 0; i < 11; i++) if (i !== 5) { g.save(); g.translate(-(300 + hash(i) * 2600) - t * (46 + 34 * hash(i, 7)), 60 + i * 90); tui(0, 0, run, { c: P.dim, a: k * (.22 + .2 * hash(i, 2)) }); g.restore(); }
    const s = '文字如暗河般平稳涌出', L = layout(s, 116, 500, 34), i0 = LN.a.text.indexOf(s);
    L.forEach((q, i) => { const p = ease((t - LN.a.ct[i0 + i] + .08) / .9); glyph(q.ch, 300 + q.x - (t - t2) * 48 + (1 - p) * 760, 588, 116, 500, { a: clamp(p * 1.4) }); }); } });

// 2 半个屏幕
const dense = Array.from({ length: 21 }, (_, r) => { let s = ''; for (let i = 0; s.length < 60; i++) s += ASC[Math.floor(hash(r, i + 1) * 9)] + ' '; return s.slice(hash(r) * 9 | 0).slice(0, 41); });
scene(T('b') - .1, T('w0') - .04, t => { const t1 = T('b', '半个'), t2 = T('b', '那是');
  if (t < t1 - .04) return void say(t, 'b', '一瞬间', W / 2, 725, 540, { w: 900, al: 'c', cut: 1 });
  status(); const o = ease((t - t1) / .5); box(PC, 1, PW, Math.max(2, Math.round(24 * o)), 'resume_2013.tex', { c: P.faint });
  const f = 21 * clamp((t - T('b', '密密')) / (T('b', '填满') + .25 - T('b', '密密'))), a = 1 - clamp((t - t2) / .5);
  for (let r = 0; r < f; r++) tui(PC + 2, 3 + r, dense[r].slice(0, Math.ceil(41 * clamp(f - r))), { c: P.dim, a });
  if (t < t2 - .04) { say(t, 'b', '半个屏幕', X, 330, 168, { w: 900 }); say(t, 'b', '被密密麻麻的', X, 520, 84, { w: 300 }); say(t, 'b', '技术词汇填满', X, 650, 84, { w: 300 }); }
  else { say(t, 'b', '那是属于', X, 330, 56, { w: 300, c: P.dim }); say(t, 'b', '二〇二六年的', X, 460, 104, { w: 400 }); say(t, 'b', '全栈星图', X, 700, 172, { w: 900 }); } });

// 3 报词：左边炸开，右边落表
const BIG = { 9: ['分布式', '多模态', '推理引擎'], 10: ['异构', '计算图', '编译'] };
scene(T('w0') - .04, T('c') - .05, t => { let i = 0; while (i < 10 && t >= T('w' + (i + 1)) - .04) i++; const u = t - T('w' + i) + .04;
  status(); list({ n: i + 1, hot: i }); const rows = BIG[i] ?? [WORDS[i]], z = Math.min(...rows.map(s => fit(s, 640))), k = 1 + .07 * (1 - ease(u / .16));
  g.translate(X, 540); g.scale(k, k); rows.forEach((s, j) => text(s, 0, z * .34 + (j - (rows.length - 1) / 2) * z * 1.18, z, { w: 700, mono: 1 })); });
for (let i = 0; i < 11; i++) EV.push({ t: T('w' + i), k: 'key' });

// 4 随便拎出几项
scene(T('c') - .05, T('d') - .15, t => { status(); const t1 = T('c', '拎出'); list({ off: [0, 2, 3].filter((_, j) => t > t1 + j * .22) });
  say(t, 'c', '随便拎出几项', X, 330, 84, { w: 300 }); say(t, 'c', '都足以在', X, 470, 48, { w: 300, c: P.dim }); say(t, 'c', '二〇二六年的面试桌上', X, 550, 62, { w: 400 }); say(t, 'c', '镇住场子', X, 770, 168, { w: 900 }); });

// 5 拉远：桌前
scene(T('d') - .15, T('e1') - .5, t => { const k = io((t - T('d') + .15) / 2), z = 1 - .58 * k, cx = 960 + 200 * k, cy = 540 - 110 * k, dark = 1 - .75 * clamp((t - T('d', '忽然')) / .3);
  g.save(); g.translate(960, 540 - 120 * k); g.scale(z, z); g.translate(-cx, -cy); const o = { c: P.dim, a: k * dark }, f = { c: P.faint, a: k * dark };
  list({ a: dark, title: '' }); tui(PC - 4, 25, '╘' + '═'.repeat(PW + 6) + '╛', o); tui(-80, 26, '─'.repeat(300), f);
  box(-34, -9, 56, 27, '', { c: P.dim, a: k * dark * .7 }); for (let r = -8; r < 17; r++) tui(-7, r, '║', f); tui(-33, 3, '─'.repeat(26) + '╫' + '─'.repeat(27), f);
  for (let r = 0; r < 7; r++) for (let q = 0; q < 14 - 2 * r; q++) { if (hash(q, r) > .35) tui(-33 + q, 16 - r, '*·.'[hash(r, q) * 3 | 0], f); if (hash(q, r + 9) > .35) tui(20 - q, 16 - r, '*·.'[hash(r + 9, q) * 3 | 0], f); }
  tui(108, 22, '╭───────╮', o); tui(108, 23, '│       ├─╮', o); tui(108, 24, '│       ├─╯', o); tui(108, 25, '╰───────╯', o);
  for (let r = 0; r < 4; r++) tui(111 + Math.round(Math.sin(t * 1.6 + r) * 1), 20 - r, r % 2 ? ')  )' : '(  (', { ...f, a: f.a * (1 - r / 5) }); g.restore();
  if (t < T('d', '忽然') - .05) { const e = say(t, 'd', '周序靠在椅背上，', X, 950, 58, { w: 300 }); if (t > T('d', '盯着') - .1) say(t, 'd', '盯着暗夜里发亮的英文单词', e, 950, 58, { w: 300 }); } else say(t, 'd', '忽然笑了一声。', X, 950, 58, { w: 400 }); });

// 6 删掉吧
scene(T('e1') - .05, T('e2') - .3, t => say(t, 'e1', '删掉吧', W / 2, 700, 440, { w: 900, al: 'c', cut: 1 }));
EV.push({ t: T('e1'), k: 'hit' });

// 7 幽灵
scene(T('e2') - .1, T('f1') - .25, t => { const t1 = T('e2', '尚未'), k = clamp((t - t1) / .5); ASC.forEach((s, i) => { const y = 150 + i * 98; text(s, 1680, y, 74, { w: 400, mono: 1, al: 'r', c: P.dim, outline: k > 0 ? 1.6 : 0, a: 1 - .15 * k }); });
  say(t, 'e2', '这些词', X, 260, 84, { w: 300 }); say(t, 'e2', '在今晚的沈阳', X, 380, 84, { w: 300 }); say(t, 'e2', '都是尚未诞生的', X, 540, 60, { w: 300, c: P.dim });
  const u = t - T('e2', '幽灵'), fl = u < .5 ? (hash(Math.floor(t * 22)) > .4 ? 1 : .15) : .85 + .15 * Math.sin(t * 5); say(t, 'e2', '幽灵', X, 870, 330, { w: 900, cut: 1, outline: 2, a: fl }); });

// 8 不到半秒
scene(T('f1') - .1, T('f2') - .05, t => { status(); tui(12, 4, 'tunnel://gpt-6.3-astra', { c: P.dim }); const t1 = T('f1', '沉默'), v = clamp(t - t1, 0, .487);
  say(t, 'f1', '屏幕另一端的 6.3 Astra', X, 330, 76, { w: 300 }); say(t, 'f1', '沉默了', X, 860, 76, { w: 300 }); say(t, 'f1', '不到半秒', X + 250, 860, 76, { w: 900 });
  if (t >= t1) text(v.toFixed(3) + 's', X, 700, 330, { w: 700, mono: 1, c: v < .487 ? P.fg : P.dim }); else caret(t, X, 690, 240, 1); });

// 9 时代裁剪
scene(T('f2') - .05, T('g1') - .15, t => { status(); const t1 = T('f2', '开始'), t2 = T('f2', '逐行'), t3 = T('f2', '时代'); const u = (t - t2) / (t3 - t2);
  list({ hot: t < t2 ? -1 : u < 1 ? Math.floor(clamp(u, 0, .999) * 11) : 0, title: t < t3 ? 'resume_2013.tex' : '基准 2013-11-19' });
  if (t < t1 - .05) { say(t, 'f2', '像一位', X, 360, 56, { w: 300, c: P.dim }); say(t, 'f2', '冷静而精密的', X, 490, 96, { w: 300 }); say(t, 'f2', '史官', X, 780, 280, { w: 900 }); }
  else { say(t, 'f2', '开始逐行执行', X, 440, 84, { w: 300 }); say(t, 'f2', '时代裁剪', X, 680, 168, { w: 900 }); } });

// 删除：划线，再从末尾逐字退格
function kill(id, words, tEnd, keep = []) { const l = LN[id], ts = l.t1 - .12, d0 = l.t1 + .16, seq = []; words.filter(w => !keep.includes(w)).reverse().forEach(w => { for (let i = w.length; i > 0; i--) seq.push([w, i]); });
  const step = (tEnd - .12 - d0) / seq.length; seq.forEach((_, i) => EV.push({ t: d0 + i * step, k: 'del' }));
  scene(l.t0 - .1, tEnd, t => { const z = Math.min(...words.map(s => fit(s, 1440, 330))); say(t, id, '划去', X, 250, 72, { w: 400, c: P.red }); const n = clamp(Math.floor((t - d0) / step) + 1, 0, seq.length);
    words.forEach((w, i) => { if (t < T(id, w) - .03) return; const y = 540 + z * .34 + (i - (words.length - 1) / 2) * z * 1.25, gone = seq.slice(0, n).filter(q => q[0] === w).length, left = w.slice(0, w.length - gone), k = keep.includes(w);
      const e = text(left, X, y, z, { w: 700, mono: 1, c: k && t > ts ? P.faint : P.fg }); if (!k && t > ts && left) { g.fillStyle = P.red; g.fillRect(X, y - z * .3, (e - X) * ease((t - ts) / .24), Math.max(6, z * .045)); }
      if (n && !k && (seq[Math.min(n, seq.length - 1)][0] === w)) caret(t, left ? e + 6 : X, y, z * .9, 1); }); }); }
kill('g1', ['Kubernetes'], T('g2') - .1); kill('h1', ['Spring Boot', 'Vue'], T('h2') - .1); kill('i1', ['PyTorch', 'Transformer'], T('i2') - .1, ['Transformer']);

// 10 蓝图：虚线是还不存在的东西
scene(T('g2') - .1, T('g3') - .1, t => { status(); const n = Math.floor(7 * ease((t - T('g2', '掀开')) / .7)), on = ease((t - T('g2')) / .6);
  box(PC, 1, PW, 24, '', { dash: 1, c: P.dim, a: on }); for (let i = 0; i < 9; i++) box(PC + 4 + (i % 3) * 13, 3 + (i / 3 | 0) * 7, 11, 6, '', { dash: 1, c: P.faint, a: ease((t - T('g2') - .2 - i * .08) / .4) });
  if (n) { g.fillStyle = P.bg; for (let r = 0; r <= n; r++) g.fillRect((PC + PW - 2 * (n - r) - 1) * CW, (1 + r) * CH, (2 * (n - r) + 2) * CW, CH);
    for (let r = 0; r < n; r++) { tui(PC + PW - 2 * (n - r) - 1, 1 + r, '╲', { c: P.fg }); tui(PC + PW - 2 * (n - r), 1 + r, '▁', { c: P.fg, a: 0 }); } }
  say(t, 'g2', '谷歌的', X, 300, 56, { w: 300, c: P.dim }); say(t, 'g2', '容器编排蓝图', X, 420, 104, { w: 500 }); say(t, 'g2', '还要等', X, 560, 56, { w: 300, c: P.dim }); say(t, 'g2', '明年夏天', X, 740, 168, { w: 900 }); say(t, 'g2', '才会掀开一角', X, 860, 72, { w: 300 }); });

// 11 摇晃的容器
scene(T('g3') - .1, T('h1') - .1, t => { status(); const t1 = T('g3', '不稳定'), u = Math.max(0, t - t1);
  for (let i = 0; i < 3; i++) { const p = ease((t - T('g3', 'Docker') - i * .14) / .35), sw = u ? Math.sin(u * 7 + i * .7) * (.018 + i * .022) * Math.min(1, u * 2) : 0; g.save(); g.translate(1410 + sw * 700 * i, 800 - i * 210); g.rotate(sw); g.translate(-280, -200);
    box(0, 0, 28, 5, i === 1 ? 'docker' : '', { c: P.fg, a: p }); tui(3, 2, '║ '.repeat(11), { c: P.faint, a: p }); g.restore(); }
  tui(56, 21, '▔'.repeat(29), { c: P.dim }); say(t, 'g3', '此刻的 Docker', X, 300, 84, { w: 400 }); say(t, 'g3', '才诞生八个月', X, 420, 84, { w: 300 });
  for (let i = 0; i < 8; i++) if (t > T('g3', '八个月') + i * .06) tui(12 + i * 2, 12, '■', { c: P.amb }); say(t, 'g3', '在绝大多数运维眼里', X, 640, 56, { w: 300, c: P.dim }); say(t, 'g3', '还是不稳定的', X, 760, 84, { w: 300 });
  const e = '玩具', x = X, y = 930; g.save(); g.translate(x, y); g.rotate(u ? Math.sin(u * 7) * .02 : 0); say(t, 'g3', e, 0, 0, 150, { w: 900 }); g.restore(); });

// 12 无人问津
scene(T('h2') - .1, T('h3') - .1, t => { ['M1', 'M2', 'M3', 'M4', 'M5', 'M6'].forEach((m, i) => tui(70, 8 + i * 2, 'v0.5.0.' + m, { c: P.dim, a: .75 * clamp((t - T('h2', '几个') - i * .14) / .1) }));
  say(t, 'h2', '前者才放出几个', X, 520, 44, { w: 300, tr: 4 }); say(t, 'h2', '少有人问津的里程碑版', X, 600, 44, { w: 300, tr: 4, c: P.dim }); });

// 13 XML
const XML = `<?xml version="1.0" encoding="UTF-8"?>
<beans xmlns="http://www.springframework.org/schema/beans"
       xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
       xmlns:tx="http://www.springframework.org/schema/tx"
       xmlns:context="http://www.springframework.org/schema/context">
  <context:component-scan base-package="com.example.service"/>
  <context:property-placeholder location="classpath:jdbc.properties"/>
  <bean id="dataSource" class="org.apache.commons.dbcp.BasicDataSource">
    <property name="driverClassName" value="\${jdbc.driver}"/>
    <property name="url" value="\${jdbc.url}"/>
    <property name="username" value="\${jdbc.username}"/>
    <property name="password" value="\${jdbc.password}"/>
  </bean>
  <bean id="sessionFactory" class="org.mybatis.spring.SqlSessionFactoryBean">
    <property name="dataSource" ref="dataSource"/>
    <property name="mapperLocations" value="classpath:mapper/*.xml"/>
  </bean>
  <bean id="transactionManager"
        class="org.springframework.jdbc.datasource.DataSourceTransactionManager">
    <property name="dataSource" ref="dataSource"/>
  </bean>
  <tx:advice id="txAdvice" transaction-manager="transactionManager">
    <tx:attributes>
      <tx:method name="get*" read-only="true"/>
      <tx:method name="*" propagation="REQUIRED"/>
    </tx:attributes>
  </tx:advice>
</beans>
`.split('\n');
scene(T('h3') - .1, T('h4') - .08, t => { const u = t - T('h3') + .1, sc = u * 3.2 + u * u * .55, t1 = T('h3', '仍在'); for (let r = -1; r < 29; r++) { const i = Math.floor(sc) + r; tui(3, r - (sc % 1), XML[((i % XML.length) + XML.length) % XML.length], { c: P.dim, a: .55 }); }
  g.fillStyle = P.bg; g.fillRect(0, 418, W, 236); tui(0, 10.6, '─'.repeat(96), { c: P.faint }); tui(0, 16.1, '─'.repeat(96), { c: P.faint });
  if (t < t1 - .05) say(t, 'h3', '此刻全中国的 Java 程序员', X, 572, 100, { w: 500 }); else say(t, 'h3', '仍在漫山遍野的 XML 配置文件里跋涉', X + (t - t1) * 12, 568, 78, { w: 400 }); });

// 14 两个像素
scene(T('h4') - .08, T('i1') - .15, t => { status(); const t1 = T('h4', '错位'), sh = t > t1 ? 10 : 0; ['IE6', 'IE8'].forEach((n, i) => { const c = 12 + i * 37, a = ease((t - T('h4', '页面') + .1 - i * .2) / .3); box(c, 1, 34, 14, n, { c: P.dim, a });
      box(c + 2, 2, 30, 3, '', { c: P.fg, a }); box(c + 2, 5, 9, 8, '', { c: P.fg, a }); g.save(); if (!i) { g.translate(sh, sh); } box(c + 11, 5, 21, 8, '', { c: !i && sh ? P.red : P.fg, a }); g.restore(); if (!i && sh) tui(c + 14, 8, '→ 2px ←', { c: P.red }); });
  say(t, 'h4', '前端工程师每天的噩梦', X, 700, 84, { w: 500 }); say(t, 'h4', '是如何让页面在 IE6 和 IE8 上', X, 800, 56, { w: 300, c: P.dim }); const x = say(t, 'h4', '别错位', X, 930, 104, { w: 900 }); if (t > T('h4', '两个') - .06) say(t, 'h4', '两个像素', x + sh, 930 + sh, 104, { w: 900 }); });

// 15 余烬
scene(T('i2') - .1, T('i3') - .1, t => { const pw = .2 + .8 * ease((t - T('i2', '点亮')) / .9), R = 28; g.save(); g.translate(1180, 858); g.scale(.6, .6);
  for (let r = 0; r < R * pw; r++) for (let q = 0; q < 50; q++) { const h = r / (R * pw), hw = 21 * Math.pow(1 - h, .8) * Math.pow(h + .12, .35), d = (q - 24.5 - Math.sin(t * 2.3 + r * .22) * h * 3.2) / hw;
      const v = (1 - d * d) * 1.05 - h * .4 + (noise(q * .3, r * .22 - t * 4) - .5) * (.45 + h); if (v > .1) tui(q, -1 - r, '.:-=+*#%@'[Math.min(8, v * 9 | 0)], { c: P.amb, a: clamp(.3 + v) * (.55 + .45 * pw) }); } g.restore();
  tui(58, 22, '─'.repeat(34), { c: P.faint }); say(t, 'i2', '深度学习的圣火', X, 340, 92, { w: 500 }); say(t, 'i2', '才刚刚在', X, 470, 56, { w: 300, c: P.dim }); say(t, 'i2', 'AlexNet 的余烬里', X, 580, 76, { w: 300 }); say(t, 'i2', '点亮', X, 840, 220, { w: 900, c: P.amb }); });

// 16 四年后；然后在沉默里删掉最后一个词
const TF = 'Transformer', d0 = LN.i3.t1 + .75, dstep = 1.05 / TF.length; for (let i = 0; i < TF.length; i++) EV.push({ t: d0 + i * dstep, k: 'del' });
// 论文：虚线、空心 = 还不存在；念到「降临」才变实
const ATT = ['Attention Is', 'All You Need'], DAY = 864e5, D0 = Date.UTC(2013, 10, 19), D1 = Date.UTC(2017, 5, 12);
const paper = t => { const a = T('i3', '四年后'), b = T('i3', '某篇'), c = T('i3', '降临'); if (t < a - .05) return;
  const d = new Date(D0 + Math.round((D1 - D0) / DAY * io((t - a) / (b - a + .2))) * DAY).toISOString().slice(0, 10), on = ease((t - b) / .4), born = t >= c, z = fit(ATT[1], 570, 90), n = Math.floor(clamp((t - b) / (c - b - .3)) * 24);
  box(60, 5, 33, 19, '', { dash: !born, c: born ? P.fg : P.dim, a: on }); tui(62, 7, 'arXiv:1706.03762', { c: P.dim, a: on });
  ATT.forEach((q, i) => text(q.slice(0, Math.max(0, n - i * 12)), 1240, 470 + i * 100, z, { w: 700, mono: 1, outline: born ? 0 : 1.6, c: born ? P.fg : P.dim }));
  text(d, 1240, 860, 84, { w: 700, mono: 1, c: t > b + .2 ? P.fg : P.dim }); };
scene(T('i3') - .1, T('j1') - .1, t => { const tz = LN.i3.t1 + .12; if (t < tz) { paper(t); say(t, 'i3', '注意力机制', X, 300, 92, { w: 500 }); say(t, 'i3', '还要在', X, 420, 56, { w: 300, c: P.dim }); say(t, 'i3', '四年后', X, 710, 300, { w: 900 }); say(t, 'i3', '的某篇论文里', X, 830, 56, { w: 300, c: P.dim }); say(t, 'i3', '才会降临人间', X, 940, 76, { w: 400 }); return; }
  const z = fit(TF, 1440), n = clamp(Math.floor((t - d0) / dstep) + 1, 0, TF.length), y = 540 + z * .34, left = TF.slice(0, TF.length - n), e = text(left, X, y, z, { w: 700, mono: 1 }); if (left && t > tz + .3) { g.fillStyle = P.red; g.fillRect(X, y - z * .3, (e - X) * ease((t - tz - .3) / .25), 10); } if (n) caret(t, left ? e + 6 : X, y, z * .9, 1); });

// 17 按键；合上
scene(T('j1') - .1, T('j2') - .1, t => { const t1 = T('j1', '仿佛'), t2 = T('j1', '重新'), t3 = T('j1', '合上') + .12;
  if (t < t1 - .05) { const pr = t > T('j1', '按下') && t < T('j1', '按下') + .28 ? 1 : 0; g.save(); g.translate(0, pr * 14); box(56, 8, 28, 9, '', { c: P.fg }); box(58, 8.5, 24, 7, '', { c: pr ? P.red : P.faint }); tui(65, 11.5, 'Backspace', { c: pr ? P.red : P.fg, w: 700 }); g.restore(); tui(55, 17.4, '▔'.repeat(30), { c: P.faint });
    say(t, 'j1', '每按下一次', X, 500, 84, { w: 300 }); return void say(t, 'j1', '删除', X, 760, 260, { w: 900 }); }
  const h = 300 * (1 - io((t - t2) / (t3 - t2))), sq = t > t3 ? 1 - io((t - t3 - .1) / .35) : 1; g.save(); g.beginPath(); g.rect(0, 540 - h, W, 2 * h); g.clip(); say(t, 'j1', '仿佛都有一整段', X, 385, 60, { w: 300, c: P.dim }); say(t, 'j1', '尚未发生的历史', X, 600, 190, { w: 900 }); say(t, 'j1', '被重新合上', X, 730, 60, { w: 300, c: P.dim }); g.restore();
  g.fillStyle = P.fg; const lw = 1440 * sq; g.fillRect(960 - lw / 2, 540 - h - 2, lw, 4); g.fillRect(960 - lw / 2, 540 + h - 2, lw, 4); });
EV.push({ t: T('j1', '按下'), k: 'del' }, { t: T('j1', '合上') + .12, k: 'hit' });

// 18 依次熄灭
const REST = ['Rust 1.0', 'Swift', 'GraphQL', 'WebAssembly', '分布式多模态推理引擎', '异构计算图编译'], outT = i => T('j2', '依次') - .5 + i * .5; REST.forEach((_, i) => EV.push({ t: outT(i), k: 'out' }));
scene(T('j2') - .1, T('k') - .1, t => { REST.forEach((s, i) => { const u = t - outT(i), y = 200 + i * 118; if (u < 0) text(s, X, y, 92, { w: 700, mono: 1 }); else if (u < .55) text(s, X - 60 * ease(u / .55), y, 92, { w: 700, mono: 1, c: P.dim, outline: 1.2, a: u < .12 ? 1 : (1 - u / .55) * .7 }); });
  const e = say(t, 'j2', '一行行来自未来的词汇', X, 950, 56, { w: 300 }); if (t > T('j2', '在屏幕') - .1) say(t, 'j2', '在屏幕前依次熄灭、退场', e, 950, 56, { w: 300 }); });

// 19 退潮；20 白纸黑字
const ROCK = [['系统与底层', '精通 C / C++11 / Java / Python / x86 汇编；熟悉 Linux 3.x 内核源码、内存管理与 TCP/IP 协议栈调优'], ['分布式与高并发', '精通高并发服务架构设计、无锁数据结构、MySQL / InnoDB 存储引擎底层调优及 Hadoop 大规模日志处理'], ['图形、多媒体与安全', '熟悉 OpenGL 渲染管线及 H.264 音视频编解码性能优化；具备二进制逆向与高危漏洞审计能力'], ['工程交付', '习惯全流程自动化测试与持续集成，可在极短周期内独立完成从底层架构到生产部署的完整交付']];
const rocks = () => ROCK.forEach((r, i) => text(r[0], X, 400 + i * 172, 84, { w: 900 }));
scene(T('k') - .1, T('l') - .1, t => { rocks(); const y0 = 230 + 900 * io((t - T('k') - .2) / (LN.k.t1 - T('k') + .2)); g.fillStyle = P.bg; g.fillRect(0, y0, W, H);
  for (let r = 0; r < 24; r++) { const y = y0 + r * CH; if (y > H) break; let s = ''; for (let q = 0; q < 96; q++) { const v = noise(q * .12 + t * .5 + r * 3, r * .5 - t * .35); s += v > .68 ? '≈' : v > .42 ? '~' : v > .3 ? '-' : ' '; } g.save(); g.translate(Math.sin(t * .9 + r) * 10, y); tui(0, 0, s, { c: r ? P.dim : P.fg, a: r ? clamp(.6 - r * .02) : .9 }); g.restore(); }
  if (t < T('k', '露出') - .05) say(t, 'k', '像潮水缓缓退去后', X, 170, 60, { w: 300 }); else { g.fillStyle = P.bg; say(t, 'k', '露出水底嶙峋而坚硬的礁石', X, 170, 60, { w: 300 }); } });
scene(T('l') - .1, LN.cv ? T('cv') - .1 : TL.dur - .7, t => { const inv = t >= T('l', '白纸'); if (inv) { Object.assign(P, PAPER); g.fillStyle = P.bg; g.fillRect(0, 0, W, H); } rocks(); const cut = ['最终留在白纸黑字上的', '全都是二〇一三年已经存在', '却绝无可能同时被一个十九岁大一新生', '握在掌心的冷硬基石'], e = LN.cv ? 1e9 : LN.l.t1 + .35;
  if (t < e) { let i = 0; while (i < 3 && t >= T('l', cut[i + 1]) - .05) i++; say(t, 'l', cut[i], X, 170, 60, { w: i === 3 ? 900 : 300 }); return; }
  text('周序', X, 160, 60, { w: 900 }); text('东北大学 · 信息科学与工程学院 · 计算机科学与技术专业（2013 级，大一在读）', X, 232, 32, { w: 400, c: P.dim }); g.fillStyle = P.fg; g.fillRect(X, 272, 1440, 3);
  ROCK.forEach((r, i) => { const n = Math.floor((t - e - .3 - i * .35) * 90); if (n > 0) text(r[1].slice(0, n), X, 450 + i * 172, 28, { w: 400, c: P.dim }); }); });
EV.push({ t: T('l', '白纸'), k: 'hit' }); EV.sort((a, b) => a.t - b.t);
