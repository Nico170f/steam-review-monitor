"""Draw the 200 reviews we label by hand for one game.

    .venv/bin/python src/make_label_sample.py --game hd2     # Helldivers 2
    .venv/bin/python src/make_label_sample.py --game nms     # No Man's Sky NEXT window (default)

The sample is stratified by period (before/after the game's key update), language
(English/Simplified Chinese/other) and verdict (negative/positive); the quotas are in games.py.
English and Simplified Chinese are the two languages the keyword codebooks cover; "other" shows
what they miss. Negatives and the smaller strata are oversampled so each has enough rows to
measure on, and each row carries a weight (stratum size / rows drawn) so precision and recall
can be reweighted to the full window.

Writes data/labels/<prefix>_label_sample.csv. The seed is fixed, so rerunning gives the same
reviews. It refuses to run once labeling has started (<prefix>_labels.csv exists).
"""
import argparse

import pandas as pd

from games import add_game_arg, game

DOUBLE_LABEL_SHARE = 0.2  # rows a second teammate also labels, for agreement
LABEL_COLUMNS = ["complaint", "topics", "labeler", "notes"]


def load(g):
    d = pd.read_json(g["raw"], lines=True, dtype=False)
    # Unix line breaks only: git would otherwise rewrite \r\n inside review texts on commit.
    d["review"] = d["review"].fillna("").str.replace("\r\n", "\n").str.replace("\r", "\n").str.strip()
    d = d[d["review"] != ""].copy()
    created = pd.to_datetime(d["timestamp_created"], unit="s", utc=True)
    updated = pd.to_datetime(d["timestamp_updated"], unit="s", utc=True)
    d["created_utc"] = created.dt.strftime("%Y-%m-%d")
    d["period"] = (created >= pd.Timestamp(g["update"], tz="UTC")).map({True: "after", False: "before"})
    d["lang_group"] = d["language"].where(d["language"].isin(["english", "schinese"]), "other")
    d["verdict"] = d["voted_up"].astype(bool).map({True: "positive", False: "negative"})
    d["edited_after_window"] = updated >= pd.Timestamp(g["window_end"], tz="UTC")
    d["playtime_at_review_h"] = (d["author"].str["playtime_at_review"] / 60).round(1)
    return d


def draw(d, g):
    parts = []
    for (period, lang, verdict), n in g["quotas"].items():
        pool = d[(d["period"] == period) & (d["lang_group"] == lang) & (d["verdict"] == verdict)]
        if len(pool) < n:
            raise SystemExit(f"stratum {period}/{lang}/{verdict} has {len(pool)} reviews, need {n}")
        part = pool.sample(n=n, random_state=g["seed"]).copy()
        part["stratum"] = f"{period}_{lang}_{verdict}"
        part["stratum_size"] = len(pool)
        part["weight"] = round(len(pool) / n, 3)
        parts.append(part)
    s = pd.concat(parts)
    # Shuffle so the labeler does not see the strata in blocks (and is not
    # primed by knowing a block is all negative).
    s = s.sample(frac=1, random_state=g["seed"]).reset_index(drop=True)
    s.insert(0, "label_id", [f"{g['id_letter']}{i:03d}" for i in range(1, len(s) + 1)])
    s["double_label"] = False
    s.loc[s.sample(frac=DOUBLE_LABEL_SHARE, random_state=g["seed"]).index, "double_label"] = True
    for c in LABEL_COLUMNS:
        s[c] = ""
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_game_arg(ap)
    g = game(ap.parse_args().game)
    if g["labels"].exists():
        raise SystemExit(f"{g['labels']} exists, so labeling has started. Not redrawing the sample.")
    s = draw(load(g), g)
    cols = [
        "label_id", "recommendationid", "stratum", "stratum_size", "weight",
        "period", "created_utc", "language", "verdict", "votes_up", "votes_funny",
        "playtime_at_review_h", "edited_after_window", "double_label",
        "review", *LABEL_COLUMNS,
    ]
    g["sample"].parent.mkdir(parents=True, exist_ok=True)
    s[cols].to_csv(g["sample"], index=False)
    print(f"{g['name']}: wrote {len(s)} reviews to {g['sample']}")
    print(s.groupby("stratum").agg(rows=("label_id", "size"), weight=("weight", "first")).to_string())
    print(f"languages: {s['language'].nunique()}, double-labeled: {int(s['double_label'].sum())}, "
          f"edited after window: {int(s['edited_after_window'].sum())}")


if __name__ == "__main__":
    main()
