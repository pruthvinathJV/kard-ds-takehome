"""Reusable balance and distribution diagnostics.

SMD definition (plan Section 3 and Change Log 2026-12-08):
    SMD = (weighted exposed mean - weighted control mean) / pooled SD
    pooled SD = sqrt((var_exposed + var_unexposed) / 2), computed on UNWEIGHTED data.

Weights are optional everywhere. With no weights the functions reduce to the
ordinary unweighted statistics. Later phases pass ATT weights (controls weighted,
exposed weight 1) or ATC weights (exposed weighted, controls weight 1).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


# ---------------------------------------------------------------------------
# Weighted moments
# ---------------------------------------------------------------------------
def _as_weights(x: np.ndarray, w: np.ndarray | None) -> np.ndarray:
    """Return a float weight vector aligned with x (all ones if w is None)."""
    if w is None:
        return np.ones_like(x, dtype=float)
    w = np.asarray(w, dtype=float)
    if w.shape != x.shape:
        raise ValueError(f"weights shape {w.shape} does not match data shape {x.shape}")
    if np.any(w < 0):
        raise ValueError("weights must be non-negative")
    return w


def weighted_mean(x, w=None) -> float:
    """Weighted mean; equals the plain mean when w is None."""
    x = np.asarray(x, dtype=float)
    w = _as_weights(x, w)
    return float(np.sum(w * x) / np.sum(w))


def weighted_var(x, w=None) -> float:
    """Weighted variance with the reliability-weight correction.

    Denominator is sum(w) - sum(w^2) / sum(w), so with unit weights this equals
    the sample variance with ddof=1.
    """
    x = np.asarray(x, dtype=float)
    w = _as_weights(x, w)
    m = np.sum(w * x) / np.sum(w)
    denom = np.sum(w) - np.sum(w**2) / np.sum(w)
    if denom <= 0:
        return float("nan")
    return float(np.sum(w * (x - m) ** 2) / denom)


# ---------------------------------------------------------------------------
# Balance statistics
# ---------------------------------------------------------------------------
def smd(x_t, x_c, w_c=None, w_t=None) -> float:
    """Standardized mean difference, exposed minus control.

    Means may be weighted (w_c for controls, w_t for exposed). The pooled SD is
    always computed from the unweighted variances, so the denominator does not
    move when weights change and SMDs before and after weighting are comparable.
    Returns 0.0 when both the mean difference and the pooled SD are zero, and NaN
    when only the pooled SD is zero.
    """
    x_t = np.asarray(x_t, dtype=float)
    x_c = np.asarray(x_c, dtype=float)
    diff = weighted_mean(x_t, w_t) - weighted_mean(x_c, w_c)
    pooled_sd = np.sqrt((weighted_var(x_t) + weighted_var(x_c)) / 2.0)
    if pooled_sd == 0:
        return 0.0 if diff == 0 else float("nan")
    return float(diff / pooled_sd)


def variance_ratio(x_t, x_c, w_t=None, w_c=None) -> float:
    """Ratio of (optionally weighted) variances, exposed over control."""
    var_t = weighted_var(np.asarray(x_t, dtype=float), w_t)
    var_c = weighted_var(np.asarray(x_c, dtype=float), w_c)
    if var_c == 0:
        return float("nan")
    return float(var_t / var_c)


def one_hot(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Indicator columns for every level of each categorical column (no level dropped).

    Column names are '<column>=<level>'. Keeping all levels is correct for balance
    checks; a reference level is dropped only when building a model matrix.
    """
    parts = []
    for col in columns:
        dummies = pd.get_dummies(df[col], prefix=col, prefix_sep="=", dtype=float)
        parts.append(dummies)
    return pd.concat(parts, axis=1)


def covariate_frame(df: pd.DataFrame, numeric: list[str], categorical: list[str]) -> pd.DataFrame:
    """Numeric columns plus one-hot categoricals, as one float DataFrame."""
    num = df[numeric].astype(float)
    cat = one_hot(df, categorical) if categorical else pd.DataFrame(index=df.index)
    return pd.concat([num, cat], axis=1)


def balance_table(
    X: pd.DataFrame,
    treat,
    weights=None,
    smd_flag: float | None = None,
) -> pd.DataFrame:
    """Balance table for every column of X.

    Parameters
    ----------
    X : covariates (numeric, categoricals already one-hot), one row per user.
    treat : 0/1 array aligned with X (1 = exposed).
    weights : optional full-length weights. Exposed rows weight the exposed mean,
        control rows weight the control mean. None gives the unadjusted table.
    smd_flag : optional |SMD| threshold; adds a boolean 'flag' column.

    Returns one row per covariate with group means, unweighted SDs, pooled SD,
    SMD, |SMD|, and the (weighted) variance ratio.
    """
    treat = np.asarray(treat).astype(int)
    if set(np.unique(treat)) - {0, 1}:
        raise ValueError("treat must be 0/1")
    w = np.ones(len(treat)) if weights is None else np.asarray(weights, dtype=float)
    is_t, is_c = treat == 1, treat == 0
    rows = []
    for col in X.columns:
        x = X[col].to_numpy(dtype=float)
        x_t, x_c = x[is_t], x[is_c]
        w_t, w_c = w[is_t], w[is_c]
        sd_t, sd_c = np.sqrt(weighted_var(x_t)), np.sqrt(weighted_var(x_c))
        rows.append(
            {
                "variable": col,
                "mean_exposed": weighted_mean(x_t, w_t),
                "mean_unexposed": weighted_mean(x_c, w_c),
                "sd_exposed": sd_t,
                "sd_unexposed": sd_c,
                "pooled_sd": np.sqrt((sd_t**2 + sd_c**2) / 2.0),
                "smd": smd(x_t, x_c, w_c=w_c, w_t=w_t),
                "variance_ratio": variance_ratio(x_t, x_c, w_t=w_t, w_c=w_c),
            }
        )
    out = pd.DataFrame(rows)
    out["abs_smd"] = out["smd"].abs()
    if smd_flag is not None:
        out["flag"] = out["abs_smd"] >= smd_flag
    return out


# ---------------------------------------------------------------------------
# Distribution summaries
# ---------------------------------------------------------------------------
def distribution_summary(x, winsor_pct: float | None = None) -> dict:
    """Mean, SD, skewness, 99th percentile, max, and tail diagnostics for a count variable.

    Tail diagnostics:
      - dispersion_index = variance / mean (1 for a Poisson count)
      - poisson_ref_skew = 1 / sqrt(mean), the skewness of a Poisson count with the
        same mean; observed skewness above it indicates a heavier right tail
      - share_top1pct = share of the total held by the top 1 percent of values
      - winsorized_mean and its relative change, if winsor_pct is given
    """
    x = np.asarray(x, dtype=float)
    mean = x.mean()
    sd = x.std(ddof=1)
    p99 = np.quantile(x, 0.99)
    n_top = max(1, int(np.ceil(0.01 * len(x))))
    out = {
        "n": int(len(x)),
        "mean": mean,
        "sd": sd,
        "median": float(np.median(x)),
        "skewness": float(stats.skew(x, bias=False)),
        "p99": float(p99),
        "max": float(x.max()),
        "max_over_p99": float(x.max() / p99) if p99 > 0 else float("nan"),
        "share_zero": float(np.mean(x == 0)),
        "dispersion_index": float(sd**2 / mean) if mean > 0 else float("nan"),
        "poisson_ref_skew": float(1 / np.sqrt(mean)) if mean > 0 else float("nan"),
        "share_top1pct": float(np.sort(x)[-n_top:].sum() / x.sum()) if x.sum() > 0 else float("nan"),
    }
    out["right_skew_vs_poisson"] = bool(out["skewness"] > out["poisson_ref_skew"])
    if winsor_pct is not None:
        cap = np.quantile(x, winsor_pct)
        wmean = np.minimum(x, cap).mean()
        out["winsor_cap"] = float(cap)
        out["winsorized_mean"] = float(wmean)
        out["winsor_mean_change_pct"] = float(100 * (wmean - mean) / mean) if mean > 0 else float("nan")
    return out


def mean_ci(x, level: float) -> tuple[float, float, float, float, int]:
    """Mean, SE, and normal-approximation CI bounds for a sample. Returns (mean, se, lo, hi, n)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    m = x.mean()
    se = x.std(ddof=1) / np.sqrt(n) if n > 1 else float("nan")
    z = stats.norm.ppf(0.5 + level / 2)
    return float(m), float(se), float(m - z * se), float(m + z * se), int(n)
