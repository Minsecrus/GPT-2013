/*
 * RimeGrad :: CPU kernels.
 *
 * Everything the Python side cannot afford to do itself: elementwise
 * arithmetic with broadcasting, reductions, GEMM, convolution, softmax and
 * its fused cross-entropy, the fused attention kernel, random fills and the
 * optimizer updates.
 *
 * Every kernel exists twice, for float and for double: tensors are float32,
 * but the gradient self-check ("梯度自检") runs the whole framework in
 * float64, where a central difference is actually trustworthy. The two
 * copies come from one template, kernels_impl.inc.
 *
 * Shapes and strides arrive as int64 arrays; strides are in elements, and a
 * stride of zero broadcasts that axis. No kernel allocates memory and no
 * kernel keeps state.
 */
#include <math.h>
#include <string.h>

typedef long long i64;
typedef unsigned long long u64;

#define RG_MAX_ND   8
#define RG_ATTN_MAXD 256

/* binary op codes */
enum { RG_B_ADD, RG_B_SUB, RG_B_MUL, RG_B_DIV, RG_B_MAX, RG_B_POW, RG_B_GT };
/* unary op codes */
enum { RG_U_NEG, RG_U_EXP, RG_U_LOG, RG_U_RELU, RG_U_TANH, RG_U_SQRT };

/* xorshift64*: cheap, decent, and the same sequence on every platform */
static inline u64 rng_next(u64 *s)
{
    u64 x = *s;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    *s = x;
    return x * 2685821657736338717ULL;
}

static inline double rng_u01(u64 *s)
{
    return (double)(rng_next(s) >> 11) * (1.0 / 9007199254740992.0);
}

#define RG_CAT2(a, b) a##b
#define RG_CAT(a, b)  RG_CAT2(a, b)
#define FN(name)      RG_CAT(name, RG_SFX)

#define RG_T   float
#define RG_SFX _f32
#include "kernels_impl.inc"
#undef RG_T
#undef RG_SFX

#define RG_T   double
#define RG_SFX _f64
#include "kernels_impl.inc"
#undef RG_T
#undef RG_SFX

void rg_cast_f32_f64(i64 n, const float *a, double *out)
{
    for (i64 i = 0; i < n; i++)
        out[i] = a[i];
}

void rg_cast_f64_f32(i64 n, const double *a, float *out)
{
    for (i64 i = 0; i < n; i++)
        out[i] = (float)a[i];
}
