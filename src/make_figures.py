"""Figures for the proposal slides.

Run from the project folder:  .venv/bin/python src/make_figures.py
Reads  data/helldivers2_weekly.csv  (from collect_steam.py weekly)
Writes outputs/fig_weekly_reviews.png (300 dpi)
"""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BLUE, ORANGE = "#2a78d6", "#eb6834"          # validated pair (dataviz palette check)
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e6e5e1"
EVENTS = {"2026-08-12": "Major update 7.0.0", "2026-10-20": "Anti-cheat change\nand update 7.2.0"}

w = pd.read_csv("data/helldivers2_weekly.csv", parse_dates=["week_start", "week_end"])
w["positive"] = w["reviews"] - w["negative"]
x = range(len(w))

plt.rcParams.update({"font.family": "Arial", "font.size": 10})
fig, ax = plt.subplots(figsize=(10, 4.6), dpi=300)
fig.patch.set_facecolor(SURFACE); ax.set_facecolor(SURFACE)
ax.bar(x, w["negative"], width=0.72, color=ORANGE, label="Negative reviews", edgecolor=SURFACE, linewidth=1)
ax.bar(x, w["positive"], width=0.72, bottom=w["negative"], color=BLUE, label="Positive reviews",
       edgecolor=SURFACE, linewidth=1)

# mark the two update events at the week that contains them
idx = {}
for d, label in EVENTS.items():
    i = int(((w["week_start"] <= pd.Timestamp(d)) & (w["week_end"] > pd.Timestamp(d))).idxmax())
    idx[d] = i
    ax.axvline(i - 0.5, ymax=0.86, color=INK2, linewidth=0.8)
    ax.text(i - 0.6, w["reviews"].max() * 0.98, label, va="top", ha="right", fontsize=8.5, color=INK2)

# selective direct labels: negative share in the week before and the week of the anti-cheat change
j = idx["2026-10-20"]
for k, ha, dx in ((j - 1, "right", 0.36), (j, "left", -0.36)):
    ax.text(k + dx, w.loc[k, "reviews"] + w["reviews"].max() * 0.015, f"{w.loc[k, 'negative_share']:.0%} negative",
            ha=ha, va="bottom", fontsize=8.5, color=INK)
ax.set_ylim(0, w["reviews"].max() * 1.08)

ax.set_xticks(list(x)[::2])
ax.set_xticklabels([d.strftime("%d %b") for d in w["week_start"]][::2], fontsize=8.5, color=INK2)
ax.set_xlim(-0.6, len(w) - 0.4)
ax.set_ylabel("Reviews per week", color=INK2)
ax.tick_params(colors=INK2, length=0)
ax.yaxis.grid(True, color=GRID, linewidth=0.6); ax.set_axisbelow(True)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(GRID)
ax.set_title("Helldivers 2: Steam reviews per week, by week start (UTC), May to November 2026",
             loc="left", fontsize=11, color=INK)
ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 0.88), fontsize=9)
fig.text(0.01, 0.01, "Source: Steam GetAppReviews API, all languages and purchase types, collected 16 Nov 2026.",
         fontsize=7.5, color=INK2)
fig.tight_layout(rect=(0, 0.03, 1, 1))
Path("outputs").mkdir(exist_ok=True)
fig.savefig("outputs/fig_weekly_reviews.png", dpi=300, facecolor=SURFACE)
print("saved outputs/fig_weekly_reviews.png")
