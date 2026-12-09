"""Charts for the marketing memo: plain language, large fonts, axes from zero, takeaway titles.

Numbers are read from the saved Phase 6 and Phase 8 outputs, never typed in.

Run from the project root:
    .venv/bin/python -m src.plots_memo
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src import config  # noqa: E402
from src.plots import COLORS, DPI, INK, MUTED, save  # noqa: E402

MEMO = config.OUTPUTS / "memo"
STYLE = {"font.size": 15, "axes.titlesize": 18, "axes.titleweight": "bold", "axes.titlelocation": "left",
         "axes.labelsize": 15, "xtick.labelsize": 14, "ytick.labelsize": 14, "axes.spines.top": False,
         "axes.spines.right": False, "axes.grid": True, "grid.color": "#E6E6E6", "axes.axisbelow": True,
         "axes.edgecolor": "#BBBBBB", "savefig.dpi": DPI}


def load_numbers() -> dict:
    """Headline and segment numbers from outputs/phase6 and outputs/phase8."""
    rec = pd.read_csv(config.OUTPUTS / "phase6" / "reconciliation.csv").set_index("key")
    seg = pd.read_csv(config.OUTPUTS / "phase8" / "segment_estimates.csv").set_index("segment")
    tests = pd.read_csv(config.OUTPUTS / "phase8" / "difference_tests.csv").set_index("test")
    a = rec.loc["aipw_att"]
    return {"naive": float(rec.loc["naive", "estimate"]), "att": float(a["estimate"]), "lo": float(a["ci_lo"]),
            "hi": float(a["ci_hi"]), "seg": seg, "eng_test": tests.loc["Engagement tier: high minus low"]}


def chart_naive_vs_true(n: dict, path) -> None:
    """(a) Simple comparison vs the estimate after accounting for targeting."""
    ratio = n["naive"] / n["att"]
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(12, 5.4))
        bars = [(1, n["naive"], MUTED, "Simple comparison", f"{n['naive']:.1f} extra sessions", None),
                (0, n["att"], COLORS[1], "After accounting for who was targeted",
                 f"{n['att']:.1f} extra sessions (range {n['lo']:.1f} to {n['hi']:.1f})", (n["lo"], n["hi"]))]
        for y, v, color, name, value_label, rng in bars:
            ax.barh(y, v, height=0.5, color=color, edgecolor="white")
            ax.text(0.05, y + 0.33, name, fontsize=15, fontweight="bold", color=INK, va="bottom")
            x_text = (rng[1] if rng else v) + n["naive"] * 0.02
            if rng:
                ax.hlines(y, rng[0], rng[1], color=INK, linewidth=2.5)
                ax.vlines(rng, y - 0.08, y + 0.08, color=INK, linewidth=2.5)
            ax.text(x_text, y, value_label, fontsize=15, color=INK, va="center")
        ax.set_yticks([])
        ax.set_ylim(-0.5, 1.75)
        ax.set_xlim(0, n["naive"] * 1.45)
        ax.set_xlabel("Extra app sessions per exposed user in the 7 days after seeing the ad")
        ax.set_title(f"The simple comparison overstated the ad's effect about {ratio:.1f} times")
        ax.grid(axis="y", visible=False)
        fig.text(0.01, -0.04, "Simple comparison: exposed minus unexposed users, with no adjustment for who was "
                 "targeted. Range: 95% range from 1,000 resamples.", fontsize=11.5, color="#555555")
        save(fig, path)


def chart_by_engagement(n: dict, path) -> None:
    """(b) Extra sessions by engagement tier, with ranges, percentage lift, and the overall reference line.

    Percentage lift is the Phase 8 descriptive relative lift saved in outputs/phase8/segment_estimates.csv
    (segment ATT / segment counterfactual mean).
    """
    seg = n["seg"]
    tiers = [("eng_low", "Lower engagement\n(bottom third)"), ("eng_mid", "Middle engagement\n(middle third)*"),
             ("eng_high", "Higher engagement\n(top third)")]
    diff = float(n["eng_test"]["difference"])
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(11, 7.2))
        top = max(seg.loc[k, "ci_hi"] for k, _ in tiers)
        for i, (k, label) in enumerate(tiers):
            v, lo, hi, rel = seg.loc[k, ["att", "ci_lo", "ci_hi", "rel_lift"]]
            mid = k == "eng_mid"
            ax.bar(i, v, width=0.6, color=COLORS[1], alpha=0.45 if mid else 1.0, hatch="//" if mid else None,
                   edgecolor="white")
            ax.vlines(i, lo, hi, color=INK, linewidth=2.5)
            ax.hlines([lo, hi], i - 0.08, i + 0.08, color=INK, linewidth=2.5)
            ax.text(i, hi + top * 0.03, f"+{v:.1f} sessions\n+{100 * rel:.1f}% lift\n(range {lo:.1f} to {hi:.1f})",
                    ha="center", va="bottom", fontsize=14, color=INK, zorder=4,
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 2})
        ax.axhline(n["att"], color=INK, linestyle="--", linewidth=1.6)
        ax.text(2.42, n["att"], f"All exposed\nusers: {n['att']:.1f}", va="center", ha="left", fontsize=13, color=INK)
        ax.set_xticks(range(len(tiers)), [lbl for _, lbl in tiers])
        ax.set_xlim(-0.5, 2.95)
        ax.set_ylim(0, top * 1.45)
        ax.set_ylabel("Extra app sessions per exposed user\nin the 7 days after seeing the ad")
        ax.set_title("The top third gained more extra sessions than the bottom third", pad=36)
        ax.text(0, 1.02, "Higher-engagement users gain more extra sessions, but a smaller percentage lift",
                transform=ax.transAxes, fontsize=14, color="#444444", va="bottom")
        ax.grid(axis="x", visible=False)
        fig.text(0.01, -0.09,
                 f"Higher vs lower engagement: {diff:+.1f} sessions, a difference that held up after correcting for "
                 f"testing three segment splits.\n* Middle tier shown for completeness only (descriptive; not part of "
                 f"the pre-planned comparison). Black lines show 95% ranges.\nPercentage lift = extra sessions / "
                 f"sessions expected without the ad (descriptive, not part of the pre-planned tests).",
                 fontsize=11.5, color="#555555")
        save(fig, path)


def main() -> None:
    MEMO.mkdir(parents=True, exist_ok=True)
    n = load_numbers()
    chart_naive_vs_true(n, MEMO / "memo_naive_vs_true.png")
    chart_by_engagement(n, MEMO / "memo_effect_by_engagement.png")
    print(f"Wrote {MEMO / 'memo_naive_vs_true.png'} and {MEMO / 'memo_effect_by_engagement.png'}")


if __name__ == "__main__":
    main()
