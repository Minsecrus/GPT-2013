"""RimeGrad :: the gradient self-check.

Chapter 24's "梯度自检": every analytic gradient the tape produces is
compared against a central finite difference. The check runs the whole
framework in float64 - in float32 the difference quotient itself drowns in
rounding noise long before a real bug would.
"""

from .tensor import Tensor, no_grad, randn, sum_


def gradcheck(fn, inputs, eps=1e-5, rtol=1e-4, atol=1e-6, verbose=False):
    """Check d(fn)/d(input) for every float64 input that wants gradients.

    fn gets *inputs and returns one tensor. The output is projected onto a
    fixed random cotangent, so one scalar checks every output element.
    """
    for t in inputs:
        if t.requires_grad and t.dtype != "f64":
            raise TypeError("gradcheck wants float64 inputs (use rg.randn(..., dtype='f64'))")

    out = fn(*inputs)
    with no_grad():
        cot = randn(*out.shape, dtype=out.dtype, _seed_override=0xC07A4E57)
    loss = sum_(out * cot)

    for t in inputs:
        t.grad = None
    loss.backward()

    def eval_loss():
        with no_grad():
            return sum_(fn(*inputs) * cot).item()

    worst = 0.0
    for idx, t in enumerate(inputs):
        if not t.requires_grad:
            continue
        if t.grad is None:
            raise AssertionError("input %d got no gradient at all" % idx)
        for i in range(t.numel):
            saved = t._buf[i]
            t._buf[i] = saved + eps
            up = eval_loss()
            t._buf[i] = saved - eps
            dn = eval_loss()
            t._buf[i] = saved
            num = (up - dn) / (2 * eps)
            ana = t.grad._buf[i]
            err = abs(num - ana)
            tol = atol + rtol * max(abs(num), abs(ana))
            worst = max(worst, err - tol)
            if err > tol:
                raise AssertionError(
                    "input %d element %d: analytic %.8g vs numerical %.8g (err %.3g > tol %.3g)"
                    % (idx, i, ana, num, err, tol))
    if verbose:
        print("gradcheck ok (worst margin %.3g)" % worst)
    return True
