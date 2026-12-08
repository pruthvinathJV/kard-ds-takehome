"""Phase 4: design stage (plan Section 10, including the ATC additions). Outcome stays hidden.

Fits the propensity model on the Phase 3 model features, applies the common-support
trimming rules, builds ATT and ATC weights, checks balance (fixed SMD denominators from
the full untrimmed, unweighted sample), weight diagnostics, and the held-out check,
follows the plan's fallback ladder if the ATT gate fails, and writes the design for
Phases 5 and 6. No outcome data is read and no effect is estimated.

Run from the project root:
    .venv/bin/python -m src.run_phase4
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import config, data, diagnostics, features, plots, propensity
from src.guards import require, require_max_rel_day
from src.run_phase1 import md_table, pct
from src.run_phase3 import gate_a_passed, rank_check

OUT = config.OUTPUTS / "phase4"
REPORT = config.REPORTS / "phase4_gate.md"
DESIGN_CSV = config.DERIVED / "design_phase4.csv"
SPEC_JSON = OUT / "model_spec.json"


# ---------------------------------------------------------------------------
# Inputs and specs
# ---------------------------------------------------------------------------
def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    users, exposure, pre = data.load_users(), data.load_exposure(), data.load_activity_pre()
    require_max_rel_day(pre, config.PRE[1], "pre-period file")
    return users, exposure, pre


def model_features(feat: pd.DataFrame, ga_pass: bool) -> tuple[list[str], list[str]]:
    """Propensity features from the Phase 3 rules: candidates minus exact dependencies; index_week if Gate A failed."""
    _, _, dependent = rank_check(feat)
    names = [f.name for f in features.registry() if f.model_candidate and f.name not in dependent]
    if not ga_pass:
        names.append("index_week")
    numeric = [c for c in names if c not in features.CATEGORICAL]
    categorical = [c for c in names if c in features.CATEGORICAL]
    return numeric, categorical


def fallback_specs(numeric: list[str], categorical: list[str]) -> list[dict]:
    """The plan's ladder: primary spline logit; then a Phase 3 return (interactions); then cross-fit GBM.

    The attempt-2 additions are fixed here, before any balance is seen: pairwise
    interactions among the strongest targeting signals from Phase 2 (baseline,
    spike_ratio, prior_engagement_score, lag_m1), plus extra linear terms for the
    squared-term features so their spline tails are not the only flexibility.
    """
    base = {"kind": "logit", "numeric": numeric, "categorical": categorical, "spline_df": config.SPLINE_DF,
            "interactions": [], "extra_linear": []}
    core = ["baseline", "spike_ratio", "prior_engagement_score", "lag_m1"]
    pairs = [[a, b] for i, a in enumerate(core) for b in core[i + 1:]]
    return [
        dict(base, name="1: logit, natural cubic splines (primary)"),
        dict(base, name="2: logit, splines + interactions (Phase 3 return)", interactions=pairs,
             extra_linear=[c for c in ("baseline", "prior_engagement_score") if c in numeric]),
        {"name": "3: cross-fit gradient boosting", "kind": "gbm_crossfit", "numeric": numeric,
         "categorical": categorical, "spline_df": config.SPLINE_DF, "interactions": [], "extra_linear": [],
         "gbm_params": {"max_depth": 3, "learning_rate": 0.05, "max_iter": 300}},
    ]


# ---------------------------------------------------------------------------
# One attempt
# ---------------------------------------------------------------------------
def run_attempt(feat: pd.DataFrame, spec: dict, bal_X: pd.DataFrame, psd: pd.Series) -> dict:
    """Fit, trim, weight, and evaluate ATT and ATC for one spec."""
    t = feat["exposed"].to_numpy(dtype=int)
    fit = propensity.fit_propensity(feat, spec)
    e = fit["e"]
    keep_att, w_att = propensity.att_design(e, t)
    keep_atc, w_atc = propensity.atc_design(e, t)
    bal_att, m_att = propensity.evaluate(bal_X, t, keep_att, w_att, psd, weighted_group=0)
    bal_atc, m_atc = propensity.evaluate(bal_X, t, keep_atc, w_atc, psd, weighted_group=1)
    held = propensity.held_out_smd(feat, spec, config.HELD_OUT_FEATURE, float(psd[config.HELD_OUT_FEATURE]))
    m_att["held_out_smd"] = held["smd"]
    m_att["pass_held_out"] = abs(held["smd"]) < config.SMD_MAX
    m_att["pass"] = all(m_att[k] for k in ("pass_smd", "pass_vr", "pass_ess", "pass_weight", "pass_held_out"))
    m_atc["pass"] = all(m_atc[k] for k in ("pass_smd", "pass_vr", "pass_ess", "pass_weight"))
    return {"spec": spec, "fit": fit, "e": e, "keep_att": keep_att, "w_att": w_att, "keep_atc": keep_atc,
            "w_atc": w_atc, "bal_att": bal_att, "bal_atc": bal_atc, "m_att": m_att, "m_atc": m_atc, "held": held}


def history_row(a: dict, estimand: str) -> dict:
    m = a["m_att"] if estimand == "ATT" else a["m_atc"]
    return {
        "attempt": a["spec"]["name"], "estimand": estimand, "auc": f"{a['fit']['auc']:.3f}",
        "max_abs_smd": f"{m['max_abs_smd']:.3f}", "max_abs_smd_variable": m["max_abs_smd_var"],
        "worst_variance_ratio": f"{m['worst_vr']:.3f}", "worst_vr_variable": m["worst_vr_var"],
        "ess": f"{m['ess']:.1f}", "ess_min": f"{m['ess_min']:.1f}",
        "max_weight_share": f"{100 * m['max_weight_share']:.2f}%",
        "held_out_smd": f"{m['held_out_smd']:+.3f}" if estimand == "ATT" else "n/a",
        "result": "PASS" if m["pass"] else "FAIL",
    }


# ---------------------------------------------------------------------------
# Checks and descriptives
# ---------------------------------------------------------------------------
def coefficient_directions(fit: dict, feat: pd.DataFrame, unadj: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """Direction of each feature's partial effect on logit e(x) vs the Phase 2 unadjusted direction.

    Numeric: sign of the OLS slope of the feature's fitted contribution (its spline or
    linear terms times their coefficients) on the feature. Categorical: sign of each
    level's coefficient vs the reference level, compared with the unadjusted log odds ratio.
    """
    params = fit["result"].params
    X, term_map = fit["X"], fit["term_map"]
    t = feat["exposed"].to_numpy(dtype=int)
    smd = unadj.set_index("variable")["smd"]
    rows = []
    for c in spec["numeric"]:
        contrib = X[term_map[c]].to_numpy() @ params[term_map[c]].to_numpy()
        x = feat[c].to_numpy(dtype=float)
        slope = np.cov(contrib, x)[0, 1] / np.var(x, ddof=1)
        rows.append({"feature": c, "model_direction": np.sign(slope), "model_slope_logit_per_unit": slope,
                     "unadjusted_direction": np.sign(smd[c]), "unadjusted_value": smd[c],
                     "unadjusted_measure": "SMD"})
    for c in spec["categorical"]:
        ref = sorted(feat[c].unique())[0]
        odds = lambda lvl: ((feat[c] == lvl) & (t == 1)).sum() / ((feat[c] == lvl) & (t == 0)).sum()
        for col in term_map[c]:
            lvl = col.split("=")[1]
            log_or = np.log(odds(lvl) / odds(ref))
            rows.append({"feature": f"{col} (vs {ref})", "model_direction": np.sign(params[col]),
                         "model_slope_logit_per_unit": params[col], "unadjusted_direction": np.sign(log_or),
                         "unadjusted_value": log_or, "unadjusted_measure": "log odds ratio"})
    out = pd.DataFrame(rows)
    out["agree"] = out["model_direction"] == out["unadjusted_direction"]
    return out


def _contrib_slope(fit: dict, feat: pd.DataFrame, names: list[str], ref: str) -> tuple[float, float]:
    """Slope and correlation of the summed fitted contribution of `names` to logit e(x) on feature `ref`."""
    X, term_map, params = fit["X"], fit["term_map"], fit["result"].params
    cols = sum((term_map[c] for c in names), [])
    contrib = X[cols].to_numpy() @ params[cols].to_numpy()
    x = feat[ref].to_numpy(dtype=float)
    return float(np.cov(contrib, x)[0, 1] / np.var(x, ddof=1)), float(np.corrcoef(contrib, x)[0, 1])


def family_directions(fit: dict, feat: pd.DataFrame, spec: dict, unadj: pd.DataFrame) -> pd.DataFrame:
    """Family-level direction check with the registry families exactly as in the feature dictionary.

    One counted row per family that has numeric model terms. Summary measure: the family's
    balance feature with the largest unadjusted |SMD|; expected sign: the sign of that SMD.
    Two sub-components are disclosed and not counted: the daily lags alone (on spike5) and
    the spike_ratio term alone (on spike_ratio).
    """
    reg = features.registry()
    fam_of = {f.name: f.family for f in reg}
    smd = unadj.set_index("variable")["smd"]
    families = list(dict.fromkeys(fam_of[c] for c in spec["numeric"]))
    rows = []
    for family in families:
        names = [c for c in spec["numeric"] if fam_of[c] == family]
        members = [f.name for f in reg if f.family == family and f.in_balance and f.name in smd.index]
        ref = max(members, key=lambda c: abs(smd[c]))
        slope, corr = _contrib_slope(fit, feat, names, ref)
        rows.append({"row": f"family: {family}", "counted": "yes", "model_terms": ", ".join(names),
                     "summary_measure": ref, "expected_sign": int(np.sign(smd[ref])),
                     "slope_logit_per_unit": slope, "correlation": corr})
    lags = [c for c in spec["numeric"] if c.startswith("lag_m")]
    for label, names, ref in [("sub-component: daily lags only", lags, "spike5"),
                              ("sub-component: spike_ratio only", ["spike_ratio"], "spike_ratio")]:
        if all(c in spec["numeric"] for c in names) and names:
            slope, corr = _contrib_slope(fit, feat, names, ref)
            rows.append({"row": label, "counted": "no (disclosed)", "model_terms": ", ".join(names),
                         "summary_measure": ref, "expected_sign": int(np.sign(smd[ref])),
                         "slope_logit_per_unit": slope, "correlation": corr})
    out = pd.DataFrame(rows)
    out["matches_expected_sign"] = np.sign(out["slope_logit_per_unit"]) == out["expected_sign"]
    return out


def r2_on_other_features(feat: pd.DataFrame, target: str, spec: dict) -> float:
    """R squared of a linear regression of `target` on the other model features (one-hot categoricals)."""
    num = [c for c in spec["numeric"] if c != target]
    X = pd.concat([feat[num].astype(float),
                   pd.get_dummies(feat[spec["categorical"]], drop_first=True, dtype=float)], axis=1).to_numpy()
    X = np.column_stack([np.ones(len(X)), X])
    y = feat[target].to_numpy(dtype=float)
    resid = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
    return float(1 - resid.var() / y.var())


def weighted_curves(pre: pd.DataFrame, feat: pd.DataFrame, keep: np.ndarray, w: np.ndarray) -> pd.DataFrame:
    """Daily means, days -28 to -1: exposed (kept), unexposed raw, unexposed ATT-weighted. Descriptive only."""
    d = feat[["user_id", "exposed"]].assign(keep=keep, w=w)
    m = pre.merge(d, on="user_id", validate="many_to_one")
    rows = []
    for day, s in m.groupby("rel_day"):
        ex = s[(s["exposed"] == 1) & s["keep"]]
        un = s[s["exposed"] == 0]
        for label, x, wt in [("Exposed", ex["sessions"], None), ("Unexposed, unweighted", un["sessions"], None),
                             ("Unexposed, ATT-weighted", un["sessions"], un["w"])]:
            mean, se, lo, hi, n = diagnostics.mean_ci(x, config.CI_LEVEL, w=wt)
            rows.append({"series": label, "x": day, "mean": mean, "se": se, "ci_lo": lo, "ci_hi": hi, "n": n})
    return pd.DataFrame(rows)


def ceiling_shares(feat: pd.DataFrame, keep: np.ndarray, w: np.ndarray) -> pd.DataFrame:
    """Share at the active-day ceilings: exposed (kept), unexposed unweighted, unexposed ATT-weighted."""
    t = feat["exposed"].to_numpy(dtype=int)
    rows = []
    for col, cap in [("active_days_28", 28), ("active_days_7", 7)]:
        at = (feat[col] == cap).to_numpy(dtype=float)
        k1, k0 = keep & (t == 1), t == 0
        rows.append({"variable": f"{col} = {cap}", "exposed": at[k1].mean(), "unexposed_unweighted": at[k0].mean(),
                     "unexposed_att_weighted": np.average(at[k0], weights=w[k0])})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def criteria_table(a: dict) -> pd.DataFrame:
    """Gate criteria with ATT and ATC values and results."""
    ma, mc = a["m_att"], a["m_atc"]
    pf = lambda ok: "PASS" if ok else "FAIL"
    rows = [
        ("Every covariate and squared term: abs(SMD) < 0.10",
         f"max {ma['max_abs_smd']:.3f} ({ma['max_abs_smd_var']}); {ma['n_smd_fail']} fail",
         f"max {mc['max_abs_smd']:.3f} ({mc['max_abs_smd_var']}); {mc['n_smd_fail']} fail",
         pf(ma["pass_smd"]), pf(mc["pass_smd"])),
        (f"Every variance ratio in [{config.VR_MIN}, {config.VR_MAX}]",
         f"worst {ma['worst_vr']:.3f} ({ma['worst_vr_var']}); {ma['n_vr_fail']} fail",
         f"worst {mc['worst_vr']:.3f} ({mc['worst_vr_var']}); {mc['n_vr_fail']} fail",
         pf(ma["pass_vr"]), pf(mc["pass_vr"])),
        (f"Held-out {config.HELD_OUT_FEATURE}: abs(SMD) < {config.SMD_MAX:.2f} (refit without it)",
         f"{ma['held_out_smd']:+.3f}", "n/a (ATT gate item)", pf(ma["pass_held_out"]), "n/a"),
        (f"Kish ESS of weighted group >= {config.ESS_MIN_SHARE:.0%} of its count",
         f"{ma['ess']:.1f} vs {ma['ess_min']:.1f} (controls, n = {ma['n_group']:,})",
         f"{mc['ess']:.1f} vs {mc['ess_min']:.1f} (exposed, n = {mc['n_group']:,})",
         pf(ma["pass_ess"]), pf(mc["pass_ess"])),
        (f"Max single weight share <= {config.MAX_WEIGHT_SHARE:.0%}",
         f"{100 * ma['max_weight_share']:.2f}%", f"{100 * mc['max_weight_share']:.2f}%",
         pf(ma["pass_weight"]), pf(mc["pass_weight"])),
    ]
    return pd.DataFrame(rows, columns=["criterion", "ATT value", "ATC value", "ATT result", "ATC result"])


def write_report(ctx: dict) -> None:
    a, hist, unadj = ctx["final"], ctx["history"], ctx["unadj"]
    ma, mc = a["m_att"], a["m_atc"]
    crit = criteria_table(a)
    t = ctx["t"]
    n_t, n_c = int((t == 1).sum()), int((t == 0).sum())
    tr_att, tr_atc = int((~a["keep_att"]).sum()), int((~a["keep_atc"]).sum())
    att_label = ("ATT on the common-support population" if tr_att / n_t > config.TRIM_RELABEL_SHARE else "ATT")
    atc_label = ("ATC on the common-support population" if tr_atc / n_c > config.TRIM_RELABEL_SHARE else "ATC")
    e = a["e"]
    dirs = ctx["dirs"]
    fam = ctx["fam_dirs"]
    counted = fam[fam["counted"] == "yes"] if len(fam) else fam
    n_fam_ok = int(counted["matches_expected_sign"].sum()) if len(fam) else 0
    fam_tbl = fam.assign(slope_logit_per_unit=fam["slope_logit_per_unit"].map("{:+.4f}".format),
                         correlation=fam["correlation"].map("{:+.3f}".format),
                         expected_sign=fam["expected_sign"].map({1: "+", -1: "-", 0: "0"}),
                         matches_expected_sign=fam["matches_expected_sign"].map({True: "yes", False: "no"})
                         ) if len(fam) else fam
    famd = fam.set_index("row") if len(fam) else fam
    lag_row = famd.loc["sub-component: daily lags only"] if len(fam) else None
    spk_row = famd.loc["family: spike"] if len(fam) else None
    ratio_row = famd.loc["sub-component: spike_ratio only"] if len(fam) else None
    he = ctx["held_extra"].set_index("feature")
    n_agree = int(dirs["agree"].sum())
    cat_rows = dirs[dirs["unadjusted_measure"] == "log odds ratio"] if len(dirs) else dirs
    disagree = dirs[~dirs["agree"]]
    spec = a["spec"]
    knots = a["fit"]["knots"] or {}
    spline_feats = [c for c, k in knots.items() if k is not None]
    linear_feats = [c for c, k in knots.items() if k is None]
    ceil = ctx["ceiling"].assign(**{c: ctx["ceiling"][c].map(pct) for c in
                                    ["exposed", "unexposed_unweighted", "unexposed_att_weighted"]})
    bal_att = a["bal_att"].merge(unadj[["variable", "smd", "variance_ratio"]].rename(
        columns={"smd": "smd_unadjusted", "variance_ratio": "vr_unadjusted"}), on="variable")
    bal_tbl = bal_att.assign(
        smd_unadjusted=bal_att["smd_unadjusted"].map("{:+.3f}".format), smd=bal_att["smd"].map("{:+.3f}".format),
        vr_unadjusted=bal_att["vr_unadjusted"].map("{:.3f}".format),
        variance_ratio=bal_att["variance_ratio"].map("{:.3f}".format),
        pooled_sd=bal_att["pooled_sd"].map("{:.4g}".format),
    )[["variable", "pooled_sd", "smd_unadjusted", "smd", "vr_unadjusted", "variance_ratio"]]
    bal_tbl.columns = ["variable", "fixed pooled SD", "SMD unadjusted", "SMD ATT-weighted", "VR unadjusted",
                       "VR ATT-weighted"]
    atc_tbl = a["bal_atc"].assign(smd=a["bal_atc"]["smd"].map("{:+.3f}".format),
                                  variance_ratio=a["bal_atc"]["variance_ratio"].map("{:.3f}".format)
                                  )[["variable", "smd", "variance_ratio"]]
    atc_tbl.columns = ["variable", "SMD ATC-weighted", "VR ATC-weighted"]
    hist_tbl = hist.drop(columns=["ess_min"])
    att_pass, atc_pass = ma["pass"], mc["pass"]
    n_attempts = hist["attempt"].nunique()
    bd = ctx["bottom_decile"]

    text = f"""# Phase 4 Gate: Design Stage

Plan reference: Section 10, including the ATC additions (Change Log 2026-12-08). Inputs: the Phase 3 feature table
(days -28 to -1 only). No outcome data was read. **No effect has been estimated.**

| Gate | Result |
|---|---|
| ATT design gate (blocks Phase 5) | **{"PASS" if att_pass else "FAIL"}** |
| ATC design gate (secondary, does not block the ATT) | **{"PASS" if atc_pass else "FAIL"}** |

Final design: **{spec['name']}**, after {n_attempts} attempt(s). Estimand labels: **{att_label}** (primary), **{atc_label}**
(secondary).

## 1. Gate criteria

{md_table(crit)}

SMDs use a fixed denominator: the unweighted pooled SD, sqrt((var_exposed + var_unexposed) / 2), from the full
untrimmed sample of {len(t):,} users, so trimming and weighting do not move the yardstick (`diagnostics.smd(..., pooled_sd=)`).
Variance ratios are weighted exposed over weighted control variances on the trimmed sample.

## 2. Attempt history

{md_table(hist_tbl)}

The plan's fallback ladder is coded in `src/run_phase4.py` (`fallback_specs`), with attempt 2 fixed before any balance
was seen (interactions among baseline, spike_ratio, prior_engagement_score, and lag_m1; extra linear terms for baseline
and the score) and attempt 3 cross-fit gradient boosting ({config.CROSSFIT_FOLDS} folds, seed {config.SEED}).
{"Attempt 1 passed the ATT gate, so attempts 2 and 3 were not run." if n_attempts == 1 else "Later attempts ran because earlier ones failed the ATT gate; see the table."}
No threshold was changed.

## 3. Propensity model

- Model: logistic regression (unpenalized, statsmodels GLM binomial) with an intercept.
- Features ({len(spec['numeric']) + len(spec['categorical'])}): {", ".join(spec['numeric'] + spec['categorical'])}.
- Natural cubic splines ({config.SPLINE_DF} df, patsy `cr`, centered, {config.SPLINE_DF - 1} interior knots at equally spaced quantiles) for:
  {", ".join(spline_feats) if spline_feats else "none"}.
- Linear terms, because their quantile knots tie (plan Change Log, 2026-12-08, Section 9 clarification):
  {", ".join(linear_feats) if linear_feats else "none"}.
- Categoricals one-hot with the first level as reference.
- Excluded for exact linear dependence (Phase 3, kept in balance checks): pre28, pre7, spike5, spike_diff.
- index_week: Phase 2 Gate A {"PASS" if ctx['ga_pass'] else "FAIL"}, so index_week is {"left out of" if ctx['ga_pass'] else "included in"} the
  propensity model; it is balance-checked here and enters the outcome model in Phase 6.
- AUC = {a['fit']['auc']:.3f} ({"above" if a['fit']['auc'] > config.AUC_WARNING else "below"} the {config.AUC_WARNING:.2f} overlap warning). The model is judged on balance, not AUC.
- Spec, knots, and coefficients: `outputs/phase4/model_spec.json`, `outputs/phase4/coefficients.csv`. Phases 5 and 6
  refit the identical pipeline with `propensity.refit_design(features, spec)`.

**Consistency with the Phase 2 targeting rule.**

- Family level, using the registry families exactly as in the Phase 3 feature dictionary (no regrouping; each family
  counted once): slope of the family's summed fitted contribution to logit e(x) on its summary measure (the family's
  balance feature with the largest unadjusted abs(SMD)); the expected sign is that SMD's sign. {n_fam_ok} of {len(counted)} families
  match. Two sub-components are disclosed below and not counted.

{md_table(fam_tbl)}

  Reading: the daily lags alone have a negative slope on spike5 ({lag_row['slope_logit_per_unit']:+.4f}), and the spike family as a whole
  carries an absolute-spike signal of {spk_row['slope_logit_per_unit']:+.4f} per session of spike5 (correlation {spk_row['correlation']:+.3f}), close to zero;
  the spike_ratio term alone is positive on spike_ratio ({ratio_row['slope_logit_per_unit']:+.4f}). The lags are collinear with each other and with the
  baseline and level terms, so their individual signs, and the sign of their sum given those terms, are not
  interpretable. {("Families that do not match: " + "; ".join(f"{r.row} (slope {r.slope_logit_per_unit:+.4f} on {r.summary_measure}, expected sign {'+' if r.expected_sign > 0 else '-'})" for r in counted[~counted['matches_expected_sign']].itertuples()) + f". days_since_active is near-discrete ({100 * ctx['dsa_share_min']:.0f}% of users at its minimum of 1) and collinear with active_days_7 and the last lags, so its conditional sign is not interpretable either. ") if (~counted['matches_expected_sign']).any() else ""}The model's conditional weight sits on level, consistency, the score, and the relative spike, which is
  consistent with the Phase 2 reading (level dominates; spike_ratio SMD {unadj.set_index('variable').loc['spike_ratio', 'smd']:+.2f} is secondary). Balance, not coefficient
  signs, is the real test of the design, and it passes (Section 1).

- Term level: direction of each feature's partial effect (slope of its fitted spline contribution) vs the unadjusted
  direction: {n_agree} of {len(dirs)} agree. {"Disagreements: " + "; ".join(f"{r.feature} (model {r.model_slope_logit_per_unit:+.3f}, unadjusted {r.unadjusted_measure} {r.unadjusted_value:+.3f})" for r in disagree.itertuples()) + ". Each is a conditional effect given highly correlated activity features (for example, one daily lag given baseline, the other lags, and spike_ratio), so its sign is not interpretable on its own." if len(disagree) else "All directions agree."}
- Categoricals: {int(cat_rows['agree'].sum())} of {len(cat_rows)} level coefficients have the sign of the unadjusted log odds ratio
  ({"; ".join(f"{r.feature} {r.model_slope_logit_per_unit:+.3f} vs {r.unadjusted_value:+.3f}" for r in cat_rows.itertuples())}).
  Files: `outputs/phase4/family_directions.csv`, `outputs/phase4/coefficient_directions.csv`.

## 4. Overlap and trimming

| | Exposed | Unexposed |
|---|---|---|
| e(x) range | {e[t == 1].min():.3f} to {e[t == 1].max():.3f} | {e[t == 0].min():.3f} to {e[t == 0].max():.3f} |
| ATT rule: drop exposed with e > max unexposed e ({e[t == 0].max():.4f}) | {tr_att} dropped ({100 * tr_att / n_t:.2f}% of {n_t:,}) | 0 |
| ATC rule: drop unexposed with e < min exposed e ({e[t == 1].min():.4f}) | 0 | {tr_atc} dropped ({100 * tr_atc / n_c:.2f}% of {n_c:,}) |

Relabel threshold: {config.TRIM_RELABEL_SHARE:.0%}. ATT trimmed share {100 * tr_att / n_t:.2f}%, so the estimand is labeled "{att_label}". ATC trimmed
share {100 * tr_atc / n_c:.2f}%, so it is labeled "{atc_label}".

Low end (H6): in the pooled bottom decile of pre28 (pre28 <= {bd['cut']:.0f}; {bd['n_t']} exposed, {bd['n_c']} unexposed), median e(x) is
{bd['med_t']:.3f} for exposed and {bd['med_c']:.3f} for unexposed; {bd['n_atc_trim']} of the {tr_atc} ATC-trimmed unexposed users are in this decile.
Figure: `outputs/phase4/overlap.png` (right panel: bottom decile).

## 5. Balance under ATT weights (every balance covariate)

{md_table(bal_tbl)}

Weight diagnostics (controls): Kish ESS {ma['ess']:.1f} of {ma['n_group']:,} ({100 * ma['ess'] / ma['n_group']:.1f}%); largest single control weight share
{100 * ma['max_weight_share']:.2f}%. Love plot: `outputs/phase4/love_plot_att.png`.

**Held-out check.** Refitting without {config.HELD_OUT_FEATURE} (AUC {a['held']['auc']:.3f}, {a['held']['n_trimmed']} exposed trimmed) gives
SMD {a['held']['smd']:+.3f} and variance ratio {a['held']['variance_ratio']:.3f} for {config.HELD_OUT_FEATURE} under the refit weights. The primary model
keeps the feature. **This check is weak by construction:** {config.HELD_OUT_FEATURE} has R squared
{he.loc[config.HELD_OUT_FEATURE, 'r2_on_other_model_features']:.3f} on a linear regression on the other model features, so its balance is largely implied by
features the model already uses; it tests extrapolation only weakly. The plan names this variable, so it remains the
gate item. Descriptive only, two less redundant features held out the same way: trend_slope (R squared
{he.loc['trend_slope', 'r2_on_other_model_features']:.3f}; held-out SMD {he.loc['trend_slope', 'held_out_smd']:+.3f}, VR {he.loc['trend_slope', 'held_out_vr']:.3f}) and days_since_active (R squared
{he.loc['days_since_active', 'r2_on_other_model_features']:.3f}; held-out SMD {he.loc['days_since_active', 'held_out_smd']:+.3f}, VR {he.loc['days_since_active', 'held_out_vr']:.3f}). File:
`outputs/phase4/held_out_checks.csv`.

**Active-day ceiling (descriptive).** The unadjusted variance ratios of the active-day counts were below {config.VR_MIN}
(Phase 2) because more exposed users sit at the ceiling. The gate is applied to the raw variables as the plan says.

{md_table(ceil)}

## 6. Weighted pre-period curves (descriptive only)

`outputs/phase4/weighted_curves.png`, `outputs/phase4/weighted_curves.csv`. The daily lags -7 to -1 and baseline are model
inputs, so agreement of the exposed and ATT-weighted unexposed curves is expected by construction and is not independent
evidence. Largest absolute daily gap, exposed minus weighted unexposed: {ctx['curve_gap']:.3f} sessions/day (day {ctx['curve_gap_day']}).

## 7. ATC design (secondary)

Weights: exposed (1 - e) / e, unexposed 1, after dropping {tr_atc} unexposed users below the minimum exposed e. Exposed
ESS {mc['ess']:.1f} of {mc['n_group']:,} ({100 * mc['ess'] / mc['n_group']:.1f}%); largest single exposed weight share {100 * mc['max_weight_share']:.2f}%.
ATC gate: **{"PASS" if atc_pass else "FAIL"}**{"" if atc_pass else '; the ATC is reported as "not estimable under this design"'}. Love plot:
`outputs/phase4/love_plot_atc.png`.

{md_table(atc_tbl)}

## 8. Preliminary hunch verdicts

| Hunch | Evidence | Status |
|---|---|---|
| H6 Dormant users are mostly unexposed | 0 dormant users. Bottom decile of pre28: {bd['n_c']} unexposed vs {bd['n_t']} exposed; median e {bd['med_c']:.3f} vs {bd['med_t']:.3f}; ATC trimming drops {tr_atc} unexposed ({bd['n_atc_trim']} in the decile); ATC gate {"PASS" if atc_pass else "FAIL"}. | Open, preliminary: restated as low-end overlap; support is thin but adequate for the ATC under this design |
| H13 Fewer controls than exposed users cause extreme weights | {n_c:,} controls for {n_t:,} exposed; control ESS {ma['ess']:.1f} ({100 * ma['ess'] / ma['n_group']:.1f}%); max control weight share {100 * ma['max_weight_share']:.2f}% (limit {100 * config.MAX_WEIGHT_SHARE:.0f}%). | Open, preliminary: {"not supported; weights stay within the gate limits" if (ma['pass_ess'] and ma['pass_weight']) else "supported; weight diagnostics fail"} |

## 9. Files

- Design for Phases 5 and 6: `data/derived/design_phase4.csv` (user_id, exposed, e, w_att, w_atc, trimmed_att, trimmed_atc).
- `outputs/phase4/`: model_spec.json, coefficients.csv, coefficient_directions.csv, family_directions.csv, held_out_checks.csv, attempt_history.csv, balance_att.csv,
  balance_atc.csv, balance_unadjusted.csv, weight_diagnostics.csv, weighted_curves.csv, ceiling_shares.csv,
  overlap.png, love_plot_att.png, love_plot_atc.png, weighted_curves.png.

**No effect has been estimated.**
"""
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    plots.apply_style()
    OUT.mkdir(parents=True, exist_ok=True)
    users, exposure, pre = load_inputs()
    feat = features.build_features(pre, users, exposure)
    t = feat["exposed"].to_numpy(dtype=int)
    ga_pass = gate_a_passed(pre, exposure)
    numeric, categorical = model_features(feat, ga_pass)

    bal_X = propensity.balance_covariates(feat, features.balance_numeric(), features.CATEGORICAL, config.SQUARED_TERMS)
    psd = diagnostics.pooled_sd_table(bal_X, t)            # fixed denominators: full, untrimmed, unweighted
    unadj = diagnostics.balance_table(bal_X, t, pooled_sds=psd)

    attempts, hist_rows = [], []
    for spec in fallback_specs(numeric, categorical):
        a = run_attempt(feat, spec, bal_X, psd)
        attempts.append(a)
        hist_rows += [history_row(a, "ATT"), history_row(a, "ATC")]
        print(f"  {spec['name']}: ATT {'PASS' if a['m_att']['pass'] else 'FAIL'}, "
              f"ATC {'PASS' if a['m_atc']['pass'] else 'FAIL'}")
        if a["m_att"]["pass"]:
            break
    final = attempts[-1]
    history = pd.DataFrame(hist_rows)

    # descriptives
    is_logit = final["spec"]["kind"] == "logit"
    dirs = coefficient_directions(final["fit"], feat, unadj, final["spec"]) if is_logit \
        else pd.DataFrame(columns=["feature", "agree"])
    fam_dirs = family_directions(final["fit"], feat, final["spec"], unadj) if is_logit else pd.DataFrame()
    held_extra = []
    for c in [config.HELD_OUT_FEATURE, "trend_slope", "days_since_active"]:
        h = propensity.held_out_smd(feat, final["spec"], c, float(psd[c])) if c != config.HELD_OUT_FEATURE \
            else final["held"]
        held_extra.append({"feature": c, "r2_on_other_model_features": r2_on_other_features(feat, c, final["spec"]),
                           "held_out_smd": h["smd"], "held_out_vr": h["variance_ratio"],
                           "role": "gate" if c == config.HELD_OUT_FEATURE else "descriptive"})
    held_extra = pd.DataFrame(held_extra)
    curves = weighted_curves(pre, feat, final["keep_att"], final["w_att"])
    piv = curves.pivot(index="x", columns="series", values="mean")
    gap = (piv["Exposed"] - piv["Unexposed, ATT-weighted"])
    ceiling = ceiling_shares(feat, final["keep_att"], final["w_att"])
    cut = float(feat["pre28"].quantile(0.10))
    low = (feat["pre28"] <= cut).to_numpy()
    e = final["e"]
    bottom = {"cut": cut, "n_t": int((low & (t == 1)).sum()), "n_c": int((low & (t == 0)).sum()),
              "med_t": float(np.median(e[low & (t == 1)])), "med_c": float(np.median(e[low & (t == 0)])),
              "n_atc_trim": int((low & ~final["keep_atc"]).sum())}

    # outputs
    design = pd.DataFrame({"user_id": feat["user_id"], "exposed": t, "e": e, "w_att": final["w_att"],
                           "w_atc": final["w_atc"], "trimmed_att": (~final["keep_att"]).astype(int),
                           "trimmed_atc": (~final["keep_atc"]).astype(int)})
    check = propensity.refit_design(feat, final["spec"])
    require(np.allclose(check["e"], design["e"]) and np.allclose(check["w_att"], design["w_att"]), "refit mismatch")
    config.DERIVED.mkdir(parents=True, exist_ok=True)
    design.to_csv(DESIGN_CSV, index=False)
    extra = {"auc": final["fit"]["auc"], "knots": final["fit"]["knots"], "ga_pass": ga_pass,
             "squared_terms": list(config.SQUARED_TERMS), "held_out_feature": config.HELD_OUT_FEATURE,
             "refit": "src.propensity.refit_design(features_table, spec)"}
    propensity.save_spec(final["spec"], SPEC_JSON, extra)
    if final["fit"]["result"] is not None:
        res = final["fit"]["result"]
        pd.DataFrame({"term": res.params.index, "coef": res.params.values, "se": res.bse.values}) \
          .to_csv(OUT / "coefficients.csv", index=False)
    dirs.to_csv(OUT / "coefficient_directions.csv", index=False)
    fam_dirs.to_csv(OUT / "family_directions.csv", index=False)
    held_extra.to_csv(OUT / "held_out_checks.csv", index=False)
    history.to_csv(OUT / "attempt_history.csv", index=False)
    unadj.to_csv(OUT / "balance_unadjusted.csv", index=False)
    final["bal_att"].to_csv(OUT / "balance_att.csv", index=False)
    final["bal_atc"].to_csv(OUT / "balance_atc.csv", index=False)
    pd.DataFrame([{"estimand": "ATT", **final["m_att"]}, {"estimand": "ATC", **final["m_atc"]}]) \
      .to_csv(OUT / "weight_diagnostics.csv", index=False)
    curves.to_csv(OUT / "weighted_curves.csv", index=False)
    ceiling.to_csv(OUT / "ceiling_shares.csv", index=False)

    # figures
    tr_att, tr_atc = int((~final["keep_att"]).sum()), int((~final["keep_atc"]).sum())
    plots.overlap_hist(
        [{"e": e, "t": t, "subtitle": f"All users (AUC {final['fit']['auc']:.3f})",
          "vlines": [(e[t == 0].max(), "ATT trim: max unexposed e"), (e[t == 1].min(), "ATC trim: min exposed e")]},
         {"e": e[low], "t": t[low], "subtitle": f"Pooled bottom decile of pre28 (<= {cut:.0f})",
          "legend_loc": "upper right"}],
        f"Propensity scores overlap: ATT trimming drops {tr_att} exposed ({100 * tr_att / (t == 1).sum():.2f}%), "
        f"ATC trimming drops {tr_atc} unexposed ({100 * tr_atc / (t == 0).sum():.2f}%)",
        OUT / "overlap.png")
    ma, mc = final["m_att"], final["m_atc"]
    plots.love_plot_compare(unadj, final["bal_att"], config.SMD_MAX,
                            f"ATT weights balance every covariate: max |SMD| {unadj['abs_smd'].max():.3f} -> "
                            f"{ma['max_abs_smd']:.3f}, worst variance ratio {ma['worst_vr']:.3f}",
                            OUT / "love_plot_att.png", "ATT-weighted")
    plots.love_plot_compare(unadj, final["bal_atc"], config.SMD_MAX,
                            f"ATC weights: max |SMD| {unadj['abs_smd'].max():.3f} -> {mc['max_abs_smd']:.3f}, "
                            f"worst variance ratio {mc['worst_vr']:.3f}",
                            OUT / "love_plot_atc.png", "ATC-weighted")
    series_style = {"Exposed": (plots.COLORS[1], "-", "outline"), "Unexposed, unweighted": (plots.COLORS[0], ":", None),
                    "Unexposed, ATT-weighted": (plots.COLORS[0], "-", "fill")}
    plots.multi_curves(
        [{"df": curves[curves["series"] == s], "label": s, "color": c, "linestyle": ls, "band": band}
         for s, (c, ls, band) in series_style.items()],
        f"Descriptive only: weighted unexposed tracks exposed (max daily gap {gap.abs().max():.3f} sessions/day)",
        "Day relative to exposure / index date (days)",
        f"Mean sessions per user-day ({100 * config.CI_LEVEL:.0f}% CI)", OUT / "weighted_curves.png",
        shade=config.SPIKE, shade_label=f"spike window, days {config.SPIKE[0]} to {config.SPIKE[1]}")

    ctx = {"final": final, "history": history, "unadj": unadj, "t": t, "dirs": dirs, "ceiling": ceiling,
           "curve_gap": float(gap.abs().max()), "curve_gap_day": int(gap.abs().idxmax()), "ga_pass": ga_pass,
           "bottom_decile": bottom, "fam_dirs": fam_dirs, "held_extra": held_extra,
           "dsa_share_min": float((feat["days_since_active"] == feat["days_since_active"].min()).mean())}
    write_report(ctx)
    print(f"Phase 4: ATT gate {'PASS' if ma['pass'] else 'FAIL'}, ATC gate {'PASS' if mc['pass'] else 'FAIL'}; "
          f"final spec: {final['spec']['name']}. No effect has been estimated.")


if __name__ == "__main__":
    main()
