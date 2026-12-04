"""Weekly complaint alerts: which topic should go to the developers first.

    .venv/bin/python alerts.py              No Man's Sky, the five update windows
    .venv/bin/python alerts.py --game hd2   Helldivers 2, the 120-day window

Reads  outputs/<game>_weekly_topics.csv (from weekly_topics.py)
Writes outputs/<game>_alerts.csv   one row per alert: window, week, topic, weighting, the numbers
                                   behind it, and its rank within the week

The rule, per window, topic and weighting. A topic alerts in a week when all three hold:
  1. its complaint share is at least RATIO times its mean over the previous HISTORY weeks
     (at least MIN_HISTORY of them, all inside the same window),
  2. the share rose by at least MIN_RISE (2 percentage points of labelled reviews), so a jump
     from 0.1% to 0.3% does not count,
  3. at least MIN_COUNT negative reviews in that week carry the topic.
complaint_share counts negative reviews with the topic per labelled review, so it rises when a
complaint grows and when negative reviews grow overall. When a whole update goes badly (Helldivers 2
week 0: negative share from 19% to 83%) almost every topic passes, so each alert also says whether
the topic stands out: its share of the negative reviews (what the complaints are about) is at least
STAND_OUT times its history mean, meaning it grew faster than the negativity around it.

Alerts in the same week are ranked by the rise in complaint share (topics that stand out first),
so rank 1 is the complaint that grew most: the one a community manager should pass on first.
"""
import argparse
from pathlib import Path

import pandas as pd

OUT = Path("outputs")
HISTORY, MIN_HISTORY = 4, 2    # weeks of history to compare with
RATIO = 2.0                    # complaint share at least twice the history mean
MIN_RISE = 0.02                # and at least 2 percentage points above it
MIN_COUNT = 10                 # negative reviews with the topic in the week
STAND_OUT = 1.5                # share of negative reviews at least 1.5x its history mean


def history_mean(s):
    """Mean of the previous HISTORY values, or NaN with fewer than MIN_HISTORY of them."""
    return s.shift(1).rolling(HISTORY, min_periods=MIN_HISTORY).mean()


def alerts(weekly):
    w = weekly.sort_values(["window", "topic", "weighting", "week"]).copy()
    g = w.groupby(["window", "topic", "weighting"], sort=False)
    w["history_share"] = g["complaint_share"].transform(history_mean)
    w["history_share_of_negative"] = g["share_of_negative"].transform(history_mean)
    w["ratio"] = w["complaint_share"] / w["history_share"]
    w["rise"] = w["complaint_share"] - w["history_share"]
    w["stands_out"] = w["share_of_negative"] >= STAND_OUT * w["history_share_of_negative"]
    hit = w[(w["ratio"] >= RATIO) & (w["rise"] >= MIN_RISE) & (w["negative_with_topic"] >= MIN_COUNT)].copy()
    hit = hit.sort_values(["window", "weighting", "week", "stands_out", "rise"],
                          ascending=[True, True, True, False, False])
    hit["rank"] = hit.groupby(["window", "weighting", "week"]).cumcount() + 1
    cols = ["window", "week", "week_start", "weighting", "rank", "topic", "stands_out", "negative_with_topic",
            "complaint_share", "history_share", "ratio", "rise", "share_of_negative", "history_share_of_negative"]
    return hit[cols].round(4)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", choices=["hd2", "nms"], default="nms",
                    help="nms = No Man's Sky (default), hd2 = Helldivers 2")
    key = ap.parse_args().game
    a = alerts(pd.read_csv(OUT / f"{key}_weekly_topics.csv"))
    a.to_csv(OUT / f"{key}_alerts.csv", index=False)

    v = a[a["weighting"] == "votes"]
    print(f"{len(a)} alerts over all weightings, {len(v)} with vote weighting:")
    for (window, week), x in v.groupby(["window", "week"], sort=False):
        tops = ", ".join(f"{r.topic}{'*' if r.stands_out else ''} +{r.rise * 100:.1f}pp" for r in x.itertuples())
        print(f"  {window:12s} week {week:>3}  {tops}")
    print("* = stands out: grew faster than the negative reviews overall")


if __name__ == "__main__":
    main()
