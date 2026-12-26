"""RimeGrad :: the graph-trace exporter (静态图追踪导出器).

Dynamic graphs have no graph file to ship. To get a model off the training
machine and into something like a factory box, the exporter runs the model
once under a recorder: every C-kernel call the forward pass makes is written
down with its exact shapes. That straight-line trace *is* the static graph -
specialised to one input shape, control flow already resolved - and it is
emitted as a single self-contained C file:

  - no RimeGrad, no Python, no libraries beyond libm: the file carries its
    own copies of the handful of kernels it uses;
  - weights embedded as static const arrays;
  - every intermediate lives in one static arena whose slots are reused as
    soon as a buffer's last reader has run (内存复用), so peak memory is a
    fraction of the sum of the intermediates.

    stats = export_c(lambda x: model(x), example, "model.c")

gives `void rimegrad_forward(const float *in0, float *out)`.
"""

import ctypes

from . import _cnative as C
from .tensor import Tensor, _TRACE, _prod, no_grad

# ---------------------------------------------------------------------------
# recording
# ---------------------------------------------------------------------------


class _Recorder:
    def __init__(self):
        self.ops = []
        self.sizes = {}         # buffer key -> numel
        self.pinned = {}        # buffer key -> tensor (keeps the id alive)

    def _key(self, t):
        k = id(t._buf)
        self.pinned[k] = t
        self.sizes[k] = max(t.numel, 1)
        return k

    def emit(self, kind, kw):
        rec = {"kind": kind}
        for name, val in kw.items():
            if isinstance(val, Tensor):
                rec[name] = self._key(val)
            else:
                rec[name] = val
        if kw.get("b", None) is None and kind == "conv2d":
            rec["b"] = None
        self.ops.append(rec)


# which record fields read / write buffers, per kind
_READS = {
    "binary": ("a", "b"), "unary": ("a",), "copy": ("a",), "reduce": ("a",),
    "gemm": ("a", "b"), "conv2d": ("x", "w", "b"), "softmax": ("a",),
    "logsoftmax": ("a",), "attn": ("q", "k", "v"),
}


def _cfloat(v):
    s = "%.9g" % float(v)
    if "." not in s and "e" not in s and "E" not in s:
        s += ".0"
    return s + "f"


def _fmt_floats(vals):
    out, line = [], []
    for v in vals:
        line.append(_cfloat(v))
        if len(line) == 10:
            out.append(", ".join(line) + ",")
            line = []
    if line:
        out.append(", ".join(line))
    return "\n    ".join(out) if out else "0"


def _ll(vals):
    vals = list(vals) or [0]
    return ", ".join(str(int(v)) + "LL" for v in vals)


# ---------------------------------------------------------------------------
# export
# ---------------------------------------------------------------------------

def export_c(fn, example_inputs, path, func_name="rimegrad_forward"):
    """Trace fn over the example inputs and write a zero-dependency C file.

    Returns a stats dict: ops, arena_bytes, naive_bytes, const_bytes.
    """
    if isinstance(example_inputs, Tensor):
        example_inputs = [example_inputs]
    inputs = list(example_inputs)
    for t in inputs:
        if t.dtype != "f32":
            raise TypeError("the exporter handles float32 graphs only")

    rec = _Recorder()
    if _TRACE[0] is not None:
        raise RuntimeError("already tracing")
    _TRACE[0] = rec
    try:
        with no_grad():
            y = fn(*inputs)
    finally:
        _TRACE[0] = None
    if not isinstance(y, Tensor) or y.dtype != "f32":
        raise TypeError("the traced function must return one float32 tensor")

    input_keys = {id(t._buf): i for i, t in enumerate(inputs)}
    out_key = id(y._buf)

    # Who produces what, who reads what last.
    produced_at = {}
    for i, op in enumerate(rec.ops):
        k = op["out"]
        if k not in produced_at and k not in input_keys:
            produced_at[k] = i
    last_use = dict(produced_at)                    # never-read buffers die at birth
    for i, op in enumerate(rec.ops):
        for field in _READS[op["kind"]]:
            k = op.get(field)
            if k is not None and k in produced_at:
                last_use[k] = i
    if out_key in produced_at:
        last_use[out_key] = len(rec.ops)            # the final memcpy reads it
    consts = []
    for op in rec.ops:
        for field in _READS[op["kind"]] + ("out",):
            k = op.get(field)
            if k is not None and k not in produced_at and k not in input_keys:
                if k not in consts:
                    consts.append(k)

    # Arena slots, reused the moment the last reader has run.
    offset_of, free, arena_top, naive = {}, {}, 0, 0
    expiring = {}
    for k, i in last_use.items():
        expiring.setdefault(i, []).append(k)
    for i, op in enumerate(rec.ops):
        k = op["out"]
        if k in produced_at and produced_at[k] == i:
            n = rec.sizes[k]
            naive += n
            bucket = free.get(n)
            if bucket:
                offset_of[k] = bucket.pop()
            else:
                offset_of[k] = arena_top
                arena_top += n
        for dead in expiring.get(i, []):
            free.setdefault(rec.sizes[dead], []).append(offset_of[dead])

    # ---- code generation ----
    def expr(k, off=0):
        if k in input_keys:
            base = "in%d" % input_keys[k]
        elif k in offset_of:
            base = "arena + %d" % offset_of[k]
        else:
            base = "c%d" % consts.index(k)
        return "(%s + %d)" % (base, off) if off else ("(%s)" % base)

    lines = []
    w = lines.append
    w("/* Generated by RimeGrad %s :: do not edit.                        */" % func_name)
    w("/* Self-contained: compile with  gcc -O2 -c model.c  and call      */")
    w("/* %s(input..., output). No other files are needed. */" % func_name)
    w(_PREAMBLE)
    for ci, k in enumerate(consts):
        t = rec.pinned[k]
        vals = list(t._buf[:rec.sizes[k]])
        w("static const float c%d[%d] = {\n    %s\n};" % (ci, len(vals), _fmt_floats(vals)))
    w("")
    w("static float arena[%d];" % max(arena_top, 1))
    w("")
    args = ", ".join("const float *in%d" % i for i in range(len(inputs)))
    w("void %s(%s, float *out)" % (func_name, args))
    w("{")

    for ri, op in enumerate(rec.ops):
        kind = op["kind"]
        if kind == "binary":
            nd = len(op["shape"])
            w("    { static const i64 sh[]={%s}, sa[]={%s}, sb[]={%s};" %
              (_ll(op["shape"]), _ll(op["astr"]), _ll(op["bstr"])))
            w("      rgx_binary(%d, %d, sh, %s, %s, sa, %s, sb); }" %
              (op["op"], nd, expr(op["out"]), expr(op["a"]), expr(op["b"])))
        elif kind == "unary":
            w("    rgx_unary(%d, %d, %s, %s);" %
              (op["op"], op["n"], expr(op["out"]), expr(op["a"])))
        elif kind == "copy":
            nd = len(op["shape"])
            w("    { static const i64 sh[]={%s}, st[]={%s};" %
              (_ll(op["shape"]), _ll(op["istr"])))
            w("      rgx_copy(%d, sh, %s, %s, st); }" %
              (nd, expr(op["out"]), expr(op["a"])))
        elif kind == "reduce":
            nd = len(op["shape"])
            w("    memset(%s, 0, %d * sizeof(float));" %
              (expr(op["out"]), rec.sizes[op["out"]]))
            w("    { static const i64 sh[]={%s}, si[]={%s}, so[]={%s};" %
              (_ll(op["shape"]), _ll(op["istr"]), _ll(op["ostr"])))
            w("      rgx_reduce(%d, sh, %s, si, %s, so); }" %
              (nd, expr(op["a"]), expr(op["out"])))
        elif kind == "gemm":
            M, N, K, ta, tb = op["M"], op["N"], op["K"], op["ta"], op["tb"]
            lda = M if ta else K
            ldb = K if tb else N
            w("    rgx_gemm(%d, %d, %d, %d, %d, %s, %d, %s, %d, %s, %d);" %
              (ta, tb, M, N, K, expr(op["a"], op["aoff"]), lda,
               expr(op["b"], op["boff"]), ldb, expr(op["out"], op["ooff"]), N))
        elif kind == "conv2d":
            dims = ", ".join(str(d) for d in op["dims"])
            b = expr(op["b"]) if op["b"] is not None else "0"
            w("    rgx_conv(%s, %s, %s, %s, %s);" %
              (dims, expr(op["x"]), expr(op["w"]), b, expr(op["out"])))
        elif kind in ("softmax", "logsoftmax"):
            w("    rgx_%s(%d, %d, %s, %s);" %
              (kind, op["rows"], op["cols"], expr(op["a"]), expr(op["out"])))
        elif kind == "attn":
            w("    rgx_attn(%d, %d, %d, %d, %s, %s, %s, %s, %.17g);" %
              (op["B"], op["H"], op["L"], op["D"], expr(op["q"]), expr(op["k"]),
               expr(op["v"]), expr(op["out"]), op["scale"]))
        else:
            raise RuntimeError("cannot export op %r" % kind)

    w("    memcpy(out, %s, %d * sizeof(float));" % (expr(out_key), max(y.numel, 1)))
    w("}")

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    const_floats = sum(rec.sizes[k] for k in consts)
    return {
        "ops": len(rec.ops),
        "arena_bytes": arena_top * 4,
        "naive_bytes": naive * 4,
        "const_bytes": const_floats * 4,
        "output_shape": y.shape,
        "reference_output": y,
    }


# ---------------------------------------------------------------------------
# the kernels an exported file carries with it (float32 only)
# ---------------------------------------------------------------------------

_PREAMBLE = r"""
#include <math.h>
#include <string.h>
typedef long long i64;

static void rgx_binary(int op, i64 nd, const i64 *sh, float *out,
                       const float *a, const i64 *as, const float *b, const i64 *bs)
{
    i64 c[8] = {0}, total = 1, oa = 0, ob = 0, i, d;
    for (d = 0; d < nd; d++) total *= sh[d];
    for (i = 0; i < total; i++) {
        double x = a[oa], y = b[ob], r;
        switch (op) {
        case 0: r = x + y; break;
        case 1: r = x - y; break;
        case 2: r = x * y; break;
        case 3: r = x / y; break;
        case 4: r = x > y ? x : y; break;
        case 5: r = pow(x, y); break;
        default: r = x > y ? 1.0 : 0.0; break;
        }
        out[i] = (float)r;
        for (d = nd - 1; d >= 0; d--) {
            c[d]++; oa += as[d]; ob += bs[d];
            if (c[d] < sh[d]) break;
            c[d] = 0; oa -= as[d] * sh[d]; ob -= bs[d] * sh[d];
        }
    }
}

static void rgx_unary(int op, i64 n, float *out, const float *a)
{
    i64 i;
    for (i = 0; i < n; i++) {
        double x = a[i], r;
        switch (op) {
        case 0: r = -x; break;
        case 1: r = exp(x); break;
        case 2: r = log(x); break;
        case 3: r = x > 0 ? x : 0; break;
        case 4: r = tanh(x); break;
        default: r = sqrt(x); break;
        }
        out[i] = (float)r;
    }
}

static void rgx_copy(i64 nd, const i64 *sh, float *out, const float *in, const i64 *st)
{
    i64 c[8] = {0}, total = 1, oi = 0, i, d;
    for (d = 0; d < nd; d++) total *= sh[d];
    for (i = 0; i < total; i++) {
        out[i] = in[oi];
        for (d = nd - 1; d >= 0; d--) {
            c[d]++; oi += st[d];
            if (c[d] < sh[d]) break;
            c[d] = 0; oi -= st[d] * sh[d];
        }
    }
}

static void rgx_reduce(i64 nd, const i64 *sh, const float *in, const i64 *si,
                       float *out, const i64 *so)
{
    i64 c[8] = {0}, total = 1, oi = 0, oo = 0, i, d;
    for (d = 0; d < nd; d++) total *= sh[d];
    for (i = 0; i < total; i++) {
        out[oo] += in[oi];
        for (d = nd - 1; d >= 0; d--) {
            c[d]++; oi += si[d]; oo += so[d];
            if (c[d] < sh[d]) break;
            c[d] = 0; oi -= si[d] * sh[d]; oo -= so[d] * sh[d];
        }
    }
}

static void rgx_gemm(int ta, int tb, i64 M, i64 N, i64 K,
                     const float *A, i64 lda, const float *B, i64 ldb, float *C, i64 ldc)
{
    i64 i, j, k;
    if (!ta && !tb) {
        for (i = 0; i < M; i++) {
            float *crow = C + i * ldc;
            memset(crow, 0, (size_t)N * sizeof(float));
            for (k = 0; k < K; k++) {
                float a = A[i * lda + k];
                const float *brow = B + k * ldb;
                for (j = 0; j < N; j++) crow[j] += a * brow[j];
            }
        }
        return;
    }
    for (i = 0; i < M; i++)
        for (j = 0; j < N; j++) {
            double acc = 0;
            for (k = 0; k < K; k++)
                acc += (double)(ta ? A[k * lda + i] : A[i * lda + k]) *
                       (tb ? B[j * ldb + k] : B[k * ldb + j]);
            C[i * ldc + j] = (float)acc;
        }
}

static void rgx_conv(i64 N, i64 Ci, i64 H, i64 W, i64 Co, i64 KH, i64 KW,
                     i64 sh, i64 sw, i64 ph, i64 pw,
                     const float *x, const float *w, const float *bias, float *y)
{
    i64 OH = (H + 2 * ph - KH) / sh + 1, OW = (W + 2 * pw - KW) / sw + 1;
    i64 n, co, oh, ow, ci, kh, kw;
    for (n = 0; n < N; n++)
        for (co = 0; co < Co; co++)
            for (oh = 0; oh < OH; oh++)
                for (ow = 0; ow < OW; ow++) {
                    double acc = bias ? bias[co] : 0.0;
                    for (ci = 0; ci < Ci; ci++) {
                        const float *xp = x + ((n * Ci + ci) * H) * W;
                        const float *wp = w + ((co * Ci + ci) * KH) * KW;
                        for (kh = 0; kh < KH; kh++) {
                            i64 ih = oh * sh - ph + kh;
                            if (ih < 0 || ih >= H) continue;
                            for (kw = 0; kw < KW; kw++) {
                                i64 iw = ow * sw - pw + kw;
                                if (iw < 0 || iw >= W) continue;
                                acc += xp[ih * W + iw] * wp[kh * KW + kw];
                            }
                        }
                    }
                    y[((n * Co + co) * OH + oh) * OW + ow] = (float)acc;
                }
}

static void rgx_softmax(i64 N, i64 C, const float *in, float *out)
{
    i64 i, c;
    for (i = 0; i < N; i++) {
        const float *r = in + i * C;
        float *o = out + i * C;
        double m = r[0], s = 0, inv;
        for (c = 1; c < C; c++) if (r[c] > m) m = r[c];
        for (c = 0; c < C; c++) { double e = exp(r[c] - m); o[c] = (float)e; s += e; }
        inv = 1.0 / s;
        for (c = 0; c < C; c++) o[c] = (float)(o[c] * inv);
    }
}

static void rgx_logsoftmax(i64 N, i64 C, const float *in, float *out)
{
    i64 i, c;
    for (i = 0; i < N; i++) {
        const float *r = in + i * C;
        float *o = out + i * C;
        double m = r[0], s = 0, lse;
        for (c = 1; c < C; c++) if (r[c] > m) m = r[c];
        for (c = 0; c < C; c++) s += exp(r[c] - m);
        lse = m + log(s);
        for (c = 0; c < C; c++) o[c] = (float)(r[c] - lse);
    }
}

static void rgx_attn(i64 B, i64 Hh, i64 L, i64 D, const float *q, const float *k,
                     const float *v, float *out, double scale)
{
    double acc[256];
    i64 bh, i, j, d;
    for (bh = 0; bh < B * Hh; bh++) {
        const float *qb = q + bh * L * D, *kb = k + bh * L * D, *vb = v + bh * L * D;
        float *ob = out + bh * L * D;
        for (i = 0; i < L; i++) {
            const float *qi = qb + i * D;
            double m = -1e300, s = 0, inv;
            memset(acc, 0, (size_t)D * sizeof(double));
            for (j = 0; j < L; j++) {
                const float *kj = kb + j * D, *vj = vb + j * D;
                double dot = 0;
                for (d = 0; d < D; d++) dot += qi[d] * kj[d];
                dot *= scale;
                if (dot <= m) {
                    double w = exp(dot - m);
                    s += w;
                    for (d = 0; d < D; d++) acc[d] += w * vj[d];
                } else {
                    double f = exp(m - dot);
                    s = s * f + 1.0;
                    for (d = 0; d < D; d++) acc[d] = acc[d] * f + vj[d];
                    m = dot;
                }
            }
            inv = 1.0 / s;
            for (d = 0; d < D; d++) ob[i * D + d] = (float)(acc[d] * inv);
        }
    }
}
"""
