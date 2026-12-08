"""Effect estimators for the ATT (primary) and ATC (secondary). Plan Sections 4, 11, and 12.

Every estimator takes a feature table, a treatment vector t (1 = exposed) and an outcome
vector y, and refits everything it needs internally (propensity design through
src/propensity.py with the saved spec and the plan's trimming rules; linear outcome models
by OLS). Phase 5 runs them on the placebo outcome; Phase 6 will run the same functions on
the real outcome.

Notation: e = e(x) from the spec; ATT weights w = e / (1 - e) for controls; ATC weights
w = (1 - e) / e for exposed; m0, m1 = linear outcome models fit on controls / exposed.
ATT population: exposed users kept by the ATT trimming rule, all controls. ATC population:
controls kept by the ATC trimming rule, all exposed.
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src import config, propensity
from src.features import CATEGORICAL
from src.guards import require


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------
def _arrays(feat: pd.DataFrame, t, y) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    t = np.asarray(t, dtype=int)
    y = np.asarray(y, dtype=float)
    require(len(feat) == len(t) == len(y), "feature table, treatment and outcome lengths differ")
    require(set(np.unique(t)) <= {0, 1}, "treatment must be 0/1")
    require(bool(np.all(np.isfinite(y))), "outcome contains non-finite values")
    return feat.reset_index(drop=True).assign(exposed=t), t, y


def fit_design(feat: pd.DataFrame, t, spec: dict) -> dict:
    """Propensity fit plus ATT and ATC trimming and weights (src/propensity.py)."""
    feat = feat.reset_index(drop=True).assign(exposed=np.asarray(t, dtype=int))
    fit = propensity.fit_propensity(feat, spec)
    tt = feat["exposed"].to_numpy(dtype=int)
    keep_att, w_att = propensity.att_design(fit["e"], tt)
    keep_atc, w_atc = propensity.atc_design(fit["e"], tt)
    return {"e": fit["e"], "auc": fit["auc"], "keep_att": keep_att, "w_att": w_att,
            "keep_atc": keep_atc, "w_atc": w_atc, "fit": fit}


def outcome_matrix(feat: pd.DataFrame, cols: list[str]) -> np.ndarray:
    """Intercept, numeric columns as-is, categoricals one-hot with the first level dropped."""
    num = [c for c in cols if c not in CATEGORICAL]
    cats = [c for c in cols if c in CATEGORICAL]
    parts = [np.ones((len(feat), 1)), feat[num].to_numpy(dtype=float)]
    if cats:
        parts.append(pd.get_dummies(feat[cats], drop_first=True, dtype=float).to_numpy())
    return np.column_stack(parts)


def ols_fit_predict(X: np.ndarray, y: np.ndarray, fit_mask: np.ndarray) -> np.ndarray:
    """OLS on rows in fit_mask; predictions for all rows."""
    beta, *_ = np.linalg.lstsq(X[fit_mask], y[fit_mask], rcond=None)
    return X @ beta


# ---------------------------------------------------------------------------
# Estimators
# ---------------------------------------------------------------------------
def naive(t, y) -> float:
    """Difference in means, exposed minus unexposed (reference only)."""
    t, y = np.asarray(t), np.asarray(y, dtype=float)
    return float(y[t == 1].mean() - y[t == 0].mean())


def ipw_att(feat: pd.DataFrame, t, y, spec: dict, design: dict | None = None) -> float:
    """ATT-weighted IPW with weights normalized within each group (Hajek form).

    tau = mean_{exposed kept}(Y) - sum_{controls} w Y / sum_{controls} w,  w = e / (1 - e).
    """
    feat, t, y = _arrays(feat, t, y)
    d = design or fit_design(feat, t, spec)
    k1, c = d["keep_att"] & (t == 1), t == 0
    return float(y[k1].mean() - np.sum(d["w_att"][c] * y[c]) / np.sum(d["w_att"][c]))


def reg_adj_att(feat: pd.DataFrame, t, y, outcome_cols: list[str], keep=None) -> float:
    """Regression adjustment for the ATT: OLS m0 on controls, predicted for exposed.

    tau = mean_{exposed kept}(Y - m0(X)). keep restricts the exposed population (the ATT
    trimming mask in the pipeline); default: all exposed.
    """
    feat, t, y = _arrays(feat, t, y)
    keep = np.ones(len(t), bool) if keep is None else np.asarray(keep, bool)
    m0 = ols_fit_predict(outcome_matrix(feat, outcome_cols), y, t == 0)
    k1 = keep & (t == 1)
    return float(np.mean(y[k1] - m0[k1]))


def aipw_att(feat: pd.DataFrame, t, y, spec: dict, outcome_cols: list[str], design: dict | None = None) -> float:
    """Doubly robust ATT (normalized weights; Sant'Anna and Zhao 2020, cross-sectional DR-ATT; Moodie et al. 2018).

    tau = mean_{exposed kept}(Y - m0(X)) - sum_{controls} w (Y - m0(X)) / sum_{controls} w,
    with w = e / (1 - e) and m0 a linear model fit on controls. Consistent if either e(x)
    or m0 is correctly specified.
    """
    feat, t, y = _arrays(feat, t, y)
    d = design or fit_design(feat, t, spec)
    m0 = ols_fit_predict(outcome_matrix(feat, outcome_cols), y, t == 0)
    k1, c = d["keep_att"] & (t == 1), t == 0
    r = y - m0
    return float(r[k1].mean() - np.sum(d["w_att"][c] * r[c]) / np.sum(d["w_att"][c]))


def aipw_atc(feat: pd.DataFrame, t, y, spec: dict, outcome_cols: list[str], design: dict | None = None) -> float:
    """Doubly robust ATC (mirror of the ATT form).

    tau = mean_{controls kept}(m1(X) - Y) + sum_{exposed} w (Y - m1(X)) / sum_{exposed} w,
    with w = (1 - e) / e and m1 a linear model fit on exposed users.
    """
    feat, t, y = _arrays(feat, t, y)
    d = design or fit_design(feat, t, spec)
    m1 = ols_fit_predict(outcome_matrix(feat, outcome_cols), y, t == 1)
    c0, k1 = d["keep_atc"] & (t == 0), t == 1
    return float(np.mean(m1[c0] - y[c0]) + np.sum(d["w_atc"][k1] * (y[k1] - m1[k1])) / np.sum(d["w_atc"][k1]))


def match_att(feat: pd.DataFrame, t, y, spec: dict, design: dict | None = None,
              caliper_sd: float = config.MATCH_CALIPER_SD_LOGIT) -> dict:
    """1:1 nearest-neighbor matching on logit e with replacement and a caliper; Abadie-Imbens (2006) SE.

    Eligible exposed users: those kept by the ATT trimming rule. Each is matched to the
    control with the closest logit e; matches farther than caliper_sd * SD(logit e) (SD over
    all users) are dropped and counted as unmatched. tau = mean over matched exposed of
    (Y_i - Y_j(i)).

    Variance (Abadie and Imbens 2006, population ATT, M = 1):
        V = [ sum_{matched i} (Y_i - Y_j(i) - tau)^2 + sum_{controls j} K_j (K_j - 1) s2_j ] / N1^2
    where K_j is the number of times control j is used, N1 the number of matched exposed,
    and s2_j = (Y_j - Y_l(j))^2 / 2 is the conditional variance estimated by matching j to
    its nearest other control l(j) on logit e (matching within the treatment group, J = 1).
    The SE ignores estimation of e (the 2006 form, as the plan specifies).
    """
    feat, t, y = _arrays(feat, t, y)
    d = design or fit_design(feat, t, spec)
    e = np.clip(d["e"], 1e-12, 1 - 1e-12)
    logit = np.log(e / (1 - e))
    caliper = caliper_sd * logit.std(ddof=1)
    treated = np.flatnonzero(d["keep_att"] & (t == 1))
    controls = np.flatnonzero(t == 0)
    order = np.argsort(logit[controls], kind="stable")
    lc = logit[controls][order]
    pos = np.searchsorted(lc, logit[treated])
    left = np.clip(pos - 1, 0, len(lc) - 1)
    right = np.clip(pos, 0, len(lc) - 1)
    dl, dr = np.abs(logit[treated] - lc[left]), np.abs(lc[right] - logit[treated])
    pick = np.where(dr < dl, right, left)
    dist = np.minimum(dl, dr)
    matched = dist <= caliper
    j = controls[order[pick]]
    ti, tj = treated[matched], j[matched]
    n1 = len(ti)
    require(n1 > 0, "no exposed user matched within the caliper")
    diffs = y[ti] - y[tj]
    tau = float(diffs.mean())

    k_counts = np.bincount(tj, minlength=len(y))[controls]
    # conditional variance of each control by its nearest other control (sorted order neighbors)
    yc_sorted = y[controls][order]
    s2_sorted = np.empty(len(lc))
    gap_prev = np.r_[np.inf, np.diff(lc)]
    gap_next = np.r_[np.diff(lc), np.inf]
    nb = np.where(gap_next < gap_prev, np.arange(len(lc)) + 1, np.arange(len(lc)) - 1)
    s2_sorted[:] = 0.5 * (yc_sorted - yc_sorted[nb]) ** 2
    s2 = np.empty(len(lc))
    s2[order] = s2_sorted
    var = (np.sum((diffs - tau) ** 2) + np.sum(k_counts * (k_counts - 1) * s2)) / n1**2
    return {"estimate": tau, "se": float(np.sqrt(var)), "n_eligible": int(len(treated)), "n_matched": int(n1),
            "n_unmatched_caliper": int((~matched).sum()), "n_trimmed": int(((t == 1) & ~d["keep_att"]).sum()),
            "n_controls_used": int((k_counts > 0).sum()), "max_reuse": int(k_counts.max()),
            "caliper_logit": float(caliper)}


def did(t, y, y_pre, keep=None) -> dict:
    """Two-group difference-in-differences on change scores, unweighted, with a Welch standard error.

    tau = mean_{exposed in population}(Y - Y_pre) - mean_{controls in population}(Y - Y_pre).
    Y_pre is supplied by the caller: the sum over the spike-anchored pre window, or 7 times
    the baseline mean. keep is the population mask; the pipeline passes the ATT trimming
    mask, so DiD uses the same ATT-trimmed population as every other ATT estimator (plan
    Change Log 2026-12-08, superseding clarification (d)). keep=None uses every user.
    """
    t = np.asarray(t, dtype=int)
    dy = np.asarray(y, dtype=float) - np.asarray(y_pre, dtype=float)
    m = np.ones(len(t), bool) if keep is None else np.asarray(keep, bool)
    a, b = dy[m & (t == 1)], dy[m & (t == 0)]
    return {"estimate": float(a.mean() - b.mean()),
            "se": float(np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))}


# ---------------------------------------------------------------------------
# One pass and bootstrap
# ---------------------------------------------------------------------------
def estimate_all(feat: pd.DataFrame, t, y, spec: dict, outcome_cols: list[str],
                 y_pre_spike=None, y_pre_base=None) -> dict:
    """All estimators from one propensity fit (the design is shared by IPW, AIPW and matching)."""
    feat, t, y = _arrays(feat, t, y)
    d = fit_design(feat, t, spec)
    out = {
        "naive": naive(t, y),
        "ipw_att": ipw_att(feat, t, y, spec, design=d),
        "reg_adj_att": reg_adj_att(feat, t, y, outcome_cols, keep=d["keep_att"]),
        "aipw_att": aipw_att(feat, t, y, spec, outcome_cols, design=d),
        "aipw_atc": aipw_atc(feat, t, y, spec, outcome_cols, design=d),
        "matching": match_att(feat, t, y, spec, design=d),
        "design": d,
    }
    if y_pre_spike is not None:
        out["did_spike"] = did(t, y, y_pre_spike, keep=d["keep_att"])
    if y_pre_base is not None:
        out["did_baseline"] = did(t, y, y_pre_base, keep=d["keep_att"])
    return out


BOOT_COLS = ["ipw_att", "reg_adj_att", "aipw_att", "aipw_atc"]
# Recorded in every replicate as well (plan Change Log, estimator agreement and relative lift):
#   mean_y_exposed_kept  mean Y among included (ATT-kept) exposed users
#   n_exposed_kept       number of included exposed users
#   cf_mean_att          counterfactual mean = mean_y_exposed_kept - aipw_att
#   rel_lift             aipw_att / cf_mean_att
#   diff_aipw_ipw, diff_aipw_ra   paired differences for the agreement tests
#   did_spike, did_baseline       DiD estimates on the ATT-trimmed population (when pre values are supplied)
EXTRA_COLS = ["mean_y_exposed_kept", "n_exposed_kept", "cf_mean_att", "rel_lift", "diff_aipw_ipw", "diff_aipw_ra",
              "did_spike", "did_baseline"]


def _one_replicate(feat: pd.DataFrame, t: np.ndarray, y: np.ndarray, spec: dict, outcome_cols: list[str],
                   seed: np.random.SeedSequence, y_pre_spike=None, y_pre_base=None) -> dict:
    """Stratified resample (within exposed and within unexposed), then refit the full pipeline."""
    rng = np.random.default_rng(seed)
    i1, i0 = np.flatnonzero(t == 1), np.flatnonzero(t == 0)
    idx = np.r_[rng.choice(i1, len(i1), replace=True), rng.choice(i0, len(i0), replace=True)]
    fb, tb, yb = feat.iloc[idx].reset_index(drop=True), t[idx], y[idx]
    try:
        d = fit_design(fb, tb, spec)
        out = {"ipw_att": ipw_att(fb, tb, yb, spec, design=d),
               "reg_adj_att": reg_adj_att(fb, tb, yb, outcome_cols, keep=d["keep_att"]),
               "aipw_att": aipw_att(fb, tb, yb, spec, outcome_cols, design=d),
               "aipw_atc": aipw_atc(fb, tb, yb, spec, outcome_cols, design=d), "failed": 0}
        k1 = d["keep_att"] & (tb == 1)
        out["mean_y_exposed_kept"] = float(yb[k1].mean())
        out["n_exposed_kept"] = int(k1.sum())
        out["cf_mean_att"] = out["mean_y_exposed_kept"] - out["aipw_att"]
        out["rel_lift"] = out["aipw_att"] / out["cf_mean_att"]
        out["diff_aipw_ipw"] = out["aipw_att"] - out["ipw_att"]
        out["diff_aipw_ra"] = out["aipw_att"] - out["reg_adj_att"]
        k = d["keep_att"]
        out["did_spike"] = did(tb, yb, y_pre_spike[idx], keep=k)["estimate"] if y_pre_spike is not None else np.nan
        out["did_baseline"] = did(tb, yb, y_pre_base[idx], keep=k)["estimate"] if y_pre_base is not None else np.nan
        return out
    except Exception:  # noqa: BLE001  (record the failure, never drop it silently)
        return {**{c: np.nan for c in BOOT_COLS + EXTRA_COLS}, "failed": 1}


def bootstrap(feat: pd.DataFrame, t, y, spec: dict, outcome_cols: list[str], n_boot: int = config.N_BOOT,
              seed: int = config.SEED, n_jobs: int = -1, y_pre_spike=None,
              y_pre_base=None) -> tuple[pd.DataFrame, float]:
    """Full-pipeline bootstrap (propensity and outcome models refit in every replicate).

    Replicate seeds come from SeedSequence(seed).spawn(n_boot), so results do not depend on
    n_jobs. Each replicate records the four estimators plus EXTRA_COLS (counterfactual mean,
    relative lift, paired differences, and the DiD bounds when y_pre arrays are given), so
    every derived quantity's CI comes from the same replicates. Returns the replicate table
    and the runtime in seconds.
    """
    feat, t, y = _arrays(feat, t, y)
    yps = None if y_pre_spike is None else np.asarray(y_pre_spike, dtype=float)
    ypb = None if y_pre_base is None else np.asarray(y_pre_base, dtype=float)
    seeds = np.random.SeedSequence(seed).spawn(n_boot)
    start = time.perf_counter()
    reps = Parallel(n_jobs=n_jobs)(delayed(_one_replicate)(feat, t, y, spec, outcome_cols, s, yps, ypb)
                                   for s in seeds)
    cols = BOOT_COLS + ["failed"] + EXTRA_COLS
    return pd.DataFrame(reps)[cols], time.perf_counter() - start


def percentile_ci(draws, level: float = config.CI_LEVEL) -> tuple[float, float]:
    """Percentile interval over finite draws."""
    d = np.asarray(draws, dtype=float)
    d = d[np.isfinite(d)]
    lo, hi = np.quantile(d, [(1 - level) / 2, (1 + level) / 2])
    return float(lo), float(hi)
