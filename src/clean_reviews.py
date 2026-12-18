"""Cleaning step: clean review text and report data quality for one game.

    .venv/bin/python src/clean_reviews.py              No Man's Sky, the five update windows
    .venv/bin/python src/clean_reviews.py --game hd2   Helldivers 2, the 120-day window

Reads  data/raw/nms_reviews_<update>.jsonl.gz or data/raw/helldivers2_reviews_120d.jsonl.gz
Writes outputs/<game>_data_quality.json

clean_text() is the cleaning other scripts can import (for example before embeddings): it removes
Steam's formatting tags ([b], [h1], [list], [url=...] and so on) and extra whitespace, and keeps the
words inside the tags. The report counts the problems we know about, so the weekly series and the
report can say how much of the data each one touches. It also checks whether cleaning the text
first would change any keyword topic label.
"""
import argparse, json, re
from pathlib import Path

import pandas as pd

import topics
import topics_hd2

# Steam's formatting tags (help page "Formatting Help" on steamcommunity.com). Words inside stay.
MARKUP = re.compile(r"\[/?(?:h[1-6]|b|u|i|strike|spoiler|noparse|hr|url(?:=[^\]]*)?|list|olist|\*"
                    r"|quote(?:=[^\]]*)?|code|table(?:=[^\]]*)?|tr|th|td|img)\]", re.I)
SHORT = 20  # characters; shorter reviews rarely name a topic ("good", "10/10", "no")
DAY = 86400


def clean_text(text):
    return re.sub(r"\s+", " ", MARKUP.sub(" ", text or "")).strip()


def load_raw(game):
    if game == "hd2":
        d = pd.read_json("data/raw/helldivers2_reviews_120d.jsonl.gz", lines=True, compression="gzip", dtype=False)
        d["window"] = "120 days"
        return d
    frames = []
    for u in pd.read_csv("data/nms_updates.csv")["update"]:
        f = pd.read_json(f"data/raw/nms_reviews_{u.lower().replace(' ', '_')}.jsonl.gz", lines=True,
                         compression="gzip", dtype=False)
        frames.append(f.assign(window=u))
    return pd.concat(frames, ignore_index=True)


def flags(df):
    """One True/False column per known data problem."""
    text = df["review"].fillna("")
    cleaned = text.map(clean_text)
    playtime = df["author"].map(lambda a: (a or {}).get("playtime_at_review") or 0)
    return pd.DataFrame({
        "duplicate_id": df["recommendationid"].duplicated(keep="first"),
        "empty": cleaned.eq(""),
        "short": cleaned.str.len().lt(SHORT),
        "has_markup": text.str.contains(MARKUP),
        "edited_later": df["timestamp_updated"] > df["timestamp_created"] + DAY,
        "no_playtime": playtime.eq(0),
        "free_copy": df["received_for_free"].astype(bool),
        "refunded": df.get("refunded", pd.Series(False, index=df.index)).fillna(False).astype(bool),
        "outside_keyword_languages": ~df["language"].isin(topics.LANGS),
    }, index=df.index)


def label_changes(df, codebook):
    """How many reviews get a different keyword topic set when the text is cleaned first."""
    cols = [f"topic_{n}" for n in codebook.NAMES]
    raw = codebook.label(df[["review", "language"]])
    clean = codebook.label(df[["review", "language"]].assign(review=df["review"].map(clean_text)))
    changed = (raw[cols] != clean[cols]).any(axis=1)
    return int(changed.sum()), int((raw[cols].values & ~clean[cols].values).sum()), \
        int((~raw[cols].values & clean[cols].values).sum())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", choices=["nms", "hd2"], default="nms")
    game = ap.parse_args().game
    codebook = topics_hd2 if game == "hd2" else topics

    df = load_raw(game)
    f = flags(df)
    neg = ~df["voted_up"].astype(bool)
    changed, lost, gained = label_changes(df, codebook)
    report = {
        "game": game, "reviews": int(len(df)),
        "windows": {w: int(n) for w, n in df["window"].value_counts(sort=False).items()},
        "problems": {k: {"reviews": int(v.sum()), "share": round(float(v.mean()), 4),
                         "share_of_negative": round(float(v[neg].mean()), 4)} for k, v in f.items()},
        "short_threshold_chars": SHORT,
        "keyword_labels_if_text_cleaned_first": {
            "reviews_with_a_different_topic_set": changed,
            "topic_flags_lost": lost, "topic_flags_gained": gained,
        },
        "median_chars_after_cleaning": int(df["review"].fillna("").map(clean_text).str.len().median()),
    }
    Path("outputs").mkdir(exist_ok=True)
    Path(f"outputs/{game}_data_quality.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
