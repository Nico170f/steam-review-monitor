"""Community manager dashboard for the Steam review monitor.

    python3 dashboard.py                 serves http://127.0.0.1:8766
    python3 dashboard.py --port 8800 --open

Each week the community manager decides which complaint topics to escalate to the developers,
which to answer in public and which to keep watching. For one game and update window the page
shows the weekly negative share, the weekly complaint share of the topics, the alerts of the
selected week and the most helpful negative reviews behind each alert.

The dashboard recomputes nothing. Every number comes from the team's outputs:
  outputs/<game>_weekly_baseline.csv      negative share per week (weekly_topics.py)
  outputs/<game>_weekly_topics.csv        complaint share per week, topic and weighting (weekly_topics.py)
  outputs/<game>_alerts.csv               flagged topics per week and weighting, ranked (alert_rule.py)
  outputs/<game>_topic_labels.csv.gz      topic labels per review (label_reviews.py), for the examples
  outputs/<game>_label_eval.json and outputs/<game>_label_eval_topics.csv
                                          keyword labels against the hand labels (evaluate_labels.py)
Update dates come from weekly_topics.posts(), topic names and teams from the codebooks
(topics.py, topics_hd2.py), and review text from data/raw/. At start-up the alerts file is
checked against alert_rule.flags() on the weekly series, so a stale file is reported.

Weeks are the team's 7-day bins counted from the key update, so week 0 starts on the update day.
Partial weeks at the edge of a window (fewer than 7 days with reviews) are left out, as in
alert_rule.py. The page works offline: it fetches nothing from Steam or any CDN. Reviewer Steam
IDs are not in the data, and review IDs are not sent to the page.

Standard library plus pandas.
"""
import argparse
import datetime as dt
import glob
import gzip
import json
import math
import os
import re
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

import alert_rule
import clean_reviews
import topics
import topics_hd2
import weekly_topics

ROOT = Path(__file__).resolve().parent
UI_FILE = ROOT / "dashboard_ui.html"
OUT = Path("outputs")  # relative, like the team scripts; main() changes to the project folder
DAY = clean_reviews.DAY  # edited more than a day after it was written = edited later, as in clean_reviews.py

WEIGHTINGS = [
    {"id": "none", "label": "Each review counts once"},
    {"id": "votes", "label": "Weighted by helpful votes"},
    {"id": "playtime", "label": "Weighted by playtime"},
]
LANGUAGES = {"english": "English", "schinese": "Simplified Chinese"}  # the labelled languages (topics.LANGS)

GAMES = {
    "hd2": {
        "name": "Helldivers 2",
        "appid": 553850,
        "role": "Main case",
        "codebook": topics_hd2,
        "raw": "data/raw/helldivers2_reviews_120d.jsonl.gz",
        "hand_labels_from": "the 120-day window",  # games.py: the sample is drawn from GAMES["hd2"]["raw"]
        "event": {"120 days": "update 7.2.0 and the switch to Easy Anti-Cheat"},
    },
    "nms": {
        "name": "No Man's Sky",
        "appid": 275850,
        "role": "Comparison game",
        "codebook": topics,
        "raw": "data/raw/nms_reviews_*.jsonl.gz",
        "hand_labels_from": "the NEXT window",     # games.py: the sample is drawn from nms_reviews_next
        "event": {},  # filled from data/nms_updates.csv: "<update> update"
    },
}


def records(df):
    """DataFrame rows as dicts with NaN turned into None, so json.dumps writes null."""
    out = []
    for row in df.to_dict(orient="records"):
        out.append({k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in row.items()})
    return out


def num(v):
    """A pandas or numpy scalar as a plain Python number, NaN as None."""
    if v is None or pd.isna(v):
        return None
    return v.item() if hasattr(v, "item") else v


def display_text(text):
    """Review text without Steam's formatting tags (clean_reviews.MARKUP), keeping the line breaks."""
    lines = (re.sub(r"[ \t]+", " ", line).strip() for line in clean_reviews.MARKUP.sub(" ", text or "").splitlines())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def day_after(date, days):
    return (dt.date.fromisoformat(date) + dt.timedelta(days=days)).isoformat()


def load_texts(pattern):
    """Review text and an edited-later flag per review ID, from the raw files."""
    texts = {}
    for path in sorted(glob.glob(pattern)):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                edited = (r.get("timestamp_updated") or 0) > (r.get("timestamp_created") or 0) + DAY
                texts[str(r["recommendationid"])] = (r.get("review") or "", edited)
    return texts


def check_alerts(key, weekly, baseline, alerts):
    """Warn when outputs/<key>_alerts.csv no longer matches alert_rule.flags() on the weekly series."""
    expected = alert_rule.flags(weekly, baseline).reset_index(drop=True)
    try:
        pd.testing.assert_frame_equal(expected, alerts.reset_index(drop=True), check_dtype=False, atol=1e-4)
    except AssertionError:
        print(f"WARNING: outputs/{key}_alerts.csv differs from alert_rule.py on outputs/{key}_weekly_topics.csv. "
              f"Rerun: python3 alert_rule.py --game {key}", file=sys.stderr, flush=True)


def collected_on(key):
    """Date of the latest pull for the game, from data/raw/*_meta.json."""
    pattern = "data/raw/helldivers2_reviews_*_meta.json" if key == "hd2" else "data/raw/nms_reviews_*_meta.json"
    stamps = [json.loads(Path(p).read_text())["collected_at_utc"] for p in glob.glob(pattern)]
    return max(stamps)[:10] if stamps else None


def load_game(key):
    """Read one game's outputs into memory."""
    cfg = GAMES[key]
    cb = cfg["codebook"]
    baseline = pd.read_csv(OUT / f"{key}_weekly_baseline.csv")
    weekly = pd.read_csv(OUT / f"{key}_weekly_topics.csv")
    alerts = pd.read_csv(OUT / f"{key}_alerts.csv")
    check_alerts(key, weekly, baseline, alerts)

    labels_path = OUT / f"{key}_topic_labels.csv.gz"
    if not labels_path.exists():
        raise SystemExit(f"{labels_path} is missing; run label_reviews.py --game {key} first")
    labels = pd.read_csv(labels_path)
    if key == "hd2":
        labels["window"] = "120 days"  # as in weekly_topics.py: one window for Helldivers 2
    labels["recommendationid"] = labels["recommendationid"].astype(str)
    labels["voted_up"] = labels["voted_up"].astype(bool)
    labels["labelled"] = labels["labelled"].astype(bool)

    news, updates = weekly_topics.posts(key)
    events = dict(cfg["event"])
    focus = None
    if key == "nms":
        u = pd.read_csv("data/nms_updates.csv")
        events.update({r["update"]: f"{r['update']} update" for _, r in u.iterrows()})
        focus = u.loc[u["focus"].astype(bool), "update"].iloc[0]

    windows = []
    for name, update, start, end in weekly_topics.windows(key):
        b = baseline[baseline["window"] == name]
        windows.append({
            "id": name, "update_date": update, "start": start, "end": end,
            "event": events.get(name, name),
            "reviews": int(b["reviews"].sum()), "labelled": int(b["labelled"].sum()),
        })

    eval_summary = json.loads((OUT / f"{key}_label_eval.json").read_text(encoding="utf-8"))
    eval_topics = pd.read_csv(OUT / f"{key}_label_eval_topics.csv").set_index("topic")
    topic_list = []
    for n in cb.NAMES:
        ev = eval_topics.loc[n] if n in eval_topics.index else {}
        topic_list.append({
            "name": n, "label": cb.INFO[n]["label"], "team": cb.INFO[n]["team"],
            "hand": num(ev.get("hand")), "precision": num(ev.get("precision")),
            "recall": num(ev.get("recall")), "f1": num(ev.get("f1")),
        })
    kw = eval_summary.get("topics_keyword_languages", {})
    comp = eval_summary.get("complaint_detection", {})
    agree = eval_summary.get("agreement_before_adjudication", {})
    quality = {
        "hand_labelled": eval_summary.get("labeled_rows"),
        "keyword_reviews": kw.get("reviews"),
        "precision": kw.get("precision"), "recall": kw.get("recall"), "f1": kw.get("f1"),
        "complaint_any_topic": comp.get("any_keyword_topic"),
        "complaint_negative_baseline": comp.get("negative_review_baseline"),
        "agreement_reviews": agree.get("reviews"), "complaint_kappa": agree.get("complaint_kappa"),
    }

    return {
        "key": key, "name": cfg["name"], "appid": cfg["appid"], "role": cfg["role"],
        "codebook": cb, "baseline": baseline, "weekly": weekly, "alerts": alerts, "labels": labels,
        "texts": load_texts(cfg["raw"]), "news": news, "updates": updates,
        "windows": windows, "window_ids": {w["id"]: w for w in windows},
        "default_window": focus or windows[0]["id"],
        "topics": topic_list, "quality": quality, "collected": collected_on(key),
    }


def meta(games):
    """Everything the page needs once: games, windows, topics, label quality, weightings, rule settings."""
    return {
        "games": {k: {
            "key": k, "name": g["name"], "appid": g["appid"], "role": g["role"],
            "windows": g["windows"], "default_window": g["default_window"],
            "topics": g["topics"], "quality": g["quality"], "collected": g["collected"],
            "hand_labels_from": GAMES[k]["hand_labels_from"],
        } for k, g in games.items()},
        "weightings": WEIGHTINGS,
        "rule": {"ratio": alert_rule.RATIO, "min_rise": alert_rule.MIN_RISE, "min_count": alert_rule.MIN_COUNT,
                 "history": alert_rule.HISTORY, "min_history": alert_rule.MIN_HISTORY,
                 "stand_out": alert_rule.STAND_OUT, "full_week": alert_rule.FULL_WEEK},
    }


def titles_between(table, start, end):
    t = table[(table["date"] >= start) & (table["date"] < end)].sort_values("date")
    return [{"date": d, "title": s} for d, s in zip(t["date"], t["title"])]


def series(g, window, weighting):
    """Weekly negative share, complaint share per topic, alerts and update markers for one window."""
    b = g["baseline"]
    b = b[b["window"] == window].sort_values("week")
    full = b[b["days"] >= alert_rule.FULL_WEEK]
    partial = b[b["days"] < alert_rule.FULL_WEEK]
    weeks = []
    for r in full.itertuples(index=False):
        end = day_after(r.week_start, 7)
        weeks.append({
            "week": int(r.week), "start": r.week_start, "end": end, "days": int(r.days),
            "reviews": int(r.reviews), "negative": int(r.negative), "negative_share": num(r.negative_share),
            "labelled": int(r.labelled), "labelled_negative": int(r.labelled_negative),
            "updates": titles_between(g["updates"], r.week_start, end),
            "posts": titles_between(g["news"], r.week_start, end),
        })

    w = g["weekly"]
    w = w[(w["window"] == window) & (w["weighting"] == weighting)]
    week_ids = [x["week"] for x in weeks]
    topic_series = {}
    for t in g["codebook"].NAMES:
        s = w[w["topic"] == t].set_index("week")
        topic_series[t] = {
            "share": [num(s["complaint_share"].get(k)) for k in week_ids],
            "share_of_negative": [num(s["share_of_negative"].get(k)) for k in week_ids],
            "n": [num(s["negative_with_topic"].get(k)) for k in week_ids],
        }

    a = g["alerts"]
    a = a[(a["window"] == window) & (a["weighting"] == weighting)].sort_values(["week", "rank"])

    win = g["window_ids"][window]
    markers = []
    for u in titles_between(g["updates"], win["start"], win["end"]):
        title = u["title"]
        markers.append({
            "date": u["date"],
            "label": title.replace(" (major)", "").replace(" (patch)", ""),
            "major": "(patch)" not in title,
            "key": u["date"] == win["update_date"],
        })

    return {
        "game": g["key"], "window": win, "weighting": weighting, "weeks": weeks, "topics": topic_series,
        "alerts": records(a), "markers": markers,
        "partial": [{"week": int(r.week), "start": r.week_start, "days": int(r.days), "reviews": int(r.reviews)}
                    for r in partial.itertuples(index=False)],
    }


def reviews(g, window, week, topic, offset, limit):
    """Most helpful negative reviews with the topic in one week: the reviews behind its complaint share."""
    win = g["window_ids"][window]
    start = day_after(win["update_date"], 7 * week)
    end = day_after(start, 7)
    lab = g["labels"]
    m = ((lab["window"] == window) & (lab["created"] >= start) & (lab["created"] < end)
         & lab["labelled"] & ~lab["voted_up"] & lab[f"topic_{topic}"].astype(bool))
    sub = lab[m].sort_values(["votes_up", "weighted_vote_score"], ascending=False, kind="stable")
    info = g["codebook"].INFO
    items = []
    for r in sub.iloc[offset:offset + limit].to_dict(orient="records"):
        text, edited = g["texts"].get(r["recommendationid"], ("", False))
        items.append({
            "date": r["created"],
            "language": LANGUAGES.get(r["language"], r["language"]),
            "helpful": int(r["votes_up"]),
            "playtime_h": num(r["playtime_h"]),
            "edited_later": bool(edited),
            "also": [info[t]["label"] for t in g["codebook"].NAMES if t != topic and bool(r[f"topic_{t}"])],
            "text": display_text(text),
        })
    return {"window": window, "week": week, "topic": topic, "start": start, "end": end,
            "total": int(len(sub)), "offset": offset, "limit": limit, "items": items}


class BadRequest(Exception):
    pass


def pick(qs, name, choices=None, default=None):
    v = qs.get(name, [default])[0]
    if v is None:
        raise BadRequest(f"missing parameter: {name}")
    if choices is not None and v not in choices:
        raise BadRequest(f"unknown {name}: {v}")
    return v


def pick_int(qs, name, default=None, lo=None, hi=None):
    v = qs.get(name, [default])[0]
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise BadRequest(f"{name} must be a whole number") from None
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def make_handler(games):
    meta_json = json.dumps(meta(games), ensure_ascii=False)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body, ctype="application/json"):
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def send_json(self, obj, code=200):
            self.send(code, json.dumps(obj, ensure_ascii=False))

        def do_GET(self):
            url = urlparse(self.path)
            qs = parse_qs(url.query)
            try:
                if url.path == "/":
                    return self.send(200, UI_FILE.read_text(encoding="utf-8"), "text/html")
                if url.path == "/api/meta":
                    return self.send(200, meta_json)
                if url.path in ("/api/series", "/api/reviews"):
                    g = games[pick(qs, "game", games)]
                    window = pick(qs, "window", g["window_ids"], g["default_window"])
                    if url.path == "/api/series":
                        weighting = pick(qs, "weighting", [w["id"] for w in WEIGHTINGS], "none")
                        return self.send_json(series(g, window, weighting))
                    topic = pick(qs, "topic", g["codebook"].NAMES)
                    week = pick_int(qs, "week")
                    full = g["baseline"]
                    full = full[(full["window"] == window) & (full["days"] >= alert_rule.FULL_WEEK)]
                    if week not in set(full["week"]):
                        raise BadRequest(f"no full week {week} in window {window}")
                    offset = pick_int(qs, "offset", 0, lo=0)
                    limit = pick_int(qs, "limit", 3, lo=1, hi=20)
                    return self.send_json(reviews(g, window, week, topic, offset, limit))
                return self.send_json({"error": "not found"}, 404)
            except BadRequest as e:
                return self.send_json({"error": str(e)}, 400)
            except Exception:  # keep serving; report the cause on the console
                traceback.print_exc()
                return self.send_json({"error": "internal error, see the server console"}, 500)

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8766, help="port on 127.0.0.1 (default 8766)")
    ap.add_argument("--open", action="store_true", help="open the page in the default browser")
    args = ap.parse_args()

    os.chdir(ROOT)  # the team scripts read data/ and outputs/ relative to the project folder
    print("Loading the team's outputs...", flush=True)
    games = {k: load_game(k) for k in GAMES}
    url = f"http://127.0.0.1:{args.port}"
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(games))
    print(f"Dashboard at {url} (Ctrl+C to stop)", flush=True)
    if args.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
