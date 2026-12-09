"""Plotting helpers with one consistent style.

Conventions used in every figure:
  - exposed = #D55E00, unexposed = #0072B2 (Okabe-Ito pair, colorblind safe)
  - the title states the takeaway; axes are labeled with units
  - light grid, no top/right spines, PNG at 150 dpi
Titles are passed in by the phase scripts because they depend on computed results.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

COLORS = {1: "#D55E00", 0: "#0072B2"}
LABELS = {1: "Exposed", 0: "Unexposed"}
INK = "#222222"        # text and emphasized marks
MUTED = "#8A8A8A"      # reference lines and de-emphasized marks
DPI = 150


def apply_style() -> None:
    """Set shared rcParams (light grid, clean spines, readable fonts)."""
    plt.rcParams.update(
        {
            "figure.dpi": 100,
            "savefig.dpi": DPI,
            "font.size": 10,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.labelsize": 10,
            "axes.edgecolor": "#BBBBBB",
            "axes.labelcolor": INK,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": "#E6E6E6",
            "grid.linewidth": 0.7,
            "axes.axisbelow": True,
            "xtick.color": "#555555",
            "ytick.color": "#555555",
            "legend.frameon": False,
            "lines.linewidth": 2,
        }
    )


def save(fig: plt.Figure, path: Path) -> Path:
    """Save a figure as PNG at the shared dpi and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Distributions
# ---------------------------------------------------------------------------
def hist_by_group(
    values: pd.Series,
    group: pd.Series,
    bins: np.ndarray,
    title: str,
    xlabel: str,
    path: Path,
    ax: plt.Axes | None = None,
    share: bool = True,
) -> plt.Axes:
    """Overlaid step histograms by group (share of users per bin)."""
    own_fig = ax is None
    if own_fig:
        fig, ax = plt.subplots(figsize=(7.5, 4.2))
    for g in (0, 1):
        v = values[group == g]
        weights = np.ones(len(v)) / len(v) if share else None
        ax.hist(v, bins=bins, weights=weights, histtype="step", linewidth=2,
                color=COLORS[g], label=f"{LABELS[g]} (n = {len(v):,})")
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Share of group" if share else "Count")
    ax.set_title(title)
    ax.legend(loc="upper right")
    if own_fig:
        save(fig, path)
    return ax


def paired_bars(
    categories: list[str],
    values: list[float],
    title: str,
    ylabel: str,
    path: Path,
    ref_line: float | None = None,
    ref_label: str | None = None,
    value_fmt: str = "{:.2f}",
) -> None:
    """Simple bar chart for a few summary values, with an optional reference line."""
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    x = np.arange(len(categories))
    ax.bar(x, values, width=0.5, color="#B8B8B8", edgecolor="white", linewidth=2)
    for xi, v in zip(x, values):
        ax.text(xi, v, value_fmt.format(v), ha="center", va="bottom", fontsize=10, color=INK)
    if ref_line is not None:
        ax.axhline(ref_line, color=INK, linestyle="--", linewidth=1.3, zorder=3)
        if ref_label:
            ax.text(x.mean(), ref_line, ref_label + f" = {value_fmt.format(ref_line)}", va="bottom",
                    ha="center", fontsize=9, color=INK,
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})
    ax.set_xticks(x, categories)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(axis="x", visible=False)
    save(fig, path)


# ---------------------------------------------------------------------------
# Balance
# ---------------------------------------------------------------------------
def love_plot(bal: pd.DataFrame, threshold: float, title: str, path: Path) -> None:
    """Signed SMD per covariate, sorted by |SMD|, with +/- threshold lines.

    Covariates at or above the threshold are drawn in ink, the rest in gray.
    """
    b = bal.sort_values("abs_smd").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(7.5, 0.32 * len(b) + 1.6))
    y = np.arange(len(b))
    flagged = b["abs_smd"] >= threshold
    ax.hlines(y, 0, b["smd"], color="#D0D0D0", linewidth=1)
    ax.scatter(b.loc[~flagged, "smd"], y[~flagged], s=40, color=MUTED, zorder=3,
               label=f"|SMD| < {threshold:g}", edgecolor="white", linewidth=1)
    ax.scatter(b.loc[flagged, "smd"], y[flagged], s=40, color=INK, zorder=3,
               label=f"|SMD| >= {threshold:g}", edgecolor="white", linewidth=1)
    for t in (-threshold, threshold):
        ax.axvline(t, color=MUTED, linestyle="--", linewidth=1)
    ax.axvline(0, color="#BBBBBB", linewidth=1)
    ax.set_yticks(y, b["variable"])
    ax.set_xlabel("Standardized mean difference, exposed minus unexposed (pooled SD units)")
    ax.set_title(title)
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    save(fig, path)


# ---------------------------------------------------------------------------
# Curves
# ---------------------------------------------------------------------------
def group_curves(
    df: pd.DataFrame,
    x: str,
    title: str,
    xlabel: str,
    ylabel: str,
    path: Path,
    shade: tuple[float, float] | None = None,
    shade_label: str | None = None,
    marks: dict[int, float] | None = None,
) -> None:
    """Mean line with CI band per group. df needs columns: exposed, x, mean, ci_lo, ci_hi.

    marks: optional {group: x value} to mark each group's detected spike start.
    """
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    if shade is not None:
        ax.axvspan(shade[0] - 0.5, shade[1] + 0.5, color="#F2F2F2", zorder=0)
        if shade_label:
            ax.text((shade[0] + shade[1]) / 2, 0.02, shade_label, transform=ax.get_xaxis_transform(),
                    ha="center", va="bottom", fontsize=9, color="#555555")
    for g in (1, 0):
        d = df[df["exposed"] == g].sort_values(x)
        ax.fill_between(d[x], d["ci_lo"], d["ci_hi"], color=COLORS[g], alpha=0.18, linewidth=0)
        ax.plot(d[x], d["mean"], color=COLORS[g], label=LABELS[g])
        last = d.iloc[-1]
        ax.text(last[x] + 0.4, last["mean"], LABELS[g], color=INK, va="center", fontsize=9)
        if marks and g in marks:
            row = d[d[x] == marks[g]].iloc[0]
            ax.scatter([row[x]], [row["mean"]], s=64, color=COLORS[g], edgecolor="white",
                       linewidth=2, zorder=4)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend(loc="upper left")
    ax.margins(x=0.06)
    save(fig, path)


def single_curve_panels(
    panels: list[dict],
    title: str,
    xlabel: str,
    path: Path,
    color: str,
) -> None:
    """Stacked panels sharing an x axis, each a mean line with CI band.

    Each panel dict: df (columns x, mean, ci_lo, ci_hi), x, ylabel, subtitle,
    optional fit (x values, fitted y) drawn as a dashed line, optional hline.
    """
    fig, axes = plt.subplots(len(panels), 1, figsize=(8.5, 3.3 * len(panels)), sharex=True)
    axes = np.atleast_1d(axes)
    for ax, p in zip(axes, panels):
        d = p["df"].sort_values(p["x"])
        ax.fill_between(d[p["x"]], d["ci_lo"], d["ci_hi"], color=color, alpha=0.18, linewidth=0)
        ax.plot(d[p["x"]], d["mean"], color=color, marker="o", markersize=3.5)
        if p.get("fit") is not None:
            fx, fy = p["fit"]
            ax.plot(fx, fy, color=INK, linestyle="--", linewidth=1.2, label=p.get("fit_label"))
            ax.legend(loc="upper left")
        if p.get("hline") is not None:
            ax.axhline(p["hline"], color=MUTED, linewidth=1)
        ax.set_ylabel(p["ylabel"])
        ax.set_title(p["subtitle"], fontsize=10, fontweight="normal")
    if pd.api.types.is_datetime64_any_dtype(panels[-1]["df"][panels[-1]["x"]]):
        axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    axes[-1].set_xlabel(xlabel)
    fig.suptitle(title, x=0.01, ha="left", fontsize=11.5, fontweight="bold")
    fig.tight_layout()
    save(fig, path)


def index_share_plot(
    shares: pd.DataFrame,
    threshold: float,
    title: str,
    path: Path,
) -> None:
    """Two panels: daily share of index dates by group, and the difference in points.

    shares needs columns: date, share_exposed, share_unexposed, diff_pp.
    """
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.5, 6.4), sharex=True,
                                   gridspec_kw={"height_ratios": [2, 1.2]})
    x = np.arange(len(shares))
    width = 0.4
    ax1.bar(x - width / 2, 100 * shares["share_exposed"], width, color=COLORS[1],
            edgecolor="white", linewidth=1, label=LABELS[1])
    ax1.bar(x + width / 2, 100 * shares["share_unexposed"], width, color=COLORS[0],
            edgecolor="white", linewidth=1, label=LABELS[0])
    ax1.set_ylabel("Share of group's users (%)")
    ax1.set_title(title)
    ax1.legend(loc="upper right", ncol=2)
    ax1.grid(axis="x", visible=False)
    ax2.axhspan(-100 * threshold, 100 * threshold, color="#F2F2F2", zorder=0)
    for t in (-threshold, threshold):
        ax2.axhline(100 * t, color=MUTED, linestyle="--", linewidth=1)
    ax2.axhline(0, color="#BBBBBB", linewidth=1)
    ax2.plot(x, shares["diff_pp"], color=INK, marker="o", markersize=4)
    ax2.set_ylabel("Exposed minus\nunexposed (pp)")
    lim = max(100 * threshold * 1.4, np.abs(shares["diff_pp"]).max() * 1.2)
    ax2.set_ylim(-lim, lim)
    ax2.text(len(x) - 0.5, 100 * threshold, f"gate: +/-{100 * threshold:g} pp", ha="right",
             va="bottom", fontsize=9, color="#555555")
    labels = [pd.Timestamp(d).strftime("%b %d") for d in shares["date"]]
    ax2.set_xticks(x, labels, rotation=45, ha="right")
    ax2.set_xlabel("Index date (exposure_date), 2026")
    fig.tight_layout()
    save(fig, path)


# ---------------------------------------------------------------------------
# DAG
# ---------------------------------------------------------------------------
def draw_dag(path: Path, title: str) -> None:
    """Causal DAG for exposure and sessions.

    Six confounders point to exposure and to sessions; exposure points to sessions.
    Edges among confounders: unobserved intent -> engagement level and -> spike (dashed,
    unmeasured), engagement level -> spike. Measured nodes are solid gray boxes;
    unobserved intent is a dashed box.
    """
    fig, ax = plt.subplots(figsize=(15, 7))
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 7)
    ax.axis("off")

    confounders = [
        ("intent", "Unobserved intent /\ninterest in feature\n(unmeasured)", True),
        ("prior", "Prior engagement level\n(pre28, baseline,\nactive days, score*)", False),
        ("spike", "Recent activity spike\n(days -5 to -1)\nfades on its own (RTM)", False),
        ("country", "Country", False),
        ("device", "Device", False),
        ("calendar", "Calendar date\n(index date)", False),
    ]
    box_w, box_h = 2.05, 1.15
    xs = np.linspace(1.25, 13.75, len(confounders))
    top_y = 4.5
    centers = {}

    def box(key, cx, cy, text, dashed=False, face="#F4F4F4", edge="#9A9A9A", bold=False, w=box_w):
        patch = FancyBboxPatch((cx - w / 2, cy - box_h / 2), w, box_h,
                               boxstyle="round,pad=0.02,rounding_size=0.12",
                               facecolor="white" if dashed else face, edgecolor=edge,
                               linewidth=1.6, linestyle=(0, (4, 3)) if dashed else "solid")
        ax.add_patch(patch)
        ax.text(cx, cy, text, ha="center", va="center", fontsize=9, color=INK,
                fontweight="bold" if bold else "normal", linespacing=1.3)
        centers[key] = (cx, cy, w)

    for (key, text, dashed), cx in zip(confounders, xs):
        box(key, cx, top_y, text, dashed=dashed)
    box("A", 4.3, 1.4, "Ad exposure\n(day 0)", face="#FBE3D3", edge=COLORS[1], bold=True, w=2.3)
    box("Y", 10.7, 1.4, "Sessions\ndays 0 to +6", face="#D9E8F3", edge=COLORS[0], bold=True, w=2.3)

    def add_arrow(start, end, dashed=False, color="#9A9A9A", lw=1.2, scale=12, rad=0.0):
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=scale, color=color,
                                     linewidth=lw, shrinkA=2, shrinkB=2,
                                     connectionstyle=f"arc3,rad={rad}",
                                     linestyle=(0, (4, 3)) if dashed else "solid"))

    def down(src, dst, dashed=False):
        sx, sy, _ = centers[src]
        dx, dy, dw = centers[dst]
        offset = (sx - dx) / 15 * dw * 0.85
        add_arrow((sx, sy - box_h / 2), (dx + offset, dy + box_h / 2), dashed=dashed)

    for key, _, dashed in confounders:
        down(key, "A", dashed=dashed)
        down(key, "Y", dashed=dashed)

    # edges among confounders
    def side(src, dst, dashed=False, color="#6E6E6E"):
        sx, sy, sw = centers[src]
        dx, dy, dw = centers[dst]
        add_arrow((sx + sw / 2, sy), (dx - dw / 2, dy), dashed=dashed, color=color, lw=1.5, scale=14)

    side("intent", "prior", dashed=True)
    side("prior", "spike")
    ix, iy, _ = centers["intent"]
    px, py, _ = centers["spike"]
    add_arrow((ix + 0.3, iy + box_h / 2), (px - 0.3, py + box_h / 2), dashed=True, color="#6E6E6E",
              lw=1.5, scale=14, rad=-0.35)

    ax_x, ax_y, aw = centers["A"]
    yx, yy, yw = centers["Y"]
    add_arrow((ax_x + aw / 2, ax_y), (yx - yw / 2, yy), color=INK, lw=2.6, scale=20)
    ax.text((ax_x + yx) / 2, 1.6, "causal effect of interest (ATT)", ha="center", va="bottom", fontsize=9.5,
            color=INK, fontweight="bold")

    ax.text(0.1, 0.35, "Solid box: measured in the pre-period (days -28 to -1) or given. Dashed box and arrows: "
            "unmeasured. Darker arrows: edges among confounders.", fontsize=8.8, color="#555555")
    ax.text(0.1, 0.05, "* prior_engagement_score is a measured proxy whose timing is undocumented: assumed computed "
            "before exposure (Locked Decision 4), checked in Phase 3 (H3).", fontsize=8.8, color="#555555")
    ax.set_title(title, loc="left")
    save(fig, path)


# ---------------------------------------------------------------------------
# Phase 4 design figures
# ---------------------------------------------------------------------------
def love_plot_compare(before: pd.DataFrame, after: pd.DataFrame, threshold: float, title: str, path: Path,
                      after_label: str) -> None:
    """|SMD| per covariate before (hollow gray) and after weighting (filled ink), sorted by |SMD| before."""
    b = before.set_index("variable")["abs_smd"]
    a = after.set_index("variable")["abs_smd"].reindex(b.index)
    order = b.sort_values().index
    y = np.arange(len(order))
    fig, ax = plt.subplots(figsize=(8, 0.28 * len(order) + 1.8))
    ax.hlines(y, a[order], b[order], color="#DDDDDD", linewidth=1)
    ax.scatter(b[order], y, s=42, facecolor="white", edgecolor=MUTED, linewidth=1.5, zorder=3, label="Unadjusted")
    ax.scatter(a[order], y, s=42, color=INK, edgecolor="white", linewidth=1, zorder=4, label=after_label)
    ax.axvline(threshold, color=MUTED, linestyle="--", linewidth=1)
    ax.text(threshold, len(order) - 0.3, f" gate: {threshold:g}", color="#555555", fontsize=9, va="bottom")
    ax.set_yticks(y, order)
    ax.set_xlabel("Absolute standardized mean difference (fixed pooled SD of the full unweighted sample)")
    ax.set_title(title)
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    save(fig, path)


def overlap_hist(panels: list[dict], title: str, path: Path) -> None:
    """Side-by-side panels of e(x) by group. Each panel: e, t, subtitle, optional vlines [(x, label)]."""
    fig, axes = plt.subplots(1, len(panels), figsize=(6.2 * len(panels), 4.4))
    axes = np.atleast_1d(axes)
    bins = np.linspace(0, 1, 41)
    for ax, p in zip(axes, panels):
        for g in (1, 0):
            v = p["e"][p["t"] == g]
            ax.hist(v, bins=bins, weights=np.ones(len(v)) / max(len(v), 1), histtype="step", linewidth=2,
                    color=COLORS[g], label=f"{LABELS[g]} (n = {len(v):,})")
        for x, label in p.get("vlines", []):
            ax.axvline(x, color=MUTED, linestyle="--", linewidth=1)
            ax.text(x, ax.get_ylim()[1] * 0.5, label, rotation=90, ha="right", va="center", fontsize=8.5,
                    color="#555555")
        ax.set_xlabel("Propensity score e(x)")
        ax.set_ylabel("Share of group")
        ax.set_title(p["subtitle"], fontsize=10, fontweight="normal")
        ax.legend(loc=p.get("legend_loc", "upper left"))
    fig.suptitle(title, x=0.01, ha="left", fontsize=11.5, fontweight="bold")
    fig.tight_layout()
    save(fig, path)


def multi_curves(series: list[dict], title: str, xlabel: str, ylabel: str, path: Path,
                 shade: tuple[float, float] | None = None, shade_label: str | None = None) -> None:
    """Several mean curves with CI bands. Each series: df (x, mean, ci_lo, ci_hi), label, color, linestyle, band."""
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    if shade is not None:
        ax.axvspan(shade[0] - 0.5, shade[1] + 0.5, color="#F2F2F2", zorder=0)
        if shade_label:
            ax.text((shade[0] + shade[1]) / 2, 0.02, shade_label, transform=ax.get_xaxis_transform(),
                    ha="center", va="bottom", fontsize=9, color="#555555")
    for s in series:
        d = s["df"].sort_values("x")
        band = s.get("band", "fill")
        if band == "fill":
            ax.fill_between(d["x"], d["ci_lo"], d["ci_hi"], color=s["color"], alpha=0.16, linewidth=0)
        elif band == "outline":   # CI as thin dashed bounds, so it stays visible over a filled band
            for col in ("ci_lo", "ci_hi"):
                ax.plot(d["x"], d[col], color=s["color"], linestyle=(0, (3, 2)), linewidth=0.9)
        ax.plot(d["x"], d["mean"], color=s["color"], linestyle=s.get("linestyle", "-"),
                linewidth=s.get("linewidth", 2), label=s["label"])
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend(loc="upper left")
    save(fig, path)


# ---------------------------------------------------------------------------
# Phase 5 placebo forest plot
# ---------------------------------------------------------------------------
def forest_plot(res: pd.DataFrame, threshold: float, title: str, subtitle: str, path: Path) -> None:
    """Placebo estimates with intervals by method; two versions offset; +/- threshold band shaded.

    res columns: method, version ('with score' / 'without score'), estimate, ci_lo, ci_hi.
    """
    methods = list(dict.fromkeys(res["method"]))[::-1]
    y0 = {m: i for i, m in enumerate(methods)}
    fig, ax = plt.subplots(figsize=(9, 0.62 * len(methods) + 1.9))
    ax.axvspan(-threshold, threshold, color="#EDEDED", zorder=0)
    ax.axvline(0, color="#BBBBBB", linewidth=1)
    styles = {"with score": (0.14, INK, "o", INK, "With score (decides the gate)"),
              "without score": (-0.14, MUTED, "s", "white", "Without score (diagnostic)")}
    for version, (off, color, marker, face, label) in styles.items():
        d = res[res["version"] == version]
        ys = [y0[m] + off for m in d["method"]]
        ax.hlines(ys, d["ci_lo"], d["ci_hi"], color=color, linewidth=1.6)
        ax.scatter(d["estimate"], ys, marker=marker, s=46, facecolor=face, edgecolor=color, linewidth=1.5,
                   zorder=3, label=label)
    ax.set_yticks(range(len(methods)), methods)
    ax.set_xlabel("Placebo estimate (sessions, days -14 to -8); true effect is zero")
    fig.suptitle(title, x=0.01, ha="left", fontsize=11.5, fontweight="bold")
    ax.set_title(subtitle, fontsize=8.8, fontweight="normal", color="#555555")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, fontsize=9)
    fig.tight_layout()
    save(fig, path)


# ---------------------------------------------------------------------------
# Phase 6 figures
# ---------------------------------------------------------------------------
def reconciliation_plot(recon: pd.DataFrame, title: str, xlabel: str, path: Path) -> None:
    """Estimates with intervals: estimator block on top (primary highlighted), DiD context block below a divider.

    recon columns: block, method, key, estimate, ci_lo, ci_hi (estimator rows first, then DiD rows).
    """
    est = recon[recon["key"].str.startswith("did") == False]  # noqa: E712
    did_rows = recon[recon["key"].str.startswith("did")]
    n = len(est) + len(did_rows) + 1
    fig, ax = plt.subplots(figsize=(9.5, 0.55 * n + 1.8))
    ax.axvline(0, color="#BBBBBB", linewidth=1)
    yticks, ylabels = [], []
    for i, r in enumerate(est.itertuples()):
        y = n - 1 - i
        primary = r.key == "aipw_att"
        color = INK if primary else MUTED
        ax.hlines(y, r.ci_lo, r.ci_hi, color=color, linewidth=2.4 if primary else 1.6)
        ax.scatter([r.estimate], [y], s=90 if primary else 46, color=color, edgecolor="white", linewidth=1.2,
                   zorder=3)
        ax.text(r.ci_hi, y + 0.18, f" {r.estimate:+.3f}", color=INK, fontsize=9,
                fontweight="bold" if primary else "normal", va="bottom")
        yticks.append(y)
        ylabels.append(r.method)
    div = n - 1 - len(est) + 0.5
    ax.axhline(div, color="#999999", linestyle="--", linewidth=1)
    ax.text(0.01, div - 0.12, "DiD estimates: supporting context with a placebo pre-trend, not formal bounds",
            transform=ax.get_yaxis_transform(), fontsize=8.5, color="#555555", va="top")
    for j, r in enumerate(did_rows.itertuples()):
        y = div - 1.0 - j
        ax.hlines(y, r.ci_lo, r.ci_hi, color=MUTED, linewidth=1.6, linestyle=(0, (4, 2)))
        ax.scatter([r.estimate], [y], s=52, marker="D", facecolor="white", edgecolor=MUTED, linewidth=1.5, zorder=3)
        ax.text(r.ci_hi, y + 0.18, f" {r.estimate:+.3f}", color="#555555", fontsize=9, va="bottom")
        yticks.append(y)
        ylabels.append(r.method)
    ax.set_yticks(yticks, ylabels)
    for lbl in ax.get_yticklabels():
        if lbl.get_text().startswith("AIPW (ATT"):
            lbl.set_fontweight("bold")
            lbl.set_color(INK)
    ax.set_ylim(div - len(did_rows) - 0.6, n - 0.4)
    ax.set_xlabel(xlabel)
    ax.set_title(title)
    ax.grid(axis="y", visible=False)
    save(fig, path)


def observed_vs_counterfactual(obs: float, obs_ci: tuple[float, float], cf: float, cf_ci: tuple[float, float],
                               title: str, xlabel: str, path: Path) -> None:
    """Observed mean vs AIPW counterfactual mean for included exposed users, with intervals."""
    fig, ax = plt.subplots(figsize=(8.5, 2.9))
    rows = [("Observed, included exposed users", obs, obs_ci, COLORS[1], "-"),
            ("Counterfactual Y(0), same users (AIPW)", cf, cf_ci, "white", (0, (4, 2)))]
    for i, (label, v, ci, face, ls) in enumerate(rows):
        y = 1 - i
        ax.hlines(y, ci[0], ci[1], color=COLORS[1], linewidth=1.8, linestyle=ls)
        ax.scatter([v], [y], s=80, facecolor=face, edgecolor=COLORS[1], linewidth=1.8, zorder=3)
        ax.text(ci[1], y, f"  {v:.2f} ({ci[0]:.2f} to {ci[1]:.2f})", va="center", fontsize=9, color=INK)
    ax.set_yticks([1, 0], [r[0] for r in rows])
    hi = max(obs_ci[1], cf_ci[1])
    ax.set_xlim(0, hi * 1.35)          # zero baseline, so the visual gap is the effect on its true scale
    ax.set_ylim(-0.6, 1.6)
    ax.set_xlabel(xlabel)
    ax.set_title(title)
    ax.grid(axis="y", visible=False)
    save(fig, path)


# ---------------------------------------------------------------------------
# Phase 7 figures
# ---------------------------------------------------------------------------
def robustness_forest(table: pd.DataFrame, primary: float, title: str, xlabel: str, path: Path) -> None:
    """Variants with CIs grouped by type; primary highlighted; vertical lines at the primary estimate and at 0.

    Gated variants are filled, ungated ones hollow. table columns: group, variant, key, estimate, ci_lo, ci_hi, gate.
    """
    groups = list(dict.fromkeys(table["group"]))
    entries = []
    for g in groups:
        entries.append(("header", g, None))
        for r in table[table["group"] == g].itertuples():
            entries.append(("row", r.variant, r))
    n = len(entries)
    fig, ax = plt.subplots(figsize=(10.5, 0.36 * n + 1.8))
    ax.axvline(0, color="#BBBBBB", linewidth=1)
    ax.axvline(primary, color=COLORS[1], linestyle="--", linewidth=1.2, zorder=1)
    yt, yl = [], []
    for i, (kind, label, r) in enumerate(entries):
        y = n - 1 - i
        if kind == "header":
            ax.text(0.0, y, label.upper(), transform=ax.get_yaxis_transform(), fontsize=8.5, color="#555555",
                    fontweight="bold", va="center", ha="left")
            continue
        is_primary = r.key == "primary"
        gated = r.gate in ("PASS", "FAIL")
        color = COLORS[1] if is_primary else (INK if gated else MUTED)
        ax.hlines(y, r.ci_lo, r.ci_hi, color=color, linewidth=2.4 if is_primary else 1.5)
        ax.scatter([r.estimate], [y], s=80 if is_primary else 40, facecolor=color if (gated or is_primary) else "white",
                   edgecolor=color, linewidth=1.4, zorder=3)
        ax.text(r.ci_hi, y, f"  {r.estimate:+.2f}", va="center", fontsize=8, color=INK)
        yt.append(y)
        yl.append(label)
    ax.set_yticks(yt, yl, fontsize=8.5)
    ax.set_ylim(-0.7, n - 0.3)
    ax.set_xlabel(xlabel)
    ax.set_title(title)
    ax.grid(axis="y", visible=False)
    ax.text(primary, n - 0.4, f" primary {primary:+.3f}", color=COLORS[1], fontsize=8.5, va="bottom")
    ax.scatter([], [], s=40, color=INK, label="Gated variant (filled)")
    ax.scatter([], [], s=40, facecolor="white", edgecolor=MUTED, label="Not gated (hollow)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.06), ncol=2, fontsize=8.5)
    save(fig, path)


def sensitivity_contour(gx: np.ndarray, gy: np.ndarray, Z: np.ndarray, estimate: float, points: list, title: str,
                        path: Path) -> None:
    """Contours of the bias-adjusted estimate over confounder partial R2 with exposure (x) and outcome (y)."""
    fig, ax = plt.subplots(figsize=(7.6, 6.2))
    levels = np.linspace(np.nanmin(Z), np.nanmax(Z), 9)
    cs = ax.contour(gx, gy, Z, levels=levels, colors=MUTED, linewidths=0.9)
    ax.clabel(cs, fmt="%.2f", fontsize=8)
    if np.nanmin(Z) < 0 < np.nanmax(Z):
        ax.contour(gx, gy, Z, levels=[0], colors=[COLORS[1]], linewidths=2, linestyles="--")
    ax.scatter([0], [0], marker="^", s=70, color=INK, zorder=4)
    ax.annotate(f"Unadjusted {estimate:+.2f}", (0, 0), textcoords="offset points", xytext=(70, 12), fontsize=8.5,
                arrowprops={"arrowstyle": "-", "color": MUTED, "linewidth": 0.8})
    small = [pt for pt in points if "score" not in pt[0]]
    for label, x, y, adj in points:
        ax.scatter([x], [y], s=36, color=COLORS[0] if "score" in label else INK, zorder=4)
        if "score" in label:
            ax.annotate(f"{label} ({adj:+.2f})", (x, y), textcoords="offset points", xytext=(5, 3), fontsize=8)
    if small:   # weak benchmarks cluster at the origin: one combined label with a leader line
        top = max(small, key=lambda pt: pt[2])
        ax.annotate(f"pre7 1x to 3x ({small[0][3]:+.2f} to {small[-1][3]:+.2f})", (top[1], top[2]),
                    textcoords="offset points", xytext=(40, 28), fontsize=8,
                    arrowprops={"arrowstyle": "-", "color": MUTED, "linewidth": 0.8})
    ax.set_xlabel("Partial R2 of the confounder with exposure")
    ax.set_ylabel("Partial R2 of the confounder with the outcome")
    ax.set_title(title, fontsize=10.5)
    save(fig, path)


def daily_effect_curve(daily: pd.DataFrame, title: str, path: Path, primary_window: tuple, persistence_window: tuple) -> None:
    """Daily ATT with bootstrap CI band; primary and persistence windows shaded."""
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    for (lo, hi), label in [(primary_window, "primary window"), (persistence_window, "persistence window")]:
        ax.axvspan(lo - 0.5, hi + 0.5, color="#F2F2F2" if label == "primary window" else "#F8F8F8", zorder=0)
        ax.text((lo + hi) / 2, 0.97, label, transform=ax.get_xaxis_transform(), ha="center", va="top", fontsize=8.5,
                color="#555555")
    ax.axhline(0, color="#BBBBBB", linewidth=1)
    ax.fill_between(daily["day"], daily["ci_lo"], daily["ci_hi"], color=COLORS[1], alpha=0.18, linewidth=0)
    ax.plot(daily["day"], daily["estimate"], color=COLORS[1], marker="o", markersize=4)
    ax.set_xlabel("Day relative to exposure (days)")
    ax.set_ylabel("AIPW ATT, sessions per day (95% CI)")
    ax.set_title(title)
    save(fig, path)


# ---------------------------------------------------------------------------
# Phase 8 figure
# ---------------------------------------------------------------------------
def segment_forest(seg: pd.DataFrame, overall: float, title: str, path: Path) -> None:
    """Segment ATTs with CIs, grouped by segmentation; dashed reference line at the overall ATT."""
    groups = [("Engagement tier", ["eng_low", "eng_mid", "eng_high"]), ("Spike", ["spike_low", "spike_high"]),
              ("Exposure week", ["week_early", "week_late"])]
    s = seg.set_index("segment")
    entries = []
    for g, keys in groups:
        entries.append(("header", g, None))
        entries += [("row", k, s.loc[k]) for k in keys if k in s.index]
    n = len(entries)
    fig, ax = plt.subplots(figsize=(9.5, 0.45 * n + 1.8))
    ax.axvline(0, color="#BBBBBB", linewidth=1)
    ax.axvline(overall, color=COLORS[1], linestyle="--", linewidth=1.2)
    yt, yl = [], []
    for i, (kind, key, r) in enumerate(entries):
        y = n - 1 - i
        if kind == "header":
            ax.text(0.0, y, key.upper(), transform=ax.get_yaxis_transform(), fontsize=8.5, color="#555555",
                    fontweight="bold", va="center")
            continue
        descriptive = "descriptive" in r["label"]
        color = MUTED if descriptive else INK
        if pd.notna(r["att"]):
            ax.hlines(y, r["ci_lo"], r["ci_hi"], color=color, linewidth=1.8)
            ax.scatter([r["att"]], [y], s=50, facecolor="white" if descriptive else color, edgecolor=color,
                       linewidth=1.5, zorder=3)
            ax.text(r["ci_hi"], y, f"  {r['att']:+.2f} (ESS {r['control_ess']:.0f})", va="center", fontsize=8.5)
        yt.append(y)
        yl.append(r["label"])
    ax.set_yticks(yt, yl, fontsize=9)
    ax.set_ylim(-0.7, n - 0.3)
    ax.text(overall, n - 0.45, f" overall {overall:+.3f}", color=COLORS[1], fontsize=8.5, va="bottom")
    ax.set_xlabel("AIPW ATT, sessions per included exposed user, days 0 to +6 (95% CI)")
    ax.set_title(title, fontsize=10.5)
    ax.grid(axis="y", visible=False)
    save(fig, path)
