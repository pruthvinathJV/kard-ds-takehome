"""Tests for src/robustness.py (Phase 7 and 8 helpers) on synthetic data.

Run from the project root with plain python:
    .venv/bin/python src/test_phase7_8.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from statsmodels.stats.multitest import multipletests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import estimators  # noqa: E402
from src import robustness as R  # noqa: E402
from src.test_estimators import COLS, SPEC, TAU, make_data  # noqa: E402


def test_perm_pvalue_formula():
    perm = np.array([-3.0, -1.0, 0.5, 2.0, 4.0])
    # observed 2.0: abs values >= 2 are -3, 2, 4 -> (1 + 3) / (1 + 5)
    assert abs(R.perm_pvalue(perm, 2.0) - 4 / 6) < 1e-12
    assert abs(R.perm_pvalue(perm, -2.0) - 4 / 6) < 1e-12          # two-sided
    assert abs(R.perm_pvalue(perm, 10.0) - 1 / 6) < 1e-12          # smallest possible value


def test_holm_matches_statsmodels():
    for p in ([0.0048, 0.0250, 0.5010], [0.01, 0.04, 0.03], [0.2, 0.001, 0.049], [0.05, 0.05, 0.05]):
        adj, rej = R.holm(p, 0.05)
        ref_rej, ref_adj, _, _ = multipletests(p, alpha=0.05, method="holm")
        assert np.allclose(adj, ref_adj) and (rej == ref_rej).all(), (p, adj, ref_adj)


def test_aipw_core_equals_phase6_estimator():
    f, t, y = make_data(n=2500, seed=31)
    d = estimators.fit_design(f, t, SPEC)
    core = R.aipw_att_core(estimators.outcome_matrix(f, COLS), y, t, d["e"], d["keep_att"])
    assert core == estimators.aipw_att(f, t, y, SPEC, COLS, design=d)


def test_poisson_outcome_model_recovers_tau_on_counts():
    rng = np.random.default_rng(5)
    f, t, _ = make_data(n=4000, seed=32)
    mu0 = np.exp(1.0 + 0.4 * f["x1"] + 0.3 * f["x2"])
    y = rng.poisson(mu0) + TAU * t
    d = estimators.fit_design(f, t, SPEC)
    est = R.aipw_att_core(estimators.outcome_matrix(f, COLS), y.astype(float), t, d["e"], d["keep_att"], "poisson")
    assert abs(est - TAU) < 0.3, est


def test_ato_constant_effect():
    f, t, y = make_data(n=4000, seed=33)
    d = estimators.fit_design(f, t, SPEC)
    # with a correct propensity, overlap weights balance x exactly in expectation and recover a constant effect
    assert abs(R.ato_estimate(y, t, d["e"]) - TAU) < 0.25


def test_segment_overall_equals_att_and_bootstrap_reproducible():
    f, t, y = make_data(n=2000, seed=34)
    masks = {"all": np.ones(len(t), bool), "hi": f["x1"].to_numpy() > 0, "lo": f["x1"].to_numpy() <= 0}
    pt = R.segment_estimates(None, f, t, y, SPEC, COLS, masks)
    assert abs(pt["all"] - estimators.aipw_att(f, t, y, SPEC, COLS)) < 1e-12
    b1, _ = R.bootstrap_generic(R.segment_estimates, t, n_boot=8, seed=2, n_jobs=1, feat=f, t=t, y=y, spec=SPEC,
                                cols=COLS, masks=masks)
    b2, _ = R.bootstrap_generic(R.segment_estimates, t, n_boot=8, seed=2, n_jobs=2, feat=f, t=t, y=y, spec=SPEC,
                                cols=COLS, masks=masks)
    assert b1.equals(b2) and (b1["failed"] == 0).all()


def test_symmetric_trim_mask_restricts_both_groups():
    f, t, y = make_data(n=3000, seed=35)
    d = estimators.fit_design(f, t, SPEC)
    X = estimators.outcome_matrix(f, COLS)
    keep = (d["e"] >= 0.1) & (d["e"] <= 0.9)
    assert ((t == 0) & ~keep).any() and ((t == 1) & ~keep).any()
    assert abs(R.aipw_att_core(X, y, t, d["e"], keep) - TAU) < 0.3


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
