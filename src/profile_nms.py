"""First profile of the No Man's Sky review windows (one window per update, NEXT is the focus).

Run from the project folder after collect_steam.py:
  .venv/bin/python -I src/profile_nms.py
Reads  data/nms_updates.csv, data/raw/nms_reviews_<update>.jsonl.gz
Writes outputs/nms_profile.json
"""
import json, re
from pathlib import Path
import pandas as pd

UPDATES = pd.read_csv("data/nms_updates.csv")
# Preliminary English keyword checks only; the real topic labels come later.
KEYWORDS = {
    "multiplayer": re.compile(r"multi[\s-]?player|co-?op|friends", re.I),
    "crash_performance": re.compile(r"crash|fps|stutter|lag|performance|freez", re.I),
}
DAY = 86400


def share(mask, base):
    return round(float(mask.sum()) / len(base), 4) if len(base) else None


def neg_share(d):
    return round(float(d["negative"].mean()), 4) if len(d) else None


def profile(u):
    raw = Path(f"data/raw/nms_reviews_{u.update.lower().replace(' ', '_')}.jsonl.gz")
    df = pd.read_json(raw, lines=True, compression="gzip", convert_dates=False, keep_default_dates=False)
    df["created"] = pd.to_datetime(df["timestamp_created"], unit="s", utc=True)
    df["negative"] = ~df["voted_up"].astype(bool)
    df["after"] = df["created"] >= pd.Timestamp(u.date, tz="UTC")
    df["playtime_h"] = df["author"].apply(lambda a: (a or {}).get("playtime_at_review") or 0) / 60
    df["chars"] = df["review"].fillna("").str.len()
    # Steam returns each review as it is today. An edit can flip a review from negative to positive.
    df["edited"] = df["timestamp_updated"] > df["timestamp_created"] + DAY
    df["edited_after_window"] = df["timestamp_updated"] >= pd.Timestamp(u.window_end, tz="UTC").timestamp()

    before, after = df[~df.after], df[df.after]
    weeks_before = (pd.Timestamp(u.date) - pd.Timestamp(u.window_start)).days / 7
    weeks_after = (pd.Timestamp(u.window_end) - pd.Timestamp(u.date)).days / 7
    votes = df["votes_up"].sort_values(ascending=False)
    top1 = max(1, int(len(votes) * 0.01))
    langs = df["language"].value_counts()
    out = {
        "update": u.update, "date": u.date, "window": [u.window_start, u.window_end],
        "reviews": int(len(df)), "languages": int(langs.size),
        "top_languages": {k: int(v) for k, v in langs.head(5).items()},
        "reviews_before": int(len(before)), "reviews_after": int(len(after)),
        "reviews_per_week_before": round(len(before) / weeks_before), "reviews_per_week_after": round(len(after) / weeks_after),
        "negative_share_before": neg_share(before), "negative_share_after": neg_share(after),
        "negative_share_first_week_after": neg_share(after[after.created < pd.Timestamp(u.date, tz="UTC") + pd.Timedelta(days=7)]),
        "share_with_helpful_vote": share(df["votes_up"] > 0, df),
        "top1pct_reviews_share_of_helpful_votes": round(float(votes.iloc[:top1].sum() / votes.sum()), 4) if votes.sum() else None,
        "median_chars": int(df["chars"].median()), "share_under_20_chars": share(df["chars"] < 20, df),
        "median_playtime_at_review_h": round(float(df["playtime_h"].median()), 1),
        "share_edited_later": share(df["edited"], df),
        "share_edited_after_window": share(df["edited_after_window"], df),
        "negative_share_unedited_before": neg_share(before[~before.edited]),
        "negative_share_unedited_after": neg_share(after[~after.edited]),
    }
    eng = df[df["language"] == "english"]
    for name, rx in KEYWORDS.items():
        hit = eng["review"].fillna("").str.contains(rx)
        for side, part in (("before", ~eng.after), ("after", eng.after)):
            for tone, sel in (("negative", eng.negative), ("positive", ~eng.negative)):
                base = eng[part & sel]
                out[f"kw_{name}_{tone}_english_{side}"] = share(hit[part & sel], base)
    if u.focus:  # daily counts around the release, to check the release date
        d = df[(df.created >= pd.Timestamp(u.date, tz="UTC") - pd.Timedelta(days=7))
               & (df.created < pd.Timestamp(u.date, tz="UTC") + pd.Timedelta(days=8))]
        g = d.groupby(d.created.dt.date)["negative"].agg(["size", "mean"])
        out["daily_around_release"] = [{"day": str(k), "reviews": int(r["size"]), "negative_share": round(float(r["mean"]), 4)}
                                       for k, r in g.iterrows()]
    return out


def raw_path(u):
    return Path(f"data/raw/nms_reviews_{u.update.lower().replace(' ', '_')}_meta.json")


# The meta file is written last, so a window without one is still being pulled.
result = [profile(u) for u in UPDATES.itertuples() if raw_path(u).exists()]
Path("outputs").mkdir(exist_ok=True)
Path("outputs/nms_profile.json").write_text(json.dumps(result, indent=1))
print(json.dumps(result, indent=1))
