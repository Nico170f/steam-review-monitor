"""Keyword topic labels for every review of one game.

    .venv/bin/python label_reviews.py              No Man's Sky, the five update windows
    .venv/bin/python label_reviews.py --game hd2   Helldivers 2, the 120-day window

Reads  No Man's Sky: data/nms_updates.csv, data/raw/nms_reviews_<update>.jsonl.gz
       Helldivers 2: data/helldivers2_updates.csv, data/raw/helldivers2_reviews_120d.jsonl.gz
Writes outputs/<game>_topic_labels.csv.gz   one row per review: id, window, date, language, verdict,
                                            helpful votes, playtime, then one True/False column per topic
       outputs/<game>_topic_counts.csv      per window: labelled reviews and the share flagged with each
                                            topic, in negative and in positive reviews

For No Man's Sky the window is the update window the review was pulled for. Helldivers 2 has one
window, so there it is the latest major update out when the review was written ("before 7.0.0",
"7.0.0", "7.1.0" or "7.2.0", which brought the anti-cheat change).

Topics and their patterns are in topics.py and topics_hd2.py. Only English and Simplified Chinese
reviews are labelled (labelled = True); other languages get False in every topic column.
"""
import argparse
from pathlib import Path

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
    df["playtime_h"] = (df["author"].map(lambda a: (a or {}).get("playtime_at_review") or 0) / 60).round(1)
    cols = ["recommendationid", "window", "created", "language", "voted_up", "votes_up",
            "weighted_vote_score", "playtime_h", "labelled", *topic_cols, "update_mention", "n_topics"]
    OUT.mkdir(exist_ok=True)
    df[cols].to_csv(OUT / f"{key}_topic_labels.csv.gz", index=False)

    lab = df[df["labelled"]]
    rows = []
    for (window, voted_up), g in lab.groupby(["window", "voted_up"], sort=False):
        row = {"window": window, "verdict": "positive" if voted_up else "negative", "reviews": len(g),
               "any_topic": round(g["n_topics"].gt(0).mean(), 4)}
        row.update({n: round(g[f"topic_{n}"].mean(), 4) for n in codebook.NAMES})
        rows.append(row)
    order = {w: i for i, w in enumerate(windows)}
    counts = pd.DataFrame(rows).sort_values(["window", "verdict"], key=lambda s: s.map(order) if s.name == "window" else s)
    counts.to_csv(OUT / f"{key}_topic_counts.csv", index=False)
    print(f"{len(df)} reviews, {len(lab)} labelled, {lab['n_topics'].gt(0).sum()} with at least one topic")


if __name__ == "__main__":
    main()
