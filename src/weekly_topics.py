"""Weekly topic series and the negative-share baseline, the input for the alert rule and the backtest.

    .venv/bin/python src/weekly_topics.py              No Man's Sky, the five update windows
    .venv/bin/python src/weekly_topics.py --game hd2   Helldivers 2, the 120-day window

Reads  outputs/<game>_topic_labels.csv.gz (from label_reviews.py), the update list and news posts
Writes outputs/<game>_weekly_baseline.csv  one row per week: reviews, negative share (the baseline),
                                           labelled reviews, updates and Steam posts in that week
       outputs/<game>_weekly_topics.csv    one row per week, topic and weighting (see below)

Weeks are 7-day bins counted from the key update, so week 0 starts on the update day and week -1 is
the week before it. No Man's Sky: each update window has its own week 0 (Foundation, Atlas Rises,
NEXT, Beyond, Expeditions). Helldivers 2: week 0 starts on 20 Oct 2026 (7.2.0 and the anti-cheat
change). "days" is the number of days in the bin that have reviews, so a bin with days < 7 is a
partial week at the edge of a window.

Topic shares count only negative reviews, because counting topics in positive reviews mostly adds
praise and passing mentions (hand-label finding, 2 Dec). Only English and Simplified Chinese reviews
have keyword topics, so both shares use labelled reviews only:
  complaint_share   = weighted negative reviews with the topic / weighted labelled reviews
                      (moves when a complaint grows, and when negative reviews grow overall)
  share_of_negative = weighted negative reviews with the topic / weighted labelled negative reviews
                      (what the complaints are about, whatever the overall mood)
negative_with_topic is the unweighted count behind each share, so the alert rule can ask for a minimum.

Weightings (team decision 29 Nov: test playtime weighting against none and vote weighting):
  none      every review counts once
  votes     the vote_weight column from label_reviews.py, 1 + ln(1 + helpful votes): reviews other
            players found helpful count more, but the log stops one viral review from taking over
            (the top 1% of Helldivers 2 reviews hold 40.6% of all helpful votes)
  playtime  1 + ln(1 + hours played when the review was written): experienced players count more
Caveat for the backtest: helpful votes are counted on the day we pulled the data, not in the week the
review was written, so vote weighting can see votes from the future (a No Man's Sky review from 2018
has had eight years to collect votes). Playtime at review is fixed when the review is written.
"""
import argparse
import math
from pathlib import Path

import pandas as pd

import topics
import topics_hd2

OUT = Path("outputs")
WEIGHTS = {
    "none": lambda d: pd.Series(1.0, index=d.index),
    "votes": lambda d: d["vote_weight"],  # set in label_reviews.py: 1 + ln(1 + helpful votes)
    "playtime": lambda d: 1 + (1 + d["playtime_h"].clip(lower=0)).map(math.log),
}


def windows(game):
    """(window name, update date, first day, end day exclusive) for each window."""
    if game == "hd2":
        return [("120 days", "2026-10-20", "2026-07-19", "2026-11-17")]
    u = pd.read_csv("data/nms_updates.csv")
    return list(u[["update", "date", "window_start", "window_end"]].itertuples(index=False, name=None))


def posts(game):
    """Steam announcements with their dates, plus the version list for Helldivers 2."""
    news = pd.read_csv("data/helldivers2_news.csv" if game == "hd2" else "data/nms_news.csv")
    news = news.drop_duplicates(["date", "title"])[["date", "title"]]
    if game == "hd2":
        v = pd.read_csv("data/helldivers2_updates.csv")
        news = news[~news["title"].isin(v["title"])]  # the versions are listed on their own
        versions = v.assign(title=v["version"] + " (" + v["kind"] + ")")[["date", "title"]]
        return news, versions
    u = pd.read_csv("data/nms_updates.csv")
    return news, u.rename(columns={"update": "title"})[["date", "title"]]


def in_bin(table, start, end):
    t = table[(table["date"] >= start) & (table["date"] < end)].sort_values("date")
    return "; ".join(t["date"].str[5:] + " " + t["title"])


def series(df, names, wins, news, updates):
    """Weekly baseline and topic rows for labelled reviews (columns as label_reviews.py writes them).

    wins is a list of (window name, update date, first day, end day exclusive). pipeline.py calls this
    for games added by App ID, so every game goes through the same weekly bins and weightings.
    """
    df = df.copy()
    df["day"] = pd.to_datetime(df["created"])
    df["negative"] = ~df["voted_up"].astype(bool)
    for w, f in WEIGHTS.items():
        df[f"w_{w}"] = f(df)

    base_rows, topic_rows = [], []
    for name, update, start, end in wins:
        d = df[(df["window"] == name) & (df["day"] >= start) & (df["day"] < end)].copy()
        anchor = pd.Timestamp(update)
        d["week"] = ((d["day"] - anchor).dt.days // 7).astype(int)
        for week, g in d.groupby("week"):
            ws = anchor + pd.Timedelta(days=7 * week)
            we = ws + pd.Timedelta(days=7)
            lab = g[g["labelled"]]
            neg = lab[lab["negative"]]
            base_rows.append({
                "window": name, "update_date": update, "week": week, "week_start": ws.date().isoformat(),
                "days": g["day"].nunique(), "reviews": len(g), "negative": int(g["negative"].sum()),
                "negative_share": round(g["negative"].mean(), 4),
                "labelled": len(lab), "labelled_negative": len(neg),
                "updates_in_week": in_bin(updates, ws.date().isoformat(), we.date().isoformat()),
                "posts_in_week": in_bin(news, ws.date().isoformat(), we.date().isoformat()),
            })
            for t in names:
                hit = neg[neg[f"topic_{t}"]]
                for w in WEIGHTS:
                    topic_rows.append({
                        "window": name, "week": week, "week_start": ws.date().isoformat(), "topic": t,
                        "weighting": w, "negative_with_topic": len(hit),
                        "complaint_share": round(hit[f"w_{w}"].sum() / lab[f"w_{w}"].sum(), 4) if len(lab) else None,
                        "share_of_negative": round(hit[f"w_{w}"].sum() / neg[f"w_{w}"].sum(), 4) if len(neg) else None,
                    })
    return pd.DataFrame(base_rows), pd.DataFrame(topic_rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", choices=["nms", "hd2"], default="nms")
    game = ap.parse_args().game
    names = (topics_hd2 if game == "hd2" else topics).NAMES

    df = pd.read_csv(OUT / f"{game}_topic_labels.csv.gz")
    if game == "hd2":
        df["window"] = "120 days"  # label_reviews.py splits Helldivers 2 by major version; here it is one window
    news, updates = posts(game)

    base, top = series(df, names, windows(game), news, updates)
    assert base["reviews"].sum() == len(df), "every review should land in exactly one week"
    OUT.mkdir(exist_ok=True)
    base.to_csv(OUT / f"{game}_weekly_baseline.csv", index=False)
    top.to_csv(OUT / f"{game}_weekly_topics.csv", index=False)
    print(f"{len(base)} weeks, {len(top)} topic rows, {base['reviews'].sum()} reviews")


if __name__ == "__main__":
    main()
