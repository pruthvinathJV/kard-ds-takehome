"""Phase 2: assignment mechanism (plan Section 8).

Uses pre-period data only (days -28 to -1). Produces the DAG, the unadjusted SMD table,
daily pre-period curves, spike start days, index date distributions, the calendar trend
among unexposed users, and reports/phase2_gate.md (Gate A, Gate B, preliminary hunch verdicts).

Run from the project root:
    .venv/bin/python -m src.run_phase2
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from src import config, data, diagnostics, plots
from src.run_phase1 import CAMPAIGN_END, CAMPAIGN_START, dormant_counts, md_table, pct, presignup_analysis, user_pre28

OUT = config.OUTPUTS / "phase2"
REPORT = config.REPORTS / "phase2_gate.md"

# Spike start search window from the plan Change Log (2026-12-08). Not in config; see
# the Phase 2 report's open questions.
SPIKE_START_SEARCH = (-14, -1)

N_BASELINE_DAYS = config.BASELINE[1] - config.BASELINE[0] + 1
N_SPIKE_DAYS = config.SPIKE[1] - config.SPIKE[0] + 1
CATEGORICAL = ["country", "device_type"]
NUMERIC = ["pre28", "pre7", "baseline", "baseline_mean", "spike5", "spike_diff", "spike_ratio",
           "active_days_28", "active_days_7", "sessions_day_m1", "prior_engagement_score"]
FAMILY = {
    "pre28": "level", "baseline": "level", "baseline_mean": "level", "active_days_28": "level",
    "prior_engagement_score": "level",
    "pre7": "spike", "spike5": "spike", "spike_diff": "spike", "spike_ratio": "spike",
    "active_days_7": "spike", "sessions_day_m1": "spike",
}


# ---------------------------------------------------------------------------
# Inputs and features (days -28 to -1 only)
# ---------------------------------------------------------------------------
def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Users, exposure, and pre-period activity through the data layer (outcome lock respected)."""
    users, exposure, pre = data.load_users(), data.load_exposure(), data.load_activity_pre()
    assert pre["rel_day"].max() <= -1, "outcome lock: pre-period file must end at day -1"
    return users, exposure, pre


def daily_matrix(pre: pd.DataFrame) -> pd.DataFrame:
    """Users x relative day (-28 .. -1) matrix of sessions."""
    mat = pre.pivot(index="user_id", columns="rel_day", values="sessions")
    assert mat.columns.max() <= -1 and mat.notna().all().all()
    return mat


def window_cols(window: tuple[int, int]) -> list[int]:
    """Inclusive list of relative days; asserts the window ends before day 0."""
    assert window[1] <= -1, f"feature window {window} reaches day 0 or later"
    return list(range(window[0], window[1] + 1))


def descriptive_features(mat: pd.DataFrame, users: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    """Descriptive pre-period variables (plan Section 3 definitions), one row per user."""
    f = pd.DataFrame(index=mat.index)
    f["pre28"] = mat[window_cols(config.PRE)].sum(axis=1)
    f["pre7"] = mat[window_cols(config.PRE7)].sum(axis=1)
    f["baseline"] = mat[window_cols(config.BASELINE)].sum(axis=1)
    f["baseline_mean"] = f["baseline"] / N_BASELINE_DAYS
    f["spike5"] = mat[window_cols(config.SPIKE)].sum(axis=1)
    f["spike_diff"] = f["spike5"] / N_SPIKE_DAYS - f["baseline_mean"]
    f["spike_ratio"] = ((f["spike5"] / N_SPIKE_DAYS + config.SPIKE_RATIO_OFFSET)
                        / (f["baseline_mean"] + config.SPIKE_RATIO_OFFSET))
    f["active_days_28"] = (mat[window_cols(config.PRE)] > 0).sum(axis=1)
    f["active_days_7"] = (mat[window_cols(config.PRE7)] > 0).sum(axis=1)
    f["sessions_day_m1"] = mat[-1]
    f = f.reset_index()
    f = (f.merge(users[["user_id", "prior_engagement_score", "country", "device_type"]], on="user_id",
                 validate="one_to_one")
          .merge(exposure[["user_id", "exposed", "exposure_date"]], on="user_id", validate="one_to_one"))
    assert np.isclose(f["pre28"], f["baseline"] + f["spike5"]).all()
    return f


# ---------------------------------------------------------------------------
# Step 2: unadjusted SMDs
# ---------------------------------------------------------------------------
def smd_table(feat: pd.DataFrame) -> pd.DataFrame:
    """Unadjusted balance table, exposed vs unexposed, sorted by |SMD| descending."""
    X = diagnostics.covariate_frame(feat, NUMERIC, CATEGORICAL)
    bal = diagnostics.balance_table(X, feat["exposed"], smd_flag=config.TARGETING_SMD_FLAG)
    bal["family"] = bal["variable"].map(FAMILY).fillna("categorical")
    return bal.sort_values("abs_smd", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Step 3: daily curves
# ---------------------------------------------------------------------------
def daily_curves(pre: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    """Mean sessions by group and relative day with CIs, plus the per-day unadjusted SMD."""
    d = pre.merge(exposure[["user_id", "exposed"]], on="user_id", validate="many_to_one")
    rows = []
    for (g, day), s in d.groupby(["exposed", "rel_day"])["sessions"]:
        m, se, lo, hi, n = diagnostics.mean_ci(s, config.CI_LEVEL)
        rows.append({"exposed": g, "group": plots.LABELS[g], "rel_day": day, "mean": m, "se": se,
                     "ci_lo": lo, "ci_hi": hi, "n_users": n})
    out = pd.DataFrame(rows)
    smd_by_day = {day: diagnostics.smd(s[s["exposed"] == 1]["sessions"], s[s["exposed"] == 0]["sessions"])
                  for day, s in d.groupby("rel_day")}
    out["smd_day"] = out["rel_day"].map(smd_by_day)
    return out.sort_values(["exposed", "rel_day"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Step 4: spike start day (Change Log rule)
# ---------------------------------------------------------------------------
def spike_start(curves: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per group: relative day in the search window with the largest day-over-day increase in the mean.

    Also returns the relative spike size: mean of days -5..-1 vs mean of days -28..-6.
    """
    steps, summary = [], []
    for g in (1, 0):
        m = curves[curves["exposed"] == g].set_index("rel_day")["mean"]
        step = (m - m.shift(1)).loc[SPIKE_START_SEARCH[0]:SPIKE_START_SEARCH[1]]
        ranked = step.sort_values(ascending=False)
        for day, val in step.items():
            steps.append({"group": plots.LABELS[g], "exposed": g, "rel_day": day, "step": val,
                          "rank": int((ranked.index == day).nonzero()[0][0]) + 1})
        spike_days = m.loc[config.SPIKE[0]:config.SPIKE[1]]
        base_days = m.loc[config.BASELINE[0]:config.BASELINE[1]]
        spike_mean, base_mean = spike_days.mean(), base_days.mean()
        trend = m.loc[config.TREND[0]:config.TREND[1]]
        slope_per_day = np.polyfit(trend.index.to_numpy(dtype=float), trend.to_numpy(), 1)[0]
        summary.append({
            "group": plots.LABELS[g], "exposed": g,
            "spike_start_day": int(ranked.index[0]), "step_size": float(ranked.iloc[0]),
            "second_day": int(ranked.index[1]), "second_step": float(ranked.iloc[1]),
            "step_margin": float(ranked.iloc[0] - ranked.iloc[1]),
            "mean_spike_days": float(spike_mean), "mean_baseline_days": float(base_mean),
            "spike_abs_increase": float(spike_mean - base_mean),
            "spike_relative_size": float(spike_mean / base_mean),
            "min_spike_day_mean": float(spike_days.min()), "max_baseline_day_mean": float(base_days.max()),
            "spike_days_all_above_baseline": bool(spike_days.min() > base_days.max()),
            "baseline_trend_per_week": float(7 * slope_per_day),
        })
    return pd.DataFrame(summary), pd.DataFrame(steps)


# ---------------------------------------------------------------------------
# Step 5: index date distribution
# ---------------------------------------------------------------------------
def index_dates(exposure: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Daily shares of index dates by group (Feb 1 to 14), max absolute difference, and index-day SMD."""
    e = exposure.assign(index_day=(exposure["exposure_date"] - CAMPAIGN_START).dt.days)
    days = pd.date_range(CAMPAIGN_START, CAMPAIGN_END, freq="D")
    counts = pd.crosstab(e["exposure_date"], e["exposed"]).reindex(days, fill_value=0)
    shares = pd.DataFrame({
        "date": days.date, "index_day": range(len(days)),
        "n_exposed": counts[1].to_numpy(), "n_unexposed": counts[0].to_numpy(),
    })
    shares["share_exposed"] = shares["n_exposed"] / shares["n_exposed"].sum()
    shares["share_unexposed"] = shares["n_unexposed"] / shares["n_unexposed"].sum()
    shares["diff_pp"] = 100 * (shares["share_exposed"] - shares["share_unexposed"])
    idx_t, idx_c = e.loc[e["exposed"] == 1, "index_day"], e.loc[e["exposed"] == 0, "index_day"]
    worst = shares.loc[shares["diff_pp"].abs().idxmax()]
    summ = {
        "index_day_smd": diagnostics.smd(idx_t, idx_c),
        "max_abs_share_diff": float(shares["diff_pp"].abs().max() / 100),
        "max_diff_date": str(worst["date"]),
        "mean_index_day_exposed": float(idx_t.mean()),
        "mean_index_day_unexposed": float(idx_c.mean()),
        "share_week1_exposed": float((idx_t <= 6).mean()),
        "share_week1_unexposed": float((idx_c <= 6).mean()),
        "min_share": float(shares[["share_exposed", "share_unexposed"]].min().min()),
        "max_share": float(shares[["share_exposed", "share_unexposed"]].max().max()),
    }
    return shares, summ


# ---------------------------------------------------------------------------
# Step 6: calendar trend among unexposed users
# ---------------------------------------------------------------------------
def calendar_trend(pre: pd.DataFrame, exposure: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Mean daily sessions by calendar date, unexposed users, pre-period rows only.

    Raw means by date are the plan-specified view. Each calendar date mixes users at
    different relative days (the last dates come only from late-index users close to
    day -1, i.e. inside the spike), so relative-day composition can masquerade as a
    calendar trend. The adjusted view holds relative day fixed with a two-way model,
    sessions ~ C(date) + C(rel_day); it is identified because index dates vary across
    users. Adjusted date means are the date effects evaluated at the sample's average
    relative-day mix. Linear slopes: sessions ~ cal_day (raw) and sessions ~ cal_day +
    C(rel_day) (adjusted). All standard errors are clustered by user.
    """
    u = pre.merge(exposure[["user_id", "exposed"]], on="user_id", validate="many_to_one")
    u = u[u["exposed"] == 0].copy()
    assert u["rel_day"].max() <= -1
    t0 = u["date"].min()
    u["cal_day"] = (u["date"] - t0).dt.days
    u["date_key"] = u["date"].dt.strftime("%Y-%m-%d")
    cluster = {"groups": u["user_id"]}
    alpha = 1 - config.CI_LEVEL

    # Two-way model: one coefficient per date (no intercept) plus relative-day effects (ref = day -28)
    two_way = smf.ols("sessions ~ 0 + C(date_key) + C(rel_day)", data=u).fit(cov_type="cluster", cov_kwds=cluster)
    rel_effects = pd.Series({int(k.split("[T.")[1].rstrip("]")): v for k, v in two_way.params.items()
                             if k.startswith("C(rel_day)")})
    shift = u["rel_day"].map(rel_effects).fillna(0.0).mean()   # average relative-day mix
    ci = two_way.conf_int(alpha=alpha)

    rows = []
    for date, s in u.groupby("date"):
        m, se, lo, hi, n = diagnostics.mean_ci(s["sessions"], config.CI_LEVEL)
        key = f"C(date_key)[{date.strftime('%Y-%m-%d')}]"
        rows.append({"date": date.date(), "weekday": date.strftime("%a"), "cal_day": int((date - t0).days),
                     "n_users": n, "mean_rel_day": s["rel_day"].mean(), "mean": m, "se": se, "ci_lo": lo,
                     "ci_hi": hi, "adj_mean": two_way.params[key] + shift,
                     "adj_ci_lo": ci.loc[key, 0] + shift, "adj_ci_hi": ci.loc[key, 1] + shift})
    by_date = pd.DataFrame(rows)

    fits = {}
    for name, formula in [("raw", "sessions ~ cal_day"), ("adjusted", "sessions ~ cal_day + C(rel_day)")]:
        res = smf.ols(formula, data=u).fit(cov_type="cluster", cov_kwds=cluster)
        lo, hi = res.conf_int(alpha=alpha).loc["cal_day"]
        fits[name] = {"slope_per_week": float(7 * res.params["cal_day"]), "ci_lo_per_week": float(7 * lo),
                      "ci_hi_per_week": float(7 * hi), "slope_per_day": float(res.params["cal_day"])}

    weekday = by_date.groupby("weekday")["adj_mean"].mean()
    weekend = weekday[["Sat", "Sun"]].mean()
    weekdays = weekday.drop(["Sat", "Sun"]).mean()
    summ = {
        "first_date": str(by_date["date"].min()), "last_date": str(by_date["date"].max()),
        "n_dates": int(len(by_date)), "min_users_per_date": int(by_date["n_users"].min()),
        "max_users_per_date": int(by_date["n_users"].max()),
        "raw": fits["raw"], "adjusted": fits["adjusted"],
        "mean_first_week_raw": float(by_date.head(7)["mean"].mean()),
        "mean_last_week_raw": float(by_date.tail(7)["mean"].mean()),
        "mean_first_week_adj": float(by_date.head(7)["adj_mean"].mean()),
        "mean_last_week_adj": float(by_date.tail(7)["adj_mean"].mean()),
        "adj_weekend_mean": float(weekend), "adj_weekday_mean": float(weekdays),
    }
    return by_date, summ


def main_compute() -> dict:
    """Compute every Phase 2 result and write the CSV tables."""
    OUT.mkdir(parents=True, exist_ok=True)
    users, exposure, pre = load_inputs()
    mat = daily_matrix(pre)
    feat = descriptive_features(mat, users, exposure)
    bal = smd_table(feat)
    curves = daily_curves(pre, exposure)
    spike, steps = spike_start(curves)
    shares, idx = index_dates(exposure)
    cal, cal_summ = calendar_trend(pre, exposure)
    return dict(users=users, exposure=exposure, pre=pre, feat=feat, bal=bal, curves=curves, spike=spike,
                steps=steps, shares=shares, idx=idx, cal=cal, cal_summ=cal_summ)




# ---------------------------------------------------------------------------
# Gates
# ---------------------------------------------------------------------------
def gate_a(idx: dict, spike: pd.DataFrame) -> pd.DataFrame:
    """Gate A criteria (index date validity) with values and PASS/FAIL."""
    sp = spike.set_index("exposed")
    same_day = sp.loc[1, "spike_start_day"] == sp.loc[0, "spike_start_day"]
    rows = [
        {"criterion": "Index-day SMD (days since Feb 1), absolute value", "value": f"{idx['index_day_smd']:.3f}",
         "threshold": f"< {config.INDEX_DAY_SMD_MAX:.2f}", "result": abs(idx["index_day_smd"]) < config.INDEX_DAY_SMD_MAX},
        {"criterion": "Max absolute daily share difference, Feb 1 to 14",
         "value": f"{100 * idx['max_abs_share_diff']:.2f} pp ({idx['max_diff_date']})",
         "threshold": f"<= {100 * config.INDEX_DAILY_SHARE_DIFF_MAX:.0f} pp",
         "result": idx["max_abs_share_diff"] <= config.INDEX_DAILY_SHARE_DIFF_MAX},
        {"criterion": "Spike start day, exposed vs unexposed (Change Log rule)",
         "value": f"{int(sp.loc[1, 'spike_start_day'])} vs {int(sp.loc[0, 'spike_start_day'])}",
         "threshold": "same relative day", "result": bool(same_day)},
    ]
    out = pd.DataFrame(rows)
    out["result"] = out["result"].map({True: "PASS", False: "FAIL"})
    return out


def fmt_vars(bal: pd.DataFrame) -> str:
    """'name (+0.75), name (-0.18)' for the given rows, in table order."""
    return ", ".join(f"{r.variable} ({r.smd:+.2f})" for r in bal.itertuples())


def targeting_rule(bal: pd.DataFrame, spike: pd.DataFrame) -> tuple[str, bool]:
    """Written targeting rule naming every flagged variable and the spike window. Returns (text, passed)."""
    flagged = bal[bal["flag"]]
    sp = spike.set_index("exposed")
    level = flagged[flagged["family"] == "level"]
    spk = flagged[flagged["family"] == "spike"]
    cat = flagged[flagged["family"] == "categorical"]
    not_flagged = bal[~bal["flag"]]
    level_range = (level["abs_smd"].min(), level["abs_smd"].max()) if len(level) else (np.nan, np.nan)
    ratio_row = bal.set_index("variable").loc["spike_ratio"]
    same = sp.loc[1, "spike_start_day"] == sp.loc[0, "spike_start_day"]
    start = int(sp.loc[1, "spike_start_day"])
    window_txt = (f"days {start} to {config.SPIKE[1]}" if same else
                  f"days {int(sp.loc[1, 'spike_start_day'])} (exposed) and {int(sp.loc[0, 'spike_start_day'])} "
                  f"(unexposed) to {config.SPIKE[1]}")
    text = (
        f"Exposed users differ from unexposed users before day 0 on {len(flagged)} of {len(bal)} covariates with "
        f"unadjusted |SMD| >= {config.TARGETING_SMD_FLAG:.1f}, in three groups. "
        f"(1) Engagement level: {fmt_vars(level)}. "
        f"(2) The recent spike and recency: {fmt_vars(spk)}. "
        f"(3) Platform and market: {fmt_vars(cat)}"
        + (f"; {fmt_vars(not_flagged)} fall below the flag. " if len(not_flagged) else ". ")
        + f"The spike window is {window_txt}: both groups' daily means step up on day {start} "
        f"(+{sp.loc[1, 'step_size']:.2f} sessions/day exposed, +{sp.loc[0, 'step_size']:.2f} unexposed) and every day "
        f"from {config.SPIKE[0]} to {config.SPIKE[1]} stays above every baseline day. Relative to each group's days "
        f"{config.BASELINE[0]} to {config.BASELINE[1]} mean, the spike is +{100 * (sp.loc[1, 'spike_relative_size'] - 1):.0f}% for "
        f"exposed and +{100 * (sp.loc[0, 'spike_relative_size'] - 1):.0f}% for unexposed. Most of the separation is engagement "
        f"level (|SMD| {level_range[0]:.2f} to {level_range[1]:.2f}); the relative spike is a secondary signal "
        f"(spike_ratio SMD {ratio_row['smd']:+.2f}). Our reading: targeting favored already-engaged users, more often on iOS "
        f"and in the US, at a moment of elevated recent activity, and the unexposed index date marks a spike of the same "
        f"timing but smaller size. Evidence: `outputs/phase2/smd_unadjusted.csv`, `outputs/phase2/love_plot_unadjusted.png`, "
        f"`outputs/phase2/daily_curves.png`, `outputs/phase2/spike_start.csv`."
    )
    return text, bool(len(flagged) > 0)


# ---------------------------------------------------------------------------
# Hunch verdicts (preliminary)
# ---------------------------------------------------------------------------
def phase1_context(users: pd.DataFrame, exposure: pd.DataFrame, pre: pd.DataFrame) -> dict:
    """Phase 1 quantities needed for H4, H6, and H8, recomputed with the Phase 1 functions."""
    per_user = user_pre28(pre, exposure)
    tail = diagnostics.distribution_summary(per_user["pre28"], winsor_pct=config.WINSOR_PCT)
    dorm = dormant_counts(per_user).set_index("exposed")
    ps = presignup_analysis(users, exposure, pre)
    return {"tail": tail, "dorm": dorm, "ps": ps, "unexp_share": float((exposure["exposed"] == 0).mean())}


def hunch_verdicts(r: dict, gate_a_tbl: pd.DataFrame, p1: dict) -> pd.DataFrame:
    """Preliminary verdicts for H1, H4, H6, H7, H8, H10, H11 (status stays Open)."""
    idx, sp, cs = r["idx"], r["spike"].set_index("exposed"), r["cal_summ"]
    tail, dorm, ps = p1["tail"], p1["dorm"], p1["ps"]
    ga = gate_a_tbl.set_index("criterion")["result"]
    h1_ok = (ga.iloc[0] == "PASS") and (ga.iloc[1] == "PASS")
    adj = cs["adjusted"]
    flat = adj["ci_lo_per_week"] <= 0 <= adj["ci_hi_per_week"]
    same = sp.loc[1, "spike_start_day"] == sp.loc[0, "spike_start_day"]
    at_cfg = same and sp.loc[1, "spike_start_day"] == config.SPIKE[0]
    contained = bool(sp.loc[1, "spike_days_all_above_baseline"] and sp.loc[0, "spike_days_all_above_baseline"])
    rows = [
        ("H1", "Unexposed index dates mimic the exposed calendar",
         f"Index-day SMD {idx['index_day_smd']:.3f}; max daily share gap {100 * idx['max_abs_share_diff']:.2f} pp "
         f"({idx['max_diff_date']}); mean index day {idx['mean_index_day_exposed']:.2f} vs {idx['mean_index_day_unexposed']:.2f}; "
         f"week-1 share {pct(idx['share_week1_exposed'])} vs {pct(idx['share_week1_unexposed'])}.",
         "supported" if h1_ok else "not supported"),
        ("H4", "Heavy tails let a few heavy users drive the mean",
         f"pre28 skewness {tail['skewness']:.2f}, max {tail['max']:.0f} vs p99 {tail['p99']:.0f}; top 1% of users hold "
         f"{pct(tail['share_top1pct'])} of pre-period sessions; a p99 cap moves the pre28 mean by {tail['winsor_mean_change_pct']:.2f}%.",
         "skewed but not concentrated in the pre-period; outcome tails tested in Phase 7"),
        ("H6", "Dormant users are mostly unexposed",
         f"Dormant users: {int(dorm['n_dormant'].sum())} of 5,000. Low-activity tail (pooled bottom decile of pre28, <= "
         f"{dorm.loc[0, 'pooled_p10_pre28']:.0f}): {pct(dorm.loc[0, 'share_of_bottom_decile'])} unexposed vs "
         f"{pct(p1['unexp_share'])} of the sample.",
         "no dormant users exist; the low-activity tail is mostly unexposed; overlap checked in Phase 4"),
        ("H7", "A global February trend confounds the comparison",
         f"Unexposed, pre-period rows: raw slope {cs['raw']['slope_per_week']:+.3f} sessions/day per week "
         f"(95% CI {cs['raw']['ci_lo_per_week']:+.3f} to {cs['raw']['ci_hi_per_week']:+.3f}); holding relative day fixed "
         f"{adj['slope_per_week']:+.3f} (95% CI {adj['ci_lo_per_week']:+.3f} to {adj['ci_hi_per_week']:+.3f}). Weekend days "
         f"{cs['adj_weekend_mean']:.2f} vs weekdays {cs['adj_weekday_mean']:.2f} (adjusted means).",
         ("no calendar trend detected once relative day is fixed (the raw rise is spike composition), though the CI "
          "cannot exclude a small drift; index dates are balanced, so any common trend hits both groups alike; "
          "weekly cycle cancels in 7-day windows"
          if flat else "a calendar trend remains after holding relative day fixed")),
        ("H8", "Pre-history is truncated, or signup_date is unreliable",
         f"Pre/post-signup session ratio {ps['ratio_primary']:.3f} (rule: >= {config.SIGNUP_UNRELIABLE_RATIO:.2f}); "
         f"{ps['n_affected_users']:,} users, {ps['n_pre_signup_user_days']:,} user-days, {pct(ps['share_pre_signup_days_nonzero'])} non-zero; "
         f"affected share {pct(ps['_by_group'].set_index('exposed').loc[1, 'share_affected'])} exposed vs "
         f"{pct(ps['_by_group'].set_index('exposed').loc[0, 'share_affected'])} unexposed.",
         ("signup_date unreliable, truncation not supported; no tenure feature, sensitivity without affected users"
          if ps["signup_unreliable"] else "signup_date trusted")),
        ("H10", "Unexposed index dates are tied to their own spike",
         f"Spike start day {int(sp.loc[1, 'spike_start_day'])} (exposed) and {int(sp.loc[0, 'spike_start_day'])} (unexposed); "
         f"largest step +{sp.loc[1, 'step_size']:.3f} vs next +{sp.loc[1, 'second_step']:.3f} (exposed), "
         f"+{sp.loc[0, 'step_size']:.3f} vs next +{sp.loc[0, 'second_step']:.3f} (unexposed).",
         "supported" if same else "not supported"),
        ("H11", "The spike window is days -5 to -1",
         f"Start day {int(sp.loc[1, 'spike_start_day'])} in both groups; min daily mean on days -5 to -1 vs max on days "
         f"-28 to -6: {sp.loc[1, 'min_spike_day_mean']:.2f} vs {sp.loc[1, 'max_baseline_day_mean']:.2f} (exposed), "
         f"{sp.loc[0, 'min_spike_day_mean']:.2f} vs {sp.loc[0, 'max_baseline_day_mean']:.2f} (unexposed).",
         "supported" if (at_cfg and contained) else "not fully supported"),
    ]
    out = pd.DataFrame(rows, columns=["hunch", "statement", "evidence", "verdict"])
    out["status"] = "Open, preliminary: " + out["verdict"]
    return out.drop(columns="verdict")


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def make_figures(r: dict) -> None:
    """DAG, love plot, daily curves, index date shares, calendar trend."""
    bal, sp, idx, cs = r["bal"], r["spike"].set_index("exposed"), r["idx"], r["cal_summ"]
    plots.draw_dag(OUT / "dag.png",
                   "Assumed causal structure: six pre-exposure factors drive both exposure and sessions; "
                   "intent is unmeasured")

    n_flag = int(bal["flag"].sum())
    plots.love_plot(bal, config.TARGETING_SMD_FLAG,
                    f"Exposed users are more engaged and spikier before day 0: "
                    f"{n_flag} of {len(bal)} covariates have |SMD| >= {config.TARGETING_SMD_FLAG:g}",
                    OUT / "love_plot_unadjusted.png")

    same = sp.loc[1, "spike_start_day"] == sp.loc[0, "spike_start_day"]
    title = (f"Both groups step up on day {int(sp.loc[1, 'spike_start_day'])}; the exposed spike is larger "
             f"(+{100 * (sp.loc[1, 'spike_relative_size'] - 1):.0f}% vs +{100 * (sp.loc[0, 'spike_relative_size'] - 1):.0f}% "
             f"over days {config.BASELINE[0]} to {config.BASELINE[1]})") if same else \
            (f"Spike start differs: day {int(sp.loc[1, 'spike_start_day'])} exposed vs "
             f"{int(sp.loc[0, 'spike_start_day'])} unexposed")
    plots.group_curves(r["curves"], "rel_day", title, "Day relative to exposure / index date (days)",
                       f"Mean sessions per user-day ({100 * config.CI_LEVEL:.0f}% CI)", OUT / "daily_curves.png",
                       shade=config.SPIKE, shade_label=f"spike window, days {config.SPIKE[0]} to {config.SPIKE[1]}",
                       marks={g: int(sp.loc[g, "spike_start_day"]) for g in (0, 1)})

    plots.index_share_plot(r["shares"], config.INDEX_DAILY_SHARE_DIFF_MAX,
                           f"Index dates are spread alike over Feb 1 to 14 (max daily gap "
                           f"{100 * idx['max_abs_share_diff']:.1f} pp, index-day SMD {idx['index_day_smd']:.3f})",
                           OUT / "index_date_shares.png")

    cal = r["cal"].assign(date=lambda d: pd.to_datetime(d["date"]))
    raw, adj = cs["raw"], cs["adjusted"]
    flat = adj["ci_lo_per_week"] <= 0 <= adj["ci_hi_per_week"]
    title = ("Unexposed users: the raw January to February rise disappears once relative day is held fixed"
             if flat else "Unexposed users: a calendar trend remains after holding relative day fixed")
    adj_df = cal.rename(columns={"mean": "raw_mean", "adj_mean": "mean", "ci_lo": "raw_lo", "ci_hi": "raw_hi",
                                 "adj_ci_lo": "ci_lo", "adj_ci_hi": "ci_hi"})
    plots.single_curve_panels(
        [
            {"df": cal, "x": "date", "ylabel": "Mean sessions\nper user-day",
             "subtitle": f"Raw means by date (plan view): slope {raw['slope_per_week']:+.3f} sessions/day per week "
                         f"(95% CI {raw['ci_lo_per_week']:+.3f} to {raw['ci_hi_per_week']:+.3f})"},
            {"df": adj_df, "x": "date", "ylabel": "Adjusted mean\nsessions per user-day",
             "subtitle": f"Holding relative day fixed: slope {adj['slope_per_week']:+.3f} sessions/day per week "
                         f"(95% CI {adj['ci_lo_per_week']:+.3f} to {adj['ci_hi_per_week']:+.3f}); dips are weekends"},
        ],
        title, "Calendar date (pre-period rows only, 2026)", OUT / "calendar_trend_unexposed.png", plots.COLORS[0],
    )


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def write_report(r: dict, ga: pd.DataFrame, rule: str, rule_pass: bool, hunches: pd.DataFrame) -> None:
    """Write reports/phase2_gate.md from the computed results."""
    bal, sp, idx, cs = r["bal"], r["spike"].set_index("exposed"), r["idx"], r["cal_summ"]
    ga_pass = bool((ga["result"] == "PASS").all())
    same = sp.loc[1, "spike_start_day"] == sp.loc[0, "spike_start_day"]
    raw, adj = cs["raw"], cs["adjusted"]
    flat = adj["ci_lo_per_week"] <= 0 <= adj["ci_hi_per_week"]

    bal_tbl = bal.assign(
        mean_exposed=bal["mean_exposed"].map("{:.3f}".format), mean_unexposed=bal["mean_unexposed"].map("{:.3f}".format),
        smd=bal["smd"].map("{:+.3f}".format), variance_ratio=bal["variance_ratio"].map("{:.3f}".format),
        flag=bal["flag"].map({True: "FLAG", False: "no"}),
    )[["variable", "family", "mean_exposed", "mean_unexposed", "smd", "variance_ratio", "flag"]]
    vr_out = bal[(bal["variance_ratio"] < config.VR_MIN) | (bal["variance_ratio"] > config.VR_MAX)]
    vr_txt = ", ".join(f"{v.variable} ({v.variance_ratio:.3f})" for v in vr_out.itertuples()) or "none"

    spike_tbl = r["spike"].assign(
        step_size=lambda d: d["step_size"].map("{:+.3f}".format),
        second=lambda d: d.apply(lambda x: f"day {int(x['second_day'])}: {x['second_step']:+.3f}", axis=1),
        mean_baseline_days=lambda d: d["mean_baseline_days"].map("{:.3f}".format),
        mean_spike_days=lambda d: d["mean_spike_days"].map("{:.3f}".format),
        relative=lambda d: d["spike_relative_size"].map(lambda v: f"{v:.3f} (+{100 * (v - 1):.1f}%)"),
        trend=lambda d: d["baseline_trend_per_week"].map("{:+.3f}".format),
    )[["group", "spike_start_day", "step_size", "second", "mean_baseline_days", "mean_spike_days", "relative", "trend"]]
    spike_tbl.columns = ["group", "spike start day", "step (sessions/day)", "next-largest step",
                         f"mean days {config.BASELINE[0]} to {config.BASELINE[1]}", f"mean days {config.SPIKE[0]} to {config.SPIKE[1]}",
                         "relative spike size", f"baseline trend (per week, days {config.TREND[0]} to {config.TREND[1]})"]

    if ga_pass:
        ga_finding = (
            f"All three criteria pass. The unexposed index dates are distributed over the campaign calendar like the "
            f"exposed dates (mean index day {idx['mean_index_day_exposed']:.2f} vs {idx['mean_index_day_unexposed']:.2f}; daily "
            f"shares {pct(idx['min_share'])} to {pct(idx['max_share'])}), and both groups show the same spike starting on day "
            f"{int(sp.loc[1, 'spike_start_day'])}. Following the plan's interpretation, both groups' index dates are moments "
            f"when a user was evaluated for targeting, and the spike is part of how the index date was defined. "
            f"Consequences: index date is not added to the propensity model; index week enters the outcome model only "
            f"(plan Section 9). The comparison remains conditional on the spike, which is why spike features are required "
            f"in Phase 3."
        )
    else:
        failed = ", ".join(ga.loc[ga["result"] == "FAIL", "criterion"])
        ga_finding = (f"Gate A fails on: {failed}. Per the plan, index date is added to the propensity model and index "
                      f"date validity is recorded as a key limitation in the memo.")

    hunch_tbl = hunches[["hunch", "statement", "evidence", "status"]]
    flagged_names = ", ".join(bal.loc[bal["flag"], "variable"])

    text = f"""# Phase 2 Gate: Assignment Mechanism

Plan reference: Section 8 and the Change Log entry of 2026-12-08 (spike start day rule and SMD formula). All inputs
are pre-period (days -28 to -1); the outcome lock was respected. SMD = (exposed mean - unexposed mean) /
sqrt((var_exposed + var_unexposed) / 2), unweighted (`src/diagnostics.py`).

| Gate | Result |
|---|---|
| Gate A, index date validity | **{"PASS" if ga_pass else "FAIL"}** |
| Gate B, targeting rule | **{"PASS" if rule_pass else "FAIL"}** |

## 1. Causal DAG

Figure: `outputs/phase2/dag.png`.

Nodes and arrows (domain knowledge, drawn before modeling):

- **Prior engagement level** (measured by pre28, baseline, active days, prior_engagement_score) raises both the chance
  of being targeted and future sessions. It is the main confounder.
- **Recent activity spike** (days -5 to -1) drew targeting and also raises near-term sessions. The spike fades on its
  own (regression to the mean), so comparing exposed users with their own spiked level, or with unadjusted controls,
  mixes the fade with the ad effect (H2).
- **Country** and **device** shape both campaign delivery (inventory, platform targeting) and baseline app use.
- **Calendar date** (index date) sets how many campaign days fall in the outcome window and carries any global time
  pattern (weekday cycle, February trend).
- **Unobserved intent / interest in the new feature** (dashed, unmeasured) can drive both exposure (targeting models
  pick up intent signals we do not see) and sessions. It cannot be adjusted for or tested; it is the main threat to
  unconfoundedness and is addressed by the Cinelli-Hazlett sensitivity analysis in Phase 7. Intent plausibly also
  produces part of the spike and of engagement, so conditioning on those proxies absorbs some of it, but not all.
- **Exposure -> sessions (days 0 to +6)** is the effect of interest (ATT).

Implied adjustment set: engagement level, spike, country, device, and calendar date, all measured at or before day -1.
No variable on or after day 0 is conditioned on, so no mediator or post-treatment collider enters the model.

## 2. Unadjusted SMDs (exposed vs unexposed)

{md_table(bal_tbl)}

{int(bal['flag'].sum())} of {len(bal)} covariates have |SMD| >= {config.TARGETING_SMD_FLAG:g}. Variance ratios outside
[{config.VR_MIN}, {config.VR_MAX}] before adjustment: {vr_txt}. These matter for the Phase 4 balance gate,
which applies the same variance-ratio bounds after weighting.

Files: `outputs/phase2/smd_unadjusted.csv`, `outputs/phase2/love_plot_unadjusted.png`.

## 3. Daily pre-period curves

Mean sessions per user-day by group and relative day, with {100 * config.CI_LEVEL:.0f}% CIs, in
`outputs/phase2/daily_curves.csv` (also holds the per-day SMD) and `outputs/phase2/daily_curves.png`. Before the spike
both curves drift up slowly over days {config.TREND[0]} to {config.TREND[1]} ({sp.loc[1, 'baseline_trend_per_week']:+.3f} sessions/day per
week exposed, {sp.loc[0, 'baseline_trend_per_week']:+.3f} unexposed), with the exposed curve
{sp.loc[1, 'mean_baseline_days'] - sp.loc[0, 'mean_baseline_days']:.2f} sessions/day higher on average. Both step up on day
{int(sp.loc[1, 'spike_start_day'])} and stay elevated through day -1. The per-day SMD rises from
{r['curves'].query('rel_day == @config.PRE[0]')['smd_day'].iloc[0]:.2f} on day {config.PRE[0]} to
{r['curves'].query('rel_day == -1')['smd_day'].iloc[0]:.2f} on day -1.

## 4. Spike start day (Change Log rule: largest day-over-day increase in the group mean, days {SPIKE_START_SEARCH[0]} to {SPIKE_START_SEARCH[1]})

{md_table(spike_tbl)}

Relative spike size = mean of days {config.SPIKE[0]} to {config.SPIKE[1]} / mean of days {config.BASELINE[0]} to {config.BASELINE[1]}
(group mean daily sessions). The winning step is {sp.loc[1, 'step_size'] / sp.loc[1, 'second_step']:.1f}x the next-largest for exposed
and {sp.loc[0, 'step_size'] / sp.loc[0, 'second_step']:.1f}x for unexposed, so the start day is not a close call. All steps:
`outputs/phase2/spike_steps.csv`; summary: `outputs/phase2/spike_start.csv`.

## 5. Index date distribution

Index day = days since 2026-02-01 (0 to 13). Daily shares: `outputs/phase2/index_date_shares.csv`; figure:
`outputs/phase2/index_date_shares.png`.

| Metric | Exposed | Unexposed |
|---|---|---|
| Mean index day | {idx['mean_index_day_exposed']:.2f} | {idx['mean_index_day_unexposed']:.2f} |
| Share in week 1 (Feb 1 to 7) | {pct(idx['share_week1_exposed'])} | {pct(idx['share_week1_unexposed'])} |

Index-day SMD = {idx['index_day_smd']:.3f}. Max absolute daily share difference = {100 * idx['max_abs_share_diff']:.2f} pp on
{idx['max_diff_date']}. Daily shares range {pct(idx['min_share'])} to {pct(idx['max_share'])} across both groups.

## 6. Calendar trend among unexposed users (H7)

Pre-period rows of the {int(r['exposure']['exposed'].eq(0).sum()):,} unexposed users, {cs['first_date']} to {cs['last_date']}
({cs['n_dates']} dates; {cs['min_users_per_date']:,} to {cs['max_users_per_date']:,} users per date). Files:
`outputs/phase2/calendar_trend_unexposed.csv`, `outputs/phase2/calendar_trend_unexposed.png`.

- **Raw means by date** (plan view) rise from {cs['mean_first_week_raw']:.2f} (first 7 dates) to {cs['mean_last_week_raw']:.2f} (last 7
  dates); slope {raw['slope_per_week']:+.3f} sessions/day per week (95% CI {raw['ci_lo_per_week']:+.3f} to {raw['ci_hi_per_week']:+.3f},
  clustered by user).
- **This rise is a composition effect.** Each date mixes users at different relative days: the first date holds only
  Feb 1 index users at day -28, the last date only Feb 14 index users at day -1 (inside the spike). Holding relative day
  fixed (sessions ~ date + relative day), the slope is {adj['slope_per_week']:+.3f} per week (95% CI {adj['ci_lo_per_week']:+.3f} to
  {adj['ci_hi_per_week']:+.3f}); adjusted means go from {cs['mean_first_week_adj']:.2f} to {cs['mean_last_week_adj']:.2f}.
  {"We find no calendar trend once relative day is held fixed." if flat else "A calendar trend remains after holding relative day fixed."}
  The interval is wide because calendar date and relative day are separated only by the
  {(CAMPAIGN_END - CAMPAIGN_START).days + 1}-day spread of index dates. Its upper end ({adj['ci_hi_per_week']:+.3f}) is comparable to the
  unexposed pre-spike drift ({sp.loc[0, 'baseline_trend_per_week']:+.3f} per week, Section 4), so a slow calendar drift and a slow
  drift in relative time cannot be cleanly told apart.
- **Weekly cycle.** Adjusted means are {cs['adj_weekend_mean']:.2f} on weekends vs {cs['adj_weekday_mean']:.2f} on weekdays. Every 7-day
  window contains each weekday once, so this cancels in the outcome and in 7-day features (plan Section 9).
- Since index dates are balanced across groups (Gate A), a common calendar pattern would affect both groups alike,
  and index week enters the outcome model (plan Section 9) to absorb any residual drift.

## Gate A: index date validity

{md_table(ga)}

**Finding.** {ga_finding}

## Gate B: targeting rule

**Result: {"PASS" if rule_pass else "FAIL"}.** Variables with unadjusted |SMD| >= {config.TARGETING_SMD_FLAG:g}: {flagged_names}.

**Targeting rule.** {rule}

## Preliminary hunch verdicts

{md_table(hunch_tbl)}

## Implications for Phase 3 and 4 (no action taken here)

- Spike features (spike5, spike_diff, spike_ratio, daily lags -7 to -1) are required: the spike is real in both groups
  and larger among exposed.
- Gate A passed, so index week enters the outcome model only, not the propensity model (plan Section 9).
- signup_date is unreliable (Phase 1), so no tenure feature.
- Unadjusted variance ratios for active-day counts are below {config.VR_MIN}; Phase 4 balance must check them after weighting.
- The low-activity tail is mostly unexposed (H6), which may limit ATC overlap.

## Open questions

- The spike start search window (days {SPIKE_START_SEARCH[0]} to {SPIKE_START_SEARCH[1]}) comes from the Change Log and is not in
  `src/config.py`.
- The plan's calendar-trend step specifies raw means by date. We add a relative-day-adjusted view because raw means
  confound calendar time with relative-day composition; the plan text does not cover this.
"""
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    plots.apply_style()
    r = main_compute()
    ga = gate_a(r["idx"], r["spike"])
    rule, rule_pass = targeting_rule(r["bal"], r["spike"])
    p1 = phase1_context(r["users"], r["exposure"], r["pre"])
    hunches = hunch_verdicts(r, ga, p1)

    r["bal"].to_csv(OUT / "smd_unadjusted.csv", index=False)
    r["curves"].to_csv(OUT / "daily_curves.csv", index=False)
    r["spike"].to_csv(OUT / "spike_start.csv", index=False)
    r["steps"].to_csv(OUT / "spike_steps.csv", index=False)
    r["shares"].to_csv(OUT / "index_date_shares.csv", index=False)
    r["cal"].to_csv(OUT / "calendar_trend_unexposed.csv", index=False)
    ga.to_csv(OUT / "gate_a.csv", index=False)
    hunches.to_csv(OUT / "hunch_verdicts.csv", index=False)
    r["feat"].drop(columns=["exposure_date"]).to_csv(OUT / "descriptive_features.csv", index=False)

    make_figures(r)
    write_report(r, ga, rule, rule_pass, hunches)
    print(f"Phase 2: Gate A {'PASS' if (ga['result'] == 'PASS').all() else 'FAIL'}; "
          f"Gate B {'PASS' if rule_pass else 'FAIL'} ({int(r['bal']['flag'].sum())} flagged variables)")
    print(f"Wrote {OUT} and {REPORT}")


if __name__ == "__main__":
    main()
