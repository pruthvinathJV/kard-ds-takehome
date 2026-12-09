"""Phase 7: robustness and sensitivity (plan Section 15.1 and the Change Log 15.1 clarifications).

Every variant in the 15.1 table, exactly as specified; anything else is labeled "descriptive,
not pre-specified". Each variant reruns the Phase 6 AIPW ATT pipeline (propensity refit,
trimming, outcome model) unless the specification says otherwise, with a 95% percentile CI
from config.N_BOOT group-stratified bootstrap replicates (config.SEED).

Run from the project root (outcome unlocked):
    .venv/bin/python -m src.run_phase7
"""

from __future__ import annotations

import json
import os
import time
import warnings

import numpy as np
import pandas as pd
import sensemakr as smkr
import statsmodels.formula.api as smf
from joblib import Parallel, delayed

from src import config, data, diagnostics, estimators, features, plots, propensity
from src import robustness as R
from src.guards import require
from src.run_phase1 import md_table
from src.run_phase6 import real_features

OUT = config.OUTPUTS / "phase7"
REPORT = config.REPORTS / "phase7_report.md"
SPEC_JSON = config.OUTPUTS / "phase4" / "model_spec.json"
PHASE6_RECON = config.OUTPUTS / "phase6" / "reconciliation.csv"
SCORE = "prior_engagement_score"
LAGS = [features.lag_name(d) for d in config.DAILY_LAGS]
DAYS = list(range(config.OUTCOME[0], config.PERSISTENCE[1] + 1))          # days 0 .. +14
GATED = ["y_sens", "winsorized", "poisson", "no_score", "trim_0.05_0.95", "trim_0.1_0.9", "overlap"]
# Published Darfur results (Cinelli and Hazlett 2020; sensemakr documentation), used to validate the package
DARFUR_REF = {"estimate": 0.0973, "rv_q": 0.1388, "rv_qa": 0.0763,
              "bounds": {1: (0.0752, 0.0323, 0.1182), 2: (0.0529, 0.0130, 0.0929), 3: (0.0304, -0.0063, 0.0670)}}
DARFUR_TOL = 0.0005


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def load_inputs() -> dict:
    """Features (days -28 to -1, verified against a rebuild) and outcomes from load_activity_full()."""
    act = data.load_activity_full()
    users, exposure, pre = data.load_users(), data.load_exposure(), data.load_activity_pre()
    feat = real_features(pre, users, exposure)
    spec = propensity.load_spec(SPEC_JSON)
    wide = act[act["rel_day"].between(DAYS[0], DAYS[-1])].pivot(index="user_id", columns="rel_day",
                                                                 values="sessions").reindex(feat["user_id"])
    require(bool(wide.notna().all().all()) and list(wide.columns) == DAYS, "outcome days 0 to +14 incomplete")
    win = lambda w: wide[list(range(w[0], w[1] + 1))].sum(axis=1).to_numpy(dtype=float)  # noqa: E731
    y = win(config.OUTCOME)
    cap = float(np.quantile(y, config.WINSOR_PCT))          # all 5,000 users, before trimming (Change Log 15.1 (1))
    ys = {"primary": y, "y_sens": win(config.OUTCOME_SENS), "winsorized": np.minimum(y, cap),
          "persistence": win(config.PERSISTENCE), **{f"day_{d}": wide[d].to_numpy(dtype=float) for d in DAYS}}
    return {"feat": feat, "spec": spec, "ys": ys, "cap": cap, "t": feat["exposed"].to_numpy(dtype=int),
            "pre": pre}


def covariate_sets(spec: dict) -> dict:
    """Spec variants: removed features apply to both models (calendar is handled in the shared pass)."""
    fam = {f.name: f.family for f in features.registry()}

    def make(drop: set[str], label: str) -> tuple[dict, list[str], str]:
        num = [c for c in spec["numeric"] if c not in drop]
        cat = [c for c in spec["categorical"] if c not in drop]
        return dict(spec, numeric=num, categorical=cat, name=label), num + cat + ["index_week"], label

    model_feats = spec["numeric"] + spec["categorical"]
    by_family = lambda f: {c for c in model_feats if fam[c] == f}  # noqa: E731
    return {
        "no_spike": make(set(LAGS) | {"spike_ratio"}, "Without spike features (lags, spike_ratio)"),
        "no_score": make({SCORE}, "Without prior_engagement_score"),
        "lofo_level": make(by_family("level"), "Leave out family: level"),
        "lofo_recency": make(by_family("recency"), "Leave out family: recency"),
        "lofo_consistency": make(by_family("consistency"), "Leave out family: consistency"),
        "lofo_trend": make(by_family("trend"), "Leave out family: trend"),
        "lofo_given": make(by_family("given"), "Leave out family: given (score, country, device)"),
    }


# ---------------------------------------------------------------------------
# Cinelli-Hazlett
# ---------------------------------------------------------------------------
def sensemakr_bounds(estimate: float, se: float, dof: float, r2d: float, r2y: float, label: str) -> pd.DataFrame:
    """Bounds for confounders 1, 2, 3 times as strong as a benchmark (sensemakr manual mode).

    The package's model-based benchmark helper fails under pandas 3 (positional Series
    indexing), so the benchmark partial R2 values are computed with the package's own
    partial_r2(t_statistic, dof) and passed to Sensemakr's manual mode. Validated on Darfur.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        s = smkr.Sensemakr(estimate=estimate, se=se, dof=dof, r2dxj_x=r2d, r2yxj_dx=r2y, kd=[1, 2, 3])
    b = s.bounds.copy()
    b["benchmark"] = label
    b["multiple"] = [1, 2, 3]
    return b, s.sensitivity_stats


def benchmark_r2(outcome_model, treatment_model, covariate: str) -> tuple[float, float]:
    """(r2dxj_x, r2yxj_dx): partial R2 of the benchmark with the treatment and with the outcome."""
    r2y = float(smkr.partial_r2(t_statistic=float(outcome_model.tvalues[covariate]), dof=float(outcome_model.df_resid)))
    r2d = float(smkr.partial_r2(t_statistic=float(treatment_model.tvalues[covariate]),
                                dof=float(treatment_model.df_resid)))
    return r2d, r2y


def darfur_validation() -> tuple[pd.DataFrame, bool]:
    """Reproduce the published Darfur example with the same code path used for this analysis."""
    d = smkr.load_darfur()
    rhs = "age + farmer_dar + herder_dar + pastvoted + hhsize_darfur + female + village"
    m = smf.ols("peacefactor ~ directlyharmed + " + rhs, data=d).fit()
    tm = smf.ols("directlyharmed ~ " + rhs, data=d).fit()
    r2d, r2y = benchmark_r2(m, tm, "female")
    b, st = sensemakr_bounds(float(m.params["directlyharmed"]), float(m.bse["directlyharmed"]), float(m.df_resid),
                             r2d, r2y, "female")
    rows = [("directlyharmed coefficient", DARFUR_REF["estimate"], st["estimate"]),
            ("RV (q = 1)", DARFUR_REF["rv_q"], st["rv_q"]), ("RV (q = 1, alpha = 0.05)", DARFUR_REF["rv_qa"], st["rv_qa"])]
    for k, (est, lo, hi) in DARFUR_REF["bounds"].items():
        r = b[b["multiple"] == k].iloc[0]
        rows += [(f"{k}x female: adjusted estimate", est, r["adjusted_estimate"]),
                 (f"{k}x female: adjusted lower CI", lo, r["adjusted_lower_CI"]),
                 (f"{k}x female: adjusted upper CI", hi, r["adjusted_upper_CI"])]
    tbl = pd.DataFrame(rows, columns=["quantity", "published", "reproduced"])
    tbl["abs_diff"] = (tbl["published"] - tbl["reproduced"]).abs()
    tbl["match"] = tbl["abs_diff"] <= DARFUR_TOL
    return tbl, bool(tbl["match"].all())


def cinelli_hazlett(feat: pd.DataFrame, y: np.ndarray, t: np.ndarray, keep: np.ndarray, spec: dict) -> dict:
    """OLS of Y on exposure plus the outcome-model features (lags replaced by pre7), ATT-trimmed sample, unweighted."""
    nums = ["pre7"] + [c for c in spec["numeric"] if c not in LAGS]
    rhs = " + ".join(nums + [f"C({c})" for c in spec["categorical"]] + ["index_week"])
    df = feat.loc[keep].assign(Y=y[keep]).reset_index(drop=True)
    ols = smf.ols("Y ~ exposed + " + rhs, data=df).fit()
    tm = smf.ols("exposed ~ " + rhs, data=df).fit()
    est, se, dof = float(ols.params["exposed"]), float(ols.bse["exposed"]), float(ols.df_resid)
    bounds, stats = [], None
    for bench in [SCORE, "pre7"]:
        r2d, r2y = benchmark_r2(ols, tm, bench)
        b, stats = sensemakr_bounds(est, se, dof, r2d, r2y, bench)
        b["r2dxj_x"], b["r2yxj_dx"] = r2d, r2y
        bounds.append(b)
    bounds = pd.concat(bounds, ignore_index=True)
    s1 = bounds[(bounds["benchmark"] == SCORE) & (bounds["multiple"] == 1)].iloc[0]
    if s1["adjusted_lower_CI"] > 0:
        label = "Robust to unobserved confounding"
    elif s1["adjusted_estimate"] > 0:
        label = "Directionally robust"
    else:
        label = "Not robust"
    return {"estimate": est, "se": se, "dof": dof, "n": int(len(df)), "ci": tuple(ols.conf_int().loc["exposed"]),
            "stats": stats, "bounds": bounds, "label": label, "covariates": nums + spec["categorical"] + ["index_week"]}


def contour_figure(ch: dict, path) -> None:
    """Adjusted-estimate contours over (R2 with exposure, R2 with outcome), with benchmark points."""
    b = ch["bounds"]
    lim_x = float(min(0.99, max(0.05, b["r2dz_x"].max() * 1.25)))
    lim_y = float(min(0.99, max(0.05, b["r2yz_dx"].max() * 1.25)))
    gx, gy = np.linspace(0, lim_x, 81), np.linspace(0, lim_y, 81)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        f = np.vectorize(lambda a, c: float(np.asarray(smkr.adjusted_estimate(
            r2dz_x=a, r2yz_dx=c, estimate=ch["estimate"], se=ch["se"], dof=ch["dof"])).ravel()[0]))
        Z = f(*np.meshgrid(gx, gy))
    points = [(f"{int(r.multiple)}x {'score' if r.benchmark == SCORE else 'pre7'}", r.r2dz_x, r.r2yz_dx,
               r.adjusted_estimate) for r in b.itertuples()]
    plots.sensitivity_contour(gx, gy, Z, ch["estimate"], points,
                              f"OLS exposure coefficient {ch['estimate']:+.3f} stays above zero up to 3x the score benchmark"
                              if (b.loc[b["benchmark"] == SCORE, "adjusted_estimate"] > 0).all() else
                              f"OLS exposure coefficient {ch['estimate']:+.3f}: adjusted estimates by confounder strength",
                              path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def summarize(name: str, label: str, group: str, estimand: str, point: float, draws, n_exposed: int,
              n_trimmed: int | None, primary: float, gated: bool, retrim=None, note: str = "") -> dict:
    lo, hi = estimators.percentile_ci(draws)
    share = (n_trimmed / n_exposed) if n_trimmed is not None else 0.0
    if n_trimmed is not None and share > config.TRIM_RELABEL_SHARE and estimand.startswith("ATT"):
        estimand = "ATT on the common-support population"
    row = {"key": name, "variant": label, "group": group, "estimand": estimand, "estimate": point, "ci_lo": lo,
           "ci_hi": hi, "n_included_exposed": (n_exposed - n_trimmed) if n_trimmed is not None else n_exposed,
           "pct_exposed_trimmed": 100 * share, "change_vs_primary": point - primary,
           "gate": ("PASS" if (point > 0 and lo > 0) else "FAIL") if gated else "not gated", "note": note,
           "n_boot_ok": int(np.isfinite(np.asarray(draws, float)).sum())}
    if retrim is not None:
        row.update({"retrim_min": int(np.min(retrim)), "retrim_median": float(np.median(retrim)),
                    "retrim_max": int(np.max(retrim))})
    return row


def main() -> None:
    start = time.perf_counter()
    plots.apply_style()
    OUT.mkdir(parents=True, exist_ok=True)
    inp = load_inputs()
    feat, spec, ys, t = inp["feat"], inp["spec"], inp["ys"], inp["t"]
    y = ys["primary"]
    cols = spec["numeric"] + spec["categorical"] + ["index_week"]
    cols_nocal = spec["numeric"] + spec["categorical"]
    n_exp = int((t == 1).sum())
    runtimes = {}

    # Primary (shared pass): one propensity fit per replicate for every variant using the primary spec
    sh_point = R.shared_variants(None, feat, t, ys, spec, cols, cols_nocal, config.TRIM_ALTERNATIVES)
    sh_boot, runtimes["shared"] = R.bootstrap_generic(R.shared_variants, t, feat=feat, t=t, ys=ys, spec=spec, cols=cols,
                                                      cols_nocal=cols_nocal, trims=config.TRIM_ALTERNATIVES)
    p6 = pd.read_csv(PHASE6_RECON).set_index("key").loc["aipw_att"]
    primary = sh_point["primary"]
    lo_p, hi_p = estimators.percentile_ci(sh_boot["primary"])
    repro = {"phase6_estimate": float(p6["estimate"]), "phase7_estimate": primary,
             "phase6_ci": (float(p6["ci_lo"]), float(p6["ci_hi"])), "phase7_ci": (lo_p, hi_p)}
    require(abs(primary - repro["phase6_estimate"]) < 1e-12, "Phase 7 primary does not reproduce Phase 6")
    d0 = estimators.fit_design(feat, t, spec)
    keep0 = d0["keep_att"]
    thr = config.PLACEBO_MAX_ABS_SD * float(np.std(y[keep0 & (t == 1)], ddof=1))
    n_tr0 = sh_point["n_exposed_trimmed"]

    rows = [summarize("primary", "Primary: AIPW ATT (Phase 6)", "Primary", "ATT", primary, sh_boot["primary"], n_exp,
                      n_tr0, primary, False, sh_boot["n_exposed_trimmed"])]
    rows.append(summarize("y_sens", f"Y_sens: sessions on days +{config.OUTCOME_SENS[0]} to +{config.OUTCOME_SENS[1]}",
                          "Outcome definition", f"ATT, days +{config.OUTCOME_SENS[0]} to +{config.OUTCOME_SENS[1]}",
                          sh_point["y_sens"], sh_boot["y_sens"], n_exp, n_tr0, primary, True))
    rows.append(summarize("winsorized", f"Winsorized: Y capped at {inp['cap']:.0f} (pooled {100 * config.WINSOR_PCT:.0f}th pct, all users)",
                          "Outcome model and tails", "ATT", sh_point["winsorized"], sh_boot["winsorized"], n_exp, n_tr0,
                          primary, True))
    rows.append(summarize("poisson", "Poisson GLM (log link) outcome model", "Outcome model and tails", "ATT",
                          sh_point["poisson"], sh_boot["poisson"], n_exp, n_tr0, primary, True))

    # Covariate-set variants (own propensity spec and outcome columns)
    sets = covariate_sets(spec)
    spec_res = {}
    for key, (sp, cv, label) in sets.items():
        pt = R.spec_variant(None, feat, t, y, sp, cv)
        bt, runtimes[key] = R.bootstrap_generic(R.spec_variant, t, feat=feat, t=t, y=y, spec=sp, cols=cv)
        spec_res[key] = (pt, bt)
        rows.append(summarize(key, label, "Covariate set", "ATT", pt["estimate"], bt["estimate"], n_exp,
                              pt["n_exposed_trimmed"], primary, key == "no_score", bt["n_exposed_trimmed"]))
        if key == "no_spike":
            rows.append({**rows[-1], "key": "lofo_spike", "variant": "Leave out family: spike",
                         "note": "identical specification to 'Without spike features'; same estimate"})
    rows.append(summarize("lofo_calendar", "Leave out family: calendar (index_week, outcome model only)",
                          "Covariate set", "ATT", sh_point["lofo_calendar"], sh_boot["lofo_calendar"], n_exp, n_tr0,
                          primary, False))

    # Sample: exclude pre-signup users
    sub = feat["affected_presignup"].to_numpy() == 0
    fs, ts, ysub = feat.loc[sub].reset_index(drop=True), t[sub], y[sub]
    pt = R.spec_variant(None, fs, ts, ysub, spec, cols)
    bt, runtimes["presignup"] = R.bootstrap_generic(R.spec_variant, ts, feat=fs, t=ts, y=ysub, spec=spec, cols=cols)
    rows.append(summarize("exclude_presignup", f"Exclude the {int((~sub).sum())} pre-signup users", "Sample",
                          "ATT, excluding pre-signup users", pt["estimate"], bt["estimate"], int((ts == 1).sum()),
                          pt["n_exposed_trimmed"], primary, False, bt["n_exposed_trimmed"]))

    # Overlap: symmetric trimming and overlap weights
    for lo, hi in config.TRIM_ALTERNATIVES:
        k = f"trim_{lo:g}_{hi:g}"
        rows.append(summarize(k, f"Symmetric trimming, e in [{lo:.2f}, {hi:.2f}] (full-sample e)", "Overlap", "ATT",
                              sh_point[k], sh_boot[k], n_exp, sh_point[k + "__exposed_removed"], primary, True,
                              sh_boot[k + "__exposed_removed"],
                              note=f"{sh_point[k + '__unexposed_removed']} unexposed users also removed"))
    rows.append(summarize("overlap", "Overlap weights (ATO): exposed 1 - e, unexposed e, normalized", "Overlap",
                          "ATO (overlap population, not the ATT)", sh_point["overlap"], sh_boot["overlap"], n_exp,
                          None, primary, True))
    rows.append(summarize("persistence", f"Persistence: sessions on days +{config.PERSISTENCE[0]} to +{config.PERSISTENCE[1]} (descriptive)",
                          "Outcome definition", f"ATT, days +{config.PERSISTENCE[0]} to +{config.PERSISTENCE[1]}",
                          sh_point["persistence"], sh_boot["persistence"], n_exp, n_tr0, primary, False))
    table = pd.DataFrame(rows)
    gate_rows = table[table["key"].isin(GATED)]
    gate_pass = bool((gate_rows["gate"] == "PASS").all())

    # Spike imbalance under the without-spike weights (Change Log 15.1 (4))
    spike_cols = LAGS + ["spike_ratio", "spike5", "spike_diff"]
    bal_X = diagnostics.covariate_frame(feat, spike_cols, [])
    psd = diagnostics.pooled_sd_table(bal_X, t)
    d_ns = estimators.fit_design(feat, t, sets["no_spike"][0])
    bal_ns = diagnostics.balance_table(bal_X[d_ns["keep_att"]], t[d_ns["keep_att"]], weights=d_ns["w_att"][d_ns["keep_att"]],
                                       pooled_sds=psd)
    bal_pr = diagnostics.balance_table(bal_X[keep0], t[keep0], weights=d0["w_att"][keep0], pooled_sds=psd)
    spike_bal = pd.DataFrame({"feature": spike_cols, "smd_without_spike_weights": bal_ns["smd"].to_numpy(),
                              "vr_without_spike_weights": bal_ns["variance_ratio"].to_numpy(),
                              "smd_primary_weights": bal_pr["smd"].to_numpy()})

    # Shuffled-label placebo (code check)
    pstart = time.perf_counter()
    seeds = np.random.SeedSequence(config.SEED).spawn(config.N_PERMUTATIONS)
    perms = np.array(Parallel(n_jobs=-1)(delayed(R.permutation_estimate)(s, feat, t, y, spec, cols) for s in seeds))
    runtimes["permutation"] = time.perf_counter() - pstart
    perm = {"n": config.N_PERMUTATIONS, "mean": float(perms.mean()), "sd": float(perms.std(ddof=1)),
            "min": float(perms.min()), "max": float(perms.max()), "threshold": thr,
            "pass": bool(abs(perms.mean()) <= thr), "p_value": R.perm_pvalue(perms, primary)}

    # Cinelli-Hazlett
    darfur, darfur_ok = darfur_validation()
    require(darfur_ok, "sensemakr does not reproduce the published Darfur example")
    ch = cinelli_hazlett(feat, y, t, keep0, spec)
    contour_figure(ch, OUT / "sensitivity_contour.png")

    # Persistence: daily curve (descriptive)
    daily = pd.DataFrame([{"day": d, "estimate": sh_point[f"day_{d}"],
                           **dict(zip(["ci_lo", "ci_hi"], estimators.percentile_ci(sh_boot[f"day_{d}"])))} for d in DAYS])

    # outputs
    table.to_csv(OUT / "robustness_variants.csv", index=False)
    spike_bal.to_csv(OUT / "spike_imbalance_without_spike.csv", index=False)
    pd.DataFrame({"permutation_estimate": perms}).to_csv(OUT / "permutation_estimates.csv", index=False)
    darfur.to_csv(OUT / "darfur_validation.csv", index=False)
    ch["bounds"].to_csv(OUT / "cinelli_hazlett_bounds.csv", index=False)
    daily.to_csv(OUT / "persistence_daily.csv", index=False)
    sh_boot.to_csv(OUT / "bootstrap_shared.csv", index=False)
    summary = {"primary": primary, "phase7_gate": "PASS" if gate_pass else "FAIL", "winsor_cap": inp["cap"],
               "permutation": perm, "cinelli_hazlett": {k: (v if not isinstance(v, (pd.DataFrame,)) else None)
                                                        for k, v in ch.items() if k != "bounds"},
               "darfur_validated": darfur_ok, "reproduces_phase6": repro}
    (OUT / "phase7_summary.json").write_text(json.dumps(summary, indent=1, default=float))

    plots.robustness_forest(table, primary, f"Robustness: {int((gate_rows['gate'] == 'PASS').sum())} of {len(gate_rows)} gated "
                            f"variants keep a positive ATT with a CI above zero (primary {primary:+.3f})",
                            "AIPW estimate, sessions per included exposed user (7-day window unless noted)",
                            OUT / "robustness_forest.png")
    plots.daily_effect_curve(daily, f"Daily ATT decays from {daily.iloc[0]['estimate']:+.2f} on day 0 to "
                             f"{daily.iloc[-1]['estimate']:+.2f} on day {DAYS[-1]} (descriptive)",
                             OUT / "persistence_daily.png", config.OUTCOME, config.PERSISTENCE)

    write_report(table, gate_pass, spike_bal, perm, darfur, ch, daily, repro, inp["cap"], thr, sh_point, sh_boot)
    total = time.perf_counter() - start
    (OUT / "runtime_log.json").write_text(json.dumps(
        {"note": "wall-clock seconds; varies by machine and load; excluded from reproducibility checks",
         "seconds": {k: round(v, 1) for k, v in runtimes.items()}, "total_seconds": round(total, 1),
         "n_boot": config.N_BOOT, "n_permutations": config.N_PERMUTATIONS, "cpu_count": os.cpu_count()}, indent=1))
    print(f"Phase 7: gate {'PASS' if gate_pass else 'FAIL'}; C-H label: {ch['label']} (OLS coefficient "
          f"{ch['estimate']:+.3f}); permutation mean {perm['mean']:+.3f} ({'PASS' if perm['pass'] else 'FAIL'}); "
          f"total {total:.0f} s")


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def write_report(table, gate_pass, spike_bal, perm, darfur, ch, daily, repro, cap, thr, sh_point, sh_boot) -> None:
    f3 = lambda v: f"{v:+.3f}"  # noqa: E731
    tbl = table.assign(estimate=table["estimate"].map(f3),
                       ci_95=table.apply(lambda r: f"{r['ci_lo']:+.3f} to {r['ci_hi']:+.3f}", axis=1),
                       change_vs_primary=table["change_vs_primary"].map(f3),
                       pct_exposed_trimmed=table["pct_exposed_trimmed"].map("{:.2f}%".format),
                       n_included_exposed=table["n_included_exposed"].map("{:,}".format))
    main_tbl = tbl[["group", "variant", "estimand", "estimate", "ci_95", "n_included_exposed", "pct_exposed_trimmed",
                    "change_vs_primary", "gate", "note"]]
    gate_tbl = tbl[tbl["key"].isin(GATED)][["variant", "estimate", "ci_95", "gate"]]
    retrim = table[table["retrim_min"].notna()][["variant", "retrim_min", "retrim_median", "retrim_max"]] \
        .assign(retrim_min=lambda d: d["retrim_min"].astype(int), retrim_max=lambda d: d["retrim_max"].astype(int),
                retrim_median=lambda d: d["retrim_median"].map("{:.0f}".format))
    sb = spike_bal.assign(**{c: spike_bal[c].map("{:+.3f}".format) for c in ["smd_without_spike_weights", "smd_primary_weights"]},
                          vr_without_spike_weights=spike_bal["vr_without_spike_weights"].map("{:.3f}".format))
    dv = darfur.assign(published=darfur["published"].map("{:.4f}".format), reproduced=darfur["reproduced"].map("{:.4f}".format),
                       abs_diff=darfur["abs_diff"].map("{:.1e}".format), match=darfur["match"].map({True: "yes", False: "no"}))
    b = ch["bounds"]
    bt = b.assign(r2dz_x=b["r2dz_x"].map("{:.4f}".format), r2yz_dx=b["r2yz_dx"].map("{:.4f}".format),
                  adjusted_estimate=b["adjusted_estimate"].map(f3), adjusted_se=b["adjusted_se"].map("{:.3f}".format),
                  adjusted_ci=b.apply(lambda r: f"{r['adjusted_lower_CI']:+.3f} to {r['adjusted_upper_CI']:+.3f}", axis=1)
                  )[["benchmark", "multiple", "r2dz_x", "r2yz_dx", "adjusted_estimate", "adjusted_se", "adjusted_ci"]]
    st = ch["stats"]
    dt = daily.assign(estimate=daily["estimate"].map(f3),
                      ci_95=daily.apply(lambda r: f"{r['ci_lo']:+.3f} to {r['ci_hi']:+.3f}", axis=1))[["day", "estimate", "ci_95"]]
    per = table.set_index("key").loc["persistence"]
    ns = table.set_index("key").loc["no_spike"]
    s1 = b[(b["benchmark"] == SCORE) & (b["multiple"] == 1)].iloc[0]
    max_spike_smd = float(spike_bal["smd_without_spike_weights"].abs().max())
    if abs(ns["change_vs_primary"]) < thr:
        spike_reading = (f"The spike features are left imbalanced (max abs(SMD) {max_spike_smd:.3f}), yet the estimate moves by only "
                         f"{ns['change_vs_primary']:+.3f}, below the 0.1 SD materiality scale ({thr:.3f}). Given the level, consistency, "
                         f"recency, trend and given features, the spike features add little adjustment to the ATT.")
    else:
        spike_reading = (f"The spike features are left imbalanced (max abs(SMD) {max_spike_smd:.3f}) and the estimate moves by "
                         f"{ns['change_vs_primary']:+.3f}, above the 0.1 SD materiality scale ({thr:.3f}): the shift is read as spike "
                         f"confounding that the primary model removes.")
    text = f"""# Phase 7 Report: Robustness and Sensitivity

Plan reference: Section 15.1 and the Change Log 15.1 clarifications. Every variant in the 15.1 table is run exactly as
specified; nothing is added or dropped. Each uses the Phase 6 AIPW ATT pipeline (propensity refit, trimming, outcome
model) unless its specification says otherwise, with a 95% percentile CI from {config.N_BOOT} group-stratified bootstrap
replicates, seed {config.SEED}. The primary result is unchanged: AIPW ATT {repro['phase6_estimate']:+.3f} (95% CI
{repro['phase6_ci'][0]:+.3f} to {repro['phase6_ci'][1]:+.3f}).

**Reproduction check.** The Phase 7 primary is {repro['phase7_estimate']:+.4f} with CI {repro['phase7_ci'][0]:+.3f} to {repro['phase7_ci'][1]:+.3f}, identical to Phase 6
(the shared bootstrap uses the same resamples and code path).

## 1. Phase 7 gate (plan Section 12, unchanged in 15.1)

The ATT must keep its sign with a CI excluding zero under each of the following. **Overall: {"PASS" if gate_pass else "FAIL"}.**

{md_table(gate_tbl)}

## 2. All variants

{md_table(main_tbl)}

Change vs primary = variant estimate minus {repro['phase6_estimate']:+.3f}. Y_sens and persistence use different outcome windows,
so their change is a difference in scale as well as in estimate. The winsorizing cap ({cap:.0f} sessions) is the
{100 * config.WINSOR_PCT:.0f}th percentile of Y over all 5,000 users, computed before trimming (Change Log 15.1 (1)). The ATO targets the
overlap population, not the ATT. Relabel rule: more than {100 * config.TRIM_RELABEL_SHARE:.0f}% of exposed users trimmed; no variant reaches it.
Files: `outputs/phase7/robustness_variants.csv`, figure `outputs/phase7/robustness_forest.png`.

**Re-trimming across replicates** (Change Log 15.1 (5); exposed users removed per replicate, min / median / max):

{md_table(retrim)}

## 3. Without spike features: spike imbalance under its weights (Change Log 15.1 (4))

Without the spike family in the models, the estimate is {ns['estimate']:+.3f} ({ns['change_vs_primary']:+.3f} vs primary). The spike
features are left imbalanced by design; SMDs use the fixed pooled SD of the full sample:

{md_table(sb)}

{spike_reading}

## 4. Cinelli-Hazlett sensitivity

**Validation (Change Log 15.1 (3)).** The installed sensemakr package reproduces the published Darfur example
(Cinelli and Hazlett 2020) within {DARFUR_TOL}:

{md_table(dv)}

Implementation note: the package's model-based benchmark helper fails under pandas 3 (positional Series indexing). The
benchmark partial R2 values are computed with the package's own `partial_r2(t_statistic, dof)` and passed to
`Sensemakr` in manual mode; the table above validates this exact code path.

**Our model.** OLS of Y on exposure plus the outcome-model features (linear terms; the seven lags replaced by pre7), on
the ATT-trimmed sample (n = {ch['n']:,}), unweighted. Exposure coefficient **{ch['estimate']:+.3f}** (SE {ch['se']:.3f}; 95% CI {ch['ci'][0]:+.3f} to
{ch['ci'][1]:+.3f}); partial R2 of exposure with the outcome {st['r2yd_x']:.4f}; **RV (q = 1) = {100 * st['rv_q']:.1f}%**, **RV (q = 1, alpha = 0.05) =
{100 * st['rv_qa']:.1f}%**. An unobserved confounder would need to explain at least {100 * st['rv_q']:.1f}% of the residual variance of both
exposure and the outcome to bring the coefficient to zero.

{md_table(bt)}

**Robustness label (applied mechanically, refers to the OLS exposure coefficient, not to the AIPW estimate): {ch['label']}.**
For a confounder 1 times as strong as prior_engagement_score, the bias-adjusted coefficient is {s1['adjusted_estimate']:+.3f} with lower
95% bound {s1['adjusted_lower_CI']:+.3f}. The pre7 benchmark is reported as a stress case. Contour plot:
`outputs/phase7/sensitivity_contour.png`.

## 5. Shuffled-label placebo (code check)

Exposure labels permuted {perm['n']} times; the full AIPW pipeline (propensity refit, trimming, outcome model) rerun each
time. Mean permutation estimate {perm['mean']:+.3f} (SD {perm['sd']:.3f}; range {perm['min']:+.3f} to {perm['max']:+.3f}) against the threshold
{thr:.3f} (0.1 x SD of Y among included exposed users): **{"PASS" if perm['pass'] else "FAIL"}**. Two-sided permutation p-value of the observed ATT
(Change Log 15.1 (2)): (1 + count of abs(permutation) >= {abs(repro['phase6_estimate']):.3f}) / (1 + {perm['n']}) = {perm['p_value']:.4f}. This checks the code, not
identification.

## 6. Persistence (descriptive)

AIPW ATT on sessions summed over days +{config.PERSISTENCE[0]} to +{config.PERSISTENCE[1]}: **{per['estimate']:+.3f}** (95% CI {per['ci_lo']:+.3f} to {per['ci_hi']:+.3f}).
Daily AIPW ATT, days 0 to +{DAYS[-1]} (bootstrap percentile CIs):

{md_table(dt)}

Figure: `outputs/phase7/persistence_daily.png`.

## 7. Wild cluster bootstrap

Not run, as specified in 15.1: AIPW is not a linear regression; Gate A passed on calendar balance; and index_week is in
the outcome model.

Files: `outputs/phase7/` (robustness_variants.csv, spike_imbalance_without_spike.csv, cinelli_hazlett_bounds.csv,
darfur_validation.csv, permutation_estimates.csv, persistence_daily.csv, bootstrap_shared.csv, phase7_summary.json,
runtime_log.json, and the three figures).
"""
    REPORT.write_text(text)


if __name__ == "__main__":
    main()
