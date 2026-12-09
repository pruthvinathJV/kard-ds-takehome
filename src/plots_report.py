"""Figures for the technical report, written to memo/figures/.

(a) workflow.png: the phase-by-phase workflow chart, drawn here. Every number on it is read from the saved
    phase outputs (outputs/phase1 to phase8) and the unlock time from the plan's Change Log, never typed in.
(b) Three key figures copied unchanged from outputs/: pre-period daily curves (Phase 2), the estimator
    reconciliation (Phase 6) and the sensitivity contour (Phase 7).

Run from the project root, after the phase scripts:
    .venv/bin/python -m src.plots_report
"""

from __future__ import annotations

import json
import re
import shutil

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle  # noqa: E402

from src import config  # noqa: E402
from src.plots import COLORS, DPI, INK  # noqa: E402

FIGURES = config.ROOT / "memo" / "figures"
PLAN = config.ROOT / "00_pre_analysis_plan_2026-12-04.md"
DESIGN, OUTCOME = COLORS[0], COLORS[1]          # blue for the outcome-blind stage, orange for the outcome stage
DESIGN_TINT, OUTCOME_TINT = "#E3EEF7", "#FBE6D9"
GRAY, LIGHT, EDGE = "#555555", "#F4F4F4", "#C8C8C8"

COPIES = {  # source in outputs/ -> name in memo/figures/
    config.OUTPUTS / "phase2" / "daily_curves.png": "pre_period_curves.png",
    config.OUTPUTS / "phase6" / "reconciliation.png": "reconciliation.png",
    config.OUTPUTS / "phase7" / "sensitivity_contour.png": "sensitivity_contour.png",
}


def _csv(phase: str, name: str) -> pd.DataFrame:
    return pd.read_csv(config.OUTPUTS / phase / name)


def _json(phase: str, name: str) -> dict:
    return json.loads((config.OUTPUTS / phase / name).read_text())


def load_numbers() -> dict:
    """Every number shown on the workflow chart, from the saved outputs."""
    n: dict = {}
    checks = _csv("phase1", "checks.csv")
    n["p1_pass"] = int((checks["result"] == "PASS").sum())
    n["p1_total"] = int(checks["result"].isin(["PASS", "FAIL"]).sum())
    n["signup_ratio"] = _json("phase1", "presignup_summary.json")["ratio_primary"]

    smd = _csv("phase2", "smd_unadjusted.csv")
    n["p2_flagged"], n["p2_total"] = int(smd["flag"].sum()), len(smd)
    spike = _csv("phase2", "spike_start.csv").set_index("group")["spike_start_day"]
    n["spike_day_exp"], n["spike_day_unexp"] = int(spike["Exposed"]), int(spike["Unexposed"])
    gate_a = _csv("phase2", "gate_a.csv")
    n["index_smd"] = float(gate_a.loc[gate_a["criterion"].str.startswith("Index-day SMD"), "value"].iloc[0])

    feats = _csv("phase3", "feature_dictionary.csv")
    feats = feats[feats["family"] != "sensitivity flag"]
    n["n_features"], n["n_families"] = len(feats), feats["family"].nunique()

    w = _csv("phase4", "weight_diagnostics.csv").set_index("estimand")
    n["max_smd_att"] = float(w.loc["ATT", "max_abs_smd"])
    match = _json("phase6", "matching.json")
    n["n_trimmed"] = int(match["n_trimmed"])
    n["pct_trimmed"] = 100 * match["n_trimmed"] / (match["n_trimmed"] + match["n_eligible"])

    plc = _csv("phase5", "placebo_results.csv")
    plc = plc[plc["version"] == "with score"].set_index("key")
    n["placebo_aipw"], n["placebo_naive"] = plc.loc["aipw_att", "estimate"], plc.loc["naive", "estimate"]
    n["placebo_threshold"] = plc.loc["aipw_att", "threshold"]

    rec = _csv("phase6", "reconciliation.csv").set_index("key")
    n["att"], n["att_lo"], n["att_hi"] = rec.loc["aipw_att", ["estimate", "ci_lo", "ci_hi"]]
    n["naive"] = rec.loc["naive", "estimate"]
    agree = _csv("phase6", "agreement.csv")
    n["n_disagree"], n["n_agree_tests"] = int((agree["result"] != "agree").sum()), len(agree)

    rob = _csv("phase7", "robustness_variants.csv")
    gated = rob[rob["gate"].isin(["PASS", "FAIL"])]
    n["rob_pass"], n["rob_total"] = int((gated["gate"] == "PASS").sum()), len(gated)
    n["rob_min"], n["rob_max"] = gated["estimate"].min(), gated["estimate"].max()
    n["rv"] = 100 * _json("phase7", "phase7_summary.json")["cinelli_hazlett"]["stats"]["rv_q"]

    tests = _csv("phase8", "difference_tests.csv").set_index("test")
    eng, week = tests.loc["Engagement tier: high minus low"], tests.loc["Exposure week: early minus late"]
    n["eng_diff"], n["eng_p"], n["week_sig"] = eng["difference"], eng["p_holm"], bool(week["significant_holm"])

    unlock = re.search(r"\| (\d{4}-\d{2}-\d{2}) \|[^|]*\| OUTCOME UNLOCKED at ([0-9:]+ [A-Z]+)", PLAN.read_text())
    n["unlock"] = f"{unlock.group(1)}, {unlock.group(2)}"
    return n


def phase_rows(n: dict) -> list[dict]:
    """Phase number, short name, one-line result and gate text (every gate passed)."""
    week = "week null" if not n["week_sig"] else "week significant"
    return [
        dict(k=0, name="Question and plan", result="ATT primary, ATC secondary; outcome = sessions on days 0 to +6",
             gate="Plan, thresholds and failure actions\nsigned before any analysis"),
        dict(k=1, name="Data integrity",
             result=f"{n['p1_pass']} of {n['p1_total']} checks pass; signup date unreliable "
                    f"(ratio {n['signup_ratio']:.3f})",
             gate="Keys, windows, valid values;\nsignup rule: ratio ≥ 0.50 means unreliable"),
        dict(k=2, name="How targeting worked",
             result=f"{n['p2_flagged']} of {n['p2_total']} covariates differ; "
                    f"both groups spike from day {n['spike_day_exp']}",
             gate=f"Gate A: index dates valid (SMD {n['index_smd']:.3f})\nGate B: targeting rule documented"),
        dict(k=3, name="Features and leakage guard",
             result=f"{n['n_features']} features from days -28 to -1, in {n['n_families']} families",
             gate="Code rejects any feature window\nending after day -1"),
        dict(k=4, name="Build comparison group",
             result=f"All features balanced (max SMD {n['max_smd_att']:.2f}); "
                    f"{n['n_trimmed']} exposed trimmed ({n['pct_trimmed']:.1f}%)",
             gate="|SMD| < 0.1, variance ratio 0.5 to 2,\neffective n ≥ 25%, max weight ≤ 1%"),
        dict(k=5, name="Placebo and method choice",
             result=f"Fake outcome before any ad: AIPW {n['placebo_aipw']:+.2f}, naive {n['placebo_naive']:+.2f}",
             gate=f"|placebo| ≤ {n['placebo_threshold']:.2f} (0.1 SD)\nAIPW confirmed as primary"),
        dict(k=6, name="Estimation, run once",
             result=f"AIPW ATT {n['att']:+.2f} (95% CI {n['att_lo']:.2f} to {n['att_hi']:.2f}); "
                    f"naive {n['naive']:+.2f}",
             gate=f"AIPW stays the headline;\n{n['n_disagree']} of {n['n_agree_tests']} agreement tests disagree"),
        dict(k=7, name="Robustness and hidden confounding",
             result=f"{n['rob_pass']} of {n['rob_total']} gated variants {n['rob_min']:.2f} to {n['rob_max']:.2f}; "
                    f"robustness value {n['rv']:.1f}%",
             gate="Sign and CI hold in every variant; OLS\ncheck survives a score-strength confounder"),
        dict(k=8, name="Heterogeneity",
             result=f"High minus low engagement {n['eng_diff']:+.2f} (Holm p {n['eng_p']:.4f}); {week}",
             gate="Three pre-set segments, Holm correction,\n≥ 100 effective controls each"),
        dict(k=9, name="Deliverables", result="Marketing memo, technical report, executed notebook",
             gate="Fresh-clone rerun reproduces\nevery reported number"),
    ]


def draw_workflow(n: dict, path) -> None:
    rows = phase_rows(n)
    W = 9.0                                  # figure width, inches; coordinates below are in inches
    row_h, gap, banner_h, top_pad = 0.62, 0.11, 0.50, 1.05
    H = top_pad + 10 * row_h + 9 * gap + banner_h + gap + 0.15
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    band_x0, band_w = 0.08, 0.40
    box_x0, box_x1 = 0.58, W - 0.08
    badge_x, text_x, gate_x = 0.92, 1.25, 5.92

    ax.text(0.08, 0.30, "Analysis workflow: every design gate passed before the outcome was opened",
            fontsize=13, fontweight="bold", color=INK, va="center")
    ax.text(0.08, 0.60, "Each phase had a pass rule fixed in the signed plan. Phases 0 to 5 used only days -28 "
            "to -1; the real outcome was analyzed once.", fontsize=9.5, color=GRAY, va="center")
    ax.text(text_x, 0.93, "PHASE AND RESULT", fontsize=8.5, color=GRAY, fontweight="bold", va="center")
    ax.text(gate_x, 0.93, "GATE OR CHECK  (✓ passed)", fontsize=8.5, color=GRAY, fontweight="bold", va="center")

    y = top_pad
    tops = {}
    for r in rows:
        if r["k"] == 6:                                   # unlock banner between the two stages
            ax.add_patch(Rectangle((band_x0, y), W - 2 * band_x0, banner_h, facecolor="#2B2B2B", edgecolor="none"))
            ax.text(W / 2, y + banner_h / 2,
                    f"OUTCOME UNLOCKED  {n['unlock']}, after the Phase 5 gate.  Estimation script run once.",
                    fontsize=10, fontweight="bold", color="white", ha="center", va="center")
            y += banner_h + gap
        stage_color = DESIGN if r["k"] <= 5 else OUTCOME
        tops[r["k"]] = y
        ax.add_patch(FancyBboxPatch((box_x0, y), box_x1 - box_x0, row_h, boxstyle="round,pad=0,rounding_size=0.06",
                                    facecolor="white", edgecolor=EDGE, linewidth=0.9))
        ax.add_patch(Rectangle((gate_x - 0.15, y + 0.06), box_x1 - gate_x + 0.09, row_h - 0.12,
                               facecolor=LIGHT, edgecolor="none"))
        ax.add_patch(Circle((badge_x, y + row_h / 2), 0.19, facecolor=stage_color, edgecolor="none"))
        ax.text(badge_x, y + row_h / 2, str(r["k"]), fontsize=11, fontweight="bold", color="white",
                ha="center", va="center")
        ax.text(text_x, y + 0.20, r["name"], fontsize=11, fontweight="bold", color=INK, va="center")
        ax.text(text_x, y + 0.44, r["result"], fontsize=9.8, color=INK, va="center")
        ax.text(gate_x, y + row_h / 2, "✓", fontsize=13, fontweight="bold", color=stage_color, va="center")
        ax.text(gate_x + 0.27, y + row_h / 2, r["gate"], fontsize=8.6, color="#333333", va="center",
                linespacing=1.35)
        y += row_h + gap

    # stage bands on the left
    for k0, k1, color, tint, label in [(0, 5, DESIGN, DESIGN_TINT, "DESIGN STAGE  (outcome-blind)"),
                                       (6, 9, OUTCOME, OUTCOME_TINT, "OUTCOME STAGE")]:
        y0, y1 = tops[k0], tops[k1] + row_h
        ax.add_patch(Rectangle((band_x0, y0), band_w, y1 - y0, facecolor=tint, edgecolor="none"))
        ax.add_patch(Rectangle((band_x0, y0), 0.05, y1 - y0, facecolor=color, edgecolor="none"))
        ax.text(band_x0 + band_w / 2 + 0.02, (y0 + y1) / 2, label, rotation=90, fontsize=9.5, fontweight="bold",
                color=color, ha="center", va="center")

    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, facecolor="white")
    plt.close(fig)


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    draw_workflow(load_numbers(), FIGURES / "workflow.png")
    for src, name in COPIES.items():
        shutil.copyfile(src, FIGURES / name)
    print(f"wrote {FIGURES / 'workflow.png'} and {len(COPIES)} copied figures")


if __name__ == "__main__":
    main()
