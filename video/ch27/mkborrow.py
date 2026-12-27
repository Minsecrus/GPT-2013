# 从第十九、二十四章抄来的画法，名字统一加后缀 b27。只在需要重抄时手动跑：python video/ch27/mkborrow.py
import re, pathlib
V = pathlib.Path(__file__).resolve().parent.parent; A = lambda f: (V / f).read_text('utf-8').split('\n')
N = 'BLU9 RED9 KRAFT9 kq9 cp9 cv9 el9 gl9 WARM9 COOL9 GREEN9 ROSE9 steam9 wheel9 bus9 sun9 cloud9 hall9 hexc mixc pet9 skew9 grill9 PETAL RB RV RL RG RSK path24 pt24 rl24 res24 COLD SNO'.split()
def grab(f, names):
    L, out = A(f), []
    for n in names:
        i = next(i for i, l in enumerate(L) if re.match(r'const ' + n + r' = ', l)); j = i + 1
        while j < len(L) and L[j].startswith((' ', '\t')): j += 1
        out.append('\n'.join(L[i:j]))
    return out
b = grab('ch19/props19a.js', ['BLU9', 'cv9', 'el9', 'gl9', 'WARM9', 'steam9', 'wheel9', 'bus9', 'sun9', 'cloud9', 'hall9'])
b += ["const rl24 = (s, x, y, c, o = {}) => lab(s, x - cells(s) * CW, y, c, o);", "const cp9 = (x, y, w, h, f, r = 0) => { g.save(); g.beginPath(); g.roundRect(x, y, w, h, r); g.clip(); f(); g.restore(); };", "const hexc = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), mixc = (a, b, k) => rgba(mix3(hexc(a), hexc(b), clamp(k)), 1);", "const PETAL = '#f6f1e4', COLD = '#8d97a6', SNO = '#e6ecf6';"]
b += grab('ch19/props19.js', ['pet9']) + grab('ch19/props19b.js', ['skew9', 'grill9']) + grab('ch24/kit24.js', ['path24', 'pt24', 'RB', 'RL', 'res24'])
s = '\n'.join(b).replace('...pt24', '...ptb27'); s = re.sub(r'(?<![\w$.])(' + '|'.join(N) + r')(?![\w$])', lambda m: re.sub(r'(9|24)$', '', m[1]) + 'b27', s)
(V / 'ch27/borrow27.js').write_text('// 抄自第十九、二十四章的画法（校车、红砖建筑学馆、烤架、太阳、花瓣、残差块计算图），由 mkborrow.py 生成，名字都以 b27 结尾\n' + s + '\n', 'utf-8')
