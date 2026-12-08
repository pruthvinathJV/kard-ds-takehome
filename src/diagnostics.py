"""Reusable balance, weight, and distribution diagnostics.

SMD definition (plan Section 3 and Change Log 2026-12-08):
    SMD = (weighted exposed mean - weighted control mean) / pooled SD
    pooled SD = sqrt((var_exposed + var_unexposed) / 2), computed on UNWEIGHTED data.

Weights are optional everywhere and always keyword-only (w_t for exposed, w_c for
controls), so a positional argument can never be read as the wrong group's weights.
Phase 4 passes a fixed pooled SD (from the full untrimmed, unweighted sample) so that
trimming and weighting do not move the yardstick.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


# ---------------------------------------------------------------------------
# Weighted moments
# ---------------------------------------------------------------------------
def check_weights(w, n: int | None = None) -> np.ndarray:
    """Validate a weight vector: finite, non-negative, not all zero, and of length n if given."""
    w = np.asarray(w, dtype=float)
    if w.ndim != 1:
        raise ValueError("weights must be one-dimensional")
    if n is not None and len(w) != n:
        raise ValueError(f"weights length {len(w)} does not match data length {n}")
    if not np.all(np.isfinite(w)):
        raise ValueError("weights contain NaN or infinite values")
    if np.any(w < 0):
        raise ValueError("weights must be non-negative")
    if not np.any(w > 0):
        raise ValueError("weights are all zero")
    return w


def _as_weights(x: np.ndarray, w) -> np.ndarray:
    """Return a validated float weight vector aligned with x (all ones if w is None)."""
    if w is None:
        return np.ones(len(x), dtype=float)
    return check_weights(w, len(x))


def weighted_mean(x, w=None) -> float:
    """Weighted mean; equals the plain mean when w is None."""
    x = np.asarray(x, dtype=float)
    w = _as_weights(x, w)
    return float(np.sum(w * x) / np.sum(w))


def weighted_var(x, w=None) -> float:
    """Weighted variance with the reliability-weight correction.

    Denominator is sum(w) - sum(w^2) / sum(w), so with unit weights this equals
    the sample variance with ddof=1 (and it matches numpy.cov with aweights).
    """
    x = np.asarray(x, dtype=float)
    w = _as_weights(x, w)
    m = np.sum(w * x) / np.sum(w)
    denom = np.sum(w) - np.sum(w**2) / np.sum(w)
    if denom <= 0:
        return float("nan")
    return float(np.sum(w * (x - m) ** 2) / denom)


def unweighted_pooled_sd(x_t, x_c) -> float:
    """Unweighted pooled SD, sqrt((var_t + var_c) / 2), ddof=1."""
    return float(np.sqrt((weighted_var(x_t) + weighted_var(x_c)) / 2.0))


# ---------------------------------------------------------------------------
# Balance statistics
# ---------------------------------------------------------------------------
def smd(x_t, x_c, *, w_t=None, w_c=None, pooled_sd: float | None = None) -> float:
    """Standardized mean difference, exposed minus control.

    Means may be weighted (w_t, w_c). The denominator is the unweighted pooled SD of
    the inputs, unless a fixed pooled_sd is supplied (Phase 4 passes the SD from the
    full untrimmed sample). Returns 0.0 when both the mean difference and the SD are
    zero, and NaN when only the SD is zero.
    """
    x_t = np.asarray(x_t, dtype=float)
    x_c = np.asarray(x_c, dtype=float)
    diff = weighted_mean(x_t, w_t) - weighted_mean(x_c, w_c)
    sd = unweighted_pooled_sd(x_t, x_c) if pooled_sd is None else float(pooled_sd)
    if not np.isfinite(sd) or sd < 0:
        raise ValueError("pooled_sd must be finite and non-negative")
    if sd == 0:
        return 0.0 if diff == 0 else float("nan")
    return float(diff / sd)


def variance_ratio(x_t, x_c, *, w_t=None, w_c=None) -> float:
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
    parts = [pd.get_dummies(df[col], prefix=col, prefix_sep="=", dtype=float) for col in columns]
    return pd.concat(parts, axis=1)


def covariate_frame(df: pd.DataFrame, numeric: list[str], categorical: list[str]) -> pd.DataFrame:
    """Numeric columns plus one-hot categoricals, as one float DataFrame."""
    num = df[numeric].astype(float)
    cat = one_hot(df, categorical) if categorical else pd.DataFrame(index=df.index)
    return pd.concat([num, cat], axis=1)


def pooled_sd_table(X: pd.DataFrame, treat) -> pd.Series:
    """Unweighted pooled SD of every column of X (use on the full untrimmed sample)."""
    treat = np.asarray(treat).astype(int)
    return pd.Series({c: unweighted_pooled_sd(X[c].to_numpy(float)[treat == 1], X[c].to_numpy(float)[treat == 0])
                      for c in X.columns})


def balance_table(
    X: pd.DataFrame,
    treat,
    weights=None,
    smd_flag: float | None = None,
    pooled_sds: pd.Series | None = None,
) -> pd.DataFrame:
    """Balance table for every column of X.

    Parameters
    ----------
    X : covariates (numeric, categoricals already one-hot), one row per user.
    treat : 0/1 array aligned with X (1 = exposed).
    weights : optional full-length weights. Exposed rows weight the exposed mean,
        control rows weight the control mean. None gives the unadjusted table.
    smd_flag : optional |SMD| threshold; adds a boolean 'flag' column.
    pooled_sds : optional fixed SMD denominators by column (e.g. from the full
        untrimmed, unweighted sample). If None, computed from X itself.

    Returns one row per covariate with group means (weighted), unweighted SDs, the
    SMD denominator used, SMD, |SMD|, and the (weighted) variance ratio.
    """
    treat = np.asarray(treat).astype(int)
    if set(np.unique(treat)) - {0, 1}:
        raise ValueError("treat must be 0/1")
    w = np.ones(len(treat)) if weights is None else check_weights(weights, len(treat))
    is_t, is_c = treat == 1, treat == 0
    rows = []
    for col in X.columns:
        x = X[col].to_numpy(dtype=float)
        x_t, x_c, w_t, w_c = x[is_t], x[is_c], w[is_t], w[is_c]
        denom = unweighted_pooled_sd(x_t, x_c) if pooled_sds is None else float(pooled_sds[col])
        rows.append({
            "variable": col,
            "mean_exposed": weighted_mean(x_t, w_t),
            "mean_unexposed": weighted_mean(x_c, w_c),
            "sd_exposed": np.sqrt(weighted_var(x_t)),
            "sd_unexposed": np.sqrt(weighted_var(x_c)),
            "pooled_sd": denom,
            "smd": smd(x_t, x_c, w_t=w_t, w_c=w_c, pooled_sd=denom),
            "variance_ratio": variance_ratio(x_t, x_c, w_t=w_t, w_c=w_c),
        })
    out = pd.DataFrame(rows)
    out["abs_smd"] = out["smd"].abs()
    if smd_flag is not None:
        out["flag"] = out["abs_smd"] >= smd_flag
    return out


# ---------------------------------------------------------------------------
# Weight diagnostics
# ---------------------------------------------------------------------------
def kish_ess(w) -> float:
    """Kish effective sample size, (sum w)^2 / sum(w^2)."""
    w = check_weights(w)
    return float(w.sum() ** 2 / np.sum(w**2))


def max_weight_share(w) -> float:
    """Largest single weight as a share of the total weight."""
    w = check_weights(w)
    return float(w.max() / w.sum())


# ---------------------------------------------------------------------------
# Distribution summaries
# ---------------------------------------------------------------------------
def nb_ref_skew(mean: float, var: float) -> float:
    """Skewness of a negative binomial count with the given mean and variance.

    For NB with mean mu and variance s^2 > mu: skewness = 2 s / mu - 1 / s.
    Returns NaN when the variance does not exceed the mean (no NB exists).
    """
    if mean <= 0 or var <= mean:
        return float("nan")
    s = np.sqrt(var)
    return float(2 * s / mean - 1 / s)


def distribution_summary(x, winsor_cap: float | None = None) -> dict:
    """Mean, SD, skewness, 99th percentile, max, and tail diagnostics for a count variable.

    Tail diagnostics:
      - dispersion_index = variance / mean (1 for a Poisson count)
      - poisson_ref_skew = 1 / sqrt(mean): skewness of a Poisson count with the same mean
      - nb_ref_skew: skewness of a negative binomial with the same mean and variance
      - share_top1pct = share of the total held by the top 1 percent of values
      - winsorized mean and its relative change when values are capped at winsor_cap
        (pass the pooled cap so every group uses the same cap)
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
        "nb_ref_skew": nb_ref_skew(mean, sd**2),
        "share_top1pct": float(np.sort(x)[-n_top:].sum() / x.sum()) if x.sum() > 0 else float("nan"),
    }
    if winsor_cap is not None:
        wmean = np.minimum(x, winsor_cap).mean()
        out["winsor_cap"] = float(winsor_cap)
        out["winsorized_mean"] = float(wmean)
        out["winsor_mean_change_pct"] = float(100 * (wmean - mean) / mean) if mean > 0 else float("nan")
    return out


def mean_ci(x, level: float, w=None) -> tuple[float, float, float, float, int]:
    """Mean, SE, and normal-approximation CI bounds. Returns (mean, se, lo, hi, n).

    With weights, the mean is weighted and the SE is the linearization estimate
    sqrt(sum w^2 (x - m)^2) / sum w.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    z = stats.norm.ppf(0.5 + level / 2)
    if w is None:
        m = x.mean()
        se = x.std(ddof=1) / np.sqrt(n) if n > 1 else float("nan")
    else:
        w = check_weights(w, n)
        m = np.sum(w * x) / np.sum(w)
        se = np.sqrt(np.sum(w**2 * (x - m) ** 2)) / np.sum(w)
    return float(m), float(se), float(m - z * se), float(m + z * se), int(n)
