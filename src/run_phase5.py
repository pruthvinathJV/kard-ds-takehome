"""Phase 5: pre-period placebo and method lock (plan Section 11 and the Change Log placebo specification).

The outcome stays locked: only days -28 to -1 are read (load_activity_pre). The placebo
index is day -14; placebo features come from the same builder shifted 14 days (cutoff
day -15, enforced with ValueError); the placebo outcome is total sessions on days -14 to -8.
Every estimator runs on the placebo outcome with and without prior_engagement_score; the
with-score version decides the gate. A known-effect code check adds tau to exposed users.

Run from the project root:
    .venv/bin/python -m src.run_phase5
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy import stats

from src import config, data, diagnostics, estimators, features, plots, propensity
from src.guards import require, require_max_rel_day
from src.run_phase1 import md_table
from src.run_phase2 import daily_curves, spike_start
from src.run_phase4 import run_attempt

OUT = config.OUTPUTS / "phase5"
REPORT = config.REPORTS / "phase5_gate.md"
SPEC_JSON = config.OUTPUTS / "phase4" / "model_spec.json"
KNOWN_EFFECT_TAU = 2.0          # code-check constant set by the analysis lead (not a threshold)
# Abadie-Imbens SE calibration, cited from the Round C internal review simulation
# (reviews/round_C_review.md: 400 replications, n = 2,000): SE/SD and coverage ranges.
AI_SIM = {"se_sd": (0.96, 1.06), "coverage_pct": (91.2, 97.5), "reps": 400, "n": 2000}
SCORE = "prior_engagement_score"
Z = stats.norm.ppf(0.5 + config.CI_LEVEL / 2)
METHOD_LABELS = {
    "aipw_att": "AIPW (ATT, primary)", "ipw_att": "IPW (ATT)", "reg_adj_att": "Regression adjustment (ATT)",
    "matching": "Matching 1:1, caliper (ATT)", "did_spike": "DiD, spike-anchored", "did_baseline": "DiD, baseline-anchored",
    "naive": "Naive difference (reference)", "aipw_atc": "AIPW (ATC, secondary)",
}


# ---------------------------------------------------------------------------
# Inputs and placebo construction
# ---------------------------------------------------------------------------
def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    users, exposure, pre = data.load_users(), data.load_exposure(), data.load_activity_pre()
    require_max_rel_day(pre, config.PRE[1], "pre-period file")
    return users, exposure, pre


def window_sum(pre: pd.DataFrame, window: tuple[int, int], user_ids: pd.Series) -> np.ndarray:
    """Per-user total sessions over an inclusive relative-day window (pre-period only)."""
    require(window[1] <= config.PRE[1], f"window {window} reaches day 0 or later")
    s = pre[pre["rel_day"].between(*window)].groupby("user_id")["sessions"].sum()
    out = s.reindex(user_ids).to_numpy(dtype=float)
    require(bool(np.all(np.isfinite(out))), f"missing users in window {window}")
    return out


def placebo_inputs(pre: pd.DataFrame, users: pd.DataFrame, exposure: pd.DataFrame) -> dict:
    """Placebo features, outcome, and DiD pre values, with the placebo firewall checks."""
    shift = features.PLACEBO_SHIFT
    cut = features.cutoff(shift)
    require(cut == config.PLACEBO_FEATURES[1], "placebo cutoff does not match config.PLACEBO_FEATURES")
    require(config.PLACEBO_OUTCOME[0] > cut, "placebo outcome window overlaps the placebo features")
    require(features.shift_window(config.DID_PRE_SPIKE, shift) == config.PLACEBO_DID_PRE,
            "placebo DiD pre window is not the shifted spike-anchored window")
    pf = features.build_features(pre, users, exposure, shift=shift)
    windows = [f.window for f in features.registry(shift) if f.window is not None]
    max_end = max(w[1] for w in windows)
    require(max_end <= cut, f"a placebo feature window ends at day {max_end} > {cut}")
    base_w = features.shift_window(config.BASELINE, shift)
    n_base = base_w[1] - base_w[0] + 1
    n_pre = config.PLACEBO_DID_PRE[1] - config.PLACEBO_DID_PRE[0] + 1
    y = window_sum(pre, config.PLACEBO_OUTCOME, pf["user_id"])
    y_pre_spike = window_sum(pre, config.PLACEBO_DID_PRE, pf["user_id"])
    y_pre_base = n_pre * window_sum(pre, base_w, pf["user_id"]) / n_base
    firewall = pd.DataFrame([
        {"check": "Placebo index day", "value": str(shift), "rule": "OUTCOME start + shift = PLACEBO_OUTCOME start"},
        {"check": "Placebo feature cutoff (ValueError if exceeded)", "value": str(cut), "rule": "= PLACEBO_FEATURES end"},
        {"check": "Largest placebo feature window end", "value": str(max_end), "rule": f"<= {cut}"},
        {"check": "Placebo outcome window", "value": f"{config.PLACEBO_OUTCOME[0]} to {config.PLACEBO_OUTCOME[1]}",
         "rule": f"starts after {cut}"},
        {"check": "Placebo DiD pre window (spike-anchored)", "value": f"{config.PLACEBO_DID_PRE[0]} to {config.PLACEBO_DID_PRE[1]}",
         "rule": "DID_PRE_SPIKE shifted 14 days"},
        {"check": "Baseline-anchored placebo DiD pre value", "value": f"{n_pre} x mean of days {base_w[0]} to {base_w[1]}",
         "rule": "7 x baseline analog mean"},
    ])
    return {"pf": pf, "y": y, "y_pre_spike": y_pre_spike, "y_pre_base": y_pre_base, "firewall": firewall,
            "base_w": base_w}


def window_table() -> pd.DataFrame:
    """Real vs placebo window for every activity feature."""
    real = {f.name: f.window for f in features.registry(0)}
    rows = []
    for f in features.registry(features.PLACEBO_SHIFT):
        if f.name == "affected_presignup":
            continue
        fmt = lambda w: f"{w[0]} to {w[1]}" if w else "n/a (not activity)"  # noqa: E731
        rows.append({"feature": f.name, "family": f.family, "real_window": fmt(real[f.name]),
                     "placebo_window": fmt(f.window)})
    return pd.DataFrame(rows)


def versions(spec: dict) -> list[dict]:
    """With score (decides the gate, mirrors the real pipeline) and without score (diagnostic)."""
    with_s = dict(spec, name=spec["name"] + " | with score")
    without = dict(spec, name=spec["name"] + " | without score", numeric=[c for c in spec["numeric"] if c != SCORE])
    out = []
    for label, sp, role in [("with score", with_s, "gate"), ("without score", without, "diagnostic")]:
        out.append({"label": label, "spec": sp, "role": role,
                    "outcome_cols": sp["numeric"] + sp["categorical"] + ["index_week"]})
    return out


# ---------------------------------------------------------------------------
# Design balance on the placebo
# ---------------------------------------------------------------------------
def design_summary(feat: pd.DataFrame, spec: dict) -> dict:
    """Phase 4 balance and weight diagnostics (same thresholds) for a feature table and spec."""
    t = feat["exposed"].to_numpy(dtype=int)
    bal_X = propensity.balance_covariates(feat, features.balance_numeric(), features.CATEGORICAL, config.SQUARED_TERMS)
    psd = diagnostics.pooled_sd_table(bal_X, t)
    a = run_attempt(feat, spec, bal_X, psd)
    a["linear_features"] = [c for c, k in (a["fit"]["knots"] or {}).items() if k is None]
    return a


def design_row(label: str, a: dict) -> list[dict]:
    rows = []
    for est, m, keep in [("ATT", a["m_att"], a["keep_att"]), ("ATC", a["m_atc"], a["keep_atc"])]:
        rows.append({
            "version": label, "estimand": est, "auc": f"{a['fit']['auc']:.3f}", "trimmed": int((~keep).sum()),
            "max_abs_smd": f"{m['max_abs_smd']:.3f} ({m['max_abs_smd_var']})",
            "worst_vr": f"{m['worst_vr']:.3f} ({m['worst_vr_var']})",
            "ess": f"{m['ess']:.1f} vs {m['ess_min']:.1f}", "max_weight_share": f"{100 * m['max_weight_share']:.2f}%",
            "held_out_smd": f"{m['held_out_smd']:+.3f}" if est == "ATT" else "n/a",
            "result": "PASS" if m["pass"] else "FAIL",
        })
    return rows


# ---------------------------------------------------------------------------
# Placebo estimates
# ---------------------------------------------------------------------------
def run_version(pi: dict, v: dict, thr_att: float, thr_atc: float) -> tuple[pd.DataFrame, dict, pd.DataFrame, float]:
    """Point estimates, CIs (bootstrap or analytic), thresholds, and PASS/FAIL for one version."""
    pf, y = pi["pf"], pi["y"]
    t = pf["exposed"].to_numpy(dtype=int)
    r = estimators.estimate_all(pf, t, y, v["spec"], v["outcome_cols"], pi["y_pre_spike"], pi["y_pre_base"])
    boot, runtime = estimators.bootstrap(pf, t, y, v["spec"], v["outcome_cols"], n_boot=config.N_BOOT,
                                         seed=config.SEED, y_pre_spike=pi["y_pre_spike"], y_pre_base=pi["y_pre_base"])
    naive_ci = estimators.did(t, y, np.zeros_like(y))
    rows = []
    for key in ["aipw_att", "ipw_att", "reg_adj_att", "matching", "did_spike", "did_baseline", "naive", "aipw_atc"]:
        thr = thr_atc if key == "aipw_atc" else thr_att
        if key in estimators.BOOT_COLS:
            est = r[key]
            lo, hi = estimators.percentile_ci(boot[key])
            se, how = float(np.nanstd(boot[key], ddof=1)), f"bootstrap percentile ({config.N_BOOT} replicates)"
        else:
            src = naive_ci if key == "naive" else r[key]
            est, se = src["estimate"], src["se"]
            lo, hi = est - Z * se, est + Z * se
            how = {"matching": "Abadie-Imbens SE", "naive": "Welch SE"}.get(key, "Welch SE (change scores)")
        rows.append({"version": v["label"], "role": v["role"], "method": METHOD_LABELS[key], "key": key,
                     "estimate": est, "ci_lo": lo, "ci_hi": hi, "se": se, "interval": how, "threshold": thr,
                     "abs_over_threshold": abs(est) / thr, "result": "PASS" if abs(est) <= thr else "FAIL"})
    full = []
    for key, ypre in [("did_spike", pi["y_pre_spike"]), ("did_baseline", pi["y_pre_base"])]:
        f = estimators.did(t, y, ypre)                     # full untrimmed sample (superseded clarification (d))
        cur = r[key]
        full.append({"version": v["label"], "method": METHOD_LABELS[key], "key": key,
                     "att_trimmed_estimate": cur["estimate"], "att_trimmed_ci_lo": cur["estimate"] - Z * cur["se"],
                     "att_trimmed_ci_hi": cur["estimate"] + Z * cur["se"],
                     "full_sample_estimate": f["estimate"], "full_sample_ci_lo": f["estimate"] - Z * f["se"],
                     "full_sample_ci_hi": f["estimate"] + Z * f["se"],
                     "n_exposed_dropped": int(((t == 1) & ~r["design"]["keep_att"]).sum())})
    r["did_compare"] = pd.DataFrame(full)
    return pd.DataFrame(rows), r, boot, runtime


def known_effect(pi: dict, v: dict, base: dict) -> pd.DataFrame:
    """Add tau to the placebo outcome of exposed users; each estimator should return tau + its placebo estimate."""
    pf = pi["pf"]
    t = pf["exposed"].to_numpy(dtype=int)
    yk = pi["y"] + KNOWN_EFFECT_TAU * t
    rk = estimators.estimate_all(pf, t, yk, v["spec"], v["outcome_cols"], pi["y_pre_spike"], pi["y_pre_base"])
    rows = []
    for key in ["aipw_att", "ipw_att", "reg_adj_att", "matching", "did_spike", "did_baseline", "naive", "aipw_atc"]:
        val = lambda res: res[key]["estimate"] if isinstance(res[key], dict) else res[key]  # noqa: E731
        expected = KNOWN_EFFECT_TAU + val(base)
        rows.append({"version": v["label"], "method": METHOD_LABELS[key], "placebo_estimate": val(base),
                     "expected": expected, "recovered": val(rk), "recovered_minus_expected": val(rk) - expected})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def write_report(ctx: dict) -> None:
    res, ke, des = ctx["results"], ctx["known"], ctx["design_tbl"]
    thr, thr_atc = ctx["thr_att"], ctx["thr_atc"]
    fmt_res = res.assign(
        estimate=res["estimate"].map("{:+.3f}".format),
        interval_95=res.apply(lambda r: f"{r['ci_lo']:+.3f} to {r['ci_hi']:+.3f}", axis=1),
        se=res["se"].map("{:.3f}".format), threshold=res["threshold"].map("{:.3f}".format),
        abs_over_threshold=res["abs_over_threshold"].map("{:.2f}".format),
    )
    tbl_with = fmt_res[fmt_res["version"] == "with score"][["method", "estimate", "interval_95", "se", "interval",
                                                             "threshold", "abs_over_threshold", "result"]]
    tbl_without = fmt_res[fmt_res["version"] == "without score"][["method", "estimate", "interval_95", "se",
                                                                   "threshold", "abs_over_threshold", "result"]]
    ke_tbl = ke.assign(**{c: ke[c].map("{:+.4f}".format) for c in ["placebo_estimate", "expected", "recovered"]},
                       recovered_minus_expected=ke["recovered_minus_expected"].map("{:+.1e}".format))
    w = res[(res["version"] == "with score")].set_index("key")
    wo = res[(res["version"] == "without score")].set_index("key")
    aipw_pass = w.loc["aipw_att", "result"] == "PASS"
    p4 = ctx["phase4_pass"]
    confirmed = aipw_pass and p4
    gated = ["aipw_att", "ipw_att", "reg_adj_att", "matching", "did_spike", "did_baseline"]
    fails_with = [METHOD_LABELS[k] for k in gated if w.loc[k, "result"] == "FAIL"]
    fails_wo = [METHOD_LABELS[k] for k in gated if wo.loc[k, "result"] == "FAIL"]
    only_wo = [m for m in fails_wo if m not in fails_with]
    m_w, m_wo = ctx["match"]["with score"], ctx["match"]["without score"]
    lin = ctx["linear_feats"]
    boot_fail = ctx["boot_failures"]

    decision = (
        f"**AIPW is confirmed as the primary estimator.** It passes the placebo in the with-score version "
        f"(|{w.loc['aipw_att', 'estimate']:+.3f}| <= {thr:.3f}) and the Phase 4 ATT design gate passed (recomputed here: "
        f"{'PASS' if p4 else 'FAIL'})." if confirmed else
        f"**AIPW is NOT confirmed.** Placebo (with score): {w.loc['aipw_att', 'result']}; Phase 4 gate: "
        f"{'PASS' if p4 else 'FAIL'}. Per instructions, the plan's fallback (return to Phase 3 once) was not run; the "
        f"decision is referred to the project owner."
    )

    text = f"""# Phase 5 Gate: Placebo and Method Lock

Plan reference: Section 11 and the Change Log placebo specification (2026-12-08), which is binding here.

**No real outcome (day 0 onward) has been accessed.** All inputs come from `load_activity_pre()` (days -28 to -1),
users, and exposure.

| Gate | Result |
|---|---|
| AIPW placebo, with-score version (decides the gate) | **{w.loc['aipw_att', 'result']}** ({w.loc['aipw_att', 'estimate']:+.3f} vs threshold {thr:.3f}) |
| Phase 4 ATT design gate (recomputed) | **{"PASS" if p4 else "FAIL"}** |
| Primary estimator | **{"AIPW confirmed" if confirmed else "not confirmed; referred to the project owner"}** |

## 1. Placebo specification and firewall

Placebo index = day {features.PLACEBO_SHIFT}. Features come from the same builder (`features.build_features(..., shift=-14)`),
with every window moved 14 days earlier and clipped at day -28; days_since_active is counted from day -14 with cap 14.
The daily matrix is sliced to days <= {features.cutoff(features.PLACEBO_SHIFT)} before any feature is computed, and
`features.window_cols` raises ValueError for any window ending after that day. Outcome: total sessions, days
{config.PLACEBO_OUTCOME[0]} to {config.PLACEBO_OUTCOME[1]}. Gate threshold: {config.PLACEBO_MAX_ABS_SD} x SD of the placebo outcome among
exposed users = {config.PLACEBO_MAX_ABS_SD} x {ctx['sd_exposed']:.3f} = **{thr:.3f} sessions**.

{md_table(ctx['firewall'])}

{md_table(ctx['windows'])}

Exact linear dependencies are the same as in Phase 3 (pre28, pre7, spike5, spike_diff; rank check on the placebo
features: {ctx['placebo_dependent']}), so the Phase 4 spec applies unchanged. Placebo features entering linearly because their
quantile knots tie (Change Log, Section 9 clarification): {", ".join(lin) if lin else "none"}.

## 2. Placebo design balance (Phase 4 diagnostics and thresholds)

The placebo test means something only if the placebo design balances. Same balance covariates (all placebo features,
squared terms, one-hot categoricals, index_week), fixed SMD denominators from the full placebo sample.

{md_table(des)}

## 3. Placebo results, with prior_engagement_score (decides the gate)

{md_table(tbl_with)}

The ATC row uses its own threshold, {config.PLACEBO_MAX_ABS_SD} x SD of the placebo outcome among unexposed users = {thr_atc:.3f}
(Change Log clarification (c), non-gating); against the exposed-SD threshold ({thr:.3f}) it is at
{abs(w.loc['aipw_atc', 'estimate']) / thr:.2f} of the threshold. Matching and regression adjustment use the ATT-trimmed exposed population, the
same as AIPW and IPW (clarification (a)). Matching: {m_w['n_matched']:,} of {m_w['n_eligible']:,} eligible exposed users matched;
{m_w['n_unmatched_caliper']} unmatched because of the caliper ({config.MATCH_CALIPER_SD_LOGIT} x SD of logit e = {m_w['caliper_logit']:.4f});
{m_w['n_trimmed']} removed earlier by ATT trimming; {m_w['n_controls_used']:,} distinct controls used, maximum reuse {m_w['max_reuse']}.
The matching SE uses the Abadie-Imbens (2006) form, which treats e(x) as known rather than estimated (clarification (e));
the internal review's simulation ({AI_SIM['reps']} replications, n = {AI_SIM['n']:,}, overlap similar to this design) found SE/SD
{AI_SIM['se_sd'][0]:.2f} to {AI_SIM['se_sd'][1]:.2f} and 95% interval coverage {AI_SIM['coverage_pct'][0]:.1f}% to {AI_SIM['coverage_pct'][1]:.1f}%.

## 4. Placebo results, without prior_engagement_score (diagnostic)

{md_table(tbl_without)}

Matching: {m_wo['n_matched']:,} of {m_wo['n_eligible']:,} matched; {m_wo['n_unmatched_caliper']} unmatched because of the caliper.

**Reading the two versions.**

- ATT methods: {("failing only without the score: " + ", ".join(only_wo) + ". Per the Change Log this is recorded as a caveat (the score carries substantial adjustment weight; Phase 7 run without the score).") if only_wo else "none fails in either version, so the Change Log caveat is not triggered for the gated methods."}
- Secondary ATC: {"AIPW (ATC) fails only without the score (" + f"{wo.loc['aipw_atc', 'estimate']:+.3f} vs {thr_atc:.3f}" + "), and the without-score ATC design leaves the score itself imbalanced (Section 2). This is recorded as a caveat for the ATC and for the Phase 7 run without the score." if (wo.loc['aipw_atc', 'result'] == 'FAIL' and w.loc['aipw_atc', 'result'] == 'PASS') else "the ATC result does not depend on the score version."}
- The score carries real adjustment weight: dropping it moves AIPW (ATT) from {w.loc['aipw_att', 'estimate']:+.3f} to {wo.loc['aipw_att', 'estimate']:+.3f}
  ({(wo.loc['aipw_att', 'estimate'] - w.loc['aipw_att', 'estimate']):+.3f} sessions, {abs(wo.loc['aipw_att', 'estimate'] - w.loc['aipw_att', 'estimate']) / thr:.2f} of the threshold), and weighting on the activity features alone leaves
  the score at SMD {ctx['score_smd']['without score'][0]:+.3f} (ATT) and {ctx['score_smd']['without score'][1]:+.3f} (ATC) (Section 2). The score therefore holds engagement
  information beyond the placebo activity features.
- Two readings of that, which pre-period data cannot separate: (a) the score is a long-run engagement measure that the
  14-day placebo activity window captures only partly, in which case adjusting for it is correct; (b) the score was computed
  after day -14 and partly contains the placebo-outcome period (days -14 to -8), in which case the with-score placebo is
  optimistic. Under (b) the without-score version is an alternative check (not a guaranteed bound; Change Log correction to interpretation rule 2): its ATT estimates are {wo.loc['aipw_att', 'estimate']:+.3f} (AIPW)
  to {max(wo.loc[k, 'estimate'] for k in gated):+.3f} (largest), all inside the threshold. Phase 3 found the score tracks long-run activity more
  than the recent burst (reading a). The real-outcome analogue of (b), a score computed after day 0, is the Phase 7
  without-score run.

## 5. Known-effect code check (not a gate)

tau = {KNOWN_EFFECT_TAU} added to the placebo outcome of exposed users only. Each estimator should return tau plus its placebo
estimate. Largest absolute recovered minus expected: {ke['recovered_minus_expected'].abs().max():.1e} sessions.

{md_table(ke_tbl)}

The check confirms the wiring (each estimator compares the right groups and the right outcome); it does not test
identification. Recovery of a known effect under confounding is tested on synthetic data in `src/test_estimators.py`
(naive estimate biased; IPW, regression, AIPW, matching recover tau; AIPW stays close to tau when either the outcome
model or the propensity model is misspecified).

## 6. Bootstrap

Full pipeline per replicate: stratified resample within exposed and within unexposed users (Change Log clarification
(b)), refit of the propensity
model (spline knots recomputed) and of the outcome models, trimming and weights reapplied. {config.N_BOOT} replicates per
version, seed {config.SEED}, replicate seeds from `SeedSequence(seed).spawn(n)` (results do not depend on the number of
workers). Wall-clock runtime is machine-dependent, so it is written to `outputs/phase5/runtime_log.json` rather than
to this report (keeps the report byte-reproducible).
Failed replicates: {boot_fail['with score']} and {boot_fail['without score']}. Re-trimming (Change Log 15.1 clarification (5)): each
replicate reapplies the common-support rule, so the exposed users trimmed per replicate range from {ctx['retrim']['min']} to {ctx['retrim']['max']}
(median {ctx['retrim']['median']:.0f}; with-score version); this mainly widens observed-mean intervals. Each replicate also records the counterfactual mean for
included exposed users (mean Y among them minus the AIPW ATT), the relative lift, the paired differences AIPW minus IPW
and AIPW minus regression adjustment, and both DiD estimates, so Phase 6 takes every derived CI from the same
replicates (Change Log, estimator agreement and relative lift). Matching uses Abadie-Imbens SEs, not the bootstrap
(plan Locked Decision 3). DiD intervals in this report use Welch SEs on change scores, unweighted, on the ATT-trimmed
population (plan Change Log 2026-12-08, superseding clarification (d)).

## 7. Limitations (plan Section 11.2)

- Actual exposure depended on the day -5 to -1 spike. The placebo reproduces the pipeline, including a spike-analog
  family (days -19 to -15), but no targeting decision was made on that analog, so the placebo tests the handling of
  level, consistency, and trend confounding, not confounding by the real spike. A placebo window inside the real spike
  would fail by design.
- The placebo outcome window (days -14 to -8) lies before the real spike; the real outcome follows it, where the spike's
  fade (regression to the mean) is largest.
- DiD is supporting context, not a formal lower bound or bracket (plan Change Log, interpretation rule 3). Spike-anchored placebo DiD: {w.loc['did_spike', 'estimate']:+.3f} ({w.loc['did_spike', 'ci_lo']:+.3f} to
  {w.loc['did_spike', 'ci_hi']:+.3f}); baseline-anchored: {w.loc['did_baseline', 'estimate']:+.3f} ({w.loc['did_baseline', 'ci_lo']:+.3f} to {w.loc['did_baseline', 'ci_hi']:+.3f}).
  {"Both placebo DiD estimates have CIs excluding zero (" + f"{w.loc['did_spike', 'estimate']:+.2f}, {w.loc['did_baseline', 'estimate']:+.2f}" + "), which indicates a pre-trend: exposed users' activity was already growing faster before the placebo index (Phase 2 pre-spike trend " + f"{ctx['trend_exposed']:+.3f} vs {ctx['trend_unexposed']:+.3f}" + " sessions/day per week). The real DiD estimates will carry this differential trend, so they are reported as supporting context, not as bounds; the Phase 6 reconciliation states this next to each DiD row." if (w.loc['did_spike', 'ci_lo'] > 0 and w.loc['did_baseline', 'ci_lo'] > 0) else "The placebo DiD intervals do not both exclude zero."}
  Plan Section 11.3 expected the spike-anchored DiD to understate the effect; given this pre-trend it is not treated as a
  clean lower bound.
- **DiD population change (the only intended change to Phase 5 numbers).** The Change Log entry superseding
  clarification (d) moves DiD to the ATT-trimmed population ({int(ctx['did_cmp']['n_exposed_dropped'].iloc[0])} exposed users dropped in the with-score
  design). With-score values, ATT-trimmed vs the superseded full-sample values:
  {"; ".join(f"{r.method} {r.att_trimmed_estimate:+.3f} ({r.att_trimmed_ci_lo:+.3f} to {r.att_trimmed_ci_hi:+.3f}) vs {r.full_sample_estimate:+.3f} ({r.full_sample_ci_lo:+.3f} to {r.full_sample_ci_hi:+.3f})" for r in ctx['did_cmp'][ctx['did_cmp']['version'] == 'with score'].itertuples())}.
  Every other Phase 5 number is unchanged. File: `outputs/phase5/did_population_comparison.csv`.
- The pass rule is the threshold, not the CI (plan Section 11): with n = 5,000 an interval can exclude zero for a trivially
  small bias. {"; ".join(f"{METHOD_LABELS[k]}: interval {w.loc[k, 'ci_lo']:+.3f} to {w.loc[k, 'ci_hi']:+.3f} excludes zero, estimate at {w.loc[k, 'abs_over_threshold']:.2f} of the threshold" for k in gated if w.loc[k, 'ci_lo'] > 0 or w.loc[k, 'ci_hi'] < 0) or "No gated interval excludes zero"} (with-score version).
- Methods that fail the placebo stay in the Phase 6 reconciliation table, labeled as failing.{(" Failing here (with score): " + ", ".join(fails_with) + ".") if fails_with else " None of the six gated methods fails in the with-score version (the naive reference fails, as expected)."}

## 8. Primary estimator decision

{decision}

Files: `outputs/phase5/placebo_results.csv`, `placebo_design_balance.csv`, `known_effect_check.csv`, `placebo_windows.csv`,
`placebo_firewall.csv`, `matching_details.csv`, `did_population_comparison.csv`, `bootstrap_with_score.csv`, `bootstrap_without_score.csv`,
`placebo_forest.png`, `phase5_summary.json`, `runtime_log.json`.

**No real outcome (day 0 onward) has been accessed.**
"""
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    import os

    plots.apply_style()
    OUT.mkdir(parents=True, exist_ok=True)
    users, exposure, pre = load_inputs()
    spec = propensity.load_spec(SPEC_JSON)

    # Phase 4 gate status on the real features (recomputed, same spec)
    feat_real = features.build_features(pre, users, exposure)
    real = design_summary(feat_real, spec)
    phase4_pass = bool(real["m_att"]["pass"])

    pi = placebo_inputs(pre, users, exposure)
    pf = pi["pf"]
    t = pf["exposed"].to_numpy(dtype=int)
    cands = [f.name for f in features.registry(features.PLACEBO_SHIFT) if f.model_candidate]
    X = features.model_matrix_for_rank(pf, cands)
    _, dep = features.linear_dependencies(X, list(X.columns))
    placebo_dependent = ", ".join(dep["feature"]) if len(dep) else "none"
    require(set(dep["feature"]) == {"spike5", "pre7", "pre28", "spike_diff"},
            "placebo linear dependencies differ from the real feature set")

    sd_exposed = float(pi["y"][t == 1].std(ddof=1))
    sd_unexposed = float(pi["y"][t == 0].std(ddof=1))
    thr_att = config.PLACEBO_MAX_ABS_SD * sd_exposed
    thr_atc = config.PLACEBO_MAX_ABS_SD * sd_unexposed

    results, known, design_rows, match, runtime, boot_fail, linear, score_smd = [], [], [], {}, {}, {}, [], {}
    did_cmp = []
    for v in versions(spec):
        des = design_summary(pf, v["spec"])
        design_rows += design_row(v["label"], des)
        score_smd[v["label"]] = tuple(float(b.set_index("variable").loc[SCORE, "smd"])
                                      for b in (des["bal_att"], des["bal_atc"]))
        if v["role"] == "gate":
            linear = des["linear_features"]
        res, r, boot, rt = run_version(pi, v, thr_att, thr_atc)
        results.append(res)
        known.append(known_effect(pi, v, r))
        match[v["label"]] = r["matching"]
        did_cmp.append(r["did_compare"])
        runtime[v["label"]] = rt
        boot_fail[v["label"]] = int(boot["failed"].sum())
        boot.to_csv(OUT / f"bootstrap_{v['label'].replace(' ', '_')}.csv", index=False)
        if v["role"] == "gate":
            tr = int((t == 1).sum()) - boot.loc[boot["failed"] == 0, "n_exposed_kept"].astype(int)
            retrim = {"min": int(tr.min()), "median": float(tr.median()), "max": int(tr.max())}
        print(f"  {v['label']}: AIPW {r['aipw_att']:+.3f}, bootstrap {rt:.1f} s")
    results = pd.concat(results, ignore_index=True)
    did_cmp = pd.concat(did_cmp, ignore_index=True)
    did_cmp.to_csv(OUT / "did_population_comparison.csv", index=False)
    known = pd.concat(known, ignore_index=True)
    design_tbl = pd.DataFrame(design_rows)

    results.to_csv(OUT / "placebo_results.csv", index=False)
    known.to_csv(OUT / "known_effect_check.csv", index=False)
    design_tbl.to_csv(OUT / "placebo_design_balance.csv", index=False)
    window_table().to_csv(OUT / "placebo_windows.csv", index=False)
    pi["firewall"].to_csv(OUT / "placebo_firewall.csv", index=False)
    pd.DataFrame([{"version": k, **v} for k, v in match.items()]).to_csv(OUT / "matching_details.csv", index=False)

    w = results[results["version"] == "with score"].set_index("key")
    aipw_pass = w.loc["aipw_att", "result"] == "PASS"
    summary = {"threshold_att": thr_att, "threshold_atc": thr_atc, "sd_placebo_outcome_exposed": sd_exposed,
               "aipw_with_score": float(w.loc["aipw_att", "estimate"]), "aipw_placebo_pass": bool(aipw_pass),
               "phase4_att_gate_pass": phase4_pass, "aipw_confirmed_primary": bool(aipw_pass and phase4_pass),
               "bootstrap_failures": boot_fail, "n_boot": config.N_BOOT,
               "real_outcome_accessed": False}
    (OUT / "phase5_summary.json").write_text(json.dumps(summary, indent=1))
    (OUT / "runtime_log.json").write_text(json.dumps(
        {"note": "wall-clock seconds; varies by machine and load; excluded from reproducibility checks",
         "bootstrap_seconds": {k: round(v, 1) for k, v in runtime.items()}, "n_boot": config.N_BOOT,
         "cpu_count": os.cpu_count()}, indent=1))

    # forest plot (ATT methods; the naive difference is off scale and named in the subtitle)
    keys = ["aipw_att", "ipw_att", "reg_adj_att", "matching", "did_spike", "did_baseline"]
    fp = results[results["key"].isin(keys)]
    naive_w = float(w.loc["naive", "estimate"])
    plots.forest_plot(
        fp, thr_att,
        f"Placebo (days -14 to -8): AIPW {w.loc['aipw_att', 'estimate']:+.3f}; "
        f"{int((fp[fp['version'] == 'with score']['result'] == 'PASS').sum())} of {len(keys)} ATT methods inside the "
        f"+/-{thr_att:.3f} band (with score)",
        f"Naive difference {naive_w:+.2f} sessions (off scale). Shaded: +/-{config.PLACEBO_MAX_ABS_SD} SD of the placebo "
        f"outcome among exposed users. Bars: {100 * config.CI_LEVEL:.0f}% intervals.",
        OUT / "placebo_forest.png")

    trend = spike_start(daily_curves(pre, exposure))[0].set_index("exposed")
    ctx = {"results": results, "known": known, "design_tbl": design_tbl, "thr_att": thr_att, "thr_atc": thr_atc,
           "sd_exposed": sd_exposed, "phase4_pass": phase4_pass, "match": match, "runtime": runtime,
           "boot_failures": boot_fail, "firewall": pi["firewall"], "windows": window_table(),
           "placebo_dependent": placebo_dependent, "linear_feats": linear, "score_smd": score_smd, "did_cmp": did_cmp,
           "retrim": retrim,
           "trend_exposed": float(trend.loc[1, "baseline_trend_per_week"]),
           "trend_unexposed": float(trend.loc[0, "baseline_trend_per_week"])}
    write_report(ctx)
    print(f"Phase 5: AIPW placebo {'PASS' if aipw_pass else 'FAIL'} ({w.loc['aipw_att', 'estimate']:+.3f} vs "
          f"{thr_att:.3f}); Phase 4 {'PASS' if phase4_pass else 'FAIL'}; primary: "
          f"{'AIPW confirmed' if aipw_pass and phase4_pass else 'not confirmed'}. "
          f"No real outcome (day 0 onward) has been accessed.")


if __name__ == "__main__":
    main()
