"""Shared bits for the test suite. numpy is the oracle here and only here:
the library itself never touches it."""

import numpy as np

import rimegrad as rg


def t2n(t):
    return np.array(t.tolist(), dtype=np.float64).reshape(t.shape)


def n2t(a, dtype="f32", requires_grad=False):
    return rg.tensor(np.asarray(a).tolist(), dtype=dtype, requires_grad=requires_grad)


def max_diff(t, ref):
    return float(np.abs(t2n(t) - np.asarray(ref, dtype=np.float64)).max())
