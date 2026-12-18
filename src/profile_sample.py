"""First profile of the Steam review sample (numbers for the proposal).

Run from the project folder after collect_steam.py:
  .venv/bin/python src/profile_sample.py
Reads  data/raw/helldivers2_reviews_120d.jsonl.gz, data/helldivers2_weekly.csv, data/helldivers2_news.csv
Writes outputs/sample_profile.json
"""
import json, re
from pathlib import Path
import pandas as pd

RAW = Path("data/raw/helldivers2_reviews_120d.jsonl.gz")
EVENT = pd.Timestamp("2026-10-20", tz="UTC")  # "Changing anti-cheat in HELLDIVERS 2" and update 7.2.0
# Preliminary English keyword check only; the real topic labels come later.
ANTICHEAT = re.compile(r"anti[\s-]?cheat|kernel|rootkit|gameguard|nprotect", re.I)

df = pd.read_json(RAW, lines=True, compression="gzip")
df["created"] = pd.to_datetime(df["timestamp_created"], unit="s", utc=True)
df["negative"] = ~df["voted_up"].astype(bool)
df["after_event"] = df["created"] >= EVENT
df["playtime_h"] = df["author"].apply(lambda a: (a or {}).get("playtime_at_review") or 0) / 60
df["chars"] = df["review"].fillna("").str.len()

eng = df[df["language"] == "english"]
def share(mask, base):
    return round(float(mask.sum()) / len(base), 4) if len(base) else None

langs = df["language"].value_counts()
lang_rows = []
for lang in langs.index[:6]:
    d = df[df["language"] == lang]
    lang_rows.append({"language": lang, "reviews": int(len(d)),
                      "negative_share_before": round(float(d.loc[~d.after_event, "negative"].mean()), 4),
                      "negative_share_after": round(float(d.loc[d.after_event, "negative"].mean()), 4)})

votes = df["votes_up"].sort_values(ascending=False)
top1 = max(1, int(len(votes) * 0.01))
neg_eng_before = eng[eng.negative & ~eng.after_event]
neg_eng_after = eng[eng.negative & eng.after_event]
news = pd.read_csv("data/helldivers2_news.csv", parse_dates=["date"])
win_start = df["created"].min().tz_convert(None).normalize()

profile = {
    "reviews": int(len(df)),
    "first_review_utc": str(df["created"].min()), "last_review_utc": str(df["created"].max()),
    "languages": int(langs.size),
    "top_languages": lang_rows,
    "negative_share_all": round(float(df["negative"].mean()), 4),
    "reviews_before_event": int((~df.after_event).sum()), "reviews_after_event": int(df.after_event.sum()),
    "negative_share_before_event": round(float(df.loc[~df.after_event, "negative"].mean()), 4),
    "negative_share_after_event": round(float(df.loc[df.after_event, "negative"].mean()), 4),
    "share_with_helpful_vote": share(df["votes_up"] > 0, df),
    "top1pct_reviews_share_of_helpful_votes": round(float(votes.iloc[:top1].sum() / votes.sum()), 4),
    "median_chars": int(df["chars"].median()), "share_under_20_chars": share(df["chars"] < 20, df),
    "median_playtime_at_review_h": round(float(df["playtime_h"].median()), 1),
    "anticheat_mention_negative_english_before": share(neg_eng_before["review"].fillna("").str.contains(ANTICHEAT), neg_eng_before),
    "anticheat_mention_negative_english_after": share(neg_eng_after["review"].fillna("").str.contains(ANTICHEAT), neg_eng_after),
    "negative_english_before": int(len(neg_eng_before)), "negative_english_after": int(len(neg_eng_after)),
    "announcements_in_window": int((news["date"] >= win_start).sum()),
    "patchnotes_in_window": int(((news["date"] >= win_start) & news["is_patchnotes"]).sum()),
}
Path("outputs").mkdir(exist_ok=True)
Path("outputs/sample_profile.json").write_text(json.dumps(profile, indent=1))
print(json.dumps(profile, indent=1))
