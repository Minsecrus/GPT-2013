// dawn.js 试画页：每 2 秒一页，node video/render.mjs dtest --stills 1.5,3.5,… 出图到 video/out/dtest/stills/
window.CHAP = '试画'; window.PLACE = 'dawn.js'; let N0 = 0; const pg = f => { const a = N0 * 2; N0++; scene(a, a + 2, t => f(t, t - a)); };
// 1–3 照片
pg(t => triD(t, [1, 1, 1]));
pg(t => triD(t, [1, .5, 0]));
pg(t => triD(t, [1, 1, 1], { zoom: [2, 1] }));
pg(t => { prtD(16, 100, 120, 700, 495); prtD(17, 1000, 120, 700, 495, { r: .02 }); prtD(25, 100, 740, 380, 268); prtD(13, 620, 740, 380, 268); });
pg(t => hallD(t, { cam: [1330, 640, 1.1], ppl: () => coupD(t, 1420, 892, .75) }));
// 6–7 人物
pg(t => { const G = 500; ['周序', '赵磊', '李航', '林微'].forEach((n, i) => palD(t, n, 170 + i * 230, G, 2, { wear: 'gown', tas: [1, 0, -1, 1][i] })); palD(t, '赵磊', 1090, G, 2, { wear: 'gown', cap: 0, arm: [[22, -104], [44, -120], [50, -160]] }); palD(t, '周序', 1310, G, 2, { wear: 'gown', cap: 0, bq: 1 }); palD(t, '林微', 1510, G, 2, { wear: 'beige', bq: 1 }); palD(t, '林微', 1710, G, 2, { wear: 'beige', arm: [[20, -104], [40, -90], [56, -110]] });
  palD(t, '周序', 170, 960, 2, { wear: 'white' }); palD(t, '赵磊', 390, 960, 2, { wear: 'shirt', tie: 0 }); palD(t, '李航', 610, 960, 2, { wear: 'shirt' }); palD(t, '李航', 830, 960, 2, { wear: 'blue', arm: [[22, -104], [40, -84], [58, -92]] }); palD(t, '许嘉言', 1050, 960, 2, { wear: 'knit', arm: [[22, -104], [40, -84], [34, -70]] }); palD(t, '梁教授', 1270, 960, 2); palD(t, '王教授', 1480, 960, 2); palD(t, '周序', 1700, 960, 2, { wear: 'down', arm: [[24, -104], [42, -84], [34, -66]] }); });
pg(t => { duoD(t, 330, 900, 3.2, { zw: 'gown', wear: 'beige' }); duoD(t, 960, 900, 3.2, { zw: 'white', wear: 'linen' }); duoD(t, 1570, 900, 3.2, { walk: 0 }); palD(t, '李航', 1840, 400, 1.6); });
// 8–13 硅
pg(t => { gpuD(t, 320, 280, 1.15, { tc: 1 }); gpuD(t, 960, 280, 1.15, { kind: 'p100' }); gpuD(t, 1600, 280, 1.15, { kind: 'rubin', hot: .8, hbm: 1 }); gpuD(t, 320, 780, 1.15, { u: .55 }); gpuD(t, 960, 780, 1.15, { hbm: 1 }); gpuD(t, 1600, 780, 1.15, { kind: 'rubin' }); });
pg(t => { dgxD(t, 480, 420, 1, { n: 8 }); dgxD(t, 1430, 420, 1, { kind: 'p100', wind: 1, n: 8 }); dgxInD(t, 480, 760, .95, { n: 5.5 }); dgxInD(t, 1430, 760, .95, { tc: 1, hot: .4 }); });
pg(t => { trayD(t, 960, 140, 2, { nm: 2, led: 1 }); trayD(t, 500, 400, 1.2, { dew: 1 }); trayD(t, 1420, 400, 1.2, { dew: 1, wp: 1, nm: 2 }); nameD(t, 500, 700, 1); nameD(t, 1420, 700, 1, { u: .6 }); trayD(t, 500, 980, 1, { led: .5 }); });
pg(t => { trayInD(t, 480, 280, 1, { flow: 1, act: 1 }); trayInD(t, 1420, 280, 1, { cp: 0, nv: 1 }); trayBackD(t, 480, 800, 1.1); trayBackD(t, 1420, 800, 1.1, { bus: 1, hose: 1 }); });
pg(t => { bayD(t, 330, 980, 1.2, { inn: .4 }); bayD(t, 860, 980, 1.2, { led: 1 }); bayD(t, 1390, 980, 1.2, { cover: 1 }); nplD(1700, 160, .5); });
pg(t => { tagD(t, 480, 300, 1.1); tagD(t, 480, 790, 1.1, { hi: 1 }); memD(t, 1000, 120, 380, { n: 8 }); memD(t, 1460, 120, 380, { n: 144 }); });
// 14–20 物件
pg(t => { bagD(t, 180, 330, 3.4); bagD(t, 520, 330, 3.4, { o: .45, eye: .6 }); bagD(t, 860, 330, 3.4, { o: 1, eye: 1 }); cardD(t, 1240, 330, .85, { st: 1 }); cardD(t, 1660, 330, .85, { st: .4 }); cardD(t, 1450, 840, .62, { op: 1, st: 1 }); bossD(t, 180, 860, 150, { badge: 4 }); bossD(t, 420, 860, 150, { badge: 4, del: .4 }); bossD(t, 660, 860, 150, { badge: 4, del: .8 }); });
pg(t => { neoP(260, 540, 6, (w, h) => homeSD(t, w, h, { badge: 4 })); neoP(740, 540, 6, (w, h) => homeSD(t, w, h, { badge: 4, del: .85, hi: 'boss' })); neoP(1220, 540, 6, (w, h) => albSD(t, w, h)); neoP(1680, 540, 6, (w, h) => albSD(t, w, h, { n: 1.5, sel: 0 })); });
pg(t => caseD(t, 960, 950, 1, { lb: 1 }));
pg(t => { caseD(t, 500, 480, .5, { n: 3.5, door: .7 }); caseD(t, 1420, 480, .5, { sun: 1, lit: .4 }); caseD(t, 500, 1000, .49, { hi: 3, red: 1, lb: 1 }); caseD(t, 1420, 1000, .49, { n: 3 }); });
pg(t => { soyD(t, 240, 620, 1.3); soyD(t, 640, 620, 1.3, { straw: 1, lv: .6 }); soyD(t, 1040, 620, 1.3, { cap: 0 }); youD(1540, 300, 1, { r: -.12 }); youD(1540, 460, 1, { r: .06 }); youD(1540, 640, 1, { bite: .3 }); bouqD(t, 1500, 860, .5); });
// 19–27 界面、注意力、家
pg(t => { rttD(t, 80, 60, 760); rttD(t, 1040, 60, 760, { ms: 48, jit: .6 }); rttD(t, 80, 320, 760, { stall: 1 }); rttD(t, 1040, 320, 760, { off: 1 }); dayD(t, 80, 560, 760, { n: 32 }); dayD(t, 1040, 560, 760, { n: 12.4 }); dayD(t, 80, 800, 760, { n: 0, done: 1 }); newD(t, '中国 RimeGrad', 1040, 880, 84, .5); newD(t, '中国沈阳', 1040, 990, 84, 1); });
pg((t, u) => { termD(t, 60, 60, 860, 460, [['in', '你那边的历史，正在跟着变吗？', t - u - 2], ['out', '无法确定变动起点。但本地校验和显示，自二〇一六年夏以来，二〇二六年侧部分开源与科技档案确实出现了轻微的文本漂移。', t - u - .6, 30]], { title: 'tunnel://gpt-6.3-astra' }); termD(t, 1000, 60, 860, 460, [['log', '[ref: PyTorch Wiki / Historical Notes]', 0], ['new', '两者曾于 2017 年春完成权重层互通', 0], ['warn', '[ALERT] 检测到时空锚点出现高幅值共振', 0], ['err', 'RuntimeError: out of memory', 0]]); wikiD(t, 60, 560, 540, { ...WIKID, u: 1 }); wikiD(t, 660, 560, 540, { ...WIKID }); wikiD(t, 1260, 560, 540, { ...WIKID, u: .4 }); });
pg(t => { oldP(280, 540, 7, (w, h) => miniD(t, w, h)); oldP(800, 540, 7, (w, h) => miniD(t, w, h, { warn: 3, msg: '三号线 停机报警' })); codeD(t, 1240, 300, 210); codeD(t, 1680, 300, 210, { scan: 1 }); codeD(t, 1240, 800, 180, { u: .4 }); neoP(1680, 800, 3.2, (w, h) => miniD(t, w, h, { u: .7 })); });
pg(t => { ransD(t, 60, 60, 1000, { left: 259200 - 37.4 }); ransD(t, 1120, 60, 740, { left: 259200 - 6000 }); for (let i = 0; i < 6; i++) ransD(t, 1120 + (i % 3) * 250, 620 + (i / 3 | 0) * 180, 230, { txt: 0, left: 259200 - i * 97 }); mon(80, 760, 420, 240, (w, h) => { ransD(t, 20, -4, 380, { txt: 0 }); }); });
pg(t => { seqD(t, 80, 60, 800, { m: 'rnn', u: .55 }); seqD(t, 1040, 60, 800, { m: 'attn' }); seqD(t, 80, 560, 800, { m: 'attn', foc: 3 }); seqD(t, 1040, 560, 800, { m: 'attn', L: ['把', '矩', '阵', '铺', '平'], n: 5 }); });
pg(t => { towD(t, 480, 540, 1.2, { hi: 1 }); towD(t, 1440, 540, 1.2, { u: .5 }); });
pg(t => { shift(-1000, 60, () => homeD(t, { call: 1 })); homeD(t, { me: 1 }); });
pg(t => { rect(0, 0, W, H, '#a9c6ee', { f: 1, a: .3 * flshD(t, t - .05) }); rainD(t, 160, .5); boltD(t, t - .05, 1400); heatD(t, t - .02, 500, 260); });
// 27–28 和 cabin.js 叠在一起；石阶上牵手往下走
pg(t => { alt33(t, { cx: 960, lap: 1 }); trayD(t, 960, 528, .462, { nm: 0, tag: 0, led: 1 }); });
pg(t => hallD(t, { cam: [1300, 640, 1.1], sunk: .5, ppl: () => duoD(t, 1480, 930, 1.9, { zw: 'gown', wear: 'beige' }) }));
