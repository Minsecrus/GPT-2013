# 林微的阅读馆：用 Blender Cycles（路径追踪、Principled BSDF）真渲染，太阳按沈阳的经纬度、日期和北京时间算
# 用法：blender -b --python house.py -- 任务.json      任务是 [{out, cam, date:'12-22', hour:15.5, spp, w, h, deep:0|.3, dn:1}, …]
# 坐标：x 向东，y 向北，z 向上，单位米。厅长 30、宽 13，南面是红砖拱廊，拱廊上面是朝南的斜天窗，外面一排竖向混凝土遮阳百叶
import bpy, bmesh, json, math, random, sys, datetime, os
from mathutils import Vector
R = random.Random(28); JOBS = json.load(open(sys.argv[sys.argv.index('--') + 1], encoding='utf-8'))
LAT, LON = 41.8, 123.4

def sun(date, hour):                                     # 返回 (高度角, 方位角)，度；方位角从正南起，偏西为正
    m, d = map(int, date.split('-')); n = datetime.date(2016, m, d).timetuple().tm_yday; B = 2 * math.pi * (n - 81) / 364
    eot = 9.87 * math.sin(2 * B) - 7.53 * math.cos(B) - 1.5 * math.sin(B); dec = math.radians(23.45 * math.sin(math.radians(360 * (284 + n) / 365)))
    H = math.radians(15 * (hour + (4 * (LON - 120) + eot) / 60 - 12)); la = math.radians(LAT)
    alt = math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(H)); az = math.atan2(math.sin(H), math.cos(H) * math.sin(la) - math.tan(dec) * math.cos(la))
    return math.degrees(alt), math.degrees(az)

# ---- 材质 ----
def mat(name, rough=.8, spec=.3):
    m = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree; b = t.nodes['Principled BSDF']; b.inputs['Roughness'].default_value = rough
    if 'Specular IOR Level' in b.inputs: b.inputs['Specular IOR Level'].default_value = spec
    return m, t, b
def node(t, kind, **kw):
    n = t.nodes.new(kind)
    for k, v in kw.items():
        if k in n.inputs: n.inputs[k].default_value = v
        else: setattr(n, k, v)
    return n
def wallvec(t):                                          # 竖直墙面的砖缝坐标：朝南北的面用 (x, z)，朝东西的面用 (y, z)
    geo, sp, sn = node(t, 'ShaderNodeNewGeometry'), node(t, 'ShaderNodeSeparateXYZ'), node(t, 'ShaderNodeSeparateXYZ'); L = t.links.new
    L(geo.outputs['Position'], sp.inputs[0]); L(geo.outputs['True Normal'], sn.inputs[0]); ab = node(t, 'ShaderNodeMath', operation='ABSOLUTE'); L(sn.outputs[0], ab.inputs[0]); gt = node(t, 'ShaderNodeMath', operation='GREATER_THAN'); L(ab.outputs[0], gt.inputs[0]); gt.inputs[1].default_value = .6
    mx = node(t, 'ShaderNodeMix'); L(gt.outputs[0], mx.inputs['Factor']); L(sp.outputs[0], mx.inputs['A']); L(sp.outputs[1], mx.inputs['B']); cb = node(t, 'ShaderNodeCombineXYZ'); L(mx.outputs[0], cb.inputs[0]); L(sp.outputs[2], cb.inputs[1]); return cb.outputs[0]
def brick():
    m, t, b = mat('brick', .85, .2); L = t.links.new; v = wallvec(t)
    k = node(t, 'ShaderNodeTexBrick', offset=.5, squash=1); [k.inputs[n].__setattr__('default_value', x) for n, x in {'Color1': (.33, .085, .045, 1), 'Color2': (.46, .15, .085, 1), 'Mortar': (.36, .32, .28, 1), 'Scale': 1, 'Mortar Size': .008, 'Mortar Smooth': .1, 'Bias': -.1, 'Brick Width': .25, 'Row Height': .075}.items()]
    L(v, k.inputs['Vector']); nz = node(t, 'ShaderNodeTexNoise', Scale=2.2, Detail=6); L(v, nz.inputs['Vector']); mx = node(t, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); mx.inputs[0].default_value = .5; L(k.outputs['Color'], mx.inputs[6]); L(nz.outputs[0], mx.inputs[7]); hs = node(t, 'ShaderNodeHueSaturation', Value=1.6); L(mx.outputs[2], hs.inputs['Color']); L(hs.outputs[0], b.inputs['Base Color'])
    bp = node(t, 'ShaderNodeBump', Strength=.55, Distance=.01, invert=True); L(k.outputs['Fac'], bp.inputs['Height']); L(bp.outputs[0], b.inputs['Normal']); return m
def concrete(form=1):
    m, t, b = mat('concrete%d' % form, .72, .35); L = t.links.new; geo = node(t, 'ShaderNodeNewGeometry'); a = node(t, 'ShaderNodeTexNoise', Scale=1.1, Detail=8, Roughness=.65); L(geo.outputs['Position'], a.inputs['Vector']); r = node(t, 'ShaderNodeValToRGB'); r.color_ramp.elements[0].position = .3; r.color_ramp.elements[0].color = (.40, .39, .37, 1); r.color_ramp.elements[1].position = .72; r.color_ramp.elements[1].color = (.60, .585, .56, 1); L(a.outputs[0], r.inputs[0]); L(r.outputs[0], b.inputs['Base Color'])
    if form:                                             # 清水混凝土的模板缝
        k = node(t, 'ShaderNodeTexBrick', offset=0); [k.inputs[n].__setattr__('default_value', x) for n, x in {'Scale': 1, 'Mortar Size': .006, 'Mortar Smooth': .3, 'Brick Width': 1.8, 'Row Height': .9}.items()]; L(wallvec(t), k.inputs['Vector']); bp = node(t, 'ShaderNodeBump', Strength=.5, Distance=.02, invert=True); L(k.outputs['Fac'], bp.inputs['Height']); L(bp.outputs[0], b.inputs['Normal'])
    return m
def terrazzo():
    m, t, b = mat('terrazzo', .16, .5); L = t.links.new; geo = node(t, 'ShaderNodeNewGeometry'); v = node(t, 'ShaderNodeTexVoronoi', Scale=26); L(geo.outputs['Position'], v.inputs['Vector']); r = node(t, 'ShaderNodeValToRGB'); e = r.color_ramp.elements; e[0].color = (.50, .50, .49, 1); e[1].color = (.62, .61, .59, 1); r.color_ramp.interpolation = 'CONSTANT'
    for p, c in ((.55, (.56, .55, .53, 1)), (.8, (.34, .33, .32, 1)), (.88, (.66, .64, .60, 1))): r.color_ramp.elements.new(p).color = c
    sp = node(t, 'ShaderNodeSeparateColor'); L(v.outputs['Color'], sp.inputs[0]); L(sp.outputs[0], r.inputs[0]); k = node(t, 'ShaderNodeTexBrick', offset=0); [k.inputs[n].__setattr__('default_value', x) for n, x in {'Color1': (1, 1, 1, 1), 'Color2': (1, 1, 1, 1), 'Mortar': (.25, .22, .16, 1), 'Scale': 1, 'Mortar Size': .008, 'Brick Width': 1.5, 'Row Height': 1.5}.items()]; L(geo.outputs['Position'], k.inputs['Vector'])
    mx = node(t, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); mx.inputs[0].default_value = 1; L(r.outputs[0], mx.inputs[6]); L(k.outputs['Color'], mx.inputs[7]); L(mx.outputs[2], b.inputs['Base Color']); return m
def wood(dark=0):
    m, t, b = mat('wood%d' % dark, .42, .35); L = t.links.new; geo = node(t, 'ShaderNodeNewGeometry'); mp = node(t, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1.2, 14, 14); L(geo.outputs['Position'], mp.inputs[0]); a = node(t, 'ShaderNodeTexNoise', Scale=1.3, Detail=5); L(mp.outputs[0], a.inputs['Vector']); r = node(t, 'ShaderNodeValToRGB'); c = ((.23, .125, .06, 1), (.30, .165, .08, 1)) if dark else ((.40, .22, .10, 1), (.62, .39, .20, 1)); r.color_ramp.elements[0].position = .35; r.color_ramp.elements[0].color = c[0]; r.color_ramp.elements[1].position = .68; r.color_ramp.elements[1].color = c[1]; L(a.outputs[0], r.inputs[0]); L(r.outputs[0], b.inputs['Base Color']); return m
def lawn():
    m, t, b = mat('lawn', .95, .1); L = t.links.new; geo = node(t, 'ShaderNodeNewGeometry'); a, c = node(t, 'ShaderNodeTexNoise', Scale=.35, Detail=4), node(t, 'ShaderNodeTexNoise', Scale=9, Detail=6); r = node(t, 'ShaderNodeMath', operation='MULTIPLY'); hs = node(t, 'ShaderNodeHueSaturation'); hs.name = 'HS'
    L(geo.outputs['Position'], a.inputs['Vector']); L(geo.outputs['Position'], c.inputs['Vector']); L(a.outputs[0], r.inputs[0]); L(c.outputs[0], r.inputs[1]); q = node(t, 'ShaderNodeMath', operation='MULTIPLY_ADD'); L(r.outputs[0], q.inputs[0]); q.inputs[1].default_value = 5; q.inputs[2].default_value = -.25; L(q.outputs[0], hs.inputs['Value']); L(hs.outputs[0], b.inputs['Base Color']); return m
def flat(n, c, rough=.7, metal=0):
    m, t, b = mat(n, rough); b.inputs['Base Color'].default_value = (*c, 1); b.inputs['Metallic'].default_value = metal; return m
def books():
    m, t, b = mat('books', .75, .2); a = node(t, 'ShaderNodeVertexColor', layer_name='Col'); t.links.new(a.outputs[0], b.inputs['Base Color']); return m

# ---- 几何：每种材质一张网 ----
class Mesh:
    def __init__(s): s.b = bmesh.new(); s.col = None
    def hexa(s, p):                                      # 八个顶点：底面四个、顶面四个，都按逆时针
        v = [s.b.verts.new(q) for q in p]; return [s.b.faces.new([v[i] for i in f]) for f in ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]
    def box(s, x0, y0, z0, x1, y1, z1, c=None):
        f = s.hexa([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)])
        if c:
            s.col = s.col or s.b.loops.layers.color.new('Col')
            for q in f:
                for l in q.loops: l[s.col] = (*c, 1)
    def put(s, name, m, bevel=0):
        me = bpy.data.meshes.new(name); s.b.normal_update(); s.b.to_mesh(me); o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o); me.materials.append(m)
        if bevel: q = o.modifiers.new('b', 'BEVEL'); q.width = bevel; q.segments = 2; q.limit_method = 'ANGLE'
        return o
LX, LY, G2, HR = 30.0, 13.0, 4.48, 9.0                   # 厅的长宽、二楼标高、屋面标高
GL = [(0.0, 5.2), (2.4, 8.6)]                            # 斜天窗在南北剖面上的下沿和上沿 (y, z)
ARCH = [7.4 + i * 4.4 for i in range(5)]                 # 五个拱的中线
AW, AS, WT = 3.2, 2.2, .55                               # 拱宽、起拱高、墙厚

def arcade(br, vo, co):
    top = GL[0][1] - .3; xs = [0] + [e for a in ARCH for e in (a - AW / 2, a + AW / 2)] + [LX]
    for i in range(0, len(xs), 2): br.box(xs[i], -WT, 0, xs[i + 1], 0, top)
    n = 28
    for a in ARCH:
        p = [(a - math.cos(math.pi * i / n) * AW / 2, AS + math.sin(math.pi * i / n) * AW / 2) for i in range(n + 1)]
        for (x0, z0), (x1, z1) in zip(p, p[1:]): br.hexa([(x0, -WT, z0), (x1, -WT, z1), (x1, 0, z1), (x0, 0, z0), (x0, -WT, top), (x1, -WT, top), (x1, 0, top), (x0, 0, top)])
        for i in range(25):                              # 一圈立砌的拱券砖
            u0, u1 = math.pi * (i + .06) / 25, math.pi * (i + .94) / 25; q = lambda u, r: (a - math.cos(u) * r, AS + math.sin(u) * r); r0, r1 = AW / 2 - .004, AW / 2 + .27
            (ax, az), (bx, bz), (cx, cz), (dx, dz) = q(u0, r0), q(u1, r0), q(u1, r1), q(u0, r1); vo.hexa([(ax, -WT - .03, az), (bx, -WT - .03, bz), (bx, .03, bz), (ax, .03, az), (dx, -WT - .03, dz), (cx, -WT - .03, cz), (cx, .03, cz), (dx, .03, dz)])
        for i in range(1, 5):                            # 拱里的清水混凝土竖格栅
            x = a - AW / 2 + AW * i / 5; z = AS + math.sqrt(max(0, (AW / 2) ** 2 - (x - a) ** 2)); co.box(x - .035, -.42, 0, x + .035, -.14, z)
    co.box(-.5, -1.35, top, LX + .5, .06, GL[0][1] - .04)     # 拱廊上的混凝土压顶，向外挑出，托住百叶

def skylight(co, fr, deep):
    (y0, z0), (y1, z1) = GL; L = math.hypot(y1 - y0, z1 - z0); ey, ez = (y1 - y0) / L, (z1 - z0) / L; ny, nz = -ez, ey     # e 沿坡向上，n 朝外
    P = lambda x, s, d: (x, y0 + ey * s + ny * d, z0 + ez * s + nz * d)
    def bar(m, xa, xb, s0, s1, d0, d1): m.hexa([P(xa, s0, d0), P(xb, s0, d0), P(xb, s0, d1), P(xa, s0, d1), P(xa, s1, d0), P(xb, s1, d0), P(xb, s1, d1), P(xa, s1, d1)])
    n = 27
    for i in range(n + 1): x = .055 + i * 1.1; bar(co, x - .05, x + .05, -.55, L + .1, .06, .06 + .55 + deep)               # 遮阳百叶：间距 1.1 米，深 0.55 米，改后 0.85 米；下端压到窗台上，光不能从底下钻过去
    for s in (0, L / 3, 2 * L / 3, L): bar(fr, 0, LX, s - .025, s + .025, -.03, .03)
    for i in range(n + 1): x = .055 + i * 1.1; bar(fr, x - .02, x + .02, 0, L, -.03, .05)

def build(deep):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
    br, vo, co, cf, te, wd, wk, fr, bk, wa, gr, tl = (Mesh() for _ in range(12))
    te.box(-1, -.0, -.2, LX + 1, LY + .5, 0); gr.box(-700, -19, -.6, 700, -.56, -.05); gr.box(-700, -.56, -.6, -.4, 500, -.05); gr.box(LX + .4, -.56, -.6, 700, 500, -.05); gr.hexa([(-700, -27, -1.3), (700, -27, -1.3), (700, -19, -.6), (-700, -19, -.6), (-700, -27, -1.2), (700, -27, -1.2), (700, -19, -.05), (-700, -19, -.05)]); wa.box(-700, -420, -1.3, 700, -25, -1.05); far(tl); co.box(-.5, -3.4, -.2, LX + .5, -.0, -.02)     # 地面、室外草坡、室外平台
    arcade(br, vo, co); skylight(co, fr, deep)
    cf.box(-.4, GL[1][0] - .1, GL[1][1] + .05, LX + .4, LY + .6, HR + .5)                                                            # 屋面
    for i in range(14): x = 1.2 + i * 2.2; wk.box(x - .09, GL[1][0], GL[1][1] - .3, x + .09, LY, GL[1][1] + .05)                      # 木梁
    # 西墙：二楼一排高窗，朝西
    cf.box(-.4, -WT, 0, 0, LY + .4, G2 + .45); cf.box(-.4, -WT, 8.3, 0, LY + .4, GL[1][1] + .05); w = [2.2 + i * 2.15 for i in range(6)]; cf.box(-.4, -WT, G2 + .45, 0, w[0] - .1, 8.3)
    for i in range(5): cf.box(-.4, w[i] + 1.75, G2 + .45, 0, w[i + 1], 8.3)
    cf.box(-.4, w[5] + .05, G2 + .45, 0, LY + .4, 8.3); [fr.box(-.22, y - .02, G2 + .45, -.16, y + .02, 8.3) for a in w[:5] for y in (a, a + .87, a + 1.75)]
    cf.box(LX, -WT, 0, LX + .4, LY + .4, GL[1][1] + .05); cf.box(0, LY, 0, LX, LY + .4, GL[1][1] + .05)                                                      # 东墙、北墙
    # 楼梯：第一跑朝北 14 级，平台转角，第二跑沿北墙朝东 14 级上到二楼北廊
    X0, W1, Y0, r, d = 13.0, 2.2, 6.6, .16, .3
    for i in range(14): co.box(X0, Y0 + i * d, max(0, (i - 2) * r), X0 + W1, Y0 + (i + 1) * d + .02, (i + 1) * r)
    ZL = 14 * r; co.box(X0, LY - W1, ZL - .3, X0 + W1, LY, ZL)
    for i in range(14): co.box(X0 + W1 + i * d, LY - W1, ZL + max(-.3, (i - 2) * r), X0 + W1 + (i + 1) * d + .02, LY, ZL + (i + 1) * r)
    XE = X0 + W1 + 14 * d; cf.box(XE, LY - W1, G2 - .28, LX, LY, G2); cf.box(0, -.0, G2 - .28, 4.6, LY, G2)                            # 二楼北廊、西廊
    for i in range(4): x = XE + 1.2 + i * 3.2; cf.box(x - .14, LY - W1 + .05, 0, x + .14, LY - W1 + .33, G2 - .28)
    # 栏杆：细钢杆，木扶手
    def rail(a, b, z0, z1, n):
        for i in range(n + 1): u = i / n; x, y, z = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, z0 + (z1 - z0) * u; fr.box(x - .008, y - .008, z, x + .008, y + .008, z + .98)
        s = .035; (ax, ay), (bx, by) = a, b; hx, hy = (0, s) if abs(bx - ax) > abs(by - ay) else (s, 0); wd.hexa([(ax - hx, ay - hy, z0 + .96), (bx - hx, by - hy, z1 + .96), (bx + hx, by + hy, z1 + .96), (ax + hx, ay + hy, z0 + .96), (ax - hx, ay - hy, z0 + 1.02), (bx - hx, by - hy, z1 + 1.02), (bx + hx, by + hy, z1 + 1.02), (ax + hx, ay + hy, z0 + 1.02)])
    for x in (X0 + .06, X0 + W1 - .06): rail((x, Y0), (x, Y0 + 14 * d), r, ZL, 30)
    rail((X0 + W1, LY - W1 + .06), (XE, LY - W1 + .06), ZL + r, G2, 30); rail((XE, LY - W1 + .06), (LX, LY - W1 + .06), G2, G2, 60); rail((4.54, .1), (4.54, LY - .1), G2, G2, 90); rail((X0 + .06, Y0 + 14 * d), (X0 + .06, LY), ZL, ZL, 14)
    # 挑高书架：北墙上下两层，东墙通高
    C = [(.42, .10, .08), (.10, .17, .30), (.55, .45, .28), (.14, .26, .20), (.62, .58, .50), (.30, .20, .14), (.50, .28, .12), (.20, .20, .23), (.70, .66, .58), (.24, .09, .12)]
    def shelf(x0, x1, z0, z1, along='x', at=LY - .02):
        n = max(1, round((x1 - x0) / .95)); m = round((z1 - z0) / .37); D = .34
        def bx(M, u0, v0, w0, u1, v1, w1, c=None): M.box(u0, at - v1, w0, u1, at - v0, w1, c) if along == 'x' else M.box(at - v1, u0, w0, at - v0, u1, w1, c)
        bx(wk, x0, 0, z0, x1, .02, z1)
        for i in range(n + 1): u = x0 + (x1 - x0) * i / n; bx(wk, u - .018, 0, z0, u + .018, D, z1)
        for j in range(m + 1): z = z0 + (z1 - z0) * j / m; bx(wk, x0, 0, z - .016, x1, D, z + .016)
        for j in range(m):
            for i in range(n):
                u, e, z = x0 + (x1 - x0) * i / n + .03, x0 + (x1 - x0) * (i + 1) / n - .03, z0 + (z1 - z0) * j / m + .016
                if R.random() < .1: continue
                e -= R.choice((0, 0, .1, .25))
                while u < e: q = R.uniform(.018, .05); c = R.choice(C); k = R.uniform(.7, 1.15); bx(bk, u, .04, z, min(e, u + q - .002), R.uniform(.2, .27), z + R.uniform(.2, .31), tuple(v * k for v in c)); u += q
    shelf(XE + .2, LX - .1, .06, G2 - .4); shelf(XE + .2, LX - .1, G2 + .06, 8.3); shelf(1.0, LY - W1 - .1, .06, 8.2, 'y', LX - .02); shelf(5.2, 12.4, .06, 8.2)
    # 木质长桌和凳子
    def table(x0, y0, x1, y1, z):
        wd.box(x0, y0, z + .71, x1, y1, z + .76); L = (x1 - x0) > (y1 - y0)
        for x in (x0 + .12, x1 - .2):
            for y in (y0 + .08, y1 - .16): fr.box(x, y, z, x + .06, y + .06, z + .71)
        k = int((x1 - x0 if L else y1 - y0) / .85)
        for i in range(k):
            for q in (0, 1):
                u = (i + .5) / k; a, b = (x0 + (x1 - x0) * u, (y0 - .42, y1 + .42)[q]) if L else ((x0 - .42, x1 + .42)[q], y0 + (y1 - y0) * u); wd.box(a - .19, b - .17, z + .42, a + .19, b + .17, z + .455); [fr.box(a + p - .012, b + s - .012, z, a + p + .012, b + s + .012, z + .42) for p in (-.16, .16) for s in (-.14, .14)]
    table(17.2, 3.4, 23.2, 4.5, 0); table(17.2, 6.6, 23.2, 7.7, 0); table(1.25, 2.6, 2.25, 11.6, G2)
    for y, h, c in ((3.6, 0, 0), (5.0, 1, 2), (7.4, 0, 4), (9.1, 1, 6), (10.3, 0, 8)): bk.box(1.5, y, G2 + .76, 1.74, y + .17, G2 + .79 + h * .03, C[c]); h and bk.box(1.53, y + .01, G2 + .82, 1.75, y + .18, G2 + .85, C[c + 1])
    M = MATS; br.put('brick', M['brick']); vo.put('vou', M['vou'], .004); co.put('conc', M['conc'], .006); cf.put('form', M['form']); te.put('floor', M['terr']); wd.put('wood', M['wood'], .004); wk.put('wood2', M['wood2']); fr.put('steel', M['steel']); bk.put('books', M['books']); gr.put('lawn', M['lawn']); wa.put('lake', M['lake']); tl.put('far', M['far'])
    trees()

def far(m):                                               # 对岸和远处的一线树影
    for i in range(260):
        a = i / 260 * 6.2832; q = 430 + R.uniform(0, 40); x, y = 15 + math.cos(a) * q, math.sin(a) * q; w, h = R.uniform(8, 16), R.uniform(9, 19); m.box(x - w, y - w, -2, x + w, y + w, h)
def trees():                                             # 临水的树，影子落在草坡上，也挡一点低角度的光
    b, l = Mesh(), Mesh()
    P = [(-19, -15, 7.5), (36.5, -14, 8), (43, -17, 7), (-13, 5.5, 8.6), (-17, 12.5, 9), (-15, -4, 8)]
    for x, y, h in P:
        b.box(x - .11, y - .11, -.1, x + .11, y + .11, h * .6)
        K = [Vector((x + R.uniform(-.2, .2) * h, y + R.uniform(-.2, .2) * h, h * R.uniform(.52, .92))) for _ in range(9)]
        for j in range(1500): a, u, q = R.uniform(0, 6.28), R.uniform(-1, 1), R.uniform(.3, 1) ** .5 * h * .15; s = .11; c = R.choice(K) + Vector((math.cos(a) * math.sqrt(1 - u * u) * q, math.sin(a) * math.sqrt(1 - u * u) * q, u * q * .8)); d1, d2 = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-1, 1))).normalized() * s, Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-1, 1))).normalized() * s; l.b.faces.new([l.b.verts.new(c + v) for v in (d1, d2, -d1, -d2)])
    b.put('trunk', MATS['trunk']); o = l.put('leaf', MATS['leaf']); o['leaf'] = 1

CAMS = {'out': ((-15, -30, 1.3), (13.5, 0, 3.6), 27), 'out2': ((24, -52, 1.1), (13, 0, 3.4), 33), 'hall': ((5.6, 4.9, 1.75), (30, 6.9, 3.35), 25), 'hall2': ((7.2, 5.4, 1.75), (30, 7.0, 3.3), 25), 'stair': ((10.2, 6.2, 3.7), (17.6, 12.3, 3.35), 33), 'step': ((13.7, 9.6, 4.25), (17.6, 12.2, 3.2), 40), 'west': ((4.1, 10.6, 6.05), (.4, 3.2, 5.0), 24), 'arc': ((8.6, 8.6, 1.35), (18.5, .2, 1.5), 24), 'shelf': ((17.5, 1.2, 1.7), (25, 13, 4.4), 23)}
def look(c, t):
    o = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); bpy.context.collection.objects.link(o); (p, q, f) = c; o.location = p; o.rotation_euler = (Vector(q) - Vector(p)).to_track_quat('-Z', 'Y').to_euler(); o.data.lens = f; bpy.context.scene.camera = o; return o
def lerp(a, b, k): return a + (b - a) * k
def ramp(x, T):
    if x <= T[0][0]: return T[0][1]
    for (a, p), (b, q) in zip(T, T[1:]):
        if x <= b: return tuple(lerp(u, v, (x - a) / (b - a)) for u, v in zip(p, q))
    return T[-1][1]
def light(j):
    alt, az = sun(j['date'], j['hour']); S = bpy.context.scene; W = S.world or bpy.data.worlds.new('w'); S.world = W; W.use_nodes = True; t = W.node_tree; t.nodes.clear(); out, bg, sky = node(t, 'ShaderNodeOutputWorld'), node(t, 'ShaderNodeBackground'), node(t, 'ShaderNodeTexSky')
    try: sky.sky_type = 'MULTIPLE_SCATTERING'
    except Exception: sky.sky_type = 'NISHITA'
    sky.sun_disc = False; sky.sun_elevation = math.radians(max(alt, .2)); sky.sun_rotation = math.radians(180 + az); sky.altitude = 50; t.links.new(sky.outputs[0], bg.inputs[0]); t.links.new(bg.outputs[0], out.inputs[0]); bg.inputs[1].default_value = .5 * j.get('sky', 1)
    o = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); bpy.context.collection.objects.link(o); a, z = math.radians(alt), math.radians(az); to = Vector((-math.sin(z) * math.cos(a), -math.cos(z) * math.cos(a), math.sin(a)))      # 指向太阳：正南是 -y，偏西是 -x
    o.rotation_euler = to.to_track_quat('Z', 'Y').to_euler(); o.data.angle = math.radians(.53); am = 1 / (math.sin(math.radians(max(alt, .5))) + .15 * (max(alt, .5) + 3.885) ** -1.253); tau = (.07, .125, .25); c = [math.exp(-q * am) for q in tau]; o.data.energy = 26 * j.get('sun', 1); o.data.color = c
    S.view_settings.view_transform = 'AgX'; S.view_settings.look = j.get('look', 'AgX - Medium High Contrast'); S.view_settings.exposure = j.get('ev', 0)
    try: S.view_settings.use_white_balance = True; S.view_settings.white_balance_temperature = j.get('wb', 6000); S.view_settings.white_balance_tint = 10
    except Exception as e: print('no wb', e)
    for q in bpy.data.objects:
        if q.name.startswith('leaf'): q.hide_render = j['date'].startswith('12')
    MATS['lawn'].node_tree.nodes['HS'].inputs['Color'].default_value = (.30, .27, .20, 1) if j['date'].startswith('12') else (.10, .19, .05, 1); return alt, az

MATS = {'brick': brick(), 'vou': flat('vou', (.40, .13, .075), .85), 'conc': concrete(0), 'form': concrete(1), 'terr': terrazzo(), 'wood': wood(), 'wood2': wood(1), 'steel': flat('steel', (.05, .05, .055), .45, .6), 'books': books(), 'lawn': lawn(), 'lake': flat('lake', (.03, .055, .06), .06), 'far': flat('far', (.07, .085, .07), .95), 'trunk': flat('trunk', (.12, .08, .05), .9), 'leaf': flat('leaf', (.13, .26, .06), .8)}
S = bpy.context.scene; S.render.engine = 'CYCLES'; pr = bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type = 'ONEAPI'; pr.get_devices()
for d in pr.devices: d.use = d.type == 'ONEAPI'
S.cycles.device = 'GPU'; S.cycles.max_bounces = 8; S.cycles.diffuse_bounces = 5; S.cycles.glossy_bounces = 4; S.cycles.sample_clamp_indirect = 4; S.cycles.caustics_reflective = S.cycles.caustics_refractive = False; S.render.use_persistent_data = True; S.render.image_settings.file_format = 'JPEG'
def spots(cam):                                          # 几个关键位置在画面里的坐标（0–1，左上为原点）：转角后第七级台阶的踏面四角、拱、长桌
    from bpy_extras.object_utils import world_to_camera_view as wv
    bpy.context.view_layer.update(); r, d, x0, y0, z = .16, .3, 15.2, 10.8, 14 * .16 + 7 * .16; q = lambda *p: [round(v, 4) for v in ((lambda c: (c.x, 1 - c.y))(wv(bpy.context.scene, cam, Vector(p))))]
    return {'step7': [q(x0 + 6 * d, y0, z), q(x0 + 7 * d, y0, z), q(x0 + 7 * d, 13, z), q(x0 + 6 * d, 13, z)], 'riser7': [q(x0 + 6 * d, y0, z - r), q(x0 + 6 * d, y0, z), q(x0 + 6 * d, 13, z), q(x0 + 6 * d, 13, z - r)], 'first': q(x0, 11.9, 2.24 + .16)}
now = None
for j in JOBS:
    if os.path.exists(j['out']) and not j.get('force'): continue
    if now != j.get('deep', 0): now = j.get('deep', 0); R.seed(28); build(now)
    for o in list(bpy.data.objects):
        if o.type in ('CAMERA', 'LIGHT'): bpy.data.objects.remove(o, do_unlink=True)
    c = CAMS[j['cam']] if isinstance(j['cam'], str) else j['cam']
    if 'cam2' in j: d = CAMS[j['cam2']]; k = j['k']; c = tuple(tuple(lerp(a, b, k) for a, b in zip(c[i], d[i])) for i in (0, 1)) + (lerp(c[2], d[2], k),)
    cam = look(c, None); a = light(j); S.cycles.samples = j.get('spp', 64); S.cycles.use_denoising = bool(j.get('dn', 1)); S.cycles.use_adaptive_sampling = bool(j.get('dn', 1)); S.cycles.adaptive_threshold = .02; S.cycles.seed = 0; S.cycles.pixel_filter_type = 'BLACKMAN_HARRIS'
    S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = j.get('w', 1280), j.get('h', 720), 100; S.render.image_settings.quality = j.get('q', 88); S.render.filepath = j['out']; print('SPOT', os.path.basename(j['out']), json.dumps(spots(cam))) if j.get('spot') else 0; t0 = datetime.datetime.now(); bpy.ops.render.render(write_still=True); print('JOB', j['out'], 'alt %.1f az %.1f' % a, (datetime.datetime.now() - t0).total_seconds(), flush=True)
