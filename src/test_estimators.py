"""Known-effect tests for src/estimators.py on synthetic data.

Run from the project root with plain python:
    .venv/bin/python src/test_estimators.py
Exits with status 1 if any test fails. Synthetic data only; no project data is read.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import estimators as est  # noqa: E402

TAU = 2.0
SPEC = {"name": "test", "kind": "logit", "numeric": ["x1", "x2"], "categorical": [], "spline_df": 4,
        "interactions": [], "extra_linear": []}
COLS = ["x1", "x2"]


def make_data(n: int = 4000, seed: int = 1, tau: float = TAU) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Confounded design: x1 and x2 raise both exposure and the outcome; constant effect tau."""
    rng = np.random.default_rng(seed)
    x1, x2 = rng.normal(size=n), rng.normal(size=n)
    e = 1 / (1 + np.exp(-(-0.2 + 1.0 * x1 + 0.8 * x2)))
    t = (rng.uniform(size=n) < e).astype(int)
    y0 = 5 + 3 * x1 + 2 * x2 + rng.normal(size=n)
    y = y0 + tau * t
    return pd.DataFrame({"x1": x1, "x2": x2}), t, y


def make_nonlinear(n: int = 6000, seed: int = 2) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """Outcome nonlinear in x2 (a linear outcome model on x1, x2 is misspecified); propensity linear."""
    rng = np.random.default_rng(seed)
    x1, x2 = rng.normal(size=n), rng.normal(size=n)
    e = 1 / (1 + np.exp(-(0.8 * x1 + 0.8 * x2)))
    t = (rng.uniform(size=n) < e).astype(int)
    y = 1 + 2 * x1 + 2.5 * np.exp(x2) + rng.normal(size=n) + TAU * t
    return pd.DataFrame({"x1": x1, "x2": x2}), t, y


def test_naive_is_biased():
    f, t, y = make_data()
    assert abs(est.naive(t, y) - TAU) > 1.0, est.naive(t, y)


def test_estimators_recover_tau():
    f, t, y = make_data()
    r = est.estimate_all(f, t, y, SPEC, COLS)
    for k in ("ipw_att", "reg_adj_att", "aipw_att", "aipw_atc"):
        assert abs(r[k] - TAU) < 0.25, (k, r[k])
    assert abs(r["matching"]["estimate"] - TAU) < 0.3, r["matching"]


def test_aipw_robust_to_wrong_outcome_model():
    f, t, y = make_nonlinear()
    aipw = est.aipw_att(f, t, y, SPEC, COLS)          # outcome model linear (wrong), propensity right
    ra = est.reg_adj_att(f, t, y, COLS)
    assert abs(aipw - TAU) < 0.3, aipw
    assert abs(ra - TAU) > abs(aipw - TAU), (ra, aipw)


def test_aipw_robust_to_wrong_propensity():
    f, t, y = make_data()
    wrong = dict(SPEC, numeric=["x1"])                 # propensity omits x2 (wrong), outcome model right
    aipw = est.aipw_att(f, t, y, wrong, COLS)
    ipw = est.ipw_att(f, t, y, wrong)
    assert abs(aipw - TAU) < 0.25, aipw
    assert abs(ipw - TAU) > 0.5, ipw


def test_known_effect_shift_is_exact():
    f, t, y = make_data()
    base = est.estimate_all(f, t, y, SPEC, COLS, y_pre_spike=y * 0, y_pre_base=y * 0)
    shifted = est.estimate_all(f, t, y + 1.5 * t, SPEC, COLS, y_pre_spike=y * 0, y_pre_base=y * 0)
    for k in ("ipw_att", "reg_adj_att", "aipw_att", "aipw_atc"):
        assert abs(shifted[k] - base[k] - 1.5) < 1e-9, k
    for k in ("matching", "did_spike", "did_baseline"):
        assert abs(shifted[k]["estimate"] - base[k]["estimate"] - 1.5) < 1e-9, k


def test_did_parallel_trends():
    rng = np.random.default_rng(3)
    n = 4000
    a = rng.normal(size=n)
    t = (rng.uniform(size=n) < 1 / (1 + np.exp(-2 * a))).astype(int)
    y_pre = 10 + 4 * a + rng.normal(size=n)
    y = 11 + 4 * a + TAU * t + rng.normal(size=n)
    r = est.did(t, y, y_pre)
    assert abs(r["estimate"] - TAU) < 4 * r["se"] and abs(r["estimate"] - TAU) < 0.2, r
    assert abs(est.naive(t, y) - TAU) > 2.0


def test_did_population_mask():
    rng = np.random.default_rng(4)
    t = np.r_[np.ones(50, int), np.zeros(50, int)]
    y, y_pre = rng.normal(size=100), rng.normal(size=100)
    keep = np.ones(100, bool)
    keep[:5] = False                                  # drop 5 exposed users
    r = est.did(t, y, y_pre, keep=keep)
    dy = y - y_pre
    assert abs(r["estimate"] - (dy[5:50].mean() - dy[50:].mean())) < 1e-12


def test_bootstrap_records_derived_quantities():
    f, t, y = make_data(n=1200, seed=9)
    ypre = y * 0.5
    b, _ = est.bootstrap(f, t, y, SPEC, COLS, n_boot=10, seed=3, n_jobs=1, y_pre_spike=ypre, y_pre_base=ypre)
    assert np.allclose(b["cf_mean_att"], b["mean_y_exposed_kept"] - b["aipw_att"])
    assert np.allclose(b["rel_lift"], b["aipw_att"] / b["cf_mean_att"])
    assert np.allclose(b["diff_aipw_ipw"], b["aipw_att"] - b["ipw_att"])
    assert np.allclose(b["diff_aipw_ra"], b["aipw_att"] - b["reg_adj_att"])
    assert b["did_spike"].notna().all() and (b["failed"] == 0).all()


def test_caliper_counts_unmatched():
    f, t, y = make_data()
    r = est.match_att(f, t, y, SPEC, caliper_sd=1e-6)
    assert r["n_unmatched_caliper"] > 0.5 * r["n_eligible"], r
    assert r["n_matched"] + r["n_unmatched_caliper"] == r["n_eligible"]


def test_abadie_imbens_se_calibrated():
    ests, ses = [], []
    for s in range(100):
        f, t, y = make_data(n=1500, seed=100 + s)
        r = est.match_att(f, t, y, SPEC)
        ests.append(r["estimate"])
        ses.append(r["se"])
    ratio = np.mean(ses) / np.std(ests, ddof=1)
    assert 0.7 < ratio < 1.5, ratio


def test_bootstrap_reproducible_and_covers():
    f, t, y = make_data(n=1500, seed=7)
    b1, _ = est.bootstrap(f, t, y, SPEC, COLS, n_boot=40, seed=11, n_jobs=1)
    b2, _ = est.bootstrap(f, t, y, SPEC, COLS, n_boot=40, seed=11, n_jobs=2)
    assert b1.equals(b2)
    assert b1["failed"].sum() == 0
    lo, hi = est.percentile_ci(b1["aipw_att"])
    assert lo < TAU < hi, (lo, hi)


def test_bad_inputs_rejected():
    f, t, y = make_data(n=200)
    for bad in [(t[:-1], y), (t * 2, y), (t, np.r_[y[:-1], np.nan])]:
        try:
            est.ipw_att(f, bad[0], bad[1], SPEC)
        except ValueError:
            continue
        raise AssertionError("bad input accepted")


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
