"""Phase 6: estimation (plan Section 12, Phase 6, and the plan Change Log entries of 2026-12-08).

Two modes share one estimation path; only the inputs differ.
  --mode real    features from data/derived/features.csv (days -28 to -1); outcome Y = total
                 sessions, days 0 to +6, from data.load_activity_full(). That loader raises
                 OutcomeLockedError while config.OUTCOME_UNLOCKED is False. Writes outputs/phase6/
                 and reports/phase6_report.md.
  --mode dryrun  placebo features and placebo outcome (days -14 to -8), exactly as in Phase 5.
                 Writes outputs/phase6_dryrun/ and reports/phase6_dryrun.md. With
                 --known-effect TAU, tau is added to exposed users' placebo outcome (code check)
                 and the outputs go to outputs/phase6_dryrun_known_effect/.

Run from the project root:
    .venv/bin/python -m src.run_phase6 --mode dryrun
    .venv/bin/python -m src.run_phase6 --mode dryrun --known-effect 2.0
    .venv/bin/python -m src.run_phase6 --mode real          # only after the documented unlock
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from src import config, data, estimators, features, plots, propensity
from src.guards import require
from src.run_phase1 import md_table
from src.run_phase5 import design_summary, placebo_inputs, window_sum

SPEC_JSON = config.OUTPUTS / "phase4" / "model_spec.json"
DESIGN_CSV = config.DERIVED / "design_phase4.csv"
FEATURES_CSV = config.DERIVED / "features.csv"
PHASE5_RESULTS = config.OUTPUTS / "phase5" / "placebo_results.csv"
PHASE5_SUMMARY = config.OUTPUTS / "phase5" / "phase5_summary.json"
Z = stats.norm.ppf(0.5 + config.CI_LEVEL / 2)
REAL_MODE_LINE = "Primary estimator and all specifications were fixed before the outcome was accessed (see plan Change Log)."
DRYRUN_LINE = "No real outcome (day 0 onward) has been accessed."
# Agreement-test materiality and investigation protocol (plan Change Log, last entry, fixed before unlock)
MATERIAL_SD = config.PLACEBO_MAX_ABS_SD   # material if abs(difference) > 0.1 x SD(Y, included exposed): placebo scale
WEIGHT_CAP_PCT = 0.99                     # diagnostic (a): control weights capped at their 99th percentile
N_PS_BINS = 5                             # diagnostic (b): propensity-score quintiles
RECON_ORDER = ["naive", "reg_adj_att", "matching", "ipw_att", "aipw_att"]
DID_ORDER = ["did_spike", "did_baseline"]
LABELS = {"naive": "Naive difference", "reg_adj_att": "Regression adjustment (ATT)",
          "matching": "Matching 1:1 on logit e, caliper (ATT)", "ipw_att": "IPW, ATT weights",
          "aipw_att": "AIPW (ATT, primary)", "aipw_atc": "AIPW (ATC, secondary)",
          "did_spike": "DiD, spike-anchored (supporting context)",
          "did_baseline": "DiD, baseline-anchored (supporting context)"}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def base_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    users, exposure, pre = data.load_users(), data.load_exposure(), data.load_activity_pre()
    return users, exposure, pre, propensity.load_spec(SPEC_JSON)


def real_features(pre: pd.DataFrame, users: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    """Features from data/derived/features.csv, verified equal to a rebuild from the pre-period file."""
    feat = pd.read_csv(FEATURES_CSV)
    rebuilt = features.build_features(pre, users, exposure)
    require(list(feat.columns) == list(rebuilt.columns) and len(feat) == len(rebuilt),
            "features.csv does not match the feature builder's columns")
    num = [c for c in feat.columns if c not in features.CATEGORICAL]
    require(np.allclose(feat[num].to_numpy(float), rebuilt[num].to_numpy(float), rtol=0, atol=1e-12)
            and (feat[features.CATEGORICAL].to_numpy() == rebuilt[features.CATEGORICAL].to_numpy()).all(),
            "features.csv differs from a rebuild from days -28 to -1")
    return feat


def load_real_inputs() -> dict:
    """Real mode inputs. The outcome loader runs first and raises OutcomeLockedError while locked."""
    act = data.load_activity_full()                      # raises while config.OUTCOME_UNLOCKED is False
    users, exposure, pre, spec = base_inputs()
    feat = real_features(pre, users, exposure)
    ids = feat["user_id"]
    out = act[act["rel_day"].between(*config.OUTCOME)]
    n_days = config.OUTCOME[1] - config.OUTCOME[0] + 1
    counts = out.groupby("user_id").size().reindex(ids)
    require(bool((counts == n_days).all()), f"every user must have exactly {n_days} outcome days")
    y = out.groupby("user_id")["sessions"].sum().reindex(ids).to_numpy(dtype=float)
    n_base = config.BASELINE[1] - config.BASELINE[0] + 1
    n_pre = config.DID_PRE_SPIKE[1] - config.DID_PRE_SPIKE[0] + 1
    design = propensity.refit_design(feat, spec)
    saved = pd.read_csv(DESIGN_CSV)
    require(np.allclose(design["e"], saved["e"]) and np.allclose(design["w_att"], saved["w_att"]),
            "refit design differs from data/derived/design_phase4.csv")
    return {"mode": "real", "feat": feat, "feat_real": feat, "y": y, "spec": spec,
            "y_pre_spike": window_sum(pre, config.DID_PRE_SPIKE, ids),
            "y_pre_base": n_pre * window_sum(pre, config.BASELINE, ids) / n_base,
            "outcome_label": f"total sessions, days {config.OUTCOME[0]} to +{config.OUTCOME[1]}",
            "spike_window": config.DID_PRE_SPIKE, "base_window": config.BASELINE, "tau": 0.0}


def load_dryrun_inputs(tau: float = 0.0) -> dict:
    """Dry-run inputs: placebo features and outcome exactly as in Phase 5 (optionally plus tau for exposed)."""
    users, exposure, pre, spec = base_inputs()
    pi = placebo_inputs(pre, users, exposure)
    t = pi["pf"]["exposed"].to_numpy(dtype=int)
    return {"mode": "dryrun", "feat": pi["pf"], "feat_real": real_features(pre, users, exposure),
            "y": pi["y"] + tau * t, "y_base": pi["y"], "spec": spec,
            "y_pre_spike": pi["y_pre_spike"], "y_pre_base": pi["y_pre_base"],
            "outcome_label": f"placebo outcome, total sessions, days {config.PLACEBO_OUTCOME[0]} to {config.PLACEBO_OUTCOME[1]}",
            "spike_window": config.PLACEBO_DID_PRE, "base_window": pi["base_w"], "tau": tau}


# ---------------------------------------------------------------------------
# Estimation (identical for both modes)
# ---------------------------------------------------------------------------
def gate_status(feat_real: pd.DataFrame, spec: dict) -> dict:
    """Phase 4 gates recomputed on the real features, and the Phase 5 method lock."""
    des = design_summary(feat_real, spec)
    p5 = json.loads(PHASE5_SUMMARY.read_text())
    return {"att_gate": bool(des["m_att"]["pass"]), "atc_gate": bool(des["m_atc"]["pass"]),
            "aipw_confirmed": bool(p5["aipw_confirmed_primary"]), "aipw_placebo": p5["aipw_with_score"],
            "placebo_threshold": p5["threshold_att"]}


def estimate(inp: dict) -> dict:
    """Point estimates, bootstrap, agreement tests, lifts. Same code path in every mode."""
    feat, y, spec = inp["feat"], inp["y"], inp["spec"]
    t = feat["exposed"].to_numpy(dtype=int)
    cols = spec["numeric"] + spec["categorical"] + ["index_week"]
    r = estimators.estimate_all(feat, t, y, spec, cols, inp["y_pre_spike"], inp["y_pre_base"])
    boot, runtime = estimators.bootstrap(feat, t, y, spec, cols, n_boot=config.N_BOOT, seed=config.SEED,
                                         y_pre_spike=inp["y_pre_spike"], y_pre_base=inp["y_pre_base"])
    d = r["design"]
    k1 = d["keep_att"] & (t == 1)
    n_kept = int(k1.sum())
    mean_obs = float(y[k1].mean())
    aipw = r["aipw_att"]
    cf = mean_obs - aipw
    ci = lambda col: estimators.percentile_ci(boot[col])  # noqa: E731
    se_boot = lambda col: float(np.nanstd(boot[col], ddof=1))  # noqa: E731

    rows = {}
    for k in ["naive", "reg_adj_att", "matching", "ipw_att", "aipw_att", "aipw_atc", "did_spike", "did_baseline"]:
        if k in estimators.BOOT_COLS:
            lo, hi = ci(k)
            rows[k] = {"estimate": r[k], "ci_lo": lo, "ci_hi": hi, "se": se_boot(k),
                       "interval": f"bootstrap percentile, {config.N_BOOT} replicates"}
        else:
            src = estimators.did(t, y, np.zeros_like(y)) if k == "naive" else r[k]
            rows[k] = {"estimate": src["estimate"], "ci_lo": src["estimate"] - Z * src["se"],
                       "ci_hi": src["estimate"] + Z * src["se"], "se": src["se"],
                       "interval": "Abadie-Imbens SE" if k == "matching" else "Welch SE"}

    agree = []
    for k, col in [("ipw_att", "diff_aipw_ipw"), ("reg_adj_att", "diff_aipw_ra")]:
        lo, hi = ci(col)
        diff = aipw - r[k]
        agree.append({"comparison": f"AIPW minus {LABELS[k]}", "difference": diff, "ci_lo": lo, "ci_hi": hi,
                      "test": "paired bootstrap of the difference (same replicates)",
                      "result": "disagree" if (lo > 0 or hi < 0) else "agree"})
    se_m = r["matching"]["se"]
    diff_m = aipw - r["matching"]["estimate"]
    se_diff = float(np.sqrt(se_boot("aipw_att") ** 2 + se_m**2))
    z = diff_m / se_diff
    agree.append({"comparison": f"AIPW minus {LABELS['matching']}", "difference": diff_m,
                  "ci_lo": diff_m - Z * se_diff, "ci_hi": diff_m + Z * se_diff,
                  "test": f"z-test, sqrt(SE_AIPW^2 + SE_match^2); z = {z:+.2f}; lenient (ignores positive correlation)",
                  "result": "disagree" if abs(z) > Z else "agree"})

    material_thr = MATERIAL_SD * float(np.std(y[k1], ddof=1))
    for row in agree:
        row["material"] = materiality(row["difference"], row["result"] == "disagree", material_thr)

    lifts = {"att": aipw, "att_ci": ci("aipw_att"), "observed_mean": mean_obs,
             "observed_mean_ci": ci("mean_y_exposed_kept"), "cf_mean": cf, "cf_mean_ci": ci("cf_mean_att"),
             "rel_lift": aipw / cf, "rel_lift_ci": ci("rel_lift"), "n_included": n_kept,
             "incremental": aipw * n_kept,
             "incremental_ci": (ci("aipw_att")[0] * n_kept, ci("aipw_att")[1] * n_kept)}
    return {"r": r, "boot": boot, "runtime": runtime, "rows": rows, "agree": pd.DataFrame(agree), "lifts": lifts,
            "material_thr": material_thr, "design": d, "cols": cols,
            "n_trimmed_att": int(((t == 1) & ~d["keep_att"]).sum()), "n_exposed": int((t == 1).sum()),
            "n_trimmed_atc": int(((t == 0) & ~d["keep_atc"]).sum()), "n_unexposed": int((t == 0).sum())}


def materiality(difference: float, disagree: bool, threshold: float) -> str:
    """Change Log rule (1): a significant disagreement is material only if abs(difference) > threshold."""
    if not disagree:
        return "n/a (agree)"
    return "yes" if abs(difference) > threshold else "no"


def investigation_diagnostics(feat: pd.DataFrame, t, y, spec: dict, cols: list[str], design: dict,
                              cap_pct: float = WEIGHT_CAP_PCT, n_bins: int = N_PS_BINS,
                              squared_terms: tuple[str, ...] = config.SQUARED_TERMS) -> dict:
    """The three pre-set diagnostics of the Change Log investigation protocol (point estimates).

    (a) IPW and AIPW with control ATT weights capped at their cap_pct quantile.
    (b) AIPW, IPW, and regression adjustment within propensity-score bins (quantiles of e
        among included exposed users; controls assigned to the same bins), with the
        exposed-share (ATT) weighted average across bins.
    (c) AIPW and regression adjustment with the outcome model refit including squared terms
        of config.SQUARED_TERMS.
    The primary estimator is not changed by any of these.
    """
    feat = feat.reset_index(drop=True)
    t, y = np.asarray(t, dtype=int), np.asarray(y, dtype=float)
    c = t == 0
    k1 = design["keep_att"] & (t == 1)
    base_ipw = estimators.ipw_att(feat, t, y, spec, design=design)
    base_aipw = estimators.aipw_att(feat, t, y, spec, cols, design=design)
    base_ra = estimators.reg_adj_att(feat, t, y, cols, keep=design["keep_att"])

    # (a) capped control weights
    w = design["w_att"]
    cap = float(np.quantile(w[c], cap_pct))
    w_cap = np.where(c, np.minimum(w, cap), w)
    d_cap = dict(design, w_att=w_cap)
    capped = pd.DataFrame([
        {"estimator": "IPW", "uncapped": base_ipw, "capped": estimators.ipw_att(feat, t, y, spec, design=d_cap)},
        {"estimator": "AIPW", "uncapped": base_aipw, "capped": estimators.aipw_att(feat, t, y, spec, cols, design=d_cap)},
    ])
    capped["change"] = capped["capped"] - capped["uncapped"]
    capped["cap_value"] = cap
    capped["n_controls_capped"] = int((c & (w > cap)).sum())

    # (b) propensity-score bins
    e = design["e"]
    edges = np.quantile(e[k1], np.linspace(0, 1, n_bins + 1)[1:-1])
    b = np.searchsorted(edges, e, side="right")
    m0 = estimators.ols_fit_predict(estimators.outcome_matrix(feat, cols), y, c)
    r0 = y - m0
    rows = []
    for q in range(n_bins):
        ex, co = k1 & (b == q), c & (b == q)
        wq = w[co]
        has_c = co.sum() > 0 and wq.sum() > 0
        rows.append({
            "bin": q + 1, "e_range": f"{e[ex].min():.3f} to {e[ex].max():.3f}", "n_exposed": int(ex.sum()),
            "n_controls": int(co.sum()), "control_ess": float(wq.sum() ** 2 / np.sum(wq**2)) if has_c else 0.0,
            "aipw": float(r0[ex].mean() - np.sum(wq * r0[co]) / wq.sum()) if has_c else np.nan,
            "ipw": float(y[ex].mean() - np.sum(wq * y[co]) / wq.sum()) if has_c else np.nan,
            "reg_adj": float(r0[ex].mean()),
        })
    bins = pd.DataFrame(rows)
    share = bins["n_exposed"] / bins["n_exposed"].sum()
    avg = {"bin": "ATT-weighted average", "e_range": "", "n_exposed": int(bins["n_exposed"].sum()),
           "n_controls": int(bins["n_controls"].sum()), "control_ess": np.nan,
           **{k: float(np.nansum(share * bins[k])) for k in ("aipw", "ipw", "reg_adj")}}
    bins = pd.concat([bins, pd.DataFrame([avg])], ignore_index=True)
    bins["aipw_minus_ipw"] = bins["aipw"] - bins["ipw"]
    bins["aipw_minus_reg_adj"] = bins["aipw"] - bins["reg_adj"]

    # (c) outcome model with squared terms
    sq = {f"{v}_sq": feat[v].astype(float) ** 2 for v in squared_terms}
    feat2 = feat.assign(**sq)
    cols2 = cols + list(sq)
    squared = pd.DataFrame([
        {"estimator": "AIPW", "linear_outcome_model": base_aipw,
         "with_squared_terms": estimators.aipw_att(feat2, t, y, spec, cols2, design=design)},
        {"estimator": "Regression adjustment", "linear_outcome_model": base_ra,
         "with_squared_terms": estimators.reg_adj_att(feat2, t, y, cols2, keep=design["keep_att"])},
    ])
    squared["change"] = squared["with_squared_terms"] - squared["linear_outcome_model"]
    squared["squared_terms"] = ", ".join(sq)
    return {"capped": capped, "bins": bins, "squared": squared}


def reconciliation(res: dict, inp: dict, placebo: pd.DataFrame | None) -> pd.DataFrame:
    """Reconciliation table: naive, RA, matching, IPW, AIPW; then the DiD estimates as a separate context block."""
    sw, bw = inp["spike_window"], inp["base_window"]
    adjusts = {
        "naive": "nothing (difference in means)",
        "reg_adj_att": "pre-period features and index week, through a linear outcome model fit on unexposed users",
        "matching": "propensity score e(x) from the pre-period features: nearest unexposed user on logit e",
        "ipw_att": "propensity score e(x): unexposed users weighted by e/(1-e)",
        "aipw_att": "both: propensity weights and the linear outcome model (doubly robust)",
        "did_spike": f"stable user differences, using the sum over days {sw[0]} to {sw[1]} as the pre value; no covariates; "
                     f"ATT-trimmed population",
        "did_baseline": f"stable user differences, using 7 x the mean of days {bw[0]} to {bw[1]} as the pre value; no "
                        f"covariates; ATT-trimmed population",
    }
    p5 = placebo.set_index("key") if placebo is not None else None
    rows = []
    for block, keys in [("estimators", RECON_ORDER), ("DiD, supporting context", DID_ORDER)]:
        for k in keys:
            row = res["rows"][k]
            note = ""
            if p5 is not None and k in p5.index:
                note = f"Phase 5 placebo {p5.loc[k, 'estimate']:+.3f}: {p5.loc[k, 'result']}"
                if k in DID_ORDER:
                    note += (f"; placebo interval {p5.loc[k, 'ci_lo']:+.3f} to {p5.loc[k, 'ci_hi']:+.3f} indicates a pre-trend "
                             f"this estimate carries; not a formal bound")
            rows.append({"block": block, "method": LABELS[k], "key": k, "estimate": row["estimate"],
                         "ci_lo": row["ci_lo"], "ci_hi": row["ci_hi"], "interval": row["interval"],
                         "adjusts_for": adjusts[k], "placebo_note": note})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def retrim_stats(boot: pd.DataFrame, n_exposed: int) -> dict:
    """Exposed users re-trimmed per bootstrap replicate (common-support rule reapplied each time)."""
    b = boot[boot["failed"] == 0]
    trimmed = n_exposed - b["n_exposed_kept"].astype(int)
    return {"min": int(trimmed.min()), "median": float(trimmed.median()), "max": int(trimmed.max()),
            "corr_obs": float(np.corrcoef(trimmed, b["mean_y_exposed_kept"])[0, 1]),
            "corr_att": float(np.corrcoef(trimmed, b["aipw_att"])[0, 1])}


def diagnostics_section(diag: dict | None, n_mat: int, forced: bool) -> str:
    """Report text for the investigation diagnostics (Section 5a)."""
    if diag is None:
        return "\nNo disagreement is material, so the investigation diagnostics were not triggered.\n"
    why = ("Run because the diagnostics were forced with `--force-diagnostics` (code-path check; no disagreement is "
           "material)." if forced and n_mat == 0 else "Run because at least one disagreement is material.")
    cap = diag["capped"].assign(**{k: diag["capped"][k].map("{:+.3f}".format) for k in ("uncapped", "capped", "change")},
                                cap_value=diag["capped"]["cap_value"].map("{:.3f}".format))
    bins = diag["bins"].copy()
    for k in ("aipw", "ipw", "reg_adj", "aipw_minus_ipw", "aipw_minus_reg_adj"):
        bins[k] = bins[k].map(lambda v: "n/a" if pd.isna(v) else f"{v:+.3f}")
    bins["control_ess"] = bins["control_ess"].map(lambda v: "" if pd.isna(v) else f"{v:.1f}")
    sq = diag["squared"].assign(**{k: diag["squared"][k].map("{:+.3f}".format)
                                   for k in ("linear_outcome_model", "with_squared_terms", "change")})
    return f"""
### 5a. Investigation diagnostics (Change Log protocol)

{why} The primary estimator does not change.

(a) Control weights capped at their {100 * WEIGHT_CAP_PCT:.0f}th percentile:

{md_table(cap)}

(b) Estimates within propensity-score quintiles (quintiles of e among included exposed users; ATT-weighted average =
exposed-share weighted):

{md_table(bins)}

(c) Outcome model refit with squared terms of config.SQUARED_TERMS:

{md_table(sq)}
"""


def write_report(path: Path, out: Path, inp: dict, res: dict, gates: dict, recon: pd.DataFrame,
                 repro: pd.DataFrame | None, known: pd.DataFrame | None, diag: dict | None = None,
                 forced: bool = False) -> None:
    rows, L, ag = res["rows"], res["lifts"], res["agree"]
    att, atc = rows["aipw_att"], rows["aipw_atc"]
    t_share = res["n_trimmed_att"] / res["n_exposed"]
    att_label = "ATT on the common-support population" if t_share > config.TRIM_RELABEL_SHARE else "ATT"
    c_share = res["n_trimmed_atc"] / res["n_unexposed"]
    atc_label = "ATC on the common-support population" if c_share > config.TRIM_RELABEL_SHARE else "ATC"
    m = res["r"]["matching"]
    real = inp["mode"] == "real"
    title = "Phase 6 Report: Estimation" if real else "Phase 6 Dry Run (placebo outcome)"
    banner = REAL_MODE_LINE if real else (
        f"**DRY RUN.** Placebo features and placebo outcome from Phase 5 replace the real inputs. {DRYRUN_LINE}"
        + (f" A known effect tau = {inp['tau']} was added to exposed users' placebo outcome (code check)." if inp["tau"] else ""))
    rec_tbl = recon.assign(estimate=recon["estimate"].map("{:+.3f}".format),
                           ci_95=recon.apply(lambda r: f"{r['ci_lo']:+.3f} to {r['ci_hi']:+.3f}", axis=1)
                           )[["block", "method", "estimate", "ci_95", "interval", "adjusts_for", "placebo_note"]]
    ag_tbl = ag.assign(difference=ag["difference"].map("{:+.3f}".format),
                       ci_95=ag.apply(lambda r: f"{r['ci_lo']:+.3f} to {r['ci_hi']:+.3f}", axis=1)
                       )[["comparison", "difference", "ci_95", "test", "result", "material"]]
    n_dis = int((ag["result"] == "disagree").sum())
    n_mat = int((ag["material"] == "yes").sum())
    rt = retrim_stats(res["boot"], res["n_exposed"])
    diag_text = diagnostics_section(diag, n_mat, forced)
    unit = "sessions per included exposed user over the 7-day window"
    placebo_did = pd.read_csv(PHASE5_RESULTS)
    pd_w = placebo_did[placebo_did["version"] == "with score"].set_index("key")
    dcmp = pd.read_csv(config.OUTPUTS / "phase5" / "did_population_comparison.csv")
    dc = dcmp[dcmp["version"] == "with score"].set_index("key")

    text = f"""# {title}

{banner}

Outcome: {inp['outcome_label']}. Plan reference: Section 12 (Phase 6) and the Change Log entries of 2026-12-08
(implementation clarifications (a) to (e); estimator agreement and relative lift).

## 1. Gate statement

| Prerequisite | Result |
|---|---|
| Phase 4 ATT design gate (recomputed on the real features) | {"PASS" if gates['att_gate'] else "FAIL"} |
| Phase 4 ATC design gate (recomputed) | {"PASS" if gates['atc_gate'] else "FAIL"} |
| Phase 5: AIPW confirmed as primary (placebo {gates['aipw_placebo']:+.3f} vs threshold {gates['placebo_threshold']:.3f}) | {"YES" if gates['aipw_confirmed'] else "NO"} |

Estimand: **{att_label}**. ATT trimming drops {res['n_trimmed_att']} of {res['n_exposed']:,} exposed users ({100 * t_share:.2f}%); {L['n_included']:,} are
included. The estimates follow the pre-registered pipeline (`outputs/phase4/model_spec.json`, `src/estimators.py`).

## 2. Primary result

**AIPW {att_label}: {att['estimate']:+.3f} {unit} (95% CI {att['ci_lo']:+.3f} to {att['ci_hi']:+.3f}; bootstrap percentile,
{config.N_BOOT} replicates, full refit, group-stratified, seed {config.SEED}).**

## 3. Secondary result

{f"AIPW {atc_label}: {atc['estimate']:+.3f} sessions per included unexposed user (95% CI {atc['ci_lo']:+.3f} to {atc['ci_hi']:+.3f}). ATC trimming drops {res['n_trimmed_atc']} of {res['n_unexposed']:,} unexposed users ({100 * c_share:.2f}%)." if gates['atc_gate'] else "The Phase 4 ATC gate failed, so the ATC is not estimable under this design and no estimate is reported."}

## 4. Reconciliation (supporting estimates)

{md_table(rec_tbl)}

Matching: {m['n_matched']:,} of {m['n_eligible']:,} eligible exposed users matched; {m['n_unmatched_caliper']} unmatched because of the caliper
({config.MATCH_CALIPER_SD_LOGIT} x SD of logit e = {m['caliper_logit']:.4f}); {m['n_controls_used']:,} distinct controls, maximum reuse {m['max_reuse']}. The matching SE
uses the Abadie-Imbens (2006) form, which treats e(x) as known (Change Log clarification (e)). Matching and regression
adjustment use the ATT-trimmed exposed population (clarification (a)). The DiD estimates are unweighted, on the same
ATT-trimmed population, with Welch SEs (Change Log entry superseding clarification (d)).

**DiD caveat (Change Log interpretation rule 3).** The DiD estimates are supporting context, not a formal lower bound or
bracket. On the ATT-trimmed population, the Phase 5 placebo DiD estimates were {pd_w.loc['did_spike', 'estimate']:+.2f} (spike-anchored,
{pd_w.loc['did_spike', 'ci_lo']:+.3f} to {pd_w.loc['did_spike', 'ci_hi']:+.3f}) and {pd_w.loc['did_baseline', 'estimate']:+.2f} (baseline-anchored, {pd_w.loc['did_baseline', 'ci_lo']:+.3f} to {pd_w.loc['did_baseline', 'ci_hi']:+.3f}); on the
full sample they were {dc.loc['did_spike', 'full_sample_estimate']:+.2f} and {dc.loc['did_baseline', 'full_sample_estimate']:+.2f}. Both intervals exclude zero, which indicates a
pre-trend: the DiD estimates carry a differential trend between groups. They are not tested for agreement (Change Log).
The result to cite is the primary AIPW estimate with its interval: {att['estimate']:+.3f} (95% CI {att['ci_lo']:+.3f} to {att['ci_hi']:+.3f}).

Figure: `{(out / 'reconciliation.png').relative_to(config.ROOT)}`.

## 5. Estimator agreement (Change Log, fixed before unlock)

{md_table(ag_tbl)}

{n_dis} of {len(ag)} comparisons disagree statistically; {n_mat} {"is" if n_mat == 1 else "are"} material. Rule: a comparison disagrees if its 95% interval excludes
zero (bootstrap) or abs(z) > {Z:.2f} (matching, lenient). A disagreement is material only if abs(difference) >
{MATERIAL_SD} x SD of Y among included exposed users = {MATERIAL_SD} x {res['material_thr'] / MATERIAL_SD:.3f} = **{res['material_thr']:.3f}** (Change Log, agreement-test
materiality and investigation protocol); non-material disagreements are reported as such. A material disagreement
triggers the three pre-set diagnostics (Section 5a). The primary estimator is not switched in any case.
{diag_text}

## 6. Lifts

| Quantity | Estimate | 95% CI (same bootstrap replicates) |
|---|---|---|
| Absolute lift (AIPW ATT), {unit} | {L['att']:+.3f} | {L['att_ci'][0]:+.3f} to {L['att_ci'][1]:+.3f} |
| Observed mean Y, included exposed users | {L['observed_mean']:.3f} | {L['observed_mean_ci'][0]:.3f} to {L['observed_mean_ci'][1]:.3f} |
| Counterfactual mean Y(0), same users (observed mean minus ATT) | {L['cf_mean']:.3f} | {L['cf_mean_ci'][0]:.3f} to {L['cf_mean_ci'][1]:.3f} |
| Relative lift, ATT / counterfactual mean | {100 * L['rel_lift']:+.2f}% | {100 * L['rel_lift_ci'][0]:+.2f}% to {100 * L['rel_lift_ci'][1]:+.2f}% |
| Total incremental sessions, ATT x {L['n_included']:,} included exposed users | {L['incremental']:+,.0f} | {L['incremental_ci'][0]:+,.0f} to {L['incremental_ci'][1]:+,.0f} |

The incremental-sessions interval scales the ATT interval by the fixed included count. Figure:
`{(out / 'observed_vs_counterfactual.png').relative_to(config.ROOT)}`.

**Re-trimming inside the bootstrap (Change Log 15.1 clarification (5)).** Each replicate refits e(x) and reapplies the
common-support rule, so the number of exposed users trimmed varies across replicates: minimum {rt['min']}, median
{rt['median']:.0f}, maximum {rt['max']} (full sample: {res['n_trimmed_att']}). Correlation of the trimmed count with the replicate's
observed mean: {rt['corr_obs']:+.2f}; with the replicate's ATT: {rt['corr_att']:+.2f}. The variation mainly widens the
observed-mean and counterfactual-mean intervals; the pre-registered intervals above include it and are not altered.
"""
    if repro is not None:
        text += f"""
## 7. Dry-run check: reproduction of Phase 5

Every placebo number from the same estimation code, compared with `outputs/phase5/placebo_results.csv` (with-score
version). Largest absolute difference across estimates and interval bounds: {repro['max_abs_diff'].max():.1e}.

{md_table(repro.assign(**{c: repro[c].map("{:+.4f}".format) for c in ["phase5_estimate", "phase6_estimate"]}, max_abs_diff=repro["max_abs_diff"].map("{:.1e}".format)))}
"""
    if known is not None:
        text += f"""
## 7. Known-effect recovery (code check)

tau = {inp['tau']} added to exposed users' placebo outcome. Each estimator should return tau plus its placebo estimate; the
counterfactual mean should not change. Largest absolute recovered minus expected: {known['recovered_minus_expected'].abs().max():.1e}.

{md_table(known.assign(**{c: known[c].map("{:+.4f}".format) for c in ["placebo_estimate", "expected", "recovered"]}, recovered_minus_expected=known["recovered_minus_expected"].map("{:+.1e}".format)))}
"""
    text += f"""
## Files

`{out.relative_to(config.ROOT)}/`: reconciliation.csv, agreement.csv, lifts.json, bootstrap.csv, matching.json,
{"diagnostic_capped.csv, diagnostic_bins.csv, diagnostic_squared.csv, " if diag is not None else ""}reconciliation.png, observed_vs_counterfactual.png, runtime_log.json (wall-clock, machine-dependent).

Interpretation rules (plan Change Log, fixed before unlock): the with-score AIPW ATT is the primary result; the
without-score ATT (Phase 7) is an alternative estimate, not a guaranteed upper bound (Change Log correction to
interpretation rule 2); the DiD estimates are supporting context with the pre-trend caveat;
the primary interval, not only gate results, is what gets cited.

{REAL_MODE_LINE if real else DRYRUN_LINE}
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def paths_for(mode: str, tau: float, forced: bool = False) -> tuple[Path, Path]:
    if mode == "real":
        return config.OUTPUTS / "phase6", config.REPORTS / "phase6_report.md"
    name = "phase6_dryrun" + ("_known_effect" if tau else "") + ("_forced_diagnostics" if forced else "")
    return config.OUTPUTS / name, config.REPORTS / f"{name}.md"


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Phase 6 estimation")
    ap.add_argument("--mode", choices=["real", "dryrun"], required=True)
    ap.add_argument("--known-effect", type=float, default=0.0,
                    help="dry run only: add this constant to exposed users' placebo outcome")
    ap.add_argument("--force-diagnostics", action="store_true",
                    help="dry run only: run the investigation diagnostics even if no disagreement is material")
    args = ap.parse_args(argv)
    if args.mode == "real" and args.known_effect:
        ap.error("--known-effect is allowed only with --mode dryrun")
    if args.mode == "real" and args.force_diagnostics:
        ap.error("--force-diagnostics is allowed only with --mode dryrun")
    return args


def main(argv=None) -> None:
    args = parse_args(argv)
    start = time.perf_counter()
    inp = load_real_inputs() if args.mode == "real" else load_dryrun_inputs(args.known_effect)
    plots.apply_style()
    out, report = paths_for(args.mode, args.known_effect, args.force_diagnostics)
    out.mkdir(parents=True, exist_ok=True)

    gates = gate_status(inp["feat_real"], inp["spec"])
    require(gates["att_gate"] and gates["aipw_confirmed"],
            "Phase 4 ATT gate or the Phase 5 method lock did not pass; Phase 6 does not run")
    res = estimate(inp)
    placebo = pd.read_csv(PHASE5_RESULTS)
    placebo_w = placebo[placebo["version"] == "with score"]
    recon = reconciliation(res, inp, placebo_w)

    repro = known = None
    if args.mode == "dryrun" and not args.known_effect:
        p5 = placebo_w.set_index("key")
        rows = []
        for k in RECON_ORDER + DID_ORDER + ["aipw_atc"]:
            a, b = p5.loc[k], res["rows"][k]
            rows.append({"method": LABELS[k], "phase5_estimate": a["estimate"], "phase6_estimate": b["estimate"],
                         "max_abs_diff": max(abs(a["estimate"] - b["estimate"]), abs(a["ci_lo"] - b["ci_lo"]),
                                             abs(a["ci_hi"] - b["ci_hi"]))})
        repro = pd.DataFrame(rows)
        repro.to_csv(out / "phase5_reproduction.csv", index=False)
    if args.mode == "dryrun" and args.known_effect:
        base = estimators.estimate_all(inp["feat"], inp["feat"]["exposed"].to_numpy(int), inp["y_base"], inp["spec"],
                                       inp["spec"]["numeric"] + inp["spec"]["categorical"] + ["index_week"],
                                       inp["y_pre_spike"], inp["y_pre_base"])
        val = lambda d, k: d[k]["estimate"] if isinstance(d[k], dict) else d[k]  # noqa: E731
        rows = [{"quantity": LABELS[k], "placebo_estimate": val(base, k), "expected": args.known_effect + val(base, k),
                 "recovered": res["rows"][k]["estimate"]} for k in RECON_ORDER + DID_ORDER + ["aipw_atc"]]
        t = inp["feat"]["exposed"].to_numpy(int)
        k1 = base["design"]["keep_att"] & (t == 1)
        cf_base = float(inp["y_base"][k1].mean() - base["aipw_att"])
        rows.append({"quantity": "Counterfactual mean (should not change)", "placebo_estimate": cf_base,
                     "expected": cf_base, "recovered": res["lifts"]["cf_mean"]})
        known = pd.DataFrame(rows)
        known["recovered_minus_expected"] = known["recovered"] - known["expected"]
        known.to_csv(out / "known_effect_recovery.csv", index=False)

    diag = None
    if (res["agree"]["material"] == "yes").any() or args.force_diagnostics:
        diag = investigation_diagnostics(inp["feat"], inp["feat"]["exposed"].to_numpy(int), inp["y"], inp["spec"],
                                         res["cols"], res["design"])
        for name, tbl in diag.items():
            tbl.to_csv(out / f"diagnostic_{name}.csv", index=False)

    # outputs
    recon.to_csv(out / "reconciliation.csv", index=False)
    res["agree"].to_csv(out / "agreement.csv", index=False)
    res["boot"].to_csv(out / "bootstrap.csv", index=False)
    L = res["lifts"]
    (out / "lifts.json").write_text(json.dumps({k: v for k, v in L.items()}, indent=1, default=float))
    (out / "matching.json").write_text(json.dumps(res["r"]["matching"], indent=1, default=float))
    x_label = ("Effect on sessions, days 0 to +6, per included exposed user" if args.mode == "real" else
               "Placebo effect on sessions, days -14 to -8 (true effect zero" +
               (f" plus tau = {args.known_effect})" if args.known_effect else ")"))
    a = res["rows"]["aipw_att"]
    plots.reconciliation_plot(recon, f"AIPW (primary) {a['estimate']:+.3f} (95% CI {a['ci_lo']:+.3f} to {a['ci_hi']:+.3f}); "
                              f"naive {res['rows']['naive']['estimate']:+.3f}",
                              x_label, out / "reconciliation.png")
    plots.observed_vs_counterfactual(
        L["observed_mean"], L["observed_mean_ci"], L["cf_mean"], L["cf_mean_ci"],
        f"Included exposed users: observed {L['observed_mean']:.2f} vs counterfactual {L['cf_mean']:.2f} sessions "
        f"(ATT {L['att']:+.3f}, relative lift {100 * L['rel_lift']:+.1f}%)",
        f"Mean sessions per user, {inp['outcome_label'].replace('placebo outcome, ', '')}", out / "observed_vs_counterfactual.png")
    write_report(report, out, inp, res, gates, recon, repro, known, diag, args.force_diagnostics)
    total = time.perf_counter() - start
    (out / "runtime_log.json").write_text(json.dumps(
        {"note": "wall-clock seconds; varies by machine and load; excluded from reproducibility checks",
         "bootstrap_seconds": round(res["runtime"], 1), "total_seconds": round(total, 1), "n_boot": config.N_BOOT,
         "cpu_count": os.cpu_count()}, indent=1))
    print(f"Phase 6 ({args.mode}{', tau=' + str(args.known_effect) if args.known_effect else ''}): AIPW ATT "
          f"{a['estimate']:+.3f} ({a['ci_lo']:+.3f} to {a['ci_hi']:+.3f}); bootstrap {res['runtime']:.1f} s; "
          f"total {total:.1f} s. Wrote {report.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
