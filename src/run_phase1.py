"""Phase 1: data integrity (plan Section 7).

Inputs are restricted by the outcome lock: users, exposure, the derived pre-period
activity file (days -28 to -1), and the saved structural counts of the full activity
file. No session values from day 0 onward are read.

Run from the project root:
    .venv/bin/python -m src.run_phase1
"""

from __future__ import annotations

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import config, data, diagnostics, plots
from src.guards import require_max_rel_day

OUT = config.OUTPUTS / "phase1"
REPORT = config.REPORTS / "phase1_gate.md"
STRUCTURE_JSON = OUT / "full_file_structure.json"

CAMPAIGN_START = pd.Timestamp(config.CAMPAIGN_START)
CAMPAIGN_END = pd.Timestamp(config.CAMPAIGN_END)

N_PRE_DAYS = config.PRE[1] - config.PRE[0] + 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def check(section: str, name: str, value, criterion: str, passed: bool | None, result: str | None = None) -> dict:
    """One row of the gate table. passed=None means informational (result given)."""
    if result is None:
        result = "PASS" if passed else "FAIL"
    return {"section": section, "check": name, "value": value, "criterion": criterion, "result": result}


def fmt_int(x) -> str:
    return f"{int(x):,}"


def pct(x, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def md_table(df: pd.DataFrame) -> str:
    """Render a DataFrame as a GitHub markdown table (all cells as strings)."""
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[c]).replace("|", "\\|") for c in cols) + " |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Users, exposure, and pre-period activity (days -28 to -1) through the data layer."""
    users = data.load_users()
    exposure = data.load_exposure()
    pre = data.load_activity_pre()
    require_max_rel_day(pre, config.PRE[1], "pre-period file")
    return users, exposure, pre


def load_full_structure() -> dict:
    """Structural counts of the full activity file, recomputed on every run.

    Calls data.full_file_structure(), the counts-only path allowed by plan Principle 2
    (no session totals after day -1), and writes the result to JSON for the record.
    """
    struct = data.full_file_structure()
    OUT.mkdir(parents=True, exist_ok=True)
    STRUCTURE_JSON.write_text(json.dumps(struct, indent=1))
    return struct


# ---------------------------------------------------------------------------
# Step 1: keys and joins
# ---------------------------------------------------------------------------
def check_keys_and_joins(users: pd.DataFrame, exposure: pd.DataFrame, pre: pd.DataFrame) -> list[dict]:
    """user_id uniqueness, identical id sets, and unchanged row counts after joins."""
    rows = []
    s = "1. Keys and joins"
    n_dup_users = int(users["user_id"].duplicated().sum())
    n_dup_exp = int(exposure["user_id"].duplicated().sum())
    rows.append(check(s, "Duplicate user_id in users", n_dup_users, "= 0", n_dup_users == 0))
    rows.append(check(s, "Duplicate user_id in exposure", n_dup_exp, "= 0", n_dup_exp == 0))
    rows.append(check(s, "Unique user_id in users", fmt_int(users["user_id"].nunique()),
                      "= 5,000 (plan Section 5)", users["user_id"].nunique() == 5000))

    ids_u, ids_e, ids_p = set(users["user_id"]), set(exposure["user_id"]), set(pre["user_id"])
    sym = len(ids_u ^ ids_e) + len(ids_u ^ ids_p) + len(ids_e ^ ids_p)
    rows.append(check(s, "user_id set mismatches (users vs exposure vs pre-period)", sym, "= 0", sym == 0))

    ue = users.merge(exposure, on="user_id", how="inner", validate="one_to_one")
    rows.append(check(s, "Rows after users x exposure join", fmt_int(len(ue)),
                      f"= {len(users):,} (unchanged)", len(ue) == len(users) == len(exposure)))
    pj = pre.merge(ue, on="user_id", how="inner", validate="many_to_one")
    rows.append(check(s, "Rows after pre-period x (users, exposure) join", fmt_int(len(pj)),
                      f"= {len(pre):,} (unchanged)", len(pj) == len(pre)))

    n_missing = int(users.isna().sum().sum() + exposure.isna().sum().sum())
    rows.append(check(s, "Missing values in users and exposure", n_missing, "= 0", n_missing == 0))
    bad_flag = int((~exposure["exposed"].isin([0, 1])).sum())
    rows.append(check(s, "exposed values outside {0, 1}", bad_flag, "= 0", bad_flag == 0))
    return rows


# ---------------------------------------------------------------------------
# Step 2: complete windows and valid values (full-file structure + pre-period file)
# ---------------------------------------------------------------------------
def check_full_file(struct: dict) -> list[dict]:
    """Full-window completeness, duplicates, and invalid sessions from the saved structure counts."""
    s = "2. Full file structure (days -28 to +14, counts only)"
    n_expected = 5000 * config.N_DAYS_PER_USER
    return [
        check(s, "Rows in full activity file", fmt_int(struct["n_rows"]),
              f"= 5,000 x {config.N_DAYS_PER_USER} = {n_expected:,}", struct["n_rows"] == n_expected),
        check(s, "Users in full file / users without an exposure row",
              f"{struct['n_users']:,} / {struct['n_users_missing_exposure_row']}", "5,000 / 0",
              struct["n_users"] == 5000 and struct["n_users_missing_exposure_row"] == 0),
        check(s, "Duplicate user-days", struct["n_duplicate_user_days"], "= 0", struct["n_duplicate_user_days"] == 0),
        check(s, "Rows per user (min / max)", f"{struct['rows_per_user_min']} / {struct['rows_per_user_max']}",
              f"{config.N_DAYS_PER_USER} / {config.N_DAYS_PER_USER}",
              struct["rows_per_user_min"] == struct["rows_per_user_max"] == config.N_DAYS_PER_USER),
        check(s, f"Users with exactly one row per relative day {config.WINDOW_MIN} to +{config.WINDOW_MAX}",
              fmt_int(struct["n_users_with_exact_window"]), "= 5,000", struct["n_users_with_exact_window"] == 5000),
        check(s, "Users with consecutive dates", fmt_int(struct["n_users_with_consecutive_dates"]), "= 5,000",
              struct["n_users_with_consecutive_dates"] == 5000),
        check(s, "Relative day range", f"[{struct['rel_day_min']}, {struct['rel_day_max']}]",
              f"[{config.WINDOW_MIN}, {config.WINDOW_MAX}]",
              struct["rel_day_min"] == config.WINDOW_MIN and struct["rel_day_max"] == config.WINDOW_MAX),
        check(s, "Missing sessions", struct["n_missing_sessions"], "= 0", struct["n_missing_sessions"] == 0),
        check(s, "Negative sessions", struct["n_negative_sessions"], "= 0", struct["n_negative_sessions"] == 0),
        check(s, "Non-integer sessions", struct["n_non_integer_sessions"], "= 0", struct["n_non_integer_sessions"] == 0),
    ]


def check_pre_file(pre: pd.DataFrame, exposure: pd.DataFrame) -> list[dict]:
    """The derived pre-period file is complete, consistent with exposure_date, and valid."""
    s = "2b. Pre-period file (days -28 to -1)"
    rows_per_user = pre.groupby("user_id").size()
    rel_ok = pre.groupby("user_id")["rel_day"].apply(
        lambda r: sorted(r.tolist()) == list(range(config.PRE[0], config.PRE[1] + 1))
    )
    n_dup = int(pre.duplicated(["user_id", "rel_day"]).sum() + pre.duplicated(["user_id", "date"]).sum())
    joined = pre.merge(exposure[["user_id", "exposure_date"]], on="user_id", validate="many_to_one")
    n_date_mismatch = int(((joined["date"] - joined["exposure_date"]).dt.days != joined["rel_day"]).sum())
    sess = pre["sessions"]
    n_bad = int(sess.isna().sum() + (sess < 0).sum() + (sess.dropna() % 1 != 0).sum())
    return [
        check(s, "Rows per user (min / max)", f"{rows_per_user.min()} / {rows_per_user.max()}",
              f"{N_PRE_DAYS} / {N_PRE_DAYS}", rows_per_user.min() == rows_per_user.max() == N_PRE_DAYS),
        check(s, f"Users with relative days exactly {config.PRE[0]} to {config.PRE[1]}", fmt_int(rel_ok.sum()),
              "= 5,000", rel_ok.sum() == 5000),
        check(s, "Duplicate user-days", n_dup, "= 0", n_dup == 0),
        check(s, "Rows where date - exposure_date != rel_day", n_date_mismatch, "= 0", n_date_mismatch == 0),
        check(s, "Maximum relative day in file (leakage firewall)", int(pre["rel_day"].max()), "<= -1",
              pre["rel_day"].max() <= -1),
        check(s, "Missing, negative, or non-integer sessions", n_bad, "= 0", n_bad == 0),
    ]


# ---------------------------------------------------------------------------
# Step 3: session value distributions
# ---------------------------------------------------------------------------
def user_pre28(pre: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    """One row per user: exposed flag and pre28 (sum of sessions, days -28 to -1)."""
    require_max_rel_day(pre, config.PRE[1], "pre-period file")
    tot = pre.groupby("user_id", as_index=False)["sessions"].sum().rename(columns={"sessions": "pre28"})
    return exposure[["user_id", "exposed"]].merge(tot, on="user_id", validate="one_to_one")


def session_distributions(pre: pd.DataFrame, per_user: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    """Distribution and tail summaries for daily pre-period sessions and pre28, overall and by group."""
    daily = pre.merge(exposure[["user_id", "exposed"]], on="user_id", validate="many_to_one")
    rows = []
    for measure, frame, col in [("daily sessions (user-day)", daily, "sessions"), ("pre28 (user)", per_user, "pre28")]:
        pooled_cap = float(np.quantile(frame[col], config.WINSOR_PCT))   # same cap for every row (Phase 7 rule)
        for label, mask in [("All", np.ones(len(frame), bool)), ("Exposed", frame["exposed"] == 1),
                            ("Unexposed", frame["exposed"] == 0)]:
            summ = diagnostics.distribution_summary(frame.loc[mask, col], winsor_cap=pooled_cap)
            rows.append({"measure": measure, "group": label, **summ})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Step 4: dormant users
# ---------------------------------------------------------------------------
def dormant_counts(per_user: pd.DataFrame) -> pd.DataFrame:
    """Users with zero sessions in days -28 to -1, by group, plus the low-activity tail.

    The low-activity tail is the pooled bottom decile of pre28 (pre28 <= pooled 10th
    percentile). It is descriptive and shows whether the low end is mostly unexposed (H6).
    """
    p10 = per_user["pre28"].quantile(0.10)
    per_user = per_user.assign(dormant=per_user["pre28"] == 0, bottom_decile=per_user["pre28"] <= p10)
    out = (per_user.groupby("exposed")
           .agg(n_users=("user_id", "size"), n_dormant=("dormant", "sum"), min_pre28=("pre28", "min"),
                n_bottom_decile=("bottom_decile", "sum"))
           .reset_index())
    out["group"] = out["exposed"].map(plots.LABELS)
    out["share_dormant"] = out["n_dormant"] / out["n_users"]
    out["pooled_p10_pre28"] = p10
    out["share_of_group_in_bottom_decile"] = out["n_bottom_decile"] / out["n_users"]
    out["share_of_bottom_decile"] = out["n_bottom_decile"] / out["n_bottom_decile"].sum()
    return out[["group", "exposed", "n_users", "n_dormant", "share_dormant", "min_pre28", "pooled_p10_pre28",
                "n_bottom_decile", "share_of_group_in_bottom_decile", "share_of_bottom_decile"]]


# ---------------------------------------------------------------------------
# Step 5: category levels
# ---------------------------------------------------------------------------
def category_levels(users: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    """Counts of each country and device_type level by group, with the small-level flag."""
    ue = users.merge(exposure[["user_id", "exposed"]], on="user_id", validate="one_to_one")
    rows = []
    for var in ["country", "device_type"]:
        ct = pd.crosstab(ue[var], ue["exposed"])
        for level, r in ct.iterrows():
            n_e, n_u = int(r.get(1, 0)), int(r.get(0, 0))
            rows.append({
                "variable": var, "level": level, "n_exposed": n_e, "n_unexposed": n_u,
                "n_total": n_e + n_u,
                "share_of_exposed": n_e / (ue["exposed"] == 1).sum(),
                "share_of_unexposed": n_u / (ue["exposed"] == 0).sum(),
                "min_group_n": min(n_e, n_u),
                "flag_small_level": (n_e + n_u) < config.MIN_CATEGORY_LEVEL_N,
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Step 6: exposure dates and signup order
# ---------------------------------------------------------------------------
def exposure_date_checks(users: pd.DataFrame, exposure: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """exposure_date inside the campaign window for both groups; no signup after exposure."""
    ue = users.merge(exposure, on="user_id", validate="one_to_one")
    s = "6. Exposure dates"
    summary, rows = [], []
    for g in (1, 0):
        d = ue[ue["exposed"] == g]
        n_out = int((~d["exposure_date"].between(CAMPAIGN_START, CAMPAIGN_END)).sum())
        summary.append({"group": plots.LABELS[g], "n": len(d), "min_exposure_date": d["exposure_date"].min().date(),
                        "max_exposure_date": d["exposure_date"].max().date(), "n_outside_campaign": n_out,
                        "min_signup_date": d["signup_date"].min().date(), "max_signup_date": d["signup_date"].max().date()})
        rows.append(check(s, f"{plots.LABELS[g]}: exposure_date outside {CAMPAIGN_START.date()} to {CAMPAIGN_END.date()}",
                          n_out, "= 0", n_out == 0))
    n_after = int((ue["signup_date"] > ue["exposure_date"]).sum())
    rows.append(check(s, "Users with signup_date after exposure_date", n_after, "= 0", n_after == 0))
    return pd.DataFrame(summary), rows


# ---------------------------------------------------------------------------
# Step 7: pre-signup sessions (H8)
# ---------------------------------------------------------------------------
def presignup_analysis(users: pd.DataFrame, exposure: pd.DataFrame, pre: pd.DataFrame) -> dict:
    """Compare sessions on pre-signup vs post-signup user-days (days -28 to -1) for affected users.

    Primary ratio: mean over all pre-signup user-days / mean over all post-signup
    user-days, pooled across affected users. A day is pre-signup if date < signup_date.
    """
    max_signup = users["signup_date"].max()
    min_exposure = exposure["exposure_date"].min()
    proof_holds = bool(max_signup < min_exposure)

    d = (pre.merge(users[["user_id", "signup_date"]], on="user_id", validate="many_to_one")
            .merge(exposure[["user_id", "exposed"]], on="user_id", validate="many_to_one"))
    d["pre_signup"] = d["date"] < d["signup_date"]
    affected_ids = d.loc[d["pre_signup"], "user_id"].unique()
    a = d[d["user_id"].isin(affected_ids)]
    pre_days, post_days = a[a["pre_signup"]], a[~a["pre_signup"]]

    ratio = pre_days["sessions"].mean() / post_days["sessions"].mean()

    # Supplementary: per-user ratio (users with a non-zero post-signup mean)
    per_user = (a.groupby(["user_id", "pre_signup"])["sessions"].mean().unstack()
                  .rename(columns={False: "post_mean", True: "pre_mean"}))
    per_user.columns.name = None
    per_user["n_pre_days"] = a[a["pre_signup"]].groupby("user_id").size()
    valid = per_user["post_mean"] > 0
    per_user["ratio"] = np.where(valid, per_user["pre_mean"] / per_user["post_mean"].where(valid), np.nan)

    # Supplementary: same pooled ratio restricted to baseline days (excludes the day -5 to -1 spike)
    b = a[a["rel_day"].between(*config.BASELINE)]
    b_post = b.loc[~b["pre_signup"], "sessions"].mean()
    ratio_baseline = b.loc[b["pre_signup"], "sessions"].mean() / b_post

    # Share of affected users by group
    flag = exposure[["user_id", "exposed"]].assign(affected=lambda x: x["user_id"].isin(affected_ids).astype(float))
    by_group = flag.groupby("exposed").agg(n_users=("user_id", "size"), n_affected=("affected", "sum")).reset_index()
    by_group["group"] = by_group["exposed"].map(plots.LABELS)
    by_group["share_affected"] = by_group["n_affected"] / by_group["n_users"]
    affected_smd = diagnostics.smd(flag.loc[flag["exposed"] == 1, "affected"], flag.loc[flag["exposed"] == 0, "affected"])

    unreliable = bool(ratio >= config.SIGNUP_UNRELIABLE_RATIO)
    return {
        "max_signup_date": str(max_signup.date()),
        "min_exposure_date": str(min_exposure.date()),
        "proof_holds": proof_holds,
        "pre_signup_rel_day_min": int(pre_days["rel_day"].min()),
        "pre_signup_rel_day_max": int(pre_days["rel_day"].max()),
        "n_affected_users": int(len(affected_ids)),
        "n_pre_signup_user_days": int(len(pre_days)),
        "n_pre_signup_days_nonzero": int((pre_days["sessions"] > 0).sum()),
        "share_pre_signup_days_nonzero": float((pre_days["sessions"] > 0).mean()),
        "n_post_signup_user_days": int(len(post_days)),
        "share_post_signup_days_nonzero": float((post_days["sessions"] > 0).mean()),
        "mean_pre_signup": float(pre_days["sessions"].mean()),
        "mean_post_signup": float(post_days["sessions"].mean()),
        "ratio_primary": float(ratio),
        "ratio_baseline_days_only": float(ratio_baseline),
        "per_user_ratio_median": float(per_user["ratio"].median()),
        "per_user_ratio_n": int(valid.sum()),
        "per_user_ratio_n_excluded_zero_post": int((~valid).sum()),
        "affected_indicator_smd": float(affected_smd),
        "threshold": config.SIGNUP_UNRELIABLE_RATIO,
        "signup_unreliable": unreliable,
        "_by_group": by_group[["group", "exposed", "n_users", "n_affected", "share_affected"]],
        "_per_user": per_user.reset_index(),
    }


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def figure_session_distribution(pre: pd.DataFrame, per_user: pd.DataFrame, exposure: pd.DataFrame,
                                dist: pd.DataFrame) -> None:
    """Two panels: daily pre-period sessions and pre28, share of group per bin."""
    daily = pre.merge(exposure[["user_id", "exposed"]], on="user_id", validate="many_to_one")
    p28 = dist[(dist["measure"] == "pre28 (user)") & (dist["group"] == "All")].iloc[0]
    dly = dist[(dist["measure"] == "daily sessions (user-day)") & (dist["group"] == "All")].iloc[0]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.4))
    plots.hist_by_group(daily["sessions"], daily["exposed"], np.arange(-0.5, daily["sessions"].max() + 1.5, 1),
                        f"Daily sessions: skewness {dly['skewness']:.2f}, p99 {dly['p99']:.0f}, max {dly['max']:.0f}",
                        "Sessions per user-day, days -28 to -1", None, ax=ax1)
    ax1.set_ylabel("Share of group's user-days")
    plots.hist_by_group(per_user["pre28"], per_user["exposed"], np.arange(0, per_user["pre28"].max() + 6, 5),
                        f"pre28: skewness {p28['skewness']:.2f}, p99 {p28['p99']:.0f}, max {p28['max']:.0f}",
                        "Total sessions per user, days -28 to -1 (5-session bins)", None, ax=ax2)
    ax2.set_ylabel("Share of group's users")
    fig.suptitle("Pre-period sessions are right-skewed, and exposed users sit higher across the distribution",
                 x=0.01, ha="left", fontsize=11.5, fontweight="bold")
    fig.tight_layout()
    plots.save(fig, OUT / "fig_session_distribution.png")


def figure_presignup(res: dict) -> None:
    """Mean sessions on pre-signup vs post-signup days for affected users, against the rule threshold."""
    verdict = "unreliable" if res["signup_unreliable"] else "trusted"
    plots.paired_bars(
        ["Pre-signup days", "Post-signup days\n(same users, days -28 to -1)"],
        [res["mean_pre_signup"], res["mean_post_signup"]],
        f"Pre-signup activity is {100 * res['ratio_primary']:.0f}% of post-signup activity: signup_date {verdict}",
        "Mean sessions per user-day",
        OUT / "fig_presignup_sessions.png",
        ref_line=config.SIGNUP_UNRELIABLE_RATIO * res["mean_post_signup"],
        ref_label=f"rule threshold: {100 * config.SIGNUP_UNRELIABLE_RATIO:.0f}% of post-signup mean",
    )


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def write_report(checks: pd.DataFrame, dist: pd.DataFrame, dormant: pd.DataFrame, cats: pd.DataFrame,
                 dates: pd.DataFrame, ps: dict) -> None:
    """Write reports/phase1_gate.md from the computed results."""
    hard = checks[checks["result"].isin(["PASS", "FAIL"])]
    n_fail = int((hard["result"] == "FAIL").sum())
    gate = "PASS" if n_fail == 0 else "FAIL"

    def drow(measure, group):
        return dist[(dist["measure"] == measure) & (dist["group"] == group)].iloc[0]

    dly, p28 = drow("daily sessions (user-day)", "All"), drow("pre28 (user)", "All")
    dist_tbl = dist.assign(
        n=dist["n"].map(fmt_int), mean=dist["mean"].map("{:.2f}".format), sd=dist["sd"].map("{:.2f}".format),
        skewness=dist["skewness"].map("{:.2f}".format), poisson_ref_skew=dist["poisson_ref_skew"].map("{:.2f}".format),
        nb_ref_skew=dist["nb_ref_skew"].map("{:.2f}".format), winsor_cap=dist["winsor_cap"].map("{:.2f}".format),
        p99=dist["p99"].map("{:.0f}".format), max=dist["max"].map("{:.0f}".format),
        dispersion_index=dist["dispersion_index"].map("{:.2f}".format),
        share_top1pct=dist["share_top1pct"].map(pct), winsor_mean_change_pct=dist["winsor_mean_change_pct"].map("{:.2f}%".format),
    )[["measure", "group", "n", "mean", "sd", "skewness", "poisson_ref_skew", "nb_ref_skew", "p99", "max",
       "dispersion_index", "share_top1pct", "winsor_cap", "winsor_mean_change_pct"]]

    dorm_tbl = dormant.assign(
        share_dormant=dormant["share_dormant"].map(lambda x: pct(x, 2)),
        min_pre28=dormant["min_pre28"].map(fmt_int),
        pooled_p10_pre28=dormant["pooled_p10_pre28"].map("{:.0f}".format),
        share_of_group_in_bottom_decile=dormant["share_of_group_in_bottom_decile"].map(pct),
        share_of_bottom_decile=dormant["share_of_bottom_decile"].map(pct),
    ).drop(columns="exposed")
    n_dormant = int(dormant["n_dormant"].sum())
    d_unexp = dormant.set_index("exposed")
    unexp_share_sample = d_unexp.loc[0, "n_users"] / d_unexp["n_users"].sum()

    cat_tbl = cats.assign(share_of_exposed=cats["share_of_exposed"].map(pct),
                          share_of_unexposed=cats["share_of_unexposed"].map(pct),
                          flag_small_level=cats["flag_small_level"].map({True: "FLAG", False: "no"}))
    n_small = int(cats["flag_small_level"].sum())
    smallest = cats.loc[cats["n_total"].idxmin()]

    bg = ps["_by_group"].set_index("exposed")
    ps_verdict = "UNRELIABLE" if ps["signup_unreliable"] else "TRUSTED"
    cmp = ">=" if ps["signup_unreliable"] else "<"

    checks_tbl = checks[["section", "check", "value", "criterion", "result"]]

    if ps["signup_unreliable"]:
        signup_consequence = (
            "- No truncation adjustment: days before signup_date keep their recorded sessions (they are not set to missing).\n"
            "- No tenure or new-user feature in the primary propensity or outcome model.\n"
            f"- Phase 7 sensitivity run excludes the {ps['n_affected_users']:,} affected users."
        )
    else:
        signup_consequence = (
            "- Tenure (days from signup to index date) and a new-user flag enter the Phase 3 feature set.\n"
            "- Days before signup_date are treated as missing rather than zero."
        )


    text = f"""# Phase 1 Gate: Data Integrity

Plan reference: Section 7. Inputs: users, exposure, the derived pre-period activity file (days -28 to -1), and the
structural counts of the full activity file. The counts are recomputed on every run by `data.full_file_structure()`
(the counts-only path allowed by plan Principle 2) and saved to `outputs/phase1/full_file_structure.json`. No session
value from day 0 onward was read.

**Gate result: {gate}.** {len(hard) - n_fail} of {len(hard)} pass/fail checks pass; {n_fail} fail. A written decision for
each anomaly is given below.

## 1. Check table

{md_table(checks_tbl)}

Result codes: PASS/FAIL are mechanical checks. FLAG marks a finding that needs a written decision. DECISION is the
outcome of the pre-registered signup rule. INFO is descriptive.

## 2. Session value distributions (pre-period only)

{md_table(dist_tbl)}

- Reference skewness values: `poisson_ref_skew` = 1 / sqrt(mean) (Poisson count with the same mean);
  `nb_ref_skew` = 2 SD / mean - 1 / SD (negative binomial with the same mean and variance). `dispersion_index` =
  variance / mean (1 for Poisson). The Poisson reference is exceeded by any heterogeneous population, so the NB
  reference is the informative one.
- `winsor_cap` is the pooled {100 * config.WINSOR_PCT:.0f}th percentile of each measure, applied to every row (the Phase 7 rule);
  `winsor_mean_change_pct` is the change in that row's mean under the pooled cap. Pre-period data only.
- Daily sessions: skewness {dly['skewness']:.2f} vs NB reference {dly['nb_ref_skew']:.2f} (Poisson {dly['poisson_ref_skew']:.2f});
  dispersion index {dly['dispersion_index']:.2f}; p99 = {dly['p99']:.0f}, max = {dly['max']:.0f} ({dly['max_over_p99']:.2f} x p99).
- pre28: skewness {p28['skewness']:.2f} vs NB reference {p28['nb_ref_skew']:.2f} (Poisson {p28['poisson_ref_skew']:.2f});
  p99 = {p28['p99']:.0f}, max = {p28['max']:.0f} ({p28['max_over_p99']:.2f} x p99). Relative to an NB with the same mean and
  variance, pre28 is {"less" if p28['skewness'] < p28['nb_ref_skew'] else "more"} skewed than expected.
- Concentration (the H4 evidence): the top 1% of users hold {pct(p28['share_top1pct'])} of pre-period sessions, and capping pre28 at
  the pooled p99 moves the mean by {p28['winsor_mean_change_pct']:.2f}%. Whether this carries over to the outcome is tested in
  Phase 7 (H4).

Figure: `outputs/phase1/fig_session_distribution.png`.

## 3. Dormant users (zero sessions, days -28 to -1)

{md_table(dorm_tbl)}

Dormant users: {n_dormant} ({int(d_unexp.loc[0, 'n_dormant'])} unexposed, {int(d_unexp.loc[1, 'n_dormant'])} exposed). Every user has at least
{int(dormant['min_pre28'].min())} sessions in days -28 to -1 (minimum pre28: {int(d_unexp.loc[1, 'min_pre28'])} exposed, {int(d_unexp.loc[0, 'min_pre28'])} unexposed).

Because no user is fully dormant, the low end is described by the pooled bottom decile of pre28 (pre28 <=
{d_unexp.loc[0, 'pooled_p10_pre28']:.0f}): {int(d_unexp['n_bottom_decile'].sum())} users, of whom {pct(d_unexp.loc[0, 'share_of_bottom_decile'])} are unexposed
(unexposed users are {pct(unexp_share_sample)} of the sample). {pct(d_unexp.loc[0, 'share_of_group_in_bottom_decile'])} of unexposed vs
{pct(d_unexp.loc[1, 'share_of_group_in_bottom_decile'])} of exposed users fall in it. This is the region where exposed look-alikes may be
scarce for the ATC (Phase 4).

## 4. Category levels

{md_table(cat_tbl)}

Levels below {config.MIN_CATEGORY_LEVEL_N} users: {n_small}. Smallest level: {smallest['variable']} = {smallest['level']}
(n = {int(smallest['n_total'])}; {int(smallest['n_exposed'])} exposed, {int(smallest['n_unexposed'])} unexposed).

## 5. Exposure dates

{md_table(dates)}

## 6. Pre-signup sessions and the signup_date rule (H8)

**Proof that every pre-signup user-day lies in days -28 to -1.** The latest signup_date is {ps['max_signup_date']} and the
earliest exposure_date is {ps['min_exposure_date']}. A pre-signup day has date < signup_date <= {ps['max_signup_date']} <
{ps['min_exposure_date']} <= exposure_date, so its relative day is negative; every user's window starts at day -28
(Section 2 checks), so the day lies in -28 to -1. The pre-period file therefore holds every pre-signup user-day, and this
check never touches day 0 onward. Observed pre-signup relative days: {ps['pre_signup_rel_day_min']} to {ps['pre_signup_rel_day_max']}.

| Metric | Value |
|---|---|
| Affected users (at least one pre-signup day in days -28 to -1) | {ps['n_affected_users']:,} |
| Pre-signup user-days | {ps['n_pre_signup_user_days']:,} |
| Pre-signup user-days with non-zero sessions | {ps['n_pre_signup_days_nonzero']:,} ({pct(ps['share_pre_signup_days_nonzero'])}) |
| Post-signup user-days, same users, days -28 to -1 | {ps['n_post_signup_user_days']:,} (non-zero: {pct(ps['share_post_signup_days_nonzero'])}) |
| Mean sessions per pre-signup user-day | {ps['mean_pre_signup']:.3f} |
| Mean sessions per post-signup user-day | {ps['mean_post_signup']:.3f} |
| **Primary ratio (pre / post, pooled user-days)** | **{ps['ratio_primary']:.3f}** |
| Supplementary: median per-user ratio (n = {ps['per_user_ratio_n']:,}; {ps['per_user_ratio_n_excluded_zero_post']} with zero post-signup mean excluded) | {ps['per_user_ratio_median']:.3f} |
| Supplementary: pooled ratio on baseline days -28 to -6 only (removes the spike from the denominator) | {ps['ratio_baseline_days_only']:.3f} |
| Affected share, exposed | {int(bg.loc[1, 'n_affected']):,} / {int(bg.loc[1, 'n_users']):,} = {pct(bg.loc[1, 'share_affected'])} |
| Affected share, unexposed | {int(bg.loc[0, 'n_affected']):,} / {int(bg.loc[0, 'n_users']):,} = {pct(bg.loc[0, 'share_affected'])} |
| SMD of the affected indicator (exposed vs unexposed) | {ps['affected_indicator_smd']:.3f} |

**Decision (rule applied mechanically).** Primary ratio = {ps['ratio_primary']:.3f} {cmp} {ps['threshold']:.2f}, so signup_date is
declared **{ps_verdict}**. Consequences fixed by the plan:

{signup_consequence}

The supplementary per-user median ({ps['per_user_ratio_median']:.3f}) and baseline-only ratio ({ps['ratio_baseline_days_only']:.3f}) point
the same way, so the decision does not hinge on how the ratio is pooled or on the spike days.

Figure: `outputs/phase1/fig_presignup_sessions.png`.

## 7. Anomaly decisions

| Anomaly | Numbers | Decision | Reason |
|---|---|---|---|
| Sessions recorded before signup_date | {ps['n_affected_users']:,} users, {ps['n_pre_signup_user_days']:,} user-days, ratio {ps['ratio_primary']:.3f} | **Keep** all users and all recorded sessions; **do not use** signup_date (no tenure, no truncation) | Activity before signup is near the post-signup level, so the date field, not the activity, is the likely error. Excluding users would drop {pct(ps['n_affected_users'] / 5000)} of the sample for a field we do not need. Sensitivity without them in Phase 7. |
| Right-skewed sessions | pre28 skewness {p28['skewness']:.2f} (NB reference {p28['nb_ref_skew']:.2f}), max {p28['max']:.0f} vs p99 {p28['p99']:.0f}; top 1% hold {pct(p28['share_top1pct'])} | **Keep** | Plan Section 7: no exclusion for high activity. Values are valid integers and concentration is low. Winsorized and Poisson reruns in Phase 7 (H4). |
| Dormant users | {n_dormant} users | **None to decide** | No user has zero pre-period sessions. The low-activity tail is {pct(d_unexp.loc[0, 'share_of_bottom_decile'])} unexposed; overlap there is checked in Phase 4 (H6). |
| Small category levels | {n_small} levels below {config.MIN_CATEGORY_LEVEL_N} | {"No action needed" if n_small == 0 else "Keep; review collapsing in Phase 3"} | Smallest level has {int(smallest['n_total'])} users. |

No key, window, or value check failed, so no fix or exclusion is required for data integrity.

## 8. Open questions

- The plan sets no numeric threshold for "heavy tails". The skew checks are reported as INFO with Poisson and NB
  references and concentration measures. No decision depends on them (no exclusion; Phase 7 sensitivity runs regardless).
- The plan's dormant-user step (H6) assumes some fully dormant users exist; there are none. The bottom-decile
  description above is a descriptive substitute, not a new rule.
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
    struct = load_full_structure()

    checks = []
    checks += check_keys_and_joins(users, exposure, pre)
    checks += check_full_file(struct)
    checks += check_pre_file(pre, exposure)

    per_user = user_pre28(pre, exposure)
    dist = session_distributions(pre, per_user, exposure)
    p28 = dist[(dist["measure"] == "pre28 (user)") & (dist["group"] == "All")].iloc[0]
    dly = dist[(dist["measure"] == "daily sessions (user-day)") & (dist["group"] == "All")].iloc[0]
    for label, row in [("daily sessions", dly), ("pre28", p28)]:
        checks.append(check("3. Session values", f"Skewness, {label} (vs NB reference / Poisson reference)",
                            f"{row['skewness']:.2f} (NB {row['nb_ref_skew']:.2f} / Poisson {row['poisson_ref_skew']:.2f})",
                            "descriptive", None, "INFO"))
    checks.append(check("3. Session values", "Concentration, pre28: top 1% share of sessions / mean change at pooled p99 cap",
                        f"{pct(p28['share_top1pct'])} / {p28['winsor_mean_change_pct']:.2f}%", "descriptive", None, "INFO"))

    dormant = dormant_counts(per_user)
    dmap = dormant.set_index("exposed")
    checks.append(check("4. Dormant users", "Zero sessions in days -28 to -1 (exposed / unexposed)",
                        f"{int(dmap.loc[1, 'n_dormant'])} / {int(dmap.loc[0, 'n_dormant'])}", "descriptive", None, "INFO"))

    cats = category_levels(users, exposure)
    n_small = int(cats["flag_small_level"].sum())
    checks.append(check("5. Category levels", f"Levels with fewer than {config.MIN_CATEGORY_LEVEL_N} users",
                        n_small, f"flag if > 0 (min level n = {int(cats['n_total'].min())})", None,
                        "PASS" if n_small == 0 else "FLAG"))

    dates, date_checks = exposure_date_checks(users, exposure)
    checks += date_checks

    ps = presignup_analysis(users, exposure, pre)
    checks.append(check("7. Pre-signup sessions (H8)", "All pre-signup days in days -28 to -1 (max signup_date < min exposure_date)",
                        f"{ps['max_signup_date']} < {ps['min_exposure_date']}", "true", ps["proof_holds"]))
    checks.append(check("7. Pre-signup sessions (H8)", "signup_date rule: pre-signup / post-signup mean sessions",
                        f"{ps['ratio_primary']:.3f}", f">= {config.SIGNUP_UNRELIABLE_RATIO:.2f} means unreliable", None,
                        "DECISION: unreliable" if ps["signup_unreliable"] else "DECISION: trusted"))

    checks_df = pd.DataFrame(checks)
    checks_df.to_csv(OUT / "checks.csv", index=False)
    dist.to_csv(OUT / "session_distribution.csv", index=False)
    dormant.to_csv(OUT / "dormant_by_group.csv", index=False)
    cats.to_csv(OUT / "category_levels.csv", index=False)
    dates.to_csv(OUT / "exposure_dates_by_group.csv", index=False)
    ps["_by_group"].to_csv(OUT / "presignup_by_group.csv", index=False)
    ps["_per_user"].to_csv(OUT / "presignup_per_user.csv", index=False)
    summary = {k: v for k, v in ps.items() if not k.startswith("_")}
    (OUT / "presignup_summary.json").write_text(json.dumps(summary, indent=1))

    figure_session_distribution(pre, per_user, exposure, dist)
    figure_presignup(ps)
    write_report(checks_df, dist, dormant, cats, dates, ps)

    hard = checks_df[checks_df["result"].isin(["PASS", "FAIL"])]
    print(f"Phase 1: {int((hard['result'] == 'PASS').sum())}/{len(hard)} checks pass; "
          f"signup ratio {ps['ratio_primary']:.3f} -> {'unreliable' if ps['signup_unreliable'] else 'trusted'}")
    print(f"Wrote {OUT} and {REPORT}")


if __name__ == "__main__":
    main()
