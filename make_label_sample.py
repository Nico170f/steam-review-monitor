"""Draw the 200 reviews we label by hand from the No Man's Sky NEXT window.

The sample is stratified by period (before/after 24 Jul 2018), language
(English/Simplified Chinese/other) and verdict (negative/positive). Negatives, pre-update reviews
and non-English reviews are oversampled so each has enough rows to measure on.
Each row carries a weight (stratum size / rows drawn) so precision and recall
can be reweighted to the full window.

    .venv/bin/python make_label_sample.py

Writes data/labels/next_label_sample.csv. The seed is fixed, so rerunning gives
the same 200 reviews. Do not rerun after labeling has started: label in a copy
(next_labels.csv), never in the sample file itself.
"""

from pathlib import Path

import pandas as pd

RAW = Path("data/raw/nms_reviews_next.jsonl.gz")
OUT = Path("data/labels/next_label_sample.csv")
UPDATE = pd.Timestamp("2018-07-24", tz="UTC")
WINDOW_END = pd.Timestamp("2018-10-16", tz="UTC")
SEED = 20181024
DOUBLE_LABEL_SHARE = 0.2  # rows a second teammate also labels, for agreement

# (period, language group, verdict) -> rows to draw. Sums to 200.
# English and Simplified Chinese are the two languages topics.py has keyword
# patterns for; "other" is every remaining language, kept to show what the
# keyword labels miss and to test multilingual embeddings later.
QUOTAS = {
    ("after", "english", "negative"): 50,
    ("after", "english", "positive"): 32,
    ("before", "english", "negative"): 33,
    ("before", "english", "positive"): 25,
    ("after", "schinese", "negative"): 16,
    ("after", "schinese", "positive"): 10,
    ("before", "schinese", "negative"): 8,
    ("before", "schinese", "positive"): 6,
    ("after", "other", "negative"): 8,
    ("after", "other", "positive"): 5,
    ("before", "other", "negative"): 4,
    ("before", "other", "positive"): 3,
}

LABEL_COLUMNS = ["complaint", "topics", "labeler", "notes"]


def load() -> pd.DataFrame:
    d = pd.read_json(RAW, lines=True, dtype=False)
    d["review"] = d["review"].fillna("").str.strip()
    d = d[d["review"] != ""].copy()
    created = pd.to_datetime(d["timestamp_created"], unit="s", utc=True)
    updated = pd.to_datetime(d["timestamp_updated"], unit="s", utc=True)
    d["created_utc"] = created.dt.strftime("%Y-%m-%d")
    d["period"] = (created >= UPDATE).map({True: "after", False: "before"})
    d["lang_group"] = d["language"].where(d["language"].isin(["english", "schinese"]), "other")
    d["verdict"] = d["voted_up"].map({True: "positive", False: "negative"})
    d["edited_after_window"] = updated >= WINDOW_END
    d["playtime_at_review_h"] = (d["author"].str["playtime_at_review"] / 60).round(1)
    return d


def draw(d: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for (period, lang, verdict), n in QUOTAS.items():
        pool = d[(d["period"] == period) & (d["lang_group"] == lang) & (d["verdict"] == verdict)]
        if len(pool) < n:
            raise SystemExit(f"stratum {period}/{lang}/{verdict} has {len(pool)} reviews, need {n}")
        part = pool.sample(n=n, random_state=SEED).copy()
        part["stratum"] = f"{period}_{lang}_{verdict}"
        part["stratum_size"] = len(pool)
        part["weight"] = round(len(pool) / n, 3)
        parts.append(part)
    s = pd.concat(parts)
    # Shuffle so the labeler does not see the strata in blocks (and is not
    # primed by knowing a block is all negative).
    s = s.sample(frac=1, random_state=SEED).reset_index(drop=True)
    s.insert(0, "label_id", [f"L{i:03d}" for i in range(1, len(s) + 1)])
    s["double_label"] = False
    s.loc[s.sample(frac=DOUBLE_LABEL_SHARE, random_state=SEED).index, "double_label"] = True
    for c in LABEL_COLUMNS:
        s[c] = ""
    return s


def main() -> None:
    s = draw(load())
    cols = [
        "label_id", "recommendationid", "stratum", "stratum_size", "weight",
        "period", "created_utc", "language", "verdict", "votes_up", "votes_funny",
        "playtime_at_review_h", "edited_after_window", "double_label",
        "review", *LABEL_COLUMNS,
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    s[cols].to_csv(OUT, index=False)
    print(f"wrote {len(s)} reviews to {OUT}")
    print(s.groupby("stratum").agg(rows=("label_id", "size"), weight=("weight", "first")).to_string())
    print(f"languages: {s['language'].nunique()}, double-labeled: {int(s['double_label'].sum())}, "
          f"edited after window: {int(s['edited_after_window'].sum())}")


if __name__ == "__main__":
    main()
