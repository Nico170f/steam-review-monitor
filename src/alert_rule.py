"""Alert rule: for each week, the complaint topics worth flagging to the community manager, ranked.

    from alert_rule import alerts
    flagged = alerts(pd.read_csv("outputs/hd2_weekly_topics.csv"))

    .venv/bin/python src/alert_rule.py              No Man's Sky, writes outputs/nms_alerts.csv
    .venv/bin/python src/alert_rule.py --game hd2   Helldivers 2, writes outputs/hd2_alerts.csv

Input: Nicolai's weekly series (outputs/<game>_weekly_topics.csv from weekly_topics.py), one row
per window, week, topic and weighting. The rule runs separately for every window, topic and
weighting (none, votes, playtime), and each week only looks at that week and earlier weeks in the
same window. Partial weeks, bins with fewer than 7 days of reviews at the edge of a window (from
outputs/<game>_weekly_baseline.csv), are left out: a 2-day bin's share is too noisy to flag or to
compare with, and counting it as a full week of history would skew the mean.

What counts as a flag. A topic is flagged in a week when all three hold:
  1. its complaint share is at least RATIO (2) times its mean over the previous HISTORY (4) full
     weeks, with at least MIN_HISTORY (2) earlier full weeks to compare with,
  2. the share rose by at least MIN_RISE (2 percentage points of labelled reviews) above that mean,
     so a jump from 0.1% to 0.3% is not flagged,
  3. at least MIN_COUNT (10) negative reviews in that week carry the topic.
complaint_share counts negative reviews with the topic per labelled review, so it rises when a
complaint grows and when negative reviews grow overall. When a whole update goes badly, almost
every topic passes, so each flag also checks whether the topic stands out: its share of the negative
reviews (what the complaints are about) is at least STAND_OUT (1.5) times its mean over the same
earlier weeks, meaning it grew faster than the negativity around it.

How flags are ranked. score = the rise in complaint share (0 to 1), plus 1 if the topic stands
out. Topics that stand out therefore always rank above those that only rode the overall mood, and
within each group the bigger rise comes first. rank 1 is the top alert of the week, the complaint a
community manager should pass on first.

The thresholds were set from what a community manager would want flagged (a clear doubling, a
rise big enough to matter, enough reviews to trust), not tuned on which updates the rule catches.
"""
import argparse
from pathlib import Path

import pandas as pd

OUT = Path("outputs")
HISTORY, MIN_HISTORY = 4, 2    # earlier weeks to compare with
RATIO = 2.0                    # complaint share at least twice the history mean
MIN_RISE = 0.02                # and at least 2 percentage points above it
MIN_COUNT = 10                 # negative reviews with the topic in the week
STAND_OUT = 1.5                # share of negative reviews at least 1.5x its history mean
COLUMNS = ["window", "week_start", "weighting", "topic", "score", "rank"]
FULL_WEEK = 7                  # days with reviews in a bin; fewer is a partial week, left out


def history_mean(s):
    """Mean of the previous HISTORY weeks (never the current or later ones), or NaN with fewer than MIN_HISTORY."""
    return s.shift(1).rolling(HISTORY, min_periods=MIN_HISTORY).mean()


def days_per_week(baseline=None):
    """Days with reviews per (window, week), from the weekly baseline files."""
    if baseline is None:
        baseline = pd.concat([pd.read_csv(p) for p in sorted(OUT.glob("*_weekly_baseline.csv"))])
    return baseline[["window", "week", "days"]]


def flags(weekly, baseline=None):
    """Every flagged topic per week and weighting, with the numbers behind the flag."""
    w = weekly.merge(days_per_week(baseline), on=["window", "week"], how="left", validate="many_to_one")
    if w["days"].isna().any():
        missing = w.loc[w["days"].isna(), ["window", "week"]].drop_duplicates().values.tolist()
        raise SystemExit(f"no day count in the weekly baseline for {missing[:5]}; run weekly_topics.py first")
    w = w[w["days"] >= FULL_WEEK].sort_values(["window", "topic", "weighting", "week"])
    g = w.groupby(["window", "topic", "weighting"], sort=False)
    w["history_share"] = g["complaint_share"].transform(history_mean)
    w["history_share_of_negative"] = g["share_of_negative"].transform(history_mean)
    w["ratio"] = w["complaint_share"] / w["history_share"]
    w["rise"] = w["complaint_share"] - w["history_share"]
    w["stands_out"] = w["share_of_negative"] >= STAND_OUT * w["history_share_of_negative"]
    hit = w[(w["ratio"] >= RATIO) & (w["rise"] >= MIN_RISE) & (w["negative_with_topic"] >= MIN_COUNT)].copy()
    hit["score"] = hit["rise"] + hit["stands_out"].astype(float)
    hit = hit.sort_values(["window", "weighting", "week", "score"], ascending=[True, True, True, False])
    hit["rank"] = hit.groupby(["window", "weighting", "week"]).cumcount() + 1
    cols = ["window", "week", "week_start", "weighting", "rank", "topic", "score", "stands_out", "negative_with_topic",
            "complaint_share", "history_share", "ratio", "rise", "share_of_negative", "history_share_of_negative"]
    return hit[cols].round(4).reset_index(drop=True)


def alerts(weekly, baseline=None):
    """One row per flagged topic per week and weighting: window, week_start, weighting, topic, score, rank.

    baseline: the weekly baseline table(s) with the days per week. Left out, it is read from
    outputs/*_weekly_baseline.csv.
    """
    return flags(weekly, baseline)[COLUMNS]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", choices=["hd2", "nms"], default="nms",
                    help="nms = No Man's Sky (default), hd2 = Helldivers 2")
    key = ap.parse_args().game
    a = flags(pd.read_csv(OUT / f"{key}_weekly_topics.csv"))
    a.to_csv(OUT / f"{key}_alerts.csv", index=False)

    v = a[a["weighting"] == "votes"]
    print(f"{len(a)} alerts over all weightings, {len(v)} with vote weighting:")
    for (window, week), x in v.groupby(["window", "week"], sort=False):
        tops = ", ".join(f"{r.topic}{'*' if r.stands_out else ''} +{r.rise * 100:.1f}pp" for r in x.itertuples())
        print(f"  {window:12s} week {week:>3}  {tops}")
    print("* = stands out: grew faster than the negative reviews overall")


if __name__ == "__main__":
    main()
