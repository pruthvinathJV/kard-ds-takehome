"""Post-hoc disclosures (NOT pre-registered). Writes outputs/posthoc/ and reports/posthoc_disclosures.md.

Internal review of Phases 7 and 8 found that a few bootstrap replicates are degenerate: after the propensity
refit, one control receives a very large ATT weight e/(1-e). This script documents that, and reports how the
SD-based Phase 8 z-tests change under two robust alternatives. Every pre-registered number stays as reported;
nothing here replaces a pre-registered result. It also documents why the pre7 sensitivity benchmark is
uninformative (collinearity).

Run from the project root: .venv/bin/python -m src.posthoc_disclosures
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy import stats

from src import config, diagnostics, estimators
from src.run_phase6 import load_real_inputs
from src.run_phase8 import HOLM_ALPHA, TESTS
from src import robustness as R

OUT = config.OUTPUTS / "posthoc"
REPORT = config.REPORTS / "posthoc_disclosures.md"
ROBUST_K = 4.0  # replicates beyond 4 robust SD from the median are flagged


def robust_sd(x) -> float:
    """1.4826 x median absolute deviation (consistent for the SD under normality)."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    return float(1.4826 * np.median(np.abs(x - np.median(x))))


def outlying(x) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    return np.abs(x - np.nanmedian(x)) > ROBUST_K * robust_sd(x)


def replicate_weights(feat: pd.DataFrame, t: np.ndarray, spec: dict, seed: np.random.SeedSequence) -> dict:
    """Rebuild one Phase 6 bootstrap replicate exactly (same resampling as estimators._one_replicate)."""
    rng = np.random.default_rng(seed)
    i1, i0 = np.flatnonzero(t == 1), np.flatnonzero(t == 0)
    idx = np.r_[rng.choice(i1, len(i1), replace=True), rng.choice(i0, len(i0), replace=True)]
    fb, tb = feat.iloc[idx].reset_index(drop=True), t[idx]
    d = estimators.fit_design(fb, tb, spec)
    c = d["keep_att"] & (tb == 0)
    w = d["w_att"][c]
    top = int(np.argmax(w))
    return {"max_control_weight": float(w[top]), "max_control_weight_share": float(w[top] / w.sum()),
            "control_ess": diagnostics.kish_ess(w),
            "top_control_user_id": int(fb.loc[np.flatnonzero(c)[top], "user_id"]),
            "top_control_e": float(d["e"][np.flatnonzero(c)[top]]),
            "n_exposed_trimmed": int(((~d["keep_att"]) & (tb == 1)).sum())}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    inp = load_real_inputs()
    feat, spec = inp["feat"].reset_index(drop=True), inp["spec"]
    t = feat["exposed"].to_numpy(dtype=int)

    # 1. Per-replicate weight diagnostics for the Phase 6 bootstrap (same seeds as Phase 6, 7 and 8).
    seeds = np.random.SeedSequence(config.SEED).spawn(config.N_BOOT)
    reps = Parallel(n_jobs=-1)(delayed(replicate_weights)(feat, t, spec, s) for s in seeds)
    wdiag = pd.DataFrame(reps)
    wdiag.insert(0, "replicate", np.arange(config.N_BOOT))
    boot6 = pd.read_csv(config.OUTPUTS / "phase6" / "bootstrap.csv")
    wdiag["aipw_att"] = boot6["aipw_att"].to_numpy()
    wdiag["aipw_outlying"] = outlying(wdiag["aipw_att"])
    wdiag.to_csv(OUT / "bootstrap_weight_diagnostics.csv", index=False)

    a = boot6["aipw_att"].to_numpy()
    flag = outlying(a)
    lo_all, hi_all = estimators.percentile_ci(a)
    lo_ex, hi_ex = estimators.percentile_ci(a[~flag])
    phase6 = {"n_outlying_replicates": int(flag.sum()), "outlying_replicates": np.flatnonzero(flag).tolist(),
              "aipw_sd": float(np.nanstd(a, ddof=1)), "aipw_robust_sd": robust_sd(a),
              "aipw_ci_all": [lo_all, hi_all], "aipw_ci_excluding_outlying": [lo_ex, hi_ex],
              "max_weight_share_overall": float(wdiag["max_control_weight_share"].max()),
              "n_replicates_weight_share_above_1pct": int((wdiag["max_control_weight_share"] > 0.01).sum()),
              "n_replicates_weight_share_above_10pct": int((wdiag["max_control_weight_share"] > 0.10).sum())}
    worst = wdiag.sort_values("max_control_weight_share", ascending=False).head(5)

    # 2. Phase 8 difference tests: pre-registered SD-based z vs two robust alternatives (post hoc).
    seg_boot = pd.read_csv(config.OUTPUTS / "phase8" / "bootstrap_segments.csv")
    ok = seg_boot[seg_boot["failed"] == 0]
    point = pd.read_csv(config.OUTPUTS / "phase8" / "segment_estimates.csv").set_index("segment")["att"]
    rows = []
    for label, s1, s2 in TESTS:
        diff = float(point[s1] - point[s2])
        draws = (ok[s1] - ok[s2]).to_numpy()
        fl = outlying(draws)
        se_pre, se_rob, se_ex = float(np.std(draws, ddof=1)), robust_sd(draws), float(np.std(draws[~fl], ddof=1))
        lo, hi = estimators.percentile_ci(draws)
        lo_x, hi_x = estimators.percentile_ci(draws[~fl])
        rows.append({"test": label, "difference": diff, "n_outlying_replicates": int(fl.sum()),
                     "se_preregistered": se_pre, "se_robust_mad": se_rob, "se_excluding_outlying": se_ex,
                     "p_preregistered": float(2 * stats.norm.sf(abs(diff / se_pre))),
                     "p_robust_mad": float(2 * stats.norm.sf(abs(diff / se_rob))),
                     "p_excluding_outlying": float(2 * stats.norm.sf(abs(diff / se_ex))),
                     "percentile_ci_lo": lo, "percentile_ci_hi": hi,
                     "percentile_ci_lo_excl": lo_x, "percentile_ci_hi_excl": hi_x})
    tests = pd.DataFrame(rows)
    for col in ["p_preregistered", "p_robust_mad", "p_excluding_outlying"]:
        adj, rej = R.holm(tests[col].to_numpy(), HOLM_ALPHA)
        tests[col.replace("p_", "p_holm_")] = adj
        tests[col.replace("p_", "significant_holm_")] = rej
    tests.to_csv(OUT / "phase8_tests_robust_se.csv", index=False)

    # 3. Matching agreement z-test (Phase 6) with the robust AIPW SD (post hoc).
    m = json.loads((config.OUTPUTS / "phase6" / "matching.json").read_text())
    aipw = float(pd.read_csv(config.OUTPUTS / "phase6" / "reconciliation.csv").set_index("key").loc["aipw_att", "estimate"])
    d_m = aipw - float(m["estimate"])
    z_pre = d_m / np.sqrt(phase6["aipw_sd"] ** 2 + float(m["se"]) ** 2)
    z_rob = d_m / np.sqrt(phase6["aipw_robust_sd"] ** 2 + float(m["se"]) ** 2)

    # 4. pre7 benchmark partial R2 (from the saved Phase 7 bounds table).
    b = pd.read_csv(config.OUTPUTS / "phase7" / "cinelli_hazlett_bounds.csv")
    pre7 = b[b["benchmark"] == "pre7"].iloc[0]
    score = b[b["benchmark"] == "prior_engagement_score"].iloc[0]

    summary = {"phase6": phase6, "matching_z_preregistered": float(z_pre), "matching_z_robust": float(z_rob),
               "pre7_partial_r2_exposure": float(pre7["r2dxj_x"]), "pre7_partial_r2_outcome": float(pre7["r2yxj_dx"]),
               "score_partial_r2_exposure": float(score["r2dxj_x"]), "score_partial_r2_outcome": float(score["r2yxj_dx"])}
    (OUT / "posthoc_summary.json").write_text(json.dumps(summary, indent=1, default=float))
    write_report(summary, worst, tests)
    print(f"Post-hoc disclosures: {phase6['n_outlying_replicates']} outlying AIPW replicates; wrote {REPORT}")


def fmt_p(p: float) -> str:
    return f"{p:.4f}"


def write_report(s: dict, worst: pd.DataFrame, tests: pd.DataFrame) -> None:
    p6 = s["phase6"]
    wrows = "\n".join(
        f"| {int(r.replicate)} | {r.top_control_user_id} | {r.top_control_e:.5f} | {100 * r.max_control_weight_share:.1f}% "
        f"| {r.control_ess:.0f} | {r.aipw_att:+.3f} |" for r in worst.itertuples())
    trows = "\n".join(
        f"| {r.test} | {r.difference:+.3f} | {r.n_outlying_replicates} | {r.se_preregistered:.3f} / {fmt_p(r.p_holm_preregistered)} "
        f"| {r.se_robust_mad:.3f} / {fmt_p(r.p_holm_robust_mad)} | {r.se_excluding_outlying:.3f} / {fmt_p(r.p_holm_excluding_outlying)} "
        f"| {r.percentile_ci_lo:+.3f} to {r.percentile_ci_hi:+.3f} |" for r in tests.itertuples())
    text = f"""# Post-hoc Disclosures (not pre-registered)

Everything in this file was added after the Phase 7 and 8 results, following internal review. **No pre-registered
number changes.** The pre-registered results in `reports/phase6_report.md`, `phase7_report.md` and `phase8_report.md`
stand as reported. Generated by `src/posthoc_disclosures.py`; outputs in `outputs/posthoc/`.

## 1. Degenerate bootstrap replicates

**What happened.** In a few of the 1,000 bootstrap replicates (the same seeds are shared by Phases 6, 7 and 8), the
propensity refit pushes one control user's e(x) close to 1. That control then gets a very large ATT weight e/(1-e).
The common-support rule cannot remove it: a control above every exposed user trims nobody. This is a property of
unbounded ATT weights, not a code error. In the same replicates, the bounded overlap-weight (ATO) estimator behaves
normally (internal review).

**Most extreme replicates** (largest single-control weight share):

| Replicate | Top control (user_id) | Its e(x) | Its share of control weight | Control ESS | AIPW ATT |
|---|---|---|---|---|---|
{wrows}

- Replicates with any single control above 1% of control weight: {p6['n_replicates_weight_share_above_1pct']}; above 10%: {p6['n_replicates_weight_share_above_10pct']}.
- AIPW replicates beyond {ROBUST_K:.0f} robust SD of the median: {p6['n_outlying_replicates']} (replicates {', '.join(map(str, p6['outlying_replicates']))}).
- AIPW bootstrap SD {p6['aipw_sd']:.3f} vs robust SD (1.4826 x MAD) {p6['aipw_robust_sd']:.3f}.

**Effect on the primary interval: negligible.** The pre-registered percentile interval is
{p6['aipw_ci_all'][0]:+.3f} to {p6['aipw_ci_all'][1]:+.3f}; excluding the outlying replicates it is
{p6['aipw_ci_excluding_outlying'][0]:+.3f} to {p6['aipw_ci_excluding_outlying'][1]:+.3f}. Percentile intervals
are insensitive to a handful of extreme draws. SD-based quantities are not.

**Effect on SD-based tests.**
- Phase 6 matching agreement z-test: z = {s['matching_z_preregistered']:+.3f} as pre-registered, {s['matching_z_robust']:+.3f} with the robust SD. The conclusion (agree) is unchanged.
- Phase 8 confirmatory tests use z = difference / bootstrap SD. The table shows the pre-registered result next to two post-hoc robust alternatives (SE / Holm-adjusted p):

| Test | Difference | Outlying replicates | Pre-registered (SD) | Robust SD (MAD) | Excluding outlying | Percentile 95% CI (pre-registered) |
|---|---|---|---|---|---|---|
{trows}

**Reading.**
- The engagement-tier result (high minus low) is significant under every version.
- The exposure-week result is null under every version.
- The spike result is **borderline**. It is not significant under the pre-registered test (Holm p just above 0.05), but it is significant under both robust alternatives, and its pre-registered percentile interval already excludes zero. It is reported as neither a finding nor a null: it is sensitive to a few unstable bootstrap replicates.

## 2. The pre7 sensitivity benchmark is uninformative

In the Cinelli-Hazlett regression, pre7 sits alongside baseline, level and consistency features that almost fully
determine it.
- pre7's partial R2: {s['pre7_partial_r2_exposure']:.4f} with exposure and {s['pre7_partial_r2_outcome']:.4f} with the outcome.
- For comparison, the engagement score's: {s['score_partial_r2_exposure']:.4f} and {s['score_partial_r2_outcome']:.4f}.

So the "1x to 3x pre7" bounds barely move the estimate because of collinearity, not because the estimate is robust
to a strong confounder. The informative sensitivity numbers are:
- the robustness value RV = 28.9%;
- the engagement-score benchmark bounds (`reports/phase7_report.md`).

## 3. Hunch log verdict rules

The verdict rules in `reports/hunch_log.md` were set at Phase 8, after the Phase 7 and 8 results; they are not part
of the pre-registered plan Section 15. Following internal review:
- H2 reads "supported (DiD); immaterial for the AIPW estimate given level features".
- H5 reads "restated: immaterial to the conclusion; timing within day 0 not observable".
- H9 is stated on the pre-specified absolute scale, with the reversed relative pattern noted.
"""
    REPORT.write_text(text)


if __name__ == "__main__":
    main()
