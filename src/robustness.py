"""Estimation helpers for Phase 7 (robustness) and Phase 8 (heterogeneity), plan Section 15.

Built on src/estimators.py, which is unchanged since the reviewed Phase 6 run. The core AIPW
here performs the same operations in the same order as estimators.aipw_att, so with the ATT
trimming mask and an OLS outcome model it reproduces the Phase 6 estimate exactly; the
bootstrap uses the same group-stratified resampling and replicate seeds as Phase 6.
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd
import statsmodels.api as sm
from joblib import Parallel, delayed

from src import config, estimators


# ---------------------------------------------------------------------------
# Core estimators
# ---------------------------------------------------------------------------
def outcome_predict(X: np.ndarray, y: np.ndarray, fit_mask: np.ndarray, model: str = "ols") -> np.ndarray:
    """Outcome model fit on rows in fit_mask, predicted for all rows: OLS or Poisson GLM (log link)."""
    if model == "ols":
        return estimators.ols_fit_predict(X, y, fit_mask)
    if model == "poisson":
        res = sm.GLM(y[fit_mask], X[fit_mask], family=sm.families.Poisson()).fit()
        return np.asarray(res.predict(X))
    raise ValueError(f"unknown outcome model {model}")


def aipw_att_core(X: np.ndarray, y: np.ndarray, t: np.ndarray, e: np.ndarray, keep: np.ndarray,
                  model: str = "ols") -> float:
    """AIPW ATT on the population `keep` (both groups): m0 fit on kept controls, weights e/(1-e) on kept controls.

    tau = mean_{kept exposed}(Y - m0) - sum_{kept controls} w (Y - m0) / sum_{kept controls} w.
    With keep = the ATT trimming mask (which never drops controls) this is estimators.aipw_att.
    """
    c = (t == 0) & keep
    k1 = (t == 1) & keep
    m0 = outcome_predict(X, y, c, model)
    w = e / (1 - e)
    r = y - m0
    return float(r[k1].mean() - np.sum(w[c] * r[c]) / np.sum(w[c]))


def ato_estimate(y: np.ndarray, t: np.ndarray, e: np.ndarray) -> float:
    """Overlap-weighted difference in means (Li, Morgan and Zaslavsky 2018): exposed 1 - e, unexposed e, normalized."""
    w1, w0 = (1 - e)[t == 1], e[t == 0]
    return float(np.sum(w1 * y[t == 1]) / w1.sum() - np.sum(w0 * y[t == 0]) / w0.sum())


# ---------------------------------------------------------------------------
# Bootstrap and permutation machinery
# ---------------------------------------------------------------------------
def stratified_index(t: np.ndarray, seed) -> np.ndarray:
    """Group-stratified resample, the same scheme as the Phase 5 and 6 bootstrap."""
    rng = np.random.default_rng(seed)
    i1, i0 = np.flatnonzero(t == 1), np.flatnonzero(t == 0)
    return np.r_[rng.choice(i1, len(i1), replace=True), rng.choice(i0, len(i0), replace=True)]


def _run_replicate(fn, strata, seed, kwargs) -> dict:
    idx = stratified_index(strata, seed)
    try:
        return {**fn(idx, **kwargs), "failed": 0}
    except Exception:  # noqa: BLE001  (record the failure, never drop it silently)
        return {"failed": 1}


def bootstrap_generic(fn, strata: np.ndarray, n_boot: int = config.N_BOOT, seed: int = config.SEED, n_jobs: int = -1,
                      **kwargs) -> tuple[pd.DataFrame, float]:
    """Run fn(idx, **kwargs) -> dict on n_boot resamples stratified by `strata` (the exposure vector).

    Seeds come from SeedSequence(seed).spawn(n_boot), as in Phase 6, so replicate k uses the same resample here.
    """
    seeds = np.random.SeedSequence(seed).spawn(n_boot)
    start = time.perf_counter()
    reps = Parallel(n_jobs=n_jobs)(delayed(_run_replicate)(fn, np.asarray(strata, int), s, kwargs) for s in seeds)
    return pd.DataFrame(reps), time.perf_counter() - start


def perm_pvalue(perm, observed: float) -> float:
    """Two-sided permutation p-value (Change Log 15.1 (2)): (1 + #{abs(perm) >= abs(obs)}) / (1 + n)."""
    perm = np.asarray(perm, dtype=float)
    return float((1 + np.sum(np.abs(perm) >= abs(observed))) / (1 + len(perm)))


def holm(pvals, alpha: float = 0.05) -> tuple[np.ndarray, np.ndarray]:
    """Holm step-down: adjusted p-values and reject flags at level alpha."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    order = np.argsort(p, kind="stable")
    adj_sorted = np.maximum.accumulate((m - np.arange(m)) * p[order])
    adj = np.empty(m)
    adj[order] = np.minimum(adj_sorted, 1.0)
    return adj, adj <= alpha


def _subset(idx, feat: pd.DataFrame, t: np.ndarray, arrays: dict) -> tuple[pd.DataFrame, np.ndarray, dict]:
    if idx is None:
        return feat.reset_index(drop=True), t, arrays
    return feat.iloc[idx].reset_index(drop=True), t[idx], {k: v[idx] for k, v in arrays.items()}


# ---------------------------------------------------------------------------
# Replicate functions (idx=None gives the full-sample point estimate)
# ---------------------------------------------------------------------------
def shared_variants(idx, feat: pd.DataFrame, t: np.ndarray, ys: dict, spec: dict, cols: list[str],
                    cols_nocal: list[str], trims: tuple) -> dict:
    """All variants that share the primary propensity spec, from one propensity fit.

    ys holds the outcomes estimated with the primary AIPW ('primary', 'y_sens', 'winsorized',
    'persistence', 'day_0'..'day_14'). Also: Poisson outcome model, calendar left out of the
    outcome model, overlap weights (ATO), and symmetric trimming of the full-sample e.
    """
    fb, tb, yb = _subset(idx, feat, t, ys)
    d = estimators.fit_design(fb, tb, spec)
    e, keep = d["e"], d["keep_att"]
    X = estimators.outcome_matrix(fb, cols)
    y = yb["primary"]
    out = {"n_exposed_trimmed": int(((tb == 1) & ~keep).sum())}
    for name, yv in yb.items():
        out[name] = aipw_att_core(X, yv, tb, e, keep)
    out["poisson"] = aipw_att_core(X, y, tb, e, keep, "poisson")
    out["lofo_calendar"] = aipw_att_core(estimators.outcome_matrix(fb, cols_nocal), y, tb, e, keep)
    out["overlap"] = ato_estimate(y, tb, e)
    for lo, hi in trims:
        k = (e >= lo) & (e <= hi)
        key = f"trim_{lo:g}_{hi:g}"
        out[key] = aipw_att_core(X, y, tb, e, k)
        out[key + "__exposed_removed"] = int(((tb == 1) & ~k).sum())
        out[key + "__unexposed_removed"] = int(((tb == 0) & ~k).sum())
    return out


def spec_variant(idx, feat: pd.DataFrame, t: np.ndarray, y: np.ndarray, spec: dict, cols: list[str]) -> dict:
    """Primary AIPW pipeline with a different covariate set (propensity spec and outcome columns)."""
    fb, tb, yb = _subset(idx, feat, t, {"y": y})
    d = estimators.fit_design(fb, tb, spec)
    X = estimators.outcome_matrix(fb, cols)
    return {"estimate": aipw_att_core(X, yb["y"], tb, d["e"], d["keep_att"]),
            "n_exposed_trimmed": int(((tb == 1) & ~d["keep_att"]).sum())}


def permutation_estimate(seed, feat: pd.DataFrame, t: np.ndarray, y: np.ndarray, spec: dict, cols: list[str]) -> float:
    """Shuffle exposure labels, then rerun the full AIPW pipeline (point estimate)."""
    tp = np.random.default_rng(seed).permutation(np.asarray(t, int))
    d = estimators.fit_design(feat, tp, spec)
    return aipw_att_core(estimators.outcome_matrix(feat, cols), y, tp, d["e"], d["keep_att"])


def segment_estimates(idx, feat: pd.DataFrame, t: np.ndarray, y: np.ndarray, spec: dict, cols: list[str],
                      masks: dict) -> dict:
    """Segment AIPW ATTs from one full-sample fit (no within-segment refit), plan Section 15.2.

    For each segment S: mean over kept exposed in S of (Y - m0) minus the e/(1-e)-weighted mean
    of (Y - m0) over controls in S; m0 and e come from the whole-sample fit. Also returns each
    segment's counterfactual mean (observed mean of kept exposed in S minus the ATT).
    """
    fb, tb, arr = _subset(idx, feat, t, {"y": y, **{f"m:{k}": v for k, v in masks.items()}})
    yb = arr["y"]
    d = estimators.fit_design(fb, tb, spec)
    w, keep = d["w_att"], d["keep_att"]
    m0 = estimators.ols_fit_predict(estimators.outcome_matrix(fb, cols), yb, tb == 0)
    r = yb - m0
    out = {}
    for name in masks:
        s = arr[f"m:{name}"].astype(bool)
        k1, c = keep & (tb == 1) & s, (tb == 0) & s
        att = float(r[k1].mean() - np.sum(w[c] * r[c]) / np.sum(w[c]))
        out[name] = att
        out[name + "__cf"] = float(yb[k1].mean() - att)
        out[name + "__rel"] = att / out[name + "__cf"]
    return out
