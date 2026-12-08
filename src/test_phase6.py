"""Tests for src/run_phase6.py that never access the outcome.

Run from the project root with plain python:
    .venv/bin/python src/test_phase6.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config, data  # noqa: E402
from src import run_phase6 as p6  # noqa: E402


def test_real_mode_raises_while_locked():
    if config.OUTCOME_UNLOCKED:
        print("  skipped: outcome is unlocked")
        return
    for call in (p6.load_real_inputs, lambda: p6.main(["--mode", "real"])):
        try:
            call()
        except data.OutcomeLockedError:
            continue
        raise AssertionError("real mode did not raise OutcomeLockedError")


def test_known_effect_rejected_in_real_mode():
    try:
        p6.parse_args(["--mode", "real", "--known-effect", "2.0"])
    except SystemExit:
        return
    raise AssertionError("--known-effect accepted in real mode")


def test_output_paths_by_mode():
    assert p6.paths_for("real", 0.0) == (config.OUTPUTS / "phase6", config.REPORTS / "phase6_report.md")
    assert p6.paths_for("dryrun", 0.0)[0] == config.OUTPUTS / "phase6_dryrun"
    assert p6.paths_for("dryrun", 2.0)[0] == config.OUTPUTS / "phase6_dryrun_known_effect"


def test_reconciliation_order_and_blocks():
    keys = p6.RECON_ORDER + p6.DID_ORDER + ["aipw_atc"]
    res = {"rows": {k: {"estimate": float(i), "ci_lo": i - 1.0, "ci_hi": i + 1.0, "interval": "x"}
                    for i, k in enumerate(keys)}}
    inp = {"spike_window": (-7, -1), "base_window": (-28, -6)}
    rec = p6.reconciliation(res, inp, None)
    assert list(rec["key"]) == ["naive", "reg_adj_att", "matching", "ipw_att", "aipw_att", "did_spike", "did_baseline"]
    assert set(rec.loc[rec["key"].str.startswith("did"), "block"]) == {"DiD, supporting context"}
    assert not rec["adjusts_for"].str.contains("shrink").any()


def test_materiality_rule():
    assert p6.materiality(0.30, True, 0.974) == "no"
    assert p6.materiality(1.20, True, 0.974) == "yes"
    assert p6.materiality(-1.20, True, 0.974) == "yes"
    assert p6.materiality(1.20, False, 0.974) == "n/a (agree)"


def test_force_diagnostics_rejected_in_real_mode_and_path():
    try:
        p6.parse_args(["--mode", "real", "--force-diagnostics"])
        raise AssertionError("--force-diagnostics accepted in real mode")
    except SystemExit:
        pass
    assert p6.paths_for("dryrun", 0.0, True)[0] == config.OUTPUTS / "phase6_dryrun_forced_diagnostics"


def test_investigation_diagnostics_identities():
    from src import estimators
    from src.test_estimators import COLS, SPEC, make_data
    f, t, y = make_data(n=3000, seed=21)
    d = estimators.fit_design(f, t, SPEC)
    diag = p6.investigation_diagnostics(f, t, y, SPEC, COLS, d, squared_terms=("x1", "x2"))
    assert len(diag["bins"]) == p6.N_PS_BINS + 1 and diag["capped"]["n_controls_capped"].iloc[0] > 0
    full = p6.investigation_diagnostics(f, t, y, SPEC, COLS, d, cap_pct=1.0, squared_terms=("x1", "x2"))
    assert np.allclose(full["capped"]["capped"], full["capped"]["uncapped"], rtol=0, atol=1e-12)
    ra = estimators.reg_adj_att(f, t, y, COLS, keep=d["keep_att"])
    avg = diag["bins"].iloc[-1]
    assert abs(avg["reg_adj"] - ra) < 1e-10
    assert np.isfinite(diag["squared"]["with_squared_terms"]).all()
    assert abs(diag["squared"].iloc[0]["with_squared_terms"] - 2.0) < 0.3    # synthetic tau = 2.0 still recovered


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
