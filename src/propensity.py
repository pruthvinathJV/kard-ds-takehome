"""Propensity model, weights, trimming, and design diagnostics (plan Section 10).

The whole design is a function of a feature table and a spec dict, so Phases 5 and 6
can refit the identical pipeline (including bootstrap replicates) with refit_design().

Spec keys:
  name            label for the attempt history
  kind            "logit" (spline logistic regression) or "gbm_crossfit"
  numeric         continuous / count features
  categorical     categorical features (one-hot, first level dropped)
  spline_df       natural cubic spline df (config.SPLINE_DF)
  interactions    list of [a, b] pairs of numeric features (standardized product terms)
  extra_linear    numeric features entered as an extra linear term next to their spline
Spline rule: a numeric feature gets a natural cubic regression spline (patsy cr, centered)
with spline_df - 1 interior knots at equally spaced quantiles, if the knots and bounds are
strictly increasing. Otherwise (heavily tied counts) it enters as a linear term.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import patsy
import statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from src import config, diagnostics


# ---------------------------------------------------------------------------
# Design matrix
# ---------------------------------------------------------------------------
def spline_knots(x: np.ndarray, df: int) -> np.ndarray | None:
    """Knots [min, interior quantiles, max] for a centered cr basis with df columns; None if tied."""
    probs = np.linspace(0, 1, df + 1)          # df - 1 interior knots plus the two bounds
    k = np.quantile(np.asarray(x, dtype=float), probs)
    return k if np.all(np.diff(k) > 0) else None


def spline_basis(x: np.ndarray, knots: np.ndarray) -> np.ndarray:
    """Centered natural cubic regression spline basis (patsy cr) with the given knots."""
    return np.asarray(patsy.dmatrix(
        "cr(x, knots=inner, lower_bound=lo, upper_bound=hi, constraints='center') - 1",
        {"x": np.asarray(x, dtype=float), "inner": knots[1:-1], "lo": knots[0], "hi": knots[-1]}))


def design_matrix(feat: pd.DataFrame, spec: dict) -> tuple[pd.DataFrame, dict, dict]:
    """Model matrix (no intercept), a map feature -> its columns, and the knots used."""
    blocks, term_map, knots_used = [], {}, {}
    for c in spec["numeric"]:
        x = feat[c].to_numpy(dtype=float)
        k = spline_knots(x, spec["spline_df"])
        if k is None:
            cols = [c]
            blocks.append(pd.DataFrame({c: x}, index=feat.index))
            knots_used[c] = None
        else:
            B = spline_basis(x, k)
            cols = [f"{c}__s{j + 1}" for j in range(B.shape[1])]
            blocks.append(pd.DataFrame(B, columns=cols, index=feat.index))
            knots_used[c] = [float(v) for v in k]
        term_map[c] = cols
    for c in spec.get("extra_linear", []):
        col = f"{c}__lin"
        blocks.append(pd.DataFrame({col: feat[c].to_numpy(dtype=float)}, index=feat.index))
        term_map[c] = term_map.get(c, []) + [col]
    for c in spec["categorical"]:
        d = pd.get_dummies(feat[c], prefix=c, prefix_sep="=", drop_first=True, dtype=float)
        blocks.append(d)
        term_map[c] = list(d.columns)
    for a, b in spec.get("interactions", []):
        za = (feat[a] - feat[a].mean()) / feat[a].std()
        zb = (feat[b] - feat[b].mean()) / feat[b].std()
        col = f"{a}:{b}"
        blocks.append(pd.DataFrame({col: (za * zb).to_numpy()}, index=feat.index))
        term_map[col] = [col]
    X = pd.concat(blocks, axis=1)
    return X, term_map, knots_used


# ---------------------------------------------------------------------------
# Fitting
# ---------------------------------------------------------------------------
def fit_logit(X: pd.DataFrame, t: np.ndarray):
    """Unpenalized logistic regression with intercept (statsmodels GLM, binomial)."""
    Xc = sm.add_constant(X, has_constant="add")
    return sm.GLM(t, Xc, family=sm.families.Binomial()).fit()


def fit_gbm_crossfit(feat: pd.DataFrame, t: np.ndarray, spec: dict) -> np.ndarray:
    """Cross-fit gradient boosting: out-of-fold e(x), config.CROSSFIT_FOLDS folds, config.SEED."""
    X = pd.concat([feat[spec["numeric"]].astype(float),
                   pd.get_dummies(feat[spec["categorical"]], prefix_sep="=", dtype=float)], axis=1).to_numpy()
    e = np.empty(len(t))
    folds = StratifiedKFold(n_splits=config.CROSSFIT_FOLDS, shuffle=True, random_state=config.SEED)
    for train, test in folds.split(X, t):
        model = HistGradientBoostingClassifier(random_state=config.SEED, **spec.get("gbm_params", {}))
        model.fit(X[train], t[train])
        e[test] = model.predict_proba(X[test])[:, 1]
    return e


def fit_propensity(feat: pd.DataFrame, spec: dict) -> dict:
    """Fit the spec on a feature table. Returns e, AUC, and (for logit) the fitted model and design info."""
    t = feat["exposed"].to_numpy(dtype=int)
    if spec["kind"] == "logit":
        X, term_map, knots = design_matrix(feat, spec)
        res = fit_logit(X, t)
        e = np.asarray(res.predict(sm.add_constant(X, has_constant="add")))
        out = {"e": e, "result": res, "X": X, "term_map": term_map, "knots": knots}
    elif spec["kind"] == "gbm_crossfit":
        out = {"e": fit_gbm_crossfit(feat, t, spec), "result": None, "X": None, "term_map": None, "knots": None}
    else:
        raise ValueError(f"unknown spec kind {spec['kind']}")
    out["auc"] = float(roc_auc_score(t, out["e"]))
    return out


# ---------------------------------------------------------------------------
# Trimming and weights
# ---------------------------------------------------------------------------
def att_design(e: np.ndarray, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """ATT: drop exposed with e above the max unexposed e; weights exposed 1, unexposed e/(1-e).

    Returns (keep mask, weights); trimmed rows get weight 0.
    """
    trimmed = (t == 1) & (e > e[t == 0].max())
    w = np.where(t == 1, 1.0, e / (1 - e))
    w[trimmed] = 0.0
    return ~trimmed, w


def atc_design(e: np.ndarray, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """ATC: drop unexposed with e below the min exposed e; weights exposed (1-e)/e, unexposed 1."""
    trimmed = (t == 0) & (e < e[t == 1].min())
    w = np.where(t == 1, (1 - e) / e, 1.0)
    w[trimmed] = 0.0
    return ~trimmed, w


# ---------------------------------------------------------------------------
# Balance covariates and gate evaluation
# ---------------------------------------------------------------------------
def balance_covariates(feat: pd.DataFrame, numeric: list[str], categorical: list[str],
                       squared: tuple[str, ...]) -> pd.DataFrame:
    """All balance covariates: numeric features, squared terms, and one-hot categoricals (all levels)."""
    X = diagnostics.covariate_frame(feat, numeric, categorical)
    for c in squared:
        X[f"{c}^2"] = feat[c].astype(float) ** 2
    return X


def evaluate(bal_X: pd.DataFrame, t: np.ndarray, keep: np.ndarray, w: np.ndarray, pooled_sds: pd.Series,
             weighted_group: int) -> tuple[pd.DataFrame, dict]:
    """Weighted balance on kept rows (fixed SMD denominators) and the gate metrics.

    weighted_group: 0 for ATT (controls carry weights), 1 for ATC (exposed carry weights).
    """
    bal = diagnostics.balance_table(bal_X[keep], t[keep], weights=w[keep], pooled_sds=pooled_sds)
    bal["smd_fail"] = bal["abs_smd"] >= config.SMD_MAX
    bal["vr_fail"] = (bal["variance_ratio"] < config.VR_MIN) | (bal["variance_ratio"] > config.VR_MAX)
    wg = w[keep & (t == weighted_group)]
    n_group = int((t == weighted_group).sum())
    ess = diagnostics.kish_ess(wg)
    worst_vr_idx = np.abs(np.log(bal["variance_ratio"])).idxmax()
    m = {
        "max_abs_smd": float(bal["abs_smd"].max()),
        "max_abs_smd_var": bal.loc[bal["abs_smd"].idxmax(), "variable"],
        "n_smd_fail": int(bal["smd_fail"].sum()),
        "worst_vr": float(bal.loc[worst_vr_idx, "variance_ratio"]),
        "worst_vr_var": bal.loc[worst_vr_idx, "variable"],
        "n_vr_fail": int(bal["vr_fail"].sum()),
        "ess": ess, "ess_min": config.ESS_MIN_SHARE * n_group, "n_group": n_group,
        "max_weight_share": diagnostics.max_weight_share(wg),
    }
    m["pass_smd"] = m["n_smd_fail"] == 0
    m["pass_vr"] = m["n_vr_fail"] == 0
    m["pass_ess"] = m["ess"] >= m["ess_min"]
    m["pass_weight"] = m["max_weight_share"] <= config.MAX_WEIGHT_SHARE
    return bal, m


def held_out_smd(feat: pd.DataFrame, spec: dict, held_out: str, pooled_sd: float) -> dict:
    """Refit without the held-out feature; SMD and VR of that feature under the refit ATT weights."""
    spec_h = dict(spec, numeric=[c for c in spec["numeric"] if c != held_out],
                  extra_linear=[c for c in spec.get("extra_linear", []) if c != held_out],
                  interactions=[p for p in spec.get("interactions", []) if held_out not in p])
    fit = fit_propensity(feat, spec_h)
    t = feat["exposed"].to_numpy(dtype=int)
    keep, w = att_design(fit["e"], t)
    x = feat[held_out].to_numpy(dtype=float)
    k1, k0 = keep & (t == 1), keep & (t == 0)
    return {
        "smd": diagnostics.smd(x[k1], x[k0], w_c=w[k0], pooled_sd=pooled_sd),
        "variance_ratio": diagnostics.variance_ratio(x[k1], x[k0], w_c=w[k0]),
        "auc": fit["auc"], "n_trimmed": int((~keep).sum()),
    }


def refit_design(feat: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """Refit the full design pipeline on a feature table (for Phases 5 and 6, including bootstrap).

    Returns user_id, exposed, e, w_att, w_atc, trimmed_att, trimmed_atc.
    """
    fit = fit_propensity(feat, spec)
    t = feat["exposed"].to_numpy(dtype=int)
    keep_att, w_att = att_design(fit["e"], t)
    keep_atc, w_atc = atc_design(fit["e"], t)
    return pd.DataFrame({"user_id": feat["user_id"].to_numpy(), "exposed": t, "e": fit["e"],
                         "w_att": w_att, "w_atc": w_atc,
                         "trimmed_att": (~keep_att).astype(int), "trimmed_atc": (~keep_atc).astype(int)})


def save_spec(spec: dict, path: Path, extra: dict | None = None) -> None:
    payload = {"spec": spec, **(extra or {})}
    Path(path).write_text(json.dumps(payload, indent=1, default=float))


def load_spec(path: Path) -> dict:
    return json.loads(Path(path).read_text())["spec"]
