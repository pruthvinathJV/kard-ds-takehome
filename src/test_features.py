"""Leakage-firewall tests for src/features.py (ValueError checks that survive python -O).

Run from the project root with plain python (also under -O):
    .venv/bin/python src/test_features.py
    .venv/bin/python -O src/test_features.py
Synthetic data only.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config  # noqa: E402
from src import features as F  # noqa: E402


def _raises(fn, *args, **kwargs) -> bool:
    try:
        fn(*args, **kwargs)
    except ValueError:
        return True
    return False


def synthetic(n_users: int = 30, extra_day0: bool = False):
    rng = np.random.default_rng(0)
    rows = []
    for u in range(n_users):
        idx = pd.Timestamp(config.CAMPAIGN_START) + pd.Timedelta(days=int(rng.integers(0, 14)))
        days = list(range(config.PRE[0], config.PRE[1] + 1)) + ([0] if extra_day0 else [])
        for d in days:
            rows.append({"user_id": u, "date": idx + pd.Timedelta(days=d), "sessions": int(rng.poisson(2) + 1),
                         "rel_day": d})
    pre = pd.DataFrame(rows)
    users = pd.DataFrame({"user_id": range(n_users), "signup_date": pd.Timestamp("2025-10-01"),
                          "prior_engagement_score": rng.uniform(0, 100, n_users),
                          "country": rng.choice(["US", "UK"], n_users), "device_type": rng.choice(["iOS", "Web"], n_users)})
    first = pre.groupby("user_id")["date"].min()
    exposure = pd.DataFrame({"user_id": range(n_users), "exposed": rng.integers(0, 2, n_users),
                             "exposure_date": (first + pd.Timedelta(days=-config.PRE[0])).to_numpy()})
    return pre, users, exposure


def test_window_ending_at_day0_raises():
    assert _raises(F.window_cols, (-3, 0))
    assert _raises(F.window_cols, (-7, 2))


def test_placebo_window_past_cutoff_raises():
    cut = F.cutoff(F.PLACEBO_SHIFT)
    assert cut == config.PLACEBO_FEATURES[1]
    assert _raises(F.window_cols, (-20, -14), cut)
    assert F.window_cols((-21, -15), cut) == list(range(-21, -14))


def test_day0_input_row_raises():
    pre, users, exposure = synthetic(extra_day0=True)
    assert _raises(F.build_features, pre, users, exposure)


def test_placebo_registry_windows_end_by_cutoff():
    cut = F.cutoff(F.PLACEBO_SHIFT)
    for f in F.registry(F.PLACEBO_SHIFT):
        if f.window is not None:
            assert f.window[1] <= cut, (f.name, f.window)


def test_placebo_features_ignore_days_after_cutoff():
    pre, users, exposure = synthetic()
    a = F.build_features(pre, users, exposure, shift=F.PLACEBO_SHIFT)
    pre2 = pre.copy()
    pre2.loc[pre2["rel_day"] > F.cutoff(F.PLACEBO_SHIFT), "sessions"] += 50   # change only days -14..-1
    b = F.build_features(pre2, users, exposure, shift=F.PLACEBO_SHIFT)
    num = [c for c in a.columns if c not in ("country", "device_type")]
    assert np.allclose(a[num].to_numpy(float), b[num].to_numpy(float))


def test_placebo_days_since_active_anchor():
    pre, users, exposure = synthetic()
    pf = F.build_features(pre, users, exposure, shift=F.PLACEBO_SHIFT)
    assert pf["days_since_active"].min() >= 1 and pf["days_since_active"].max() <= 14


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
