"""Keyword topic labels for every review of one game.

    .venv/bin/python src/label_reviews.py              No Man's Sky, the five update windows
    .venv/bin/python src/label_reviews.py --game hd2   Helldivers 2, the 120-day window

Reads  No Man's Sky: data/nms_updates.csv, data/raw/nms_reviews_<update>.jsonl.gz
       Helldivers 2: data/helldivers2_updates.csv, data/raw/helldivers2_reviews_120d.jsonl.gz
Writes outputs/<game>_topic_labels.csv.gz   one row per review: id, window, date written and date
                                            last edited (the text we have is from that day), language, verdict,
                                            helpful votes, playtime, then one True/False column per topic
       outputs/<game>_topic_counts.csv      per window: labelled reviews and the share flagged with each
                                            topic, in negative and in positive reviews, counting each
                                            review once (weighting = reviews) and by vote weight (votes)

Vote weight: 1 + log(1 + helpful votes). A review nobody marked helpful counts 1, one with 10
helpful votes about 3.4, one with 1,000 about 7.9. Reviews other players found helpful count more,
but one viral review cannot swamp a week.

For No Man's Sky the window is the update window the review was pulled for. Helldivers 2 has one
window, so there it is the latest major update out when the review was written ("before 7.0.0",
"7.0.0", "7.1.0" or "7.2.0", which brought the anti-cheat change).

Topics and their patterns are in topics.py and topics_hd2.py. Only English and Simplified Chinese
reviews are labelled (labelled = True); other languages get False in every topic column.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import topics
import topics_hd2

OUT = Path("outputs")


def load_nms():
    updates = pd.read_csv("data/nms_updates.csv")["update"].tolist()
    frames = []
    for u in updates:
        d = pd.read_json(f"data/raw/nms_reviews_{u.lower().replace(' ', '_')}.jsonl.gz", lines=True,
                         compression="gzip", dtype=False)
        d["window"] = u
        frames.append(d)
    return pd.concat(frames, ignore_index=True), updates


def load_hd2():
    d = pd.read_json("data/raw/helldivers2_reviews_120d.jsonl.gz", lines=True, compression="gzip", dtype=False)
    majors = pd.read_csv("data/helldivers2_updates.csv").query("kind == 'major'").sort_values("date")
    created = pd.to_datetime(d["timestamp_created"], unit="s", utc=True)
    d["window"] = f"before {majors['version'].iloc[0]}"
    for _, m in majors.iterrows():
        d.loc[created >= pd.Timestamp(m["date"], tz="UTC"), "window"] = m["version"]
    return d, [f"before {majors['version'].iloc[0]}", *majors["version"]]


def vote_weight(votes_up):
    """1 + log(1 + helpful votes), so 0 votes -> 1, 10 -> 3.4, 1,000 -> 7.9."""
    return 1 + np.log1p(pd.Series(votes_up).fillna(0).clip(lower=0))


GAMES = {"nms": (load_nms, topics), "hd2": (load_hd2, topics_hd2)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", choices=sorted(GAMES), default="nms",
                    help="nms = No Man's Sky (default), hd2 = Helldivers 2")
    key = ap.parse_args().game
    load, codebook = GAMES[key]
    topic_cols = [f"topic_{n}" for n in codebook.NAMES]

    df, windows = load()
    df = codebook.label(df)
    df["created"] = pd.to_datetime(df["timestamp_created"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    df["updated"] = pd.to_datetime(df["timestamp_updated"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    df["playtime_h"] = (df["author"].map(lambda a: (a or {}).get("playtime_at_review") or 0) / 60).round(1)
    df["vote_weight"] = vote_weight(df["votes_up"]).round(3)
    cols = ["recommendationid", "window", "created", "updated", "language", "voted_up", "votes_up", "vote_weight",
            "weighted_vote_score", "playtime_h", "labelled", *topic_cols, "update_mention", "n_topics"]
    OUT.mkdir(exist_ok=True)
    df[cols].to_csv(OUT / f"{key}_topic_labels.csv.gz", index=False)

    lab = df[df["labelled"]]
    rows = []
    for (window, voted_up), g in lab.groupby(["window", "voted_up"], sort=False):
        for weighting, w in [("reviews", pd.Series(1.0, index=g.index)), ("votes", g["vote_weight"])]:
            row = {"window": window, "verdict": "positive" if voted_up else "negative", "weighting": weighting,
                   "reviews": len(g), "any_topic": round((w * g["n_topics"].gt(0)).sum() / w.sum(), 4)}
            row.update({n: round((w * g[f"topic_{n}"]).sum() / w.sum(), 4) for n in codebook.NAMES})
            rows.append(row)
    order = {w: i for i, w in enumerate(windows)}
    counts = pd.DataFrame(rows).sort_values(["window", "verdict", "weighting"],
                                            key=lambda s: s.map(order) if s.name == "window" else s)
    counts.to_csv(OUT / f"{key}_topic_counts.csv", index=False)
    print(f"{len(df)} reviews, {len(lab)} labelled, {lab['n_topics'].gt(0).sum()} with at least one topic")


if __name__ == "__main__":
    main()
