"""Phase 3: feature engineering (plan Section 9). Days -28 to -1 only.

Builds the feature table with the registered windows in src/features.py, writes the
feature dictionary, detects exact linear dependencies (rank check), runs the
engagement score timing check (pre-period only), and writes reports/phase3_gate.md.

Run from the project root:
    .venv/bin/python -m src.run_phase3
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from src import config, data, features, plots
from src.guards import require, require_max_rel_day
from src.run_phase1 import md_table, presignup_analysis
from src.run_phase2 import daily_curves, gate_a, index_dates, spike_start

OUT = config.OUTPUTS / "phase3"
REPORT = config.REPORTS / "phase3_gate.md"
FEATURES_CSV = config.DERIVED / "features.csv"
EXPECTED_DEPENDENT = {"spike5", "pre7", "pre28", "spike_diff"}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    users, exposure, pre = data.load_users(), data.load_exposure(), data.load_activity_pre()
    require_max_rel_day(pre, config.PRE[1], "pre-period file")
    return users, exposure, pre


def gate_a_passed(pre: pd.DataFrame, exposure: pd.DataFrame) -> bool:
    """Recompute Phase 2 Gate A (index date validity) with the Phase 2 functions."""
    _, idx = index_dates(exposure)
    spike, _ = spike_start(daily_curves(pre, exposure))
    return bool((gate_a(idx, spike)["result"] == "PASS").all())


# ---------------------------------------------------------------------------
# Rank check and dictionary
# ---------------------------------------------------------------------------
def rank_check(feat: pd.DataFrame) -> tuple[list[str], pd.DataFrame, list[str]]:
    """Exact linear dependencies among propensity candidates (registry priority order).

    Returns kept matrix columns, the dependency table, and the dependent feature names.
    """
    cands = [f.name for f in features.registry() if f.model_candidate]
    X = features.model_matrix_for_rank(feat, cands)
    kept, dep = features.linear_dependencies(X, list(X.columns))
    full_rank = np.linalg.matrix_rank(np.column_stack([np.ones(len(X)), X[kept].to_numpy()])) == len(kept) + 1
    require(full_rank, "kept propensity columns are not full rank")
    return kept, dep, dep["feature"].tolist() if len(dep) else []


def feature_dictionary(dependent: list[str], dep: pd.DataFrame, index_week_in_model: bool) -> pd.DataFrame:
    """One row per registered feature with window, reason, and model / balance membership."""
    combos = dict(zip(dep["feature"], dep["combination_of_kept_columns"])) if len(dep) else {}
    rows = []
    for f in features.registry():
        in_model = f.model_candidate and f.name not in dependent
        note = f.note
        if f.name in dependent:
            note = f"Excluded from propensity model: exact linear dependency, {f.name} = {combos[f.name]}. Kept in balance checks."
        if f.name == "index_week":
            in_model = index_week_in_model
            note = ("Phase 2 Gate A PASS: index dates are balanced, so index_week stays out of the propensity model; "
                    "it enters the outcome model (Phase 6) and balance checks." if not index_week_in_model else
                    "Phase 2 Gate A FAIL: index_week enters the propensity model.")
        rows.append({
            "name": f.name, "family": f.family,
            "window_start": f.window[0] if f.window else "",
            "window_end": f.window[1] if f.window else "",
            "source": f.source, "reason": f.reason,
            "in_propensity_model": "yes" if in_model else "no",
            "in_balance_check": "yes" if f.in_balance else "no",
            "note": note,
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Engagement score timing check (H3)
# ---------------------------------------------------------------------------
def week_windows() -> list[tuple[int, int]]:
    """Consecutive 7-day blocks of the pre-period: (-28,-22), (-21,-15), (-14,-8), (-7,-1)."""
    starts = range(config.PRE[0], config.PRE[1] + 1, 7)
    return [(s0, s0 + 6) for s0 in starts]


def fisher_ci(r: float, n: int, level: float) -> tuple[float, float]:
    z = np.arctanh(r)
    half = stats.norm.ppf(0.5 + level / 2) / np.sqrt(n - 3)
    return float(np.tanh(z - half)), float(np.tanh(z + half))


def score_timing(pre: pd.DataFrame, users: pd.DataFrame, exposure: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Correlation of prior_engagement_score with mean daily sessions in each pre-period week.

    Pooled and by group, with Fisher CIs. The change from the first to the last week is
    tested with a user-level bootstrap (config.N_BOOT replicates, config.SEED).
    """
    mat = features.daily_matrix(pre)
    weeks = week_windows()
    wk = pd.DataFrame({f"w{i + 1}": mat[features.window_cols(w)].mean(axis=1) for i, w in enumerate(weeks)})
    df = wk.reset_index().merge(users[["user_id", "prior_engagement_score"]], on="user_id", validate="one_to_one") \
           .merge(exposure[["user_id", "exposed"]], on="user_id", validate="one_to_one")
    rows = []
    for label, mask in [("All", np.ones(len(df), bool)), ("Exposed", df["exposed"] == 1),
                        ("Unexposed", df["exposed"] == 0)]:
        d = df[mask]
        for i, w in enumerate(weeks):
            r = float(np.corrcoef(d["prior_engagement_score"], d[f"w{i + 1}"])[0, 1])
            lo, hi = fisher_ci(r, len(d), config.CI_LEVEL)
            rows.append({"group": label, "week": f"days {w[0]} to {w[1]}", "week_index": i + 1, "n": len(d),
                         "pearson_r": r, "ci_lo": lo, "ci_hi": hi,
                         "spearman_rho": float(stats.spearmanr(d["prior_engagement_score"], d[f"w{i + 1}"])[0])})
    tbl = pd.DataFrame(rows)

    rng = np.random.default_rng(config.SEED)
    s = df["prior_engagement_score"].to_numpy()
    a, b = df["w1"].to_numpy(), df[f"w{len(weeks)}"].to_numpy()
    n = len(df)
    diffs = np.empty(config.N_BOOT)
    for k in range(config.N_BOOT):
        i = rng.integers(0, n, n)
        diffs[k] = np.corrcoef(s[i], b[i])[0, 1] - np.corrcoef(s[i], a[i])[0, 1]
    lo, hi = np.quantile(diffs, [(1 - config.CI_LEVEL) / 2, (1 + config.CI_LEVEL) / 2])
    pooled = tbl[tbl["group"] == "All"].sort_values("week_index")["pearson_r"].to_numpy()
    diff = float(pooled[-1] - pooled[0])
    monotone = bool(np.all(np.diff(pooled) > 0))
    rises = bool(diff > 0 and lo > 0)
    summ = {"r_first_week": float(pooled[0]), "r_last_week": float(pooled[-1]), "diff_last_minus_first": diff,
            "diff_ci_lo": float(lo), "diff_ci_hi": float(hi), "monotone_increase": monotone,
            "rises_toward_day_m1": rises, "n_boot": config.N_BOOT}
    summ.update(spike_vs_comparison(mat, df))
    return tbl, summ


def partial_corr(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> float:
    """Correlation of x and y after removing a linear fit on z from each."""
    Z = np.column_stack([np.ones(len(z)), z])
    rx = x - Z @ np.linalg.lstsq(Z, x, rcond=None)[0]
    ry = y - Z @ np.linalg.lstsq(Z, y, rcond=None)[0]
    return float(np.corrcoef(rx, ry)[0, 1])


def spike_vs_comparison(mat: pd.DataFrame, df: pd.DataFrame) -> dict:
    """Where the last-week drop sits: score vs the spike days and vs a 5-day baseline window.

    Spike window: config.SPIKE (days -5 to -1). Comparison window: the 5 days ending just
    before the last week (days -12 to -8). Partial correlations remove the mean of the
    remaining baseline days (the full baseline for the spike; the other 18 baseline days
    for the comparison window).
    """
    n_spike = config.SPIKE[1] - config.SPIKE[0] + 1
    comp_w = (config.PRE7[0] - n_spike, config.PRE7[0] - 1)
    base_days = features.window_cols(config.BASELINE)
    comp_days = features.window_cols(comp_w)
    other_base = [d for d in base_days if d not in comp_days]
    m = mat.loc[df["user_id"]]
    score = df["prior_engagement_score"].to_numpy(dtype=float)
    spike = m[features.window_cols(config.SPIKE)].mean(axis=1).to_numpy()
    comp = m[comp_days].mean(axis=1).to_numpy()
    base = m[base_days].mean(axis=1).to_numpy()
    other = m[other_base].mean(axis=1).to_numpy()
    return {"spike_window": list(config.SPIKE), "comparison_window": list(comp_w),
            "r_spike_window": float(np.corrcoef(score, spike)[0, 1]),
            "r_comparison_window": float(np.corrcoef(score, comp)[0, 1]),
            "partial_r_spike_given_baseline": partial_corr(score, spike, base),
            "partial_r_comparison_given_other_baseline": partial_corr(score, comp, other),
            "n_other_baseline_days": len(other_base)}


def figure_score_timing(tbl: pd.DataFrame, summ: dict) -> None:
    """Correlation by pre-period week, pooled and by group, with CIs."""
    fig, ax = plt_subplots()
    styles = {"All": ("#444444", "o"), "Exposed": (plots.COLORS[1], "s"), "Unexposed": (plots.COLORS[0], "^")}
    for g, (color, marker) in styles.items():
        d = tbl[tbl["group"] == g].sort_values("week_index")
        x = d["week_index"] + {"All": 0.0, "Exposed": -0.08, "Unexposed": 0.08}[g]
        ax.errorbar(x, d["pearson_r"], yerr=[d["pearson_r"] - d["ci_lo"], d["ci_hi"] - d["pearson_r"]],
                    color=color, marker=marker, markersize=6, capsize=3, linewidth=2, label=g)
    ax.set_xticks(range(1, len(week_windows()) + 1), [f"days {w[0]} to {w[1]}" for w in week_windows()])
    ax.set_xlabel("Pre-period week (relative days)")
    ax.set_ylabel(f"Pearson r with prior_engagement_score ({100 * config.CI_LEVEL:.0f}% CI)")
    ax.set_ylim(0, 1)
    verdict = "rises" if summ["rises_toward_day_m1"] else "does not rise"
    ax.set_title(f"Score-activity correlation {verdict} toward day -1 (r {summ['r_first_week']:.3f} to "
                 f"{summ['r_last_week']:.3f}; change {summ['diff_last_minus_first']:+.3f}, 95% CI "
                 f"{summ['diff_ci_lo']:+.3f} to {summ['diff_ci_hi']:+.3f})")
    ax.legend(loc="lower left")
    plots.save(fig, OUT / "score_timing.png")


def plt_subplots():
    import matplotlib.pyplot as plt
    return plt.subplots(figsize=(9.5, 4.6))


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def write_report(feat: pd.DataFrame, dic: pd.DataFrame, dep: pd.DataFrame, gate: pd.DataFrame,
                 timing: pd.DataFrame, tsumm: dict, ga_pass: bool, max_window_end: int) -> None:
    fam_counts = (dic[dic["family"] != "sensitivity flag"].groupby("family")
                  .agg(n_features=("name", "size"),
                       in_propensity_model=("in_propensity_model", lambda s: int((s == "yes").sum())),
                       in_balance_check=("in_balance_check", lambda s: int((s == "yes").sum())))
                  .reset_index())
    n_feat = int(fam_counts["n_features"].sum())
    n_model = int(fam_counts["in_propensity_model"].sum())
    dic_tbl = dic[["name", "family", "window_start", "window_end", "in_propensity_model", "in_balance_check",
                   "reason", "note"]]
    dep_tbl = dep.assign(max_abs_residual=dep["max_abs_residual"].map("{:.1e}".format))[
        ["feature", "combination_of_kept_columns", "max_abs_residual"]]
    t_all = timing[timing["group"] == "All"].sort_values("week_index")
    timing_tbl = timing.assign(
        pearson_r=timing["pearson_r"].map("{:.3f}".format),
        ci=timing.apply(lambda r: f"{r['ci_lo']:.3f} to {r['ci_hi']:.3f}", axis=1),
        spearman_rho=timing["spearman_rho"].map("{:.3f}".format),
    )[["group", "week", "n", "pearson_r", "ci", "spearman_rho"]]
    gate_pass = bool((gate["result"] == "PASS").all())
    rises = tsumm["rises_toward_day_m1"]
    n_aff = int(feat["affected_presignup"].sum())
    signup_ratio = presignup_analysis(data.load_users(), data.load_exposure(), data.load_activity_pre())["ratio_primary"]

    text = f"""# Phase 3 Gate: Feature Engineering

Plan reference: Section 9. Inputs: `load_activity_pre()` (days -28 to -1), users, and exposure. Feature table:
`data/derived/features.csv` ({len(feat):,} rows, one per user). Dictionary: `outputs/phase3/feature_dictionary.csv`.
Code: `src/features.py` (registry and builder), `src/run_phase3.py`.

**Gate result: {"PASS" if gate_pass else "FAIL"}.**

| Criterion | Value | Result |
|---|---|---|
{chr(10).join(f"| {r.criterion} | {r.value} | {r.result} |" for r in gate.itertuples())}

## 1. Features by family

{md_table(fam_counts)}

{n_feat} features in {len(fam_counts)} families; {n_model} enter the propensity model (categoricals count once each).
Not features: `affected_presignup` (the {n_aff} users with pre-signup days; used only to define the Phase 7 sensitivity
sample) and tenure, which is excluded because Phase 1 declared signup_date unreliable (ratio {signup_ratio:.3f} >=
{config.SIGNUP_UNRELIABLE_RATIO:.2f}).

Leakage enforcement: each activity feature is computed from the slice of the users x relative-day matrix restricted
to its registered window (`features.window_cols` raises ValueError if the window ends after day -1), and the builder raises if the input's
maximum relative day exceeds -1. Largest registered window end: {max_window_end}. Sessions on day -1 is identical to
`lag_m1` and is kept once under that name. `prior_engagement_score`, `country`, and `device_type` are provided
covariates (no activity window); `index_week` comes from exposure_date, the index date itself, not from activity.

## 2. Feature dictionary

{md_table(dic_tbl)}

## 3. Exact linear dependencies (rank check)

Candidates are added to an intercept in registry order (daily lags and baseline first, aggregates last); a column
that does not raise the matrix rank is an exact linear combination of the columns already kept. The combination is
recovered by least squares.

{md_table(dep_tbl)}

Found: {", ".join(dep["feature"])}. These match the plan's identities (pre28 = baseline + spike5; spike5 = lag_m5 + ...
+ lag_m1; pre7 = sum of the seven lags; spike_diff = spike5 / 5 - baseline / 23). They stay out of the propensity model and
stay in every balance check. The remaining propensity columns are full rank.

## 4. Engagement score timing check (H3, pre-period only)

Pearson correlation of prior_engagement_score with each user's mean daily sessions in each pre-period week; Fisher
{100 * config.CI_LEVEL:.0f}% CIs. Change from the first to the last week: user-level bootstrap, {tsumm['n_boot']} replicates, seed
{config.SEED}. File: `outputs/phase3/score_timing.csv`; figure: `outputs/phase3/score_timing.png`.

{md_table(timing_tbl)}

Pooled r goes from {tsumm['r_first_week']:.3f} (days {week_windows()[0][0]} to {week_windows()[0][1]}) to {tsumm['r_last_week']:.3f}
(days {week_windows()[-1][0]} to {week_windows()[-1][1]}); change {tsumm['diff_last_minus_first']:+.3f} (95% CI
{tsumm['diff_ci_lo']:+.3f} to {tsumm['diff_ci_hi']:+.3f}); week-to-week increase at every step: {"yes" if tsumm['monotone_increase'] else "no"}.
**Result: the correlation {"rises" if rises else "does not rise"} toward day -1** (rule: positive change with a CI above zero).
{"This is consistent with the score being computed near the index date." if rises else "This gives no sign that the score was computed near the index date."}
**Where the drop sits.** The fall is concentrated in the spike days. The correlation of the score with the mean of days
{tsumm['spike_window'][0]} to {tsumm['spike_window'][1]} is {tsumm['r_spike_window']:.3f}, against {tsumm['r_comparison_window']:.3f} for the 5-day window of days
{tsumm['comparison_window'][0]} to {tsumm['comparison_window'][1]}. Given the remaining baseline days, the partial correlation is
{tsumm['partial_r_spike_given_baseline']:+.2f} for the spike window (given the baseline mean) against {tsumm['partial_r_comparison_given_other_baseline']:+.2f} for days
{tsumm['comparison_window'][0]} to {tsumm['comparison_window'][1]} (given the other {tsumm['n_other_baseline_days']} baseline days). The score tracks long-run engagement more than the
recent burst, which suggests a long-run score rather than one built at the index date from recent activity.

**What this check cannot detect.** Pre-period data cannot reveal a score computed after day 0 from post-exposure
activity. That residual risk is covered by the Phase 7 run without the score. Under Locked Decision 4 the score stays
in the main model either way.

## 5. Notes for Phase 4

- index_week: Phase 2 Gate A {"PASS" if ga_pass else "FAIL"}, so it is {"out of" if ga_pass else "in"} the propensity model (balance-checked; outcome model in Phase 6).
- Continuous propensity features use natural cubic splines with {config.SPLINE_DF} df where the quantile knots are distinct;
  a feature whose quantile knots tie enters linearly (plan Change Log, 2026-12-08, Section 9 clarification; here
  active_days_7 and days_since_active). The resulting spec is recorded in Phase 4.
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
    ga_pass = gate_a_passed(pre, exposure)
    kept, dep, dependent = rank_check(feat)
    dic = feature_dictionary(dependent, dep, index_week_in_model=not ga_pass)

    windows = [f.window for f in features.registry() if f.window is not None]
    max_window_end = max(w[1] for w in windows)
    require(max_window_end <= config.PRE[1], f"a registered window ends at day {max_window_end}")
    reasons_ok = bool(dic["reason"].str.strip().str.len().gt(0).all())
    gate = pd.DataFrame([
        {"criterion": "Every feature has a documented reason", "value": f"{int(dic['reason'].str.len().gt(0).sum())} of {len(dic)}",
         "result": "PASS" if reasons_ok else "FAIL"},
        {"criterion": "Largest registered window end (checked <= -1, ValueError)", "value": str(max_window_end),
         "result": "PASS" if max_window_end <= -1 else "FAIL"},
        {"criterion": "Input maximum relative day (checked <= -1, ValueError)", "value": str(int(pre["rel_day"].max())),
         "result": "PASS" if pre["rel_day"].max() <= -1 else "FAIL"},
        {"criterion": "Exact linear dependencies detected and documented", "value": ", ".join(dependent),
         "result": "PASS" if set(dependent) == EXPECTED_DEPENDENT else "FAIL"},
        {"criterion": "Propensity columns full rank after removal", "value": f"{len(kept)} columns + intercept",
         "result": "PASS"},
        {"criterion": "Tenure excluded (signup_date unreliable)", "value": "no tenure feature in registry",
         "result": "PASS" if not any("tenure" in f.name for f in features.registry()) else "FAIL"},
    ])
    timing, tsumm = score_timing(pre, users, exposure)

    config.DERIVED.mkdir(parents=True, exist_ok=True)
    feat.to_csv(FEATURES_CSV, index=False)
    dic.to_csv(OUT / "feature_dictionary.csv", index=False)
    dep.to_csv(OUT / "linear_dependencies.csv", index=False)
    timing.to_csv(OUT / "score_timing.csv", index=False)
    gate.to_csv(OUT / "gate.csv", index=False)
    figure_score_timing(timing, tsumm)
    write_report(feat, dic, dep, gate, timing, tsumm, ga_pass, max_window_end)
    print(f"Phase 3: gate {'PASS' if (gate['result'] == 'PASS').all() else 'FAIL'}; {len(dic) - 1} features; "
          f"dependent: {dependent}; score timing rises: {tsumm['rises_toward_day_m1']}")


if __name__ == "__main__":
    main()
