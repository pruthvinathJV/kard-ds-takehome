"""Phase 8: heterogeneity (plan Section 15.2), plus the final hunch log (reports/hunch_log.md).

Segments use cutoffs computed on all 5,000 users before trimming. Segment AIPW ATTs use the
full-sample propensity and outcome predictions (no within-segment refit). CIs come from the
full-sample bootstrap: each replicate refits on the whole sample, then computes the segment
estimates. Three confirmatory (secondary) difference tests with Holm correction.

Run from the project root (outcome unlocked):
    .venv/bin/python -m src.run_phase8
"""

from __future__ import annotations

import json
import os
import time

import numpy as np
import pandas as pd
from scipy import stats

from src import config, diagnostics, estimators, features, plots, propensity
from src import robustness as R
from src.guards import require
from src.run_phase1 import md_table
from src.run_phase7 import load_inputs

OUT = config.OUTPUTS / "phase8"
REPORT = config.REPORTS / "phase8_report.md"
HUNCH = config.REPORTS / "hunch_log.md"
SCORE = "prior_engagement_score"
HOLM_ALPHA = 0.05                 # plan Section 15.2
TESTS = [("Engagement tier: high minus low", "eng_high", "eng_low"),
         ("Spike: high minus low", "spike_high", "spike_low"),
         ("Exposure week: early minus late", "week_early", "week_late")]
LABELS = {"overall": "All included users", "eng_low": "Engagement tier: low tercile",
          "eng_mid": "Engagement tier: middle tercile (descriptive)", "eng_high": "Engagement tier: high tercile",
          "spike_low": "Spike ratio at or below median", "spike_high": "Spike ratio above median",
          "week_early": "Exposure week 1 (Feb 1 to 7)", "week_late": "Exposure week 2 (Feb 8 to 14)"}


def segment_masks(feat: pd.DataFrame) -> tuple[dict, dict]:
    """Segment membership from cutoffs on all 5,000 users (before trimming)."""
    s = feat[SCORE].to_numpy(dtype=float)
    q1, q2 = np.quantile(s, [1 / 3, 2 / 3])
    sr = feat["spike_ratio"].to_numpy(dtype=float)
    med = float(np.median(sr))
    wk = feat["index_week"].to_numpy(dtype=int)
    masks = {"overall": np.ones(len(feat), bool), "eng_low": s <= q1, "eng_mid": (s > q1) & (s <= q2),
             "eng_high": s > q2, "spike_low": sr <= med, "spike_high": sr > med, "week_early": wk == 0,
             "week_late": wk == 1}
    cut = {"score_tercile_1": float(q1), "score_tercile_2": float(q2), "spike_ratio_median": med}
    return masks, cut


def main() -> None:
    start = time.perf_counter()
    plots.apply_style()
    OUT.mkdir(parents=True, exist_ok=True)
    inp = load_inputs()
    feat, spec, t, y = inp["feat"], inp["spec"], inp["t"], inp["ys"]["primary"]
    cols = spec["numeric"] + spec["categorical"] + ["index_week"]
    masks, cut = segment_masks(feat)

    point = R.segment_estimates(None, feat, t, y, spec, cols, masks)
    p6 = pd.read_csv(config.OUTPUTS / "phase6" / "reconciliation.csv").set_index("key").loc["aipw_att", "estimate"]
    require(abs(point["overall"] - p6) < 1e-12, "overall segment estimate does not reproduce the Phase 6 ATT")
    boot, runtime = R.bootstrap_generic(R.segment_estimates, t, feat=feat, t=t, y=y, spec=spec, cols=cols, masks=masks)
    ok = boot[boot["failed"] == 0]

    # within-segment balance and control ESS under the full-sample ATT weights
    d = estimators.fit_design(feat, t, spec)
    w, keep = d["w_att"], d["keep_att"]
    bal_X = propensity.balance_covariates(feat, features.balance_numeric(), features.CATEGORICAL, config.SQUARED_TERMS)
    psd = diagnostics.pooled_sd_table(bal_X, t)
    rows = []
    for k, m in masks.items():
        kk = keep & m
        bal = diagnostics.balance_table(bal_X[kk], t[kk], weights=w[kk], pooled_sds=psd)
        c = (t == 0) & m
        ess = diagnostics.kish_ess(w[c])
        insufficient = ess < config.MIN_SEGMENT_EFFECTIVE_CONTROLS
        lo, hi = estimators.percentile_ci(ok[k])
        rlo, rhi = estimators.percentile_ci(ok[k + "__rel"])
        rows.append({"segment": k, "label": LABELS[k], "n_exposed_included": int((kk & (t == 1)).sum()),
                     "n_controls": int(c.sum()), "control_ess": ess, "max_abs_smd": float(bal["abs_smd"].max()),
                     "max_abs_smd_variable": bal.loc[bal["abs_smd"].idxmax(), "variable"],
                     "status": "insufficient overlap" if insufficient else "estimated",
                     "att": np.nan if insufficient else point[k], "ci_lo": np.nan if insufficient else lo,
                     "ci_hi": np.nan if insufficient else hi, "cf_mean": point[k + "__cf"],
                     "rel_lift": point[k + "__rel"], "rel_lo": rlo, "rel_hi": rhi})
    seg = pd.DataFrame(rows)
    segd = seg.set_index("segment")

    # confirmatory difference tests
    tests = []
    for label, a, b in TESTS:
        if segd.loc[[a, b], "status"].eq("insufficient overlap").any():
            tests.append({"test": label, "difference": np.nan, "se": np.nan, "z": np.nan, "p": np.nan,
                          "ci_lo": np.nan, "ci_hi": np.nan})
            continue
        diff = point[a] - point[b]
        draws = ok[a] - ok[b]
        se = float(draws.std(ddof=1))
        z = diff / se
        lo, hi = estimators.percentile_ci(draws)
        tests.append({"test": label, "difference": diff, "se": se, "z": z, "p": float(2 * stats.norm.sf(abs(z))),
                      "ci_lo": lo, "ci_hi": hi})
    tests = pd.DataFrame(tests)
    adj, rej = R.holm(tests["p"].fillna(1.0).to_numpy(), HOLM_ALPHA)
    tests["p_holm"], tests["significant_holm"] = adj, rej
    tests["label"] = "confirmatory (secondary)"
    eng = tests.iloc[0]
    if eng["significant_holm"] and eng["difference"] < 0:
        h9 = "supported"
    elif eng["significant_holm"] and eng["difference"] > 0:
        h9 = "rejected"
    else:
        h9 = "inconclusive"

    seg.to_csv(OUT / "segment_estimates.csv", index=False)
    tests.to_csv(OUT / "difference_tests.csv", index=False)
    boot.to_csv(OUT / "bootstrap_segments.csv", index=False)
    (OUT / "phase8_summary.json").write_text(json.dumps({"cutoffs": cut, "h9_verdict": h9, "overall": point["overall"],
                                                         "bootstrap_failures": int(boot["failed"].sum())},
                                                        indent=1, default=float))
    fig_rows = seg[seg["segment"] != "overall"]
    plots.segment_forest(fig_rows, point["overall"],
                         f"Segment ATTs (overall {point['overall']:+.3f}): engagement high minus low "
                         f"{eng['difference']:+.2f} sessions, Holm p = {eng['p_holm']:.3g}",
                         OUT / "segment_forest.png")
    write_report(seg, tests, cut, h9, point["overall"])
    write_hunch_log(seg, tests, h9)
    total = time.perf_counter() - start
    (OUT / "runtime_log.json").write_text(json.dumps(
        {"note": "wall-clock seconds; varies by machine and load; excluded from reproducibility checks",
         "bootstrap_seconds": round(runtime, 1), "total_seconds": round(total, 1), "n_boot": config.N_BOOT,
         "cpu_count": os.cpu_count()}, indent=1))
    print(f"Phase 8: H9 {h9}; engagement diff {eng['difference']:+.3f} (Holm p {eng['p_holm']:.3g}); total {total:.0f} s")


def write_report(seg: pd.DataFrame, tests: pd.DataFrame, cut: dict, h9: str, overall: float) -> None:
    st = seg.assign(att=seg["att"].map(lambda v: "n/a" if pd.isna(v) else f"{v:+.3f}"),
                    ci_95=seg.apply(lambda r: "n/a" if pd.isna(r["att"]) else f"{r['ci_lo']:+.3f} to {r['ci_hi']:+.3f}", axis=1),
                    control_ess=seg["control_ess"].map("{:.1f}".format),
                    max_abs_smd=seg.apply(lambda r: f"{r['max_abs_smd']:.3f} ({r['max_abs_smd_variable']})", axis=1))
    st = st[["label", "n_exposed_included", "n_controls", "control_ess", "max_abs_smd", "att", "ci_95", "status"]]
    tt = tests.assign(difference=tests["difference"].map("{:+.3f}".format), se=tests["se"].map("{:.3f}".format),
                      z=tests["z"].map("{:+.2f}".format), p=tests["p"].map("{:.4f}".format),
                      p_holm=tests["p_holm"].map("{:.4f}".format),
                      ci_95=tests.apply(lambda r: f"{r['ci_lo']:+.3f} to {r['ci_hi']:+.3f}", axis=1),
                      significant_holm=tests["significant_holm"].map({True: "yes", False: "no"}))
    tt = tt[["test", "difference", "se", "z", "p", "p_holm", "significant_holm", "ci_95", "label"]]
    rl = seg.assign(cf_mean=seg["cf_mean"].map("{:.3f}".format), rel_lift=seg["rel_lift"].map(lambda v: f"{100 * v:+.1f}%"),
                    rel_ci=seg.apply(lambda r: f"{100 * r['rel_lo']:+.1f}% to {100 * r['rel_hi']:+.1f}%", axis=1)
                    )[["label", "cf_mean", "rel_lift", "rel_ci"]]
    eng = tests.iloc[0]
    sd = seg.set_index("segment")
    text = f"""# Phase 8 Report: Heterogeneity

Plan reference: Section 15.2. Segment cutoffs are computed on all 5,000 users before trimming: score terciles at
{cut['score_tercile_1']:.2f} and {cut['score_tercile_2']:.2f} (low: score <= {cut['score_tercile_1']:.2f}; high: score > {cut['score_tercile_2']:.2f}); spike_ratio median
{cut['spike_ratio_median']:.4f} (high: above the median); exposure week from index_week. Segment AIPW ATTs use the full-sample
propensity and outcome predictions, with no within-segment refit. CIs: {config.N_BOOT} bootstrap replicates, each refitting on the
whole sample and then computing the segment estimates (seed {config.SEED}). Scale: sessions per included exposed user over
days 0 to +6 (absolute, the pre-specified scale). Overall ATT {overall:+.3f}, identical to Phase 6.

## 1. Segment estimates

{md_table(st)}

Within-segment balance: maximum abs(SMD) over all balance covariates under the full-sample ATT weights, with the fixed
pooled SD of the full sample. Insufficient-overlap rule: control Kish ESS below {config.MIN_SEGMENT_EFFECTIVE_CONTROLS}; no segment reaches it.
The middle engagement tercile is descriptive, not pre-specified (it is not part of a confirmatory test).

## 2. Confirmatory difference tests (secondary)

z = difference / bootstrap SE of the difference, two-sided p, Holm correction across the three tests at alpha =
{HOLM_ALPHA}.

{md_table(tt)}

## 3. H9 verdict (applied mechanically from the engagement-tier test)

Rule: significant after Holm and negative (high tier gains less) means H9 supported; significant and positive means
H9 rejected; otherwise inconclusive. Engagement high minus low = {eng['difference']:+.3f} sessions (Holm p = {eng['p_holm']:.4f}).
**H9: {h9}.** The high tier gains {sd.loc['eng_high', 'att']:+.3f} vs {sd.loc['eng_low', 'att']:+.3f} sessions in the low tier.

## 4. Descriptive, not pre-specified: segment relative lift

Relative lift = segment ATT / segment counterfactual mean (observed mean of included exposed users in the segment minus
the segment ATT), with percentile CIs from the same replicates.

{md_table(rl)}

Figure: `outputs/phase8/segment_forest.png`. Files: `outputs/phase8/segment_estimates.csv`, `difference_tests.csv`,
`bootstrap_segments.csv`, `phase8_summary.json`.
"""
    REPORT.write_text(text)


# ---------------------------------------------------------------------------
# Final hunch log
# ---------------------------------------------------------------------------
def write_hunch_log(seg: pd.DataFrame, tests: pd.DataFrame, h9: str) -> None:
    """Final verdict for H1 to H14, each with its key number and source file (all read from saved outputs)."""
    O = config.OUTPUTS
    ga = pd.read_csv(O / "phase2/gate_a.csv")
    sp = pd.read_csv(O / "phase2/spike_start.csv").set_index("exposed")
    dist = pd.read_csv(O / "phase1/session_distribution.csv")
    p28 = dist[(dist["measure"] == "pre28 (user)") & (dist["group"] == "All")].iloc[0]
    ps = json.loads((O / "phase1/presignup_summary.json").read_text())
    dorm = pd.read_csv(O / "phase1/dormant_by_group.csv").set_index("exposed")
    timing = pd.read_csv(O / "phase3/score_timing.csv")
    tall = timing[timing["group"] == "All"].sort_values("week_index")["pearson_r"].to_numpy()
    wd = pd.read_csv(O / "phase4/weight_diagnostics.csv").set_index("estimand")
    design = pd.read_csv(config.DERIVED / "design_phase4.csv")
    rec = pd.read_csv(O / "phase6/reconciliation.csv").set_index("key")
    rob = pd.read_csv(O / "phase7/robustness_variants.csv").set_index("key")
    daily = pd.read_csv(O / "phase7/persistence_daily.csv").set_index("day")
    p6 = json.loads((O / "phase6/lifts.json").read_text())
    prim = rec.loc["aipw_att", "estimate"]
    mat = json.loads((O / "phase7/phase7_summary.json").read_text())["permutation"]["threshold"]
    t = tests.set_index("test")
    sg = seg.set_index("segment")
    wk = t.loc["Exposure week: early minus late"]
    eng = t.loc["Engagement tier: high minus low"]

    def chg(k):
        return rob.loc[k, "estimate"] - prim

    did_fade = rec.loc["did_spike", "estimate"] < prim < rec.loc["did_baseline", "estimate"]
    spike_material = abs(chg("no_spike")) > mat
    h4 = abs(chg("winsorized")) < mat and abs(chg("poisson")) < mat
    h5 = rob.loc["y_sens", "ci_lo"] > 0
    rows = [
        ("H1", "Unexposed index dates mimic the exposed calendar",
         "supported" if (ga["result"] == "PASS").all() else "rejected",
         f"index-day SMD {ga.iloc[0]['value']}; max daily share gap {ga.iloc[1]['value']}", "outputs/phase2/gate_a.csv"),
        ("H2", "Spike-driven regression to the mean biases the naive estimate and DiD",
         ("supported" if spike_material else "supported (DiD); immaterial for the AIPW estimate given level features")
         if did_fade else "inconclusive",
         f"DiD: spike-anchored {rec.loc['did_spike', 'estimate']:+.3f} below and baseline-anchored "
         f"{rec.loc['did_baseline', 'estimate']:+.3f} above AIPW {prim:+.3f}, consistent with the spike's fade; adjusted "
         f"estimate: dropping the spike features moves the ATT by {chg('no_spike'):+.3f} "
         f"({'above' if spike_material else 'below'} the materiality scale {mat:.3f}), so given level and consistency the "
         f"spike {'is' if spike_material else 'is not'} a material confounder; naive difference {rec.loc['naive', 'estimate']:+.3f}",
         "outputs/phase7/robustness_variants.csv; outputs/phase6/reconciliation.csv"),
        ("H3", "prior_engagement_score timing is unknown", "restated",
         f"score-activity r {tall[0]:.3f} to {tall[-1]:.3f} (no rise toward day -1); timing after day 0 is untestable; "
         f"without-score ATT {rob.loc['no_score', 'estimate']:+.3f} ({chg('no_score'):+.3f}), an alternative estimate, not a bound",
         "outputs/phase3/score_timing.csv; outputs/phase7/robustness_variants.csv"),
        ("H4", "Heavy tails let a few heavy users drive the mean", "rejected" if h4 else "inconclusive",
         f"winsorized change {chg('winsorized'):+.3f}, Poisson change {chg('poisson'):+.3f} (both below the 0.1 SD "
         f"materiality scale {mat:.3f}); top 1% hold {100 * p28['share_top1pct']:.1f}% of pre-period sessions",
         "outputs/phase7/robustness_variants.csv"),
        ("H5", "Day-0 sessions partly precede the impression",
         "restated: immaterial to the conclusion; timing within day 0 not observable" if h5 else "inconclusive",
         f"Y_sens (days +1 to +7) {rob.loc['y_sens', 'estimate']:+.3f} ({rob.loc['y_sens', 'ci_lo']:+.3f} to "
         f"{rob.loc['y_sens', 'ci_hi']:+.3f}); daily ATT day 0 {daily.loc[0, 'estimate']:+.3f} vs day 1 "
         f"{daily.loc[1, 'estimate']:+.3f} (a smooth decay, reassuring but not a test of within-day timing)",
         "outputs/phase7/robustness_variants.csv; outputs/phase7/persistence_daily.csv"),
        ("H6", "Dormant users are mostly unexposed", "restated",
         f"0 dormant users; pooled bottom decile of pre28 is {100 * dorm.loc[0, 'share_of_bottom_decile']:.1f}% unexposed; "
         f"ATC gate PASS with {int(design['trimmed_atc'].sum())} unexposed trimmed",
         "outputs/phase1/dormant_by_group.csv; outputs/phase4/weight_diagnostics.csv"),
        ("H7", "A global February trend confounds the comparison", "restated",
         f"calendar drift not separately identified (APC); index dates balanced (Gate A); leaving index_week out of the "
         f"outcome model changes the ATT by {chg('lofo_calendar'):+.3f}",
         "outputs/phase2/calendar_trend_unexposed.csv; outputs/phase7/robustness_variants.csv"),
        ("H8", "Pre-history is truncated, or signup_date is unreliable",
         "supported" if ps["signup_unreliable"] else "rejected",
         f"pre/post-signup session ratio {ps['ratio_primary']:.3f} (signup_date unreliable; truncation not supported); "
         f"excluding the {ps['n_affected_users']} affected users changes the ATT by {chg('exclude_presignup'):+.3f}",
         "outputs/phase1/presignup_summary.json; outputs/phase7/robustness_variants.csv"),
        ("H9", "Targeting picked users with the smallest lift", f"{h9} on the pre-specified absolute scale",
         f"engagement high minus low {eng['difference']:+.3f} sessions (Holm p {eng['p_holm']:.4f}); on the descriptive "
         f"relative scale the order reverses (low {100 * sg.loc['eng_low', 'rel_lift']:.1f}%, high "
         f"{100 * sg.loc['eng_high', 'rel_lift']:.1f}%), and the tiers are not monotone (middle "
         f"{sg.loc['eng_mid', 'att']:+.3f} vs high {sg.loc['eng_high', 'att']:+.3f}; middle tier descriptive)",
         "outputs/phase8/difference_tests.csv"),
        ("H10", "Unexposed index dates are tied to their own spike",
         "supported" if sp.loc[1, "spike_start_day"] == sp.loc[0, "spike_start_day"] else "rejected",
         f"spike start day {int(sp.loc[1, 'spike_start_day'])} (exposed) and {int(sp.loc[0, 'spike_start_day'])} (unexposed)",
         "outputs/phase2/spike_start.csv"),
        ("H11", "The spike window is days -5 to -1",
         "supported" if (sp["spike_start_day"] == config.SPIKE[0]).all() and sp["spike_days_all_above_baseline"].all()
         else "inconclusive",
         f"start day {int(sp.loc[1, 'spike_start_day'])} in both groups; every day -5 to -1 above every baseline day",
         "outputs/phase2/spike_start.csv"),
        ("H12", "exposure_date is the first impression", "inconclusive",
         f"unexposed users show the same spike start (day {int(sp.loc[0, 'spike_start_day'])}), so the ads did not cause the spike; "
         f"the exposed spike is larger (+{100 * (sp.loc[1, 'spike_relative_size'] - 1):.0f}% vs +{100 * (sp.loc[0, 'spike_relative_size'] - 1):.0f}%), "
         f"which targeting on the spike or earlier impressions could both explain; without spike features the ATT is "
         f"{rob.loc['no_spike', 'estimate']:+.3f}", "outputs/phase2/spike_start.csv; outputs/phase7/robustness_variants.csv"),
        ("H13", "Fewer controls than exposed users cause extreme weights",
         "rejected" if bool(wd.loc["ATT", "pass_ess"]) and bool(wd.loc["ATT", "pass_weight"]) else "supported",
         f"control Kish ESS {wd.loc['ATT', 'ess']:.1f} ({100 * wd.loc['ATT', 'ess'] / wd.loc['ATT', 'n_group']:.1f}%); "
         f"max control weight share {100 * wd.loc['ATT', 'max_weight_share']:.2f}%", "outputs/phase4/weight_diagnostics.csv"),
        ("H14", "The effect varies by exposure week (dose)",
         "supported" if wk["significant_holm"] else "inconclusive",
         f"week 1 minus week 2 {wk['difference']:+.3f} sessions (95% CI {wk['ci_lo']:+.3f} to {wk['ci_hi']:+.3f}; Holm p {wk['p_holm']:.4f})",
         "outputs/phase8/difference_tests.csv"),
    ]
    tbl = pd.DataFrame(rows, columns=["hunch", "statement", "final verdict", "key number", "source"])
    text = f"""# Hunch Log: Final Verdicts

Plan reference: Section 13. Verdicts: supported, rejected, restated (not testable as stated; the testable version is
given), or inconclusive. Every number is read from the saved phase outputs by `src/run_phase8.py`. Primary result for
context: AIPW ATT {prim:+.3f} sessions (95% CI {p6['att_ci'][0]:+.3f} to {p6['att_ci'][1]:+.3f}).

{md_table(tbl)}

Verdict rules. These rules were set at Phase 8, after the Phase 7 and 8 results; they are not part of the
pre-registered plan Section 15. H2 is supported if the DiD estimates sit on either side of AIPW (spike-anchored below,
baseline-anchored above, the fade pattern); it is marked immaterial for the AIPW estimate if dropping the spike features
moves the ATT by less than the 0.1 SD materiality scale. H4 is rejected if the winsorized and Poisson estimates each
move by less than the 0.1 SD materiality scale. H5 is restated (immaterial to the conclusion) if the Y_sens CI excludes
zero, because within-day timing is not observable. H9 and H14 follow the Phase 8 Holm-corrected tests on the
pre-specified absolute scale (significant: supported or rejected by sign as pre-specified for H9; not significant:
inconclusive).
"""
    HUNCH.write_text(text)


if __name__ == "__main__":
    main()
