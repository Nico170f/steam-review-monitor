"""Complaint monitor, version 2: a daily detector, a report for every Steam post, and alert cards.

    .venv/bin/python src/monitor.py --game hd2   Helldivers 2
    .venv/bin/python src/monitor.py              No Man's Sky (each update window on its own)

Why a second version. The Helldivers 2 backtest (backtest.py) found that the weekly rule in alert_rule.py
reacted to 1 of 9 Helldivers 2 updates, and named the causes: a ratio test goes blind after one big
wave (a 2x rise cannot be reached from a high base), weekly bins merge events days apart, only rises
count so a fix that worked looks like a miss, reviews dated by creation leak text from later edits,
and players often react to posts other than patch notes. This version changes the design to address
those causes. It was designed after seeing the backtest, so any score it gets on the same nine
updates is post hoc. alert_rule.py is kept unchanged so the backtest stays reproducible.

Input: outputs/<game>_topic_labels.csv.gz (label_reviews.py), the raw reviews for example quotes,
the Steam posts (data/<game>_news.csv) and the keyword precision per topic
(outputs/<game>_label_eval_topics.csv, from evaluate_labels.py).

Reviews are dated by their last edit, which is when the text we label was written; a review last
edited after its window ends is left out, since its text is from later. Shares count
labelled reviews (English and Simplified Chinese): share = negative reviews with the topic / labelled
reviews, as complaint_share in weekly_topics.py.

1. Daily detector. For every day d, the last WINDOW (7) days up to d are compared with the HISTORY
   (28) days before them, per topic. Two-proportion z-test on the shares:
     rising   z >= Z (3), share up by at least MIN_CHANGE (2 points), at least MIN_COUNT (10)
              negative reviews with the topic in the window
     falling  z <= -Z, share down by at least MIN_CHANGE, at least MIN_COUNT in the history
   There is no ratio test, so a topic that is already high can still alert when it rises further.
   Days in a row that pass form one episode; the episode's peak is the day with the largest |z|.
   A falling episode is how the monitor shows that a fix worked.
2. Update reports. For every Steam post in the data window, the AFTER (7) days from the post's day
   are compared with the BEFORE (14) days before it, per topic, with the same test. Every topic gets
   a row, so the report says what moved after a post even when nothing crosses the alert bar. A post
   near the end of the data is reported on the days there are (at least MIN_AFTER, 3). Other posts
   from OVERLAP (3) days before a post to the end of its after window are noted, since the reviews
   in the window may answer them instead.
3. Alert cards. Every episode gets a card: share before and at the peak, the reviews behind it, the
   split by language, Steam posts in the days before it started (likely triggers), the keyword
   precision for the topic (how far to trust the count), and the most helpful example reviews.

Writes outputs/<game>_monitor_episodes.csv   one row per rising or falling episode, with card data
       outputs/<game>_monitor_updates.csv    one row per Steam post and topic
       outputs/<game>_monitor_cards.md       the cards and update reports as readable text
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import topics
import topics_hd2

OUT = Path("outputs")
WINDOW, HISTORY = 7, 28        # days in the window and in the history before it
MIN_HISTORY_DAYS = 14          # days with reviews needed in the history
Z = 3.0                        # two-proportion z-test threshold
MIN_CHANGE = 0.02              # at least 2 percentage points of labelled reviews
MIN_COUNT = 10                 # negative reviews with the topic
BEFORE, AFTER = 14, 7          # update reports: days before a post, days from the post on
MIN_AFTER = 3                  # a post near the end of the data is reported on fewer days, at least these
OVERLAP = 3                    # posts up to this many days before, or inside the after window, share reviews
TRIGGER_DAYS = 3               # Steam posts up to this many days before an episode starts
EXAMPLES = 3                   # example reviews per card
GAMES = {
    "hd2": {"codebook": topics_hd2, "raw": ["data/raw/helldivers2_reviews_120d.jsonl.gz"],
            "news": "data/helldivers2_news.csv"},
    "nms": {"codebook": topics, "raw": sorted(str(p) for p in Path("data/raw").glob("nms_reviews_*.jsonl.gz")),
            "news": "data/nms_news.csv"},
}


def windows(key, labels):
    """Each review's window and the window's first and last day (end exclusive), as in weekly_topics.py."""
    if key == "hd2":
        return labels.assign(window="120 days"), {"120 days": ("2026-07-19", "2026-11-17")}
    u = pd.read_csv("data/nms_updates.csv")
    return labels, {r.update: (r.window_start, r.window_end) for r in u.itertuples()}


def in_window(lab, spans):
    """Keep reviews whose last edit falls inside their window."""
    start = lab["window"].map(lambda w: spans[w][0])
    end = lab["window"].map(lambda w: spans[w][1])
    return lab[(lab["updated"] >= start) & (lab["updated"] < end)]


def ztest(x1, n1, x0, n0):
    """Two-proportion z statistic for x1/n1 against x0/n0 (0 when undefined)."""
    p = (x1 + x0) / np.maximum(n1 + n0, 1)
    se = np.sqrt(p * (1 - p) * (1 / np.maximum(n1, 1) + 1 / np.maximum(n0, 1)))
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (x1 / np.maximum(n1, 1) - x0 / np.maximum(n0, 1)) / se
    return np.where(se > 0, z, 0.0)


def daily_counts(lab, names):
    """Per window and day: labelled reviews and negative reviews with each topic (all days filled in)."""
    lab = lab.assign(day=pd.to_datetime(lab["updated"]), neg=~lab["voted_up"].astype(bool))
    frames = []
    for window, g in lab.groupby("window", sort=False):
        days = pd.date_range(g["day"].min(), g["day"].max(), freq="D")
        c = pd.DataFrame({"labelled": g.groupby("day").size()}).reindex(days, fill_value=0)
        for n in names:
            c[n] = g[g["neg"] & g[f"topic_{n}"]].groupby("day").size().reindex(days, fill_value=0)
        frames.append(c.rename_axis("day").reset_index().assign(window=window))
    return pd.concat(frames, ignore_index=True)


def detect(counts, names):
    """Rising and falling episodes from the daily counts."""
    rows = []
    for window, c in counts.groupby("window", sort=False):
        c = c.reset_index(drop=True)
        n1 = c["labelled"].rolling(WINDOW, min_periods=WINDOW).sum()
        # The history may be shorter than HISTORY at the start of a window; MIN_HISTORY_DAYS decides.
        n0 = c["labelled"].shift(WINDOW).rolling(HISTORY, min_periods=1).sum()
        days0 = (c["labelled"] > 0).astype(int).shift(WINDOW).rolling(HISTORY, min_periods=1).sum()
        ok = (days0 >= MIN_HISTORY_DAYS).to_numpy()
        for n in names:
            x1 = c[n].rolling(WINDOW, min_periods=WINDOW).sum()
            x0 = c[n].shift(WINDOW).rolling(HISTORY, min_periods=1).sum()
            s1, s0 = x1 / n1.clip(lower=1), x0 / n0.clip(lower=1)
            z = pd.Series(ztest(x1.fillna(0), n1.fillna(0), x0.fillna(0), n0.fillna(0)))
            change = s1 - s0
            state = np.where(ok & (z >= Z) & (change >= MIN_CHANGE) & (x1 >= MIN_COUNT), "rising",
                     np.where(ok & (z <= -Z) & (change <= -MIN_CHANGE) & (x0 >= MIN_COUNT), "falling", ""))
            run = (pd.Series(state) != pd.Series(state).shift()).cumsum()
            for _, idx in pd.Series(range(len(c))).groupby(run):
                i = idx.to_numpy()
                if state[i[0]] == "":
                    continue
                peak = i[np.argmax(np.abs(z.to_numpy()[i]))]
                rows.append({"window": window, "topic": n, "direction": state[i[0]],
                             "start": c["day"][i[0]].date(), "end": c["day"][i[-1]].date(),
                             "days": len(i), "peak": c["day"][peak].date(),
                             "share_before": round(s0[peak], 4), "share_peak": round(s1[peak], 4),
                             "change": round(change[peak], 4), "z": round(z[peak], 1),
                             "reviews_peak": int(x1[peak]), "reviews_before": int(x0[peak]),
                             "labelled_peak": int(n1[peak])})
    e = pd.DataFrame(rows)
    if e.empty:
        return e
    return e.sort_values(["window", "start", "direction", "change"], ascending=[True, True, False, False]).reset_index(drop=True)


def update_reports(counts, names, posts):
    """Every Steam post against the days around it, per topic."""
    rows = []
    for window, c in counts.groupby("window", sort=False):
        c = c.set_index("day")
        first, last = c.index.min(), c.index.max()
        for _, p in posts.iterrows():
            d = pd.Timestamp(p["date"])
            days_after = min(AFTER, (last - d).days + 1)
            if d - pd.Timedelta(days=BEFORE) < first or days_after < MIN_AFTER:
                continue
            before = c.loc[d - pd.Timedelta(days=BEFORE): d - pd.Timedelta(days=1)]
            after = c.loc[d: d + pd.Timedelta(days=days_after - 1)]
            gap = pd.to_datetime(posts["date"]) - d
            near = posts[(posts["title"] != p["title"]) & (gap >= -pd.Timedelta(days=OVERLAP))
                         & (gap <= pd.Timedelta(days=days_after - 1))]
            n1, n0 = after["labelled"].sum(), before["labelled"].sum()
            for n in names:
                x1, x0 = after[n].sum(), before[n].sum()
                s1, s0 = x1 / max(n1, 1), x0 / max(n0, 1)
                z = float(ztest(np.array(x1), np.array(n1), np.array(x0), np.array(n0)))
                moved = ("rising" if z >= Z and s1 - s0 >= MIN_CHANGE and x1 >= MIN_COUNT else
                         "falling" if z <= -Z and s1 - s0 <= -MIN_CHANGE and x0 >= MIN_COUNT else "")
                rows.append({"window": window, "post_date": p["date"], "post": p["title"],
                             "patch_notes": bool(p["is_patchnotes"]), "days_after": days_after, "topic": n,
                             "share_before": round(s0, 4), "share_after": round(s1, 4), "change": round(s1 - s0, 4),
                             "z": round(z, 1), "reviews_after": int(x1), "labelled_after": int(n1),
                             "moved": moved, "overlaps": "; ".join(near["date"] + " " + near["title"])})
    return pd.DataFrame(rows)


def cards(episodes, lab, posts, precision, texts):
    """Add the card fields to each episode: language split, triggers, precision, example reviews."""
    if episodes.empty:
        return episodes
    lab = lab.assign(day=pd.to_datetime(lab["updated"]), neg=~lab["voted_up"].astype(bool))
    post_days = pd.to_datetime(posts["date"])
    out = []
    for _, e in episodes.iterrows():
        peak = pd.Timestamp(e["peak"])
        in_win = lab[(lab["window"] == e["window"]) & (lab["day"] > peak - pd.Timedelta(days=WINDOW))
                     & (lab["day"] <= peak)]
        hit = in_win[in_win["neg"] & in_win[f"topic_{e['topic']}"]]
        langs = hit["language"].value_counts()
        start = pd.Timestamp(e["start"])
        trig = posts[(post_days >= start - pd.Timedelta(days=TRIGGER_DAYS + WINDOW - 1)) & (post_days <= start)]
        ex = hit.sort_values("votes_up", ascending=False).head(EXAMPLES)
        quotes = [f"[{r.language[:2]}, {int(r.votes_up)} helpful] {short(texts.get(str(r.recommendationid), ''))}"
                  for r in ex.itertuples()]
        p = precision.get(e["topic"])
        out.append({**e.to_dict(),
                    "languages": ", ".join(f"{k} {v}" for k, v in langs.items()),
                    "likely_triggers": "; ".join(trig["date"] + " " + trig["title"]),
                    "keyword_precision": p,
                    "confidence": "" if p is None or pd.isna(p) else "high" if p >= 0.75 else "medium" if p >= 0.6 else "low",
                    "examples": " || ".join(quotes)})
    return pd.DataFrame(out)


def short(text, n=220):
    t = " ".join(str(text).split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " ..."


def write_md(path, game, ep, up):
    lines = [f"# Complaint monitor: {game}", "",
             "Generated by monitor.py. Rising and falling episodes from the daily detector, then the report for every Steam post.", ""]
    for window, w in ep.groupby("window", sort=False) if not ep.empty else []:
        lines += [f"## Alerts: {window}", ""]
        for e in w.itertuples():
            arrow = "up" if e.direction == "rising" else "down"
            lines += [f"### {e.start} to {e.end}: {e.topic} {e.direction}",
                      f"- Share of labelled reviews {e.share_before:.1%} -> {e.share_peak:.1%} ({arrow} {abs(e.change) * 100:.1f} points, z {e.z}) at the peak on {e.peak}",
                      f"- {e.reviews_peak} negative reviews with the topic in the 7 days to the peak ({e.labelled_peak} labelled); languages: {e.languages or 'none'}",
                      f"- Likely triggers: {e.likely_triggers or 'no Steam post in the days before'}",
                      f"- Keyword precision {e.keyword_precision} ({e.confidence or 'not measured'})"]
            if e.direction == "rising" and e.examples:
                lines += ["- Examples:"] + [f"  - {q}" for q in e.examples.split(" || ")]
            lines.append("")
    if not up.empty:
        lines += ["## What moved after each Steam post", "",
                  f"Share of labelled reviews in the {AFTER} days from the post against the {BEFORE} days before it. Only topics that passed the test are listed.", ""]
        for (window, date, post), g in up.groupby(["window", "post_date", "post"], sort=False):
            moved = g[g["moved"] != ""].sort_values("change", ascending=False)
            head = f"### {date} {post}" + (" (patch notes)" if g["patch_notes"].iloc[0] else "")
            lines += [head]
            if g["days_after"].iloc[0] < AFTER:
                lines.append(f"- Only {g['days_after'].iloc[0]} days of reviews after this post so far.")
            if g["overlaps"].iloc[0]:
                lines.append(f"- Shares reviews with: {g['overlaps'].iloc[0]}")
            if moved.empty:
                lines.append("- No topic moved significantly.")
            for r in moved.itertuples():
                lines.append(f"- {r.topic}: {r.share_before:.1%} -> {r.share_after:.1%} ({r.change * 100:+.1f} points, z {r.z}, {r.reviews_after} reviews)")
            lines.append("")
    path.write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", choices=sorted(GAMES), default="nms", help="nms = No Man's Sky (default), hd2 = Helldivers 2")
    key = ap.parse_args().game
    g = GAMES[key]
    names = g["codebook"].NAMES

    labels = pd.read_csv(OUT / f"{key}_topic_labels.csv.gz", dtype={"recommendationid": str})
    labels, spans = windows(key, labels)
    lab = in_window(labels[labels["labelled"]], spans)
    posts = pd.read_csv(g["news"])
    prec_path = OUT / f"{key}_label_eval_topics.csv"
    precision = pd.read_csv(prec_path).set_index("topic")["precision"].to_dict() if prec_path.exists() else {}
    texts = {}
    for f in g["raw"]:
        r = pd.read_json(f, lines=True, compression="gzip", dtype=False)
        texts.update(zip(r["recommendationid"].astype(str), r["review"].fillna("")))

    counts = daily_counts(lab, names)
    episodes = cards(detect(counts, names), lab, posts, precision, texts)
    updates = update_reports(counts, names, posts)
    episodes.to_csv(OUT / f"{key}_monitor_episodes.csv", index=False)
    updates.to_csv(OUT / f"{key}_monitor_updates.csv", index=False)
    write_md(OUT / f"{key}_monitor_cards.md", "Helldivers 2" if key == "hd2" else "No Man's Sky", episodes, updates)

    n_up = updates.groupby(["window", "post_date", "post"])["moved"].apply(lambda s: (s != "").any()).sum() if not updates.empty else 0
    print(f"{len(episodes)} episodes ({(episodes['direction'] == 'rising').sum() if len(episodes) else 0} rising, "
          f"{(episodes['direction'] == 'falling').sum() if len(episodes) else 0} falling); "
          f"{updates[['window', 'post_date', 'post']].drop_duplicates().shape[0] if len(updates) else 0} Steam posts reported, "
          f"{n_up} with a topic that moved")


if __name__ == "__main__":
    main()
