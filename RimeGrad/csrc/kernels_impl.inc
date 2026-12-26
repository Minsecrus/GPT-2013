/*
 * RimeGrad :: dtype-templated kernel bodies.
 * Included twice from kernels.c, with RG_T / RG_SFX set to float/_f32 and
 * double/_f64. FN(rg_gemm) expands to rg_gemm_f32 or rg_gemm_f64.
 */

void FN(rg_fill_randn)(RG_T *p, i64 n, u64 seed)
{
    u64 s = seed * 6364136223846793005ULL + 1442695040888963407ULL;
    if (!s)
        s = 0x9E3779B97F4A7C15ULL;
    for (i64 i = 0; i < n; i += 2) {
        double u1 = rng_u01(&s), u2 = rng_u01(&s);
        if (u1 < 1e-300)
            u1 = 1e-300;
        double r = sqrt(-2.0 * log(u1)), t = 6.283185307179586 * u2;
        p[i] = (RG_T)(r * cos(t));
        if (i + 1 < n)
            p[i + 1] = (RG_T)(r * sin(t));
    }
}

void FN(rg_fill_uniform)(RG_T *p, i64 n, u64 seed, double lo, double hi)
{
    u64 s = seed * 6364136223846793005ULL + 1442695040888963407ULL;
    if (!s)
        s = 0x9E3779B97F4A7C15ULL;
    for (i64 i = 0; i < n; i++)
        p[i] = (RG_T)(lo + (hi - lo) * rng_u01(&s));
}

/*
 * out[i] = a op b, iterating the output shape with an odometer. The input
 * strides may be zero on any axis (broadcasting) and are in elements.
 * The output is contiguous.
 */
void FN(rg_ew_binary)(int op, i64 ndim, const i64 *shape, RG_T *out,
                      const RG_T *a, const i64 *as, const RG_T *b, const i64 *bs)
{
    i64 c[RG_MAX_ND] = { 0 };
    i64 total = 1;
    for (i64 d = 0; d < ndim; d++)
        total *= shape[d];

    i64 oa = 0, ob = 0;
    for (i64 i = 0; i < total; i++) {
        double x = a[oa], y = b[ob], r;
        switch (op) {
        case RG_B_ADD: r = x + y; break;
        case RG_B_SUB: r = x - y; break;
        case RG_B_MUL: r = x * y; break;
        case RG_B_DIV: r = x / y; break;
        case RG_B_MAX: r = x > y ? x : y; break;
        case RG_B_POW: r = pow(x, y); break;
        default:       r = x > y ? 1.0 : 0.0; break;   /* RG_B_GT */
        }
        out[i] = (RG_T)r;
        for (i64 d = ndim - 1; d >= 0; d--) {
            c[d]++;
            oa += as[d];
            ob += bs[d];
            if (c[d] < shape[d])
                break;
            c[d] = 0;
            oa -= as[d] * shape[d];
            ob -= bs[d] * shape[d];
        }
    }
}

void FN(rg_ew_unary)(int op, i64 n, RG_T *out, const RG_T *a)
{
    for (i64 i = 0; i < n; i++) {
        double x = a[i], r;
        switch (op) {
        case RG_U_NEG:  r = -x; break;
        case RG_U_EXP:  r = exp(x); break;
        case RG_U_LOG:  r = log(x); break;
        case RG_U_RELU: r = x > 0 ? x : 0; break;
        case RG_U_TANH: r = tanh(x); break;
        default:        r = sqrt(x); break;            /* RG_U_SQRT */
        }
        out[i] = (RG_T)r;
    }
}

/*
 * out[ostr·idx] += in[istr·idx] over the full input shape. Axes being
 * reduced have ostr 0. The caller zeroes the output first.
 */
void FN(rg_reduce_sum)(i64 ndim, const i64 *shape, const RG_T *in, const i64 *istr,
                       RG_T *out, const i64 *ostr)
{
    i64 c[RG_MAX_ND] = { 0 };
    i64 total = 1;
    for (i64 d = 0; d < ndim; d++)
        total *= shape[d];

    i64 oi = 0, oo = 0;
    for (i64 i = 0; i < total; i++) {
        out[oo] += in[oi];
        for (i64 d = ndim - 1; d >= 0; d--) {
            c[d]++;
            oi += istr[d];
            oo += ostr[d];
            if (c[d] < shape[d])
                break;
            c[d] = 0;
            oi -= istr[d] * shape[d];
            oo -= ostr[d] * shape[d];
        }
    }
}

/*
 * Strided gather into a contiguous output: out[i] = in[istr·idx]. One
 * kernel covers permute, reshape (contiguous strides), broadcast
 * materialisation (zero strides) and plain copies.
 */
void FN(rg_strided_copy)(i64 ndim, const i64 *oshape, RG_T *out, const RG_T *in, const i64 *istr)
{
    i64 c[RG_MAX_ND] = { 0 };
    i64 total = 1;
    for (i64 d = 0; d < ndim; d++)
        total *= oshape[d];

    i64 oi = 0;
    for (i64 i = 0; i < total; i++) {
        out[i] = in[oi];
        for (i64 d = ndim - 1; d >= 0; d--) {
            c[d]++;
            oi += istr[d];
            if (c[d] < oshape[d])
                break;
            c[d] = 0;
            oi -= istr[d] * oshape[d];
        }
    }
}

/*
 * C = alpha * op(A) op(B) + beta * C, row-major. The no-transpose case is
 * the hot one and gets the cache-friendly i-k-j loop; the transposed cases
 * (the two GEMMs of the backward pass) take the generic path.
 */
void FN(rg_gemm)(int transA, int transB, i64 M, i64 N, i64 K, double alpha,
                 const RG_T *A, i64 lda, const RG_T *B, i64 ldb,
                 double beta, RG_T *C, i64 ldc)
{
    if (!transA && !transB) {
        for (i64 i = 0; i < M; i++) {
            RG_T *crow = C + i * ldc;
            if (beta == 0.0)
                memset(crow, 0, (size_t)N * sizeof(RG_T));
            else if (beta != 1.0)
                for (i64 j = 0; j < N; j++)
                    crow[j] = (RG_T)(beta * crow[j]);
            for (i64 k = 0; k < K; k++) {
                double a = alpha * A[i * lda + k];
                const RG_T *brow = B + k * ldb;
                for (i64 j = 0; j < N; j++)
                    crow[j] += (RG_T)(a * brow[j]);
            }
        }
        return;
    }
    for (i64 i = 0; i < M; i++) {
        for (i64 j = 0; j < N; j++) {
            double acc = 0;
            for (i64 k = 0; k < K; k++) {
                double a = transA ? A[k * lda + i] : A[i * lda + k];
                double b = transB ? B[j * ldb + k] : B[k * ldb + j];
                acc += a * b;
            }
            C[i * ldc + j] = (RG_T)(alpha * acc + beta * C[i * ldc + j]);
        }
    }
}

/* ---- convolution, NCHW, direct loops ------------------------------------ */

void FN(rg_conv2d_fwd)(i64 N, i64 Ci, i64 H, i64 W, i64 Co, i64 KH, i64 KW,
                       i64 sh, i64 sw, i64 ph, i64 pw,
                       const RG_T *x, const RG_T *w, const RG_T *bias, RG_T *y)
{
    i64 OH = (H + 2 * ph - KH) / sh + 1;
    i64 OW = (W + 2 * pw - KW) / sw + 1;
    for (i64 n = 0; n < N; n++)
        for (i64 co = 0; co < Co; co++)
            for (i64 oh = 0; oh < OH; oh++)
                for (i64 ow = 0; ow < OW; ow++) {
                    double acc = bias ? bias[co] : 0.0;
                    for (i64 ci = 0; ci < Ci; ci++) {
                        const RG_T *xp = x + ((n * Ci + ci) * H) * W;
                        const RG_T *wp = w + ((co * Ci + ci) * KH) * KW;
                        for (i64 kh = 0; kh < KH; kh++) {
                            i64 ih = oh * sh - ph + kh;
                            if (ih < 0 || ih >= H)
                                continue;
                            for (i64 kw = 0; kw < KW; kw++) {
                                i64 iw = ow * sw - pw + kw;
                                if (iw < 0 || iw >= W)
                                    continue;
                                acc += xp[ih * W + iw] * wp[kh * KW + kw];
                            }
                        }
                    }
                    y[((n * Co + co) * OH + oh) * OW + ow] = (RG_T)acc;
                }
}

/* dx += dy (*) w.  The caller zeroes dx. */
void FN(rg_conv2d_bwd_x)(i64 N, i64 Ci, i64 H, i64 W, i64 Co, i64 KH, i64 KW,
                         i64 sh, i64 sw, i64 ph, i64 pw,
                         const RG_T *dy, const RG_T *w, RG_T *dx)
{
    i64 OH = (H + 2 * ph - KH) / sh + 1;
    i64 OW = (W + 2 * pw - KW) / sw + 1;
    for (i64 n = 0; n < N; n++)
        for (i64 co = 0; co < Co; co++)
            for (i64 oh = 0; oh < OH; oh++)
                for (i64 ow = 0; ow < OW; ow++) {
                    double g = dy[((n * Co + co) * OH + oh) * OW + ow];
                    for (i64 ci = 0; ci < Ci; ci++) {
                        RG_T *xp = dx + ((n * Ci + ci) * H) * W;
                        const RG_T *wp = w + ((co * Ci + ci) * KH) * KW;
                        for (i64 kh = 0; kh < KH; kh++) {
                            i64 ih = oh * sh - ph + kh;
                            if (ih < 0 || ih >= H)
                                continue;
                            for (i64 kw = 0; kw < KW; kw++) {
                                i64 iw = ow * sw - pw + kw;
                                if (iw < 0 || iw >= W)
                                    continue;
                                xp[ih * W + iw] += (RG_T)(g * wp[kh * KW + kw]);
                            }
                        }
                    }
                }
}

/* dw += x (*) dy, db += dy.  The caller zeroes both. */
void FN(rg_conv2d_bwd_wb)(i64 N, i64 Ci, i64 H, i64 W, i64 Co, i64 KH, i64 KW,
                          i64 sh, i64 sw, i64 ph, i64 pw,
                          const RG_T *x, const RG_T *dy, RG_T *dw, RG_T *db)
{
    i64 OH = (H + 2 * ph - KH) / sh + 1;
    i64 OW = (W + 2 * pw - KW) / sw + 1;
    for (i64 n = 0; n < N; n++)
        for (i64 co = 0; co < Co; co++)
            for (i64 oh = 0; oh < OH; oh++)
                for (i64 ow = 0; ow < OW; ow++) {
                    double g = dy[((n * Co + co) * OH + oh) * OW + ow];
                    db[co] += (RG_T)g;
                    for (i64 ci = 0; ci < Ci; ci++) {
                        const RG_T *xp = x + ((n * Ci + ci) * H) * W;
                        RG_T *wp = dw + ((co * Ci + ci) * KH) * KW;
                        for (i64 kh = 0; kh < KH; kh++) {
                            i64 ih = oh * sh - ph + kh;
                            if (ih < 0 || ih >= H)
                                continue;
                            for (i64 kw = 0; kw < KW; kw++) {
                                i64 iw = ow * sw - pw + kw;
                                if (iw < 0 || iw >= W)
                                    continue;
                                wp[kh * KW + kw] += (RG_T)(g * xp[ih * W + iw]);
                            }
                        }
                    }
                }
}

/* ---- softmax ------------------------------------------------------------ */

void FN(rg_softmax_rows)(i64 N, i64 C, const RG_T *in, RG_T *out)
{
    for (i64 i = 0; i < N; i++) {
        const RG_T *r = in + i * C;
        RG_T *o = out + i * C;
        double m = r[0];
        for (i64 c = 1; c < C; c++)
            if (r[c] > m)
                m = r[c];
        double s = 0;
        for (i64 c = 0; c < C; c++) {
            double e = exp(r[c] - m);
            o[c] = (RG_T)e;
            s += e;
        }
        double inv = 1.0 / s;
        for (i64 c = 0; c < C; c++)
            o[c] = (RG_T)(o[c] * inv);
    }
}

void FN(rg_logsoftmax_rows)(i64 N, i64 C, const RG_T *in, RG_T *out)
{
    for (i64 i = 0; i < N; i++) {
        const RG_T *r = in + i * C;
        RG_T *o = out + i * C;
        double m = r[0];
        for (i64 c = 1; c < C; c++)
            if (r[c] > m)
                m = r[c];
        double s = 0;
        for (i64 c = 0; c < C; c++)
            s += exp(r[c] - m);
        double lse = m + log(s);
        for (i64 c = 0; c < C; c++)
            o[c] = (RG_T)(r[c] - lse);
    }
}

/*
 * Fused softmax + cross entropy, the training-loss hot path. Targets are
 * class indices stored as RG_T; weights, if given, scale each sample (the
 * policy-gradient trainer passes advantages there). Saves the softmax
 * probabilities for the backward kernel. loss = mean_i w_i * nll_i.
 */
void FN(rg_softmax_xent_fwd)(i64 N, i64 C, const RG_T *logits, const RG_T *targets,
                             const RG_T *weights, RG_T *probs, RG_T *loss)
{
    double total = 0;
    for (i64 i = 0; i < N; i++) {
        const RG_T *r = logits + i * C;
        RG_T *p = probs + i * C;
        double m = r[0];
        for (i64 c = 1; c < C; c++)
            if (r[c] > m)
                m = r[c];
        double s = 0;
        for (i64 c = 0; c < C; c++) {
            double e = exp(r[c] - m);
            p[c] = (RG_T)e;
            s += e;
        }
        double inv = 1.0 / s, lse = m + log(s);
        for (i64 c = 0; c < C; c++)
            p[c] = (RG_T)(p[c] * inv);
        i64 t = (i64)(targets[i] + (RG_T)0.5);
        double w = weights ? weights[i] : 1.0;
        total += w * (lse - r[t]);
    }
    *loss = (RG_T)(total / (double)N);
}

void FN(rg_softmax_xent_bwd)(i64 N, i64 C, const RG_T *probs, const RG_T *targets,
                             const RG_T *weights, double scale, RG_T *dlogits)
{
    for (i64 i = 0; i < N; i++) {
        const RG_T *p = probs + i * C;
        RG_T *d = dlogits + i * C;
        i64 t = (i64)(targets[i] + (RG_T)0.5);
        double w = (weights ? weights[i] : 1.0) * scale / (double)N;
        for (i64 c = 0; c < C; c++)
            d[c] = (RG_T)(w * (p[c] - (c == t ? 1.0 : 0.0)));
    }
}

/*
 * Fused scaled-dot-product attention, forward only:
 *
 *     out[b,h,i,:] = softmax(scale * q[b,h,i,:] · k[b,h,:,:]^T) @ v[b,h,:,:]
 *
 * One pass per output row with an online softmax: the L x L score matrix is
 * never materialised, so the working set is one accumulator row instead of
 * L^2 floats. This is the kernel the composed path (two GEMMs and a
 * softmax) is benchmarked against.
 */
void FN(rg_attn_fwd)(i64 B, i64 Hh, i64 L, i64 D, const RG_T *q, const RG_T *k,
                     const RG_T *v, RG_T *out, double scale)
{
    double acc[RG_ATTN_MAXD];
    for (i64 bh = 0; bh < B * Hh; bh++) {
        const RG_T *qb = q + bh * L * D, *kb = k + bh * L * D, *vb = v + bh * L * D;
        RG_T *ob = out + bh * L * D;
        for (i64 i = 0; i < L; i++) {
            const RG_T *qi = qb + i * D;
            double m = -1e300, s = 0;
            memset(acc, 0, (size_t)D * sizeof(double));
            for (i64 j = 0; j < L; j++) {
                const RG_T *kj = kb + j * D, *vj = vb + j * D;
                double dot = 0;
                for (i64 d = 0; d < D; d++)
                    dot += qi[d] * kj[d];
                dot *= scale;
                if (dot <= m) {
                    double w = exp(dot - m);
                    s += w;
                    for (i64 d = 0; d < D; d++)
                        acc[d] += w * vj[d];
                } else {
                    double f = exp(m - dot);
                    s = s * f + 1.0;
                    for (i64 d = 0; d < D; d++)
                        acc[d] = acc[d] * f + vj[d];
                    m = dot;
                }
            }
            double inv = 1.0 / s;
            RG_T *oi = ob + i * D;
            for (i64 d = 0; d < D; d++)
                oi[d] = (RG_T)(acc[d] * inv);
        }
    }
}

/* ---- optimizers ---------------------------------------------------------- */

void FN(rg_sgd_step)(i64 n, RG_T *p, const RG_T *g, RG_T *mom,
                     double lr, double momentum, double wd)
{
    for (i64 i = 0; i < n; i++) {
        double gi = g[i] + wd * p[i];
        if (mom) {
            mom[i] = (RG_T)(momentum * mom[i] + gi);
            gi = mom[i];
        }
        p[i] -= (RG_T)(lr * gi);
    }
}

void FN(rg_adam_step)(i64 n, RG_T *p, const RG_T *g, RG_T *m, RG_T *v,
                      double lr, double b1, double b2, double eps, i64 t, double wd)
{
    double bc1 = 1.0 - pow(b1, (double)t);
    double bc2 = 1.0 - pow(b2, (double)t);
    for (i64 i = 0; i < n; i++) {
        double gi = g[i] + wd * p[i];
        m[i] = (RG_T)(b1 * m[i] + (1.0 - b1) * gi);
        v[i] = (RG_T)(b2 * v[i] + (1.0 - b2) * gi * gi);
        p[i] -= (RG_T)(lr * (m[i] / bc1) / (sqrt(v[i] / bc2) + eps));
    }
}
