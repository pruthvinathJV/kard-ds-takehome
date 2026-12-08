"""Known-answer tests for src/diagnostics.py.

Run from the project root with plain python:
    .venv/bin/python src/test_diagnostics.py
    .venv/bin/python -m src.test_diagnostics
Exits with status 1 if any test fails.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import diagnostics as d  # noqa: E402

TOL = 1e-10


def test_unweighted_smd_hand_computed():
    # exposed [1,2,3]: mean 2, var 1; control [0,0,3]: mean 1, var 3; pooled SD = sqrt(2)
    assert abs(d.smd([1, 2, 3], [0, 0, 3]) - 1 / np.sqrt(2)) < TOL


def test_weighted_var_reduces_to_ddof1():
    x = np.array([1.0, 4.0, 2.0, 8.0])
    assert abs(d.weighted_var(x) - x.var(ddof=1)) < TOL
    assert abs(d.weighted_var(x, np.full(4, 3.0)) - x.var(ddof=1)) < TOL  # scale invariant


def test_weighted_var_matches_numpy_aweights():
    x = np.array([1.0, 4.0, 2.0, 8.0])
    w = np.array([1.0, 2.0, 0.5, 3.0])
    assert abs(d.weighted_var(x, w) - np.cov(x, aweights=w)) < TOL


def test_weighted_control_mean_and_fixed_denominator():
    # control [0, 10] with weights [3, 1]: weighted mean 2.5; exposed mean 5; fixed SD 2 -> SMD 1.25
    assert abs(d.smd([5, 5], [0, 10], w_c=[3, 1], pooled_sd=2.0) - 1.25) < TOL


def test_fixed_denominator_does_not_depend_on_sample():
    full = d.smd([1, 2, 3, 10], [0, 0, 3, 1])
    sd_full = d.unweighted_pooled_sd([1, 2, 3, 10], [0, 0, 3, 1])
    trimmed = d.smd([1, 2, 3], [0, 0, 3, 1], pooled_sd=sd_full)
    assert abs(trimmed - (2.0 - 1.0) / sd_full) < TOL
    assert full != trimmed


def test_att_weights_balance_known_propensity():
    # Two strata with known e: weighting controls by e/(1-e) reproduces the exposed mix exactly.
    x = np.array([0.0] * 10 + [1.0] * 10)
    t = np.array([1] * 2 + [0] * 8 + [1] * 8 + [0] * 2)   # e = 0.2 in x=0, 0.8 in x=1
    e = np.where(x == 1, 0.8, 0.2)
    w = np.where(t == 1, 1.0, e / (1 - e))
    assert abs(d.smd(x[t == 1], x[t == 0], w_c=w[t == 0])) < TOL


def test_atc_weights_balance_known_propensity():
    x = np.array([0.0] * 10 + [1.0] * 10)
    t = np.array([1] * 2 + [0] * 8 + [1] * 8 + [0] * 2)
    e = np.where(x == 1, 0.8, 0.2)
    w = np.where(t == 1, (1 - e) / e, 1.0)
    assert abs(d.smd(x[t == 1], x[t == 0], w_t=w[t == 1])) < TOL


def test_variance_ratio_weighted():
    assert abs(d.variance_ratio([1, 2, 3], [0, 0, 3]) - 1 / 3) < TOL
    xc, wc = np.array([0.0, 10.0, 4.0]), np.array([1.0, 1.0, 2.0])
    assert abs(d.variance_ratio([1, 2, 3], xc, w_c=wc) - 1.0 / np.cov(xc, aweights=wc)) < TOL


def test_weights_are_keyword_only():
    for fn in (d.smd, d.variance_ratio):
        try:
            fn([1, 2], [1, 2], [1, 1])
        except TypeError:
            continue
        raise AssertionError(f"{fn.__name__} accepted positional weights")


def test_bad_weights_rejected():
    for bad in ([1.0, np.nan], [1.0, -1.0], [0.0, 0.0], [1.0, np.inf], [1.0]):
        try:
            d.smd([1.0, 2.0], [1.0, 3.0], w_c=bad)
        except ValueError:
            continue
        raise AssertionError(f"weights {bad} were accepted")


def test_kish_ess_and_max_share():
    assert abs(d.kish_ess(np.ones(10)) - 10) < TOL
    assert abs(d.kish_ess([1, 1, 2]) - 16 / 6) < TOL
    assert abs(d.max_weight_share([1, 1, 2]) - 0.5) < TOL


def test_nb_reference_skew():
    # NB with mean 2.565 and SD 2.076 (Phase 1 daily sessions) has skewness 2s/mu - 1/s
    assert abs(d.nb_ref_skew(2.565, 2.076**2) - (2 * 2.076 / 2.565 - 1 / 2.076)) < TOL
    assert np.isnan(d.nb_ref_skew(2.0, 1.5))   # under-dispersed: no NB


def test_balance_table_uses_fixed_denominators():
    import pandas as pd
    X = pd.DataFrame({"a": [1.0, 2.0, 3.0, 0.0, 0.0, 3.0]})
    t = np.array([1, 1, 1, 0, 0, 0])
    bal = d.balance_table(X, t, pooled_sds=pd.Series({"a": 2.0}))
    assert abs(bal.loc[0, "smd"] - 0.5) < TOL and bal.loc[0, "pooled_sd"] == 2.0


def main() -> int:
    tests = [(name, fn) for name, fn in globals().items() if name.startswith("test_") and callable(fn)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {name}: {exc!r}")
    print(f"{len(tests) - failed}/{len(tests)} tests passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
