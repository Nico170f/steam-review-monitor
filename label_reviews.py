"""Keyword topic labels for every review in the No Man's Sky update windows.

    .venv/bin/python label_reviews.py

Reads  data/nms_updates.csv, data/raw/nms_reviews_<update>.jsonl.gz
Writes outputs/nms_topic_labels.csv.gz   one row per review: id, window, date, language, verdict,
                                         helpful votes, playtime, then one True/False column per topic
       outputs/nms_topic_counts.csv      per window: labelled reviews and the share flagged with each
                                         topic, in negative and in positive reviews

Topics and their patterns are in topics.py. Only English and Simplified Chinese reviews are
labelled (labelled = True); other languages get False in every topic column.
"""
from pathlib import Path

import pandas as pd

from topics import NAMES, label

UPDATES = pd.read_csv("data/nms_updates.csv")
OUT = Path("outputs")
TOPIC_COLS = [f"topic_{n}" for n in NAMES]


def load(update):
    path = Path(f"data/raw/nms_reviews_{update.lower().replace(' ', '_')}.jsonl.gz")
    df = pd.read_json(path, lines=True, compression="gzip", dtype=False)
    df["window"] = update
    return df


def main():
    df = pd.concat([load(u) for u in UPDATES["update"]], ignore_index=True)
    df = label(df)
    df["created"] = pd.to_datetime(df["timestamp_created"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    df["playtime_h"] = (df["author"].map(lambda a: (a or {}).get("playtime_at_review") or 0) / 60).round(1)
    cols = ["recommendationid", "window", "created", "language", "voted_up", "votes_up",
            "weighted_vote_score", "playtime_h", "labelled", *TOPIC_COLS, "update_mention", "n_topics"]
    OUT.mkdir(exist_ok=True)
    df[cols].to_csv(OUT / "nms_topic_labels.csv.gz", index=False)

    lab = df[df["labelled"]]
    rows = []
    for (window, voted_up), g in lab.groupby(["window", "voted_up"], sort=False):
        row = {"window": window, "verdict": "positive" if voted_up else "negative", "reviews": len(g),
               "any_topic": round(g["n_topics"].gt(0).mean(), 4)}
        row.update({n: round(g[f"topic_{n}"].mean(), 4) for n in NAMES})
        rows.append(row)
    counts = pd.DataFrame(rows).sort_values(["window", "verdict"], key=lambda s: s.map(
        {u: i for i, u in enumerate(UPDATES["update"])}) if s.name == "window" else s)
    counts.to_csv(OUT / "nms_topic_counts.csv", index=False)
    print(f"{len(df)} reviews, {len(lab)} labelled, {lab['n_topics'].gt(0).sum()} with at least one topic")


if __name__ == "__main__":
    main()
