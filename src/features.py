"""Phase 3 feature builder (plan Section 9). Uses days -28 to -1 only.

Every activity feature is registered with a window and a reason, and is computed from
the slice of the users x relative-day matrix restricted to that window, so a feature
cannot see any day outside its registered window. Two assertions enforce the leakage
firewall: every registered window ends at or before day -1, and the input's maximum
relative day is at most -1.

Tenure is excluded: Phase 1 declared signup_date unreliable (ratio 0.925 >= 0.50).
The pre-signup indicator is kept only for the Phase 7 sensitivity run.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from src import config

N_BASELINE_DAYS = config.BASELINE[1] - config.BASELINE[0] + 1
N_SPIKE_DAYS = config.SPIKE[1] - config.SPIKE[0] + 1
CATEGORICAL = ["country", "device_type"]


def window_cols(window: tuple[int, int]) -> list[int]:
    """Inclusive relative days of a window; asserts the window ends before day 0."""
    assert window[1] <= -1, f"feature window {window} reaches day 0 or later"
    assert window[0] >= config.PRE[0], f"feature window {window} starts before the pre-period"
    return list(range(window[0], window[1] + 1))


def lag_name(day: int) -> str:
    return f"lag_m{abs(day)}"


# ---------------------------------------------------------------------------
# Activity feature computations (each receives only its window's columns)
# ---------------------------------------------------------------------------
def _sum(m: pd.DataFrame) -> pd.Series:
    return m.sum(axis=1)


def _split(m: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Baseline mean and spike mean per day from a days -28..-1 slice."""
    base = m[window_cols(config.BASELINE)].sum(axis=1) / N_BASELINE_DAYS
    spike = m[window_cols(config.SPIKE)].sum(axis=1) / N_SPIKE_DAYS
    return base, spike


def _spike_diff(m: pd.DataFrame) -> pd.Series:
    base, spike = _split(m)
    return spike - base


def _spike_ratio(m: pd.DataFrame) -> pd.Series:
    base, spike = _split(m)
    return (spike + config.SPIKE_RATIO_OFFSET) / (base + config.SPIKE_RATIO_OFFSET)


def _days_since_active(m: pd.DataFrame) -> pd.Series:
    """Days before day 0 of the last day with sessions > 0 (day -1 -> 1), capped; never active -> cap."""
    active = m.gt(0)
    last = active.apply(lambda r: r[r].index.max() if r.any() else np.nan, axis=1)
    return (-last).fillna(config.DAYS_SINCE_ACTIVE_CAP).clip(upper=config.DAYS_SINCE_ACTIVE_CAP)


def _active_days(m: pd.DataFrame) -> pd.Series:
    return m.gt(0).sum(axis=1)


def _sd(m: pd.DataFrame) -> pd.Series:
    return m.std(axis=1, ddof=1)


def _max(m: pd.DataFrame) -> pd.Series:
    return m.max(axis=1)


def _slope(m: pd.DataFrame) -> pd.Series:
    """OLS slope of daily sessions on relative day, sessions per day."""
    t = np.asarray(m.columns, dtype=float)
    tc = t - t.mean()
    y = m.to_numpy(dtype=float)
    return pd.Series((y - y.mean(axis=1, keepdims=True)) @ tc / np.sum(tc**2), index=m.index)


@dataclass(frozen=True)
class Feature:
    name: str
    family: str
    window: tuple[int, int] | None      # None: not derived from activity
    reason: str
    compute: Callable[[pd.DataFrame], pd.Series] | None = None
    model_candidate: bool = True        # eligible for the propensity model (before the rank check)
    in_balance: bool = True
    source: str = "activity_pre"
    note: str = ""


def registry() -> list[Feature]:
    """All features in priority order for the rank check (granular first, aggregates last)."""
    lags = [
        Feature(lag_name(d), "spike", (d, d),
                "Daily sessions on this day; separate lags let the model learn the spike's shape without "
                "depending on one window choice.", _sum,
                note=("Identical to sessions on day -1; kept once under this name." if d == -1 else ""))
        for d in config.DAILY_LAGS
    ]
    core = [
        Feature("baseline", "level", config.BASELINE,
                "Normal engagement level before the spike; the main confounder.", _sum),
        Feature("active_days_7", "consistency", config.PRE7,
                "Days with any session in the last week; separates steady from bursty recent use.", _active_days),
        Feature("active_days_28", "consistency", config.PRE,
                "Days with any session in four weeks; steady vs bursty users with the same total.", _active_days),
        Feature("days_since_active", "recency", config.PRE,
                f"Very recent activity drives targeting and near-term use; capped at {config.DAYS_SINCE_ACTIVE_CAP}.",
                _days_since_active),
        Feature("sd_daily", "consistency", config.PRE,
                "Volatility of daily sessions; bursty users regress differently.", _sd),
        Feature("max_daily_sessions", "consistency", config.PRE,
                "Peak day; captures extreme bursts not visible in totals. Held-out balance check in Phase 4.", _max),
        Feature("trend_slope", "trend", config.TREND,
                "Rising or fading users, measured before the spike so trend and spike do not overlap.", _slope),
        Feature("spike_ratio", "spike", config.PRE,
                f"Relative spike, (spike5/{N_SPIKE_DAYS} + {config.SPIKE_RATIO_OFFSET:g}) / (baseline_mean + "
                f"{config.SPIKE_RATIO_OFFSET:g}); targeting favored spikes.", _spike_ratio),
        Feature("prior_engagement_score", "given", None,
                "Provided covariate; assumed computed before exposure (Locked Decision 4; timing checked in Phase 3, "
                "H3).", source="users"),
        Feature("country", "given", None, "Provided covariate; affects delivery and baseline use.", source="users"),
        Feature("device_type", "given", None, "Provided covariate; affects delivery and baseline use.",
                source="users"),
    ]
    aggregates = [
        Feature("spike5", "spike", config.SPIKE, "Total sessions in the spike window, days -5 to -1.", _sum),
        Feature("pre7", "level", config.PRE7, "Total sessions in the last week (readme feature).", _sum),
        Feature("pre28", "level", config.PRE, "Total sessions in four weeks (readme feature).", _sum),
        Feature("spike_diff", "spike", config.PRE,
                f"Absolute spike, spike5/{N_SPIKE_DAYS} minus baseline_mean.", _spike_diff),
    ]
    other = [
        Feature("index_week", "calendar", None,
                "Index week (0 = Feb 1 to 7, 1 = Feb 8 to 14); absorbs global time trends. Outcome model always; "
                "propensity model only if Phase 2 Gate A found the date distributions differ.",
                model_candidate=False, source="exposure_date (index date, not activity)"),
        Feature("affected_presignup", "sensitivity flag", config.PRE,
                "User has at least one pre-signup day in days -28 to -1. Used only to define the Phase 7 sensitivity "
                "sample; not a model feature (signup_date unreliable).",
                model_candidate=False, in_balance=False, source="activity_pre dates + signup_date"),
    ]
    return lags + core + aggregates + other


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def daily_matrix(pre: pd.DataFrame) -> pd.DataFrame:
    """Users x relative day matrix of sessions, days -28 to -1."""
    assert pre["rel_day"].max() <= -1, "outcome lock: input contains day 0 or later"
    mat = pre.pivot(index="user_id", columns="rel_day", values="sessions")
    assert mat.notna().all().all() and list(mat.columns) == window_cols(config.PRE)
    return mat


def build_features(pre: pd.DataFrame, users: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    """One row per user: user_id, exposed, every registered feature."""
    assert pre["rel_day"].max() <= -1, "outcome lock: input contains day 0 or later"
    mat = daily_matrix(pre)
    reg = registry()
    for f in reg:
        if f.window is not None:
            window_cols(f.window)   # asserts window end <= -1
    out = pd.DataFrame(index=mat.index)
    for f in reg:
        if f.compute is not None:
            out[f.name] = f.compute(mat[window_cols(f.window)]).astype(float)
    out = out.reset_index()

    u = users[["user_id", "signup_date", "prior_engagement_score", "country", "device_type"]]
    e = exposure[["user_id", "exposed", "exposure_date"]]
    n = len(out)
    out = out.merge(u, on="user_id", how="inner", validate="one_to_one")
    out = out.merge(e, on="user_id", how="inner", validate="one_to_one")
    assert len(out) == n == len(users) == len(exposure), "row count changed in feature joins"

    start = pd.Timestamp(config.CAMPAIGN_START)
    out["index_week"] = ((out["exposure_date"] - start).dt.days >= 7).astype(int)
    presignup = pre.merge(u[["user_id", "signup_date"]], on="user_id", validate="many_to_one")
    affected = presignup.loc[presignup["date"] < presignup["signup_date"], "user_id"].unique()
    out["affected_presignup"] = out["user_id"].isin(affected).astype(int)

    # exact identities from plan Section 9
    assert np.allclose(out["pre28"], out["baseline"] + out["spike5"])
    assert np.allclose(out["spike5"], out[[lag_name(d) for d in window_cols(config.SPIKE)]].sum(axis=1))
    assert np.allclose(out["pre7"], out[[lag_name(d) for d in config.DAILY_LAGS]].sum(axis=1))
    cols = ["user_id", "exposed"] + [f.name for f in reg]
    return out[cols]


# ---------------------------------------------------------------------------
# Linear dependencies (rank check)
# ---------------------------------------------------------------------------
def linear_dependencies(df: pd.DataFrame, order: list[str]) -> tuple[list[str], pd.DataFrame]:
    """Add columns in priority order; a column that does not raise the rank (with intercept) is dependent.

    Returns the kept columns and, for each dependent column, the exact combination of
    kept columns that reproduces it (least squares) and the maximum absolute residual.
    """
    n = len(df)
    kept: list[str] = []
    base = np.ones((n, 1))
    rank = 1
    rows = []
    for c in order:
        x = df[c].to_numpy(dtype=float)
        cand = np.column_stack([base, x])
        r = np.linalg.matrix_rank(cand)
        if r > rank:
            kept.append(c)
            base, rank = cand, r
            continue
        coef, *_ = np.linalg.lstsq(base, x, rcond=None)
        resid = np.abs(x - base @ coef).max()
        terms = [(name, b) for name, b in zip(["intercept"] + kept, coef) if abs(b) > 1e-8]
        expr = " + ".join(f"{b:.6g} * {name}" if not np.isclose(b, 1) else name for name, b in terms)
        rows.append({"feature": c, "combination_of_kept_columns": expr, "max_abs_residual": float(resid),
                     "rank_before": rank, "rank_with_feature": int(r)})
    return kept, pd.DataFrame(rows)


def model_matrix_for_rank(feat: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """Candidates in the given order; categoricals expand in place to one-hot with the first level dropped."""
    parts = []
    for c in names:
        if c in CATEGORICAL:
            parts.append(pd.get_dummies(feat[c], prefix=c, prefix_sep="=", drop_first=True, dtype=float))
        else:
            parts.append(feat[[c]].astype(float))
    return pd.concat(parts, axis=1)


def balance_numeric() -> list[str]:
    """Numeric features that enter balance checks (excludes categoricals and the sensitivity flag)."""
    return [f.name for f in registry() if f.in_balance and f.name not in CATEGORICAL]
