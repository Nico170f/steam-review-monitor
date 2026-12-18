"""Progress figures: the weekly baseline next to the three biggest complaint topics around the key update.

Run from the project folder after weekly_topics.py for both games:
  .venv/bin/python src/make_progress_figures.py
Reads  outputs/<game>_weekly_baseline.csv, outputs/<game>_weekly_topics.csv
Writes outputs/fig_weekly_topics_hd2.png, outputs/fig_weekly_topics_nms_next.png (300 dpi)

Two panels share the x axis instead of using two y axes: the baseline (negative share of all
reviews) on top, and the complaint share of the three topics that grew most in weeks 0 to 3 below.
Weeks with fewer than MIN_LABELLED labelled reviews are shaded, since their shares rest on few reviews.
"""
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

import topics
import topics_hd2

# Categorical slots 1-3 of the dataviz palette; they pass the all-pairs checks (validate_palette.js).
# Aqua is below 3:1 contrast on the surface, so every line also gets a direct label.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]
SURFACE, INK, INK2, GRID, SHADE = "#fcfcfb", "#0b0b0b", "#52514e", "#e6e5e1", "#efeeea"
MIN_LABELLED = 200
OUT = Path("outputs")

FIGURES = [
    {"game": "hd2", "window": "120 days", "weeks": (-13, 3), "codebook": topics_hd2,
     "out": "fig_weekly_topics_hd2.png", "event": "7.2.0 and the\nanti-cheat change",
     "title": "Helldivers 2: weekly negative share and the three fastest-growing complaints",
     "week0": "20 Oct 2026"},
    {"game": "nms", "window": "NEXT", "weeks": (-12, 11), "codebook": topics,
     "out": "fig_weekly_topics_nms_next.png", "event": "NEXT",
     "title": "No Man's Sky NEXT: weekly negative share and the three fastest-growing complaints",
     "week0": "24 Jul 2018"},
]


def label_of(codebook, name):
    info = getattr(codebook, "INFO", {}).get(name, {})
    return info.get("label", name.replace("_", " ").capitalize())


def draw(spec):
    base = pd.read_csv(OUT / f"{spec['game']}_weekly_baseline.csv")
    top = pd.read_csv(OUT / f"{spec['game']}_weekly_topics.csv")
    lo, hi = spec["weeks"]
    base = base[(base["window"] == spec["window"]) & base["week"].between(lo, hi)]
    top = top[(top["window"] == spec["window"]) & top["week"].between(lo, hi) & (top["weighting"] == "none")]
    grow = (top[top["week"].between(0, 3)].groupby("topic")["complaint_share"].mean()
            - top[top["week"].between(-4, -1)].groupby("topic")["complaint_share"].mean())
    chosen = grow.sort_values(ascending=False).index[:3].tolist()

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True, dpi=300,
                                   gridspec_kw={"height_ratios": [1, 1.7], "hspace": 0.32})
    fig.patch.set_facecolor(SURFACE)
    thin = base[base["labelled"] < MIN_LABELLED]["week"]
    for ax in (ax1, ax2):
        ax.set_facecolor(SURFACE)
        for w in thin:
            ax.axvspan(w - 0.5, w + 0.5, color=SHADE, lw=0, zorder=0)
        ax.axvline(0, color=INK2, lw=1, ls=(0, (4, 3)), zorder=1)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.tick_params(colors=INK2, labelsize=8.5, length=0)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))

    ax1.plot(base["week"], base["negative_share"], color=INK2, lw=2, solid_capstyle="round", zorder=3)
    ax1.set_ylim(0, 1)
    ax1.set_title("Negative reviews, share of all reviews (the baseline the studio sees today)",
                  loc="left", fontsize=9.5, color=INK, pad=6)
    ax1.text(0.2, 0.45, spec["event"], transform=ax1.get_xaxis_transform(), fontsize=8, color=INK2,
             va="center", ha="left")

    ymax = 0
    for color, t in zip(SERIES, chosen):
        s = top[top["topic"] == t].sort_values("week")
        ax2.plot(s["week"], s["complaint_share"], color=color, lw=2, solid_capstyle="round", zorder=3,
                 label=label_of(spec["codebook"], t))
        ymax = max(ymax, s["complaint_share"].max())
    ax2.set_ylim(0, ymax * 1.12)
    # Direct labels at the right end of each line, highest first, nudged apart so they do not collide.
    ends = sorted(((top[(top["topic"] == t) & (top["week"] == hi)]["complaint_share"].iloc[0], t) for t in chosen),
                  reverse=True)
    placed = []
    for y, t in ends:
        while any(abs(y - p) < ymax * 0.08 for p in placed):
            y -= ymax * 0.08
        placed.append(y)
        ax2.text(hi + 0.3, y, label_of(spec["codebook"], t), fontsize=8.5, color=INK, va="center", clip_on=False)
    ax2.set_title("Complaint share: negative reviews naming the topic, share of labelled reviews",
                  loc="left", fontsize=9.5, color=INK, pad=6)
    leg = ax2.legend(loc="upper left", frameon=False, fontsize=8.5, labelcolor=INK)
    ax2.set_xlabel(f"Weeks from the update (week 0 starts on {spec['week0']})", fontsize=9, color=INK2)
    ax2.set_xticks(range(lo, hi + 1, 1 if hi - lo <= 17 else 2))

    fig.suptitle(spec["title"], x=0.065, ha="left", fontsize=12, color=INK, y=0.985)
    note = ("Labelled reviews are English and Simplified Chinese (keyword topics, unweighted). "
            f"Shaded weeks have fewer than {MIN_LABELLED} labelled reviews. Source: Steam review API.")
    fig.text(0.065, 0.01, note, fontsize=7.5, color=INK2)
    fig.subplots_adjust(left=0.065, right=0.78, top=0.9, bottom=0.12)
    fig.savefig(OUT / spec["out"], facecolor=SURFACE)
    plt.close(fig)
    print(spec["out"], chosen)


for spec in FIGURES:
    draw(spec)
