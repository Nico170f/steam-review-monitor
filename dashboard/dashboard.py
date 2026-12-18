"""Community manager dashboard for the Steam review monitor.

    python3 dashboard/dashboard.py                 serves http://127.0.0.1:8766
    python3 dashboard/dashboard.py --port 8800 --open

Supports the built-in case-study games (Helldivers 2, No Man's Sky) plus any game added
by Steam App ID from the UI ("+ Add game") or `pipeline.py --add-appid <appid>`.

Endpoints:
  GET  /                                  serves dashboard_ui.html
  GET  /api/meta                          all loaded games, windows, topics, rule settings
  GET  /api/series                        weekly negative share, topic shares, alerts, markers
  GET  /api/reviews                       most helpful negative reviews for a week & topic
  POST /api/games                         register a new game by Steam App ID and fetch/process it
  POST /api/refresh?game=<key|all>        incremental fetch + re-run pipeline in background
  GET  /api/refresh/status                current background job status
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))  # the team scripts live in src/

import alert_rule  # noqa: E402
import clean_reviews  # noqa: E402
import pipeline  # noqa: E402
import topics  # noqa: E402
import topics_hd2  # noqa: E402
import weekly_topics  # noqa: E402

UI_FILE = HERE / "dashboard_ui.html"
OUT = Path("outputs")  # relative, like the team scripts; main() changes to the project folder
DAY = clean_reviews.DAY  # edited more than a day after it was written = edited later, as in clean_reviews.py

WEIGHTINGS = [
    {"id": "none", "label": "Each review counts once"},
    {"id": "votes", "label": "Weighted by helpful votes"},
    {"id": "playtime", "label": "Weighted by playtime"},
]
LANGUAGES = {"english": "English", "schinese": "Simplified Chinese"}  # the labelled languages (topics.LANGS)

BUILTIN_GAMES = {
    "hd2": {
        "name": "Helldivers 2",
        "appid": 553850,
        "role": "Main case",
        "codebook": topics_hd2,
        "raw": "data/raw/helldivers2_reviews_120d.jsonl.gz",
        "hand_labels_from": "the 120-day window",
        "event": {"120 days": "update 7.2.0 and the switch to Easy Anti-Cheat"},
    },
    "nms": {
        "name": "No Man's Sky",
        "appid": 275850,
        "role": "Comparison game",
        "codebook": topics,
        "raw": "data/raw/nms_reviews_*.jsonl.gz",
        "hand_labels_from": "the NEXT window",
        "event": {},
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
                if line.strip():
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
              f"Rerun: python3 src/alert_rule.py --game {key}", file=sys.stderr, flush=True)


def collected_on(key, custom_spec=None):
    """Date of the latest pull for the game, from data/raw/*_meta.json."""
    if key == "hd2":
        pattern = "data/raw/helldivers2_reviews_*_meta.json"
    elif key == "nms":
        pattern = "data/raw/nms_reviews_*_meta.json"
    else:
        pattern = f"data/raw/{key}_reviews_meta.json"
    stamps = [json.loads(Path(p).read_text())["collected_at_utc"] for p in glob.glob(pattern)]
    return max(stamps)[:10] if stamps else None


def load_custom_news(news_csv_path):
    """Load announcements and update rows from a custom game's *_news.csv."""
    p = Path(news_csv_path)
    if not p.exists():
        empty = pd.DataFrame(columns=["date", "title"])
        return empty, empty
    df = pd.read_csv(p)
    if df.empty:
        empty = pd.DataFrame(columns=["date", "title"])
        return empty, empty
    if "date" not in df.columns and "timestamp" in df.columns:
        df["date"] = pd.to_datetime(df["timestamp"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    df["date"] = df["date"].astype(str).str.slice(0, 10)
    df["title"] = df.get("title", "").fillna("").astype(str)
    news = df[["date", "title"]].copy()
    is_update = df["title"].str.contains(r"\b(?:patch|update|hotfix|version|v\d+\.\d+|release)\b", case=False, regex=True)
    updates = news[is_update].copy()
    return news, updates


def load_game(key, custom_spec=None):
    """Read one game's outputs into memory."""
    is_builtin = key in BUILTIN_GAMES
    if is_builtin:
        cfg = BUILTIN_GAMES[key]
        cb = cfg["codebook"]
        raw_pattern = cfg["raw"]
        game_name = cfg["name"]
        appid = cfg["appid"]
        role = cfg["role"]
        hand_labels_from = cfg["hand_labels_from"]
    else:
        if custom_spec is None:
            custom_spec = pipeline.load_custom_games()[key]
        cb = topics
        raw_pattern = custom_spec["raw"]
        game_name = custom_spec["name"]
        appid = int(custom_spec["appid"])
        role = custom_spec.get("role", "Added game")
        hand_labels_from = None

    baseline = pd.read_csv(OUT / f"{key}_weekly_baseline.csv")
    weekly = pd.read_csv(OUT / f"{key}_weekly_topics.csv")
    alerts = pd.read_csv(OUT / f"{key}_alerts.csv") if (OUT / f"{key}_alerts.csv").exists() else alert_rule.flags(weekly, baseline)
    check_alerts(key, weekly, baseline, alerts)

    labels_path = OUT / f"{key}_topic_labels.csv.gz"
    if not labels_path.exists():
        raise RuntimeError(f"{labels_path} is missing; run src/pipeline.py --game {key} first")
    labels = pd.read_csv(labels_path)
    if key == "hd2":
        labels["window"] = "120 days"
    elif not is_builtin:
        labels["window"] = custom_spec.get("window_id", "Recent window")
    labels["recommendationid"] = labels["recommendationid"].astype(str)
    labels["voted_up"] = labels["voted_up"].astype(bool)
    labels["labelled"] = labels["labelled"].astype(bool)

    if is_builtin:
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
    else:
        news, updates = load_custom_news(custom_spec["news_csv"])
        focus = None
        win_id = custom_spec.get("window_id", "Recent window")
        b = baseline[baseline["window"] == win_id]
        windows = [{
            "id": win_id,
            "update_date": custom_spec["update_date"],
            "start": custom_spec["window_start"],
            # pipeline.py stops before the day of the last pull, whose reviews are incomplete
            "end": min(x for x in (custom_spec["window_end"], pipeline.collected_day(custom_spec)) if x),
            "event": custom_spec.get("event", "reference date"),
            "reference": custom_spec.get("update_source", "auto") != "user",
            "reviews": int(b["reviews"].sum()),
            "labelled": int(b["labelled"].sum()),
        }]

    eval_json_path = OUT / f"{key}_label_eval.json"
    eval_topics_path = OUT / f"{key}_label_eval_topics.csv"
    has_eval = eval_json_path.exists() and eval_topics_path.exists()

    if has_eval:
        eval_summary = json.loads(eval_json_path.read_text(encoding="utf-8"))
        eval_topics = pd.read_csv(eval_topics_path).set_index("topic")
        kw = eval_summary.get("topics_keyword_languages", {})
        comp = eval_summary.get("complaint_detection", {})
        agree = eval_summary.get("agreement_before_adjudication", {})
        quality = {
            "available": True,
            "hand_labelled": eval_summary.get("labeled_rows"),
            "keyword_reviews": kw.get("reviews"),
            "precision": kw.get("precision"), "recall": kw.get("recall"), "f1": kw.get("f1"),
            "complaint_any_topic": comp.get("any_keyword_topic"),
            "complaint_negative_baseline": comp.get("negative_review_baseline"),
            "agreement_reviews": agree.get("reviews"), "complaint_kappa": agree.get("complaint_kappa"),
        }
    else:
        eval_topics = pd.DataFrame()
        quality = {"available": False}

    topic_list = []
    for n in cb.NAMES:
        ev = eval_topics.loc[n] if (has_eval and n in eval_topics.index) else {}
        topic_list.append({
            "name": n, "label": cb.INFO[n]["label"], "team": cb.INFO[n]["team"],
            "hand": num(ev.get("hand")), "precision": num(ev.get("precision")),
            "recall": num(ev.get("recall")), "f1": num(ev.get("f1")),
        })

    return {
        "key": key, "name": game_name, "appid": appid, "role": role,
        "custom": not is_builtin,
        "codebook": cb, "baseline": baseline, "weekly": weekly, "alerts": alerts, "labels": labels,
        "texts": load_texts(raw_pattern), "news": news, "updates": updates,
        "windows": windows, "window_ids": {w["id"]: w for w in windows},
        "default_window": focus or windows[0]["id"],
        "topics": topic_list, "quality": quality, "collected": collected_on(key, custom_spec),
        "hand_labels_from": hand_labels_from,
    }


def load_all_games():
    games = {}
    for k in BUILTIN_GAMES:
        games[k] = load_game(k)
    for k, spec in pipeline.load_custom_games().items():
        try:
            games[k] = load_game(k, spec)
        except Exception as exc:
            print(f"Skipping custom game {k} (not yet processed): {exc}", file=sys.stderr, flush=True)
    return games


def meta(games):
    """Everything the page needs once: games, windows, topics, label quality, weightings, rule settings."""
    return {
        "game_order": list(games.keys()),
        "games": {k: {
            "key": k, "name": g["name"], "appid": g["appid"], "role": g["role"],
            "custom": g["custom"],
            "windows": g["windows"], "default_window": g["default_window"],
            "topics": g["topics"], "quality": g["quality"], "collected": g["collected"],
            "hand_labels_from": g["hand_labels_from"],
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


class AppState:
    """Thread-safe holder for loaded game data and background refresh/add state."""

    def __init__(self, games):
        self.lock = threading.RLock()
        self.refresh_lock = threading.Lock()
        self.games = games
        self.meta_json = json.dumps(meta(games), ensure_ascii=False)
        self.refresh_status = {
            "running": False,
            "game": None,
            "activate_game": None,
            "step": "Idle",
            "started_at": None,
            "finished_at": None,
            "error": None,
        }

    def snapshot(self):
        with self.lock:
            return self.games, self.meta_json

    def status_snapshot(self):
        with self.lock:
            return dict(self.refresh_status)

    def start_refresh(self, game_key="all", skip_fetch=False, activate_game=None):
        if not self.refresh_lock.acquire(blocking=False):
            return False, self.status_snapshot()

        with self.lock:
            self.refresh_status = {
                "running": True,
                "game": game_key,
                "activate_game": activate_game,
                "step": f"Starting pipeline for {game_key}...",
                "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "finished_at": None,
                "error": None,
            }

        def log_step(msg):
            print(f"[refresh] {msg}", flush=True)
            with self.lock:
                self.refresh_status["step"] = msg

        # The case-study games are frozen (see pipeline.py), so a refresh only touches added games.
        targets = list(pipeline.load_custom_games()) if game_key == "all" else [game_key]

        def worker():
            try:
                for k in targets:
                    pipeline.run_pipeline(game=k, skip_fetch=skip_fetch, log_cb=log_step)
                log_step("Reloading dashboard data into memory...")
                reloaded = {k: load_game(k) for k in targets}
                with self.lock:
                    self.games.update(reloaded)
                    self.meta_json = json.dumps(meta(self.games), ensure_ascii=False)
                    self.refresh_status["running"] = False
                    self.refresh_status["step"] = "Up to date"
                    self.refresh_status["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            except Exception as exc:
                traceback.print_exc()
                with self.lock:
                    self.refresh_status["running"] = False
                    self.refresh_status["step"] = "Failed"
                    self.refresh_status["error"] = str(exc)
                    self.refresh_status["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            finally:
                self.refresh_lock.release()

        threading.Thread(target=worker, daemon=True).start()
        return True, self.status_snapshot()

    def add_and_fetch_game(self, appid, name=None, start=None, end=None, update_date=None, days=84):
        try:
            spec = pipeline.register_custom_game(
                appid=appid,
                name=name,
                start=start,
                end=end,
                update_date=update_date,
                days=days,
            )
        except ValueError as exc:
            raise BadRequest(str(exc)) from None

        started, status = self.start_refresh(game_key=spec["key"], skip_fetch=False, activate_game=spec["key"])
        return started, status, spec


def make_handler(state: AppState):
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

        def read_json_body(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise BadRequest("JSON body must be an object")
                return data
            except json.JSONDecodeError:
                raise BadRequest("Invalid JSON body") from None

        def do_POST(self):
            url = urlparse(self.path)
            qs = parse_qs(url.query)
            try:
                if url.path == "/api/refresh":
                    games, _ = state.snapshot()
                    allowed = ["all", *games.keys()]
                    game_key = pick(qs, "game", allowed, "all")
                    if game_key in BUILTIN_GAMES:
                        raise BadRequest("The case-study games use frozen data. Only games added by App ID are fetched.")
                    if game_key == "all" and not pipeline.load_custom_games():
                        raise BadRequest("No games have been added by App ID yet.")
                    skip_fetch = qs.get("skip_fetch", ["0"])[0] in ("1", "true", "yes")
                    started, status = state.start_refresh(game_key=game_key, skip_fetch=skip_fetch)
                    return self.send_json(status, code=202 if started else 409)
                if url.path == "/api/games":
                    body = self.read_json_body()
                    raw_appid = body.get("appid")
                    try:
                        appid = int(raw_appid)
                    except (TypeError, ValueError):
                        raise BadRequest("Please enter a valid numeric Steam App ID.") from None
                    days = int(body.get("days") or 84)
                    started, status, spec = state.add_and_fetch_game(
                        appid=appid,
                        name=body.get("name"),
                        start=body.get("start"),
                        end=body.get("end"),
                        update_date=body.get("update_date"),
                        days=days,
                    )
                    return self.send_json({"status": status, "game": spec}, code=202 if started else 409)
                return self.send_json({"error": "not found"}, 404)
            except BadRequest as e:
                return self.send_json({"error": str(e)}, 400)
            except Exception:
                traceback.print_exc()
                return self.send_json({"error": "internal error, see the server console"}, 500)

        def do_GET(self):
            url = urlparse(self.path)
            qs = parse_qs(url.query)
            try:
                if url.path == "/":
                    if not UI_FILE.exists():
                        return self.send_json({"error": f"UI file missing at {UI_FILE}"}, 500)
                    return self.send(200, UI_FILE.read_text(encoding="utf-8"), "text/html")
                if url.path == "/api/refresh/status":
                    return self.send_json(state.status_snapshot())
                games, meta_json = state.snapshot()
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
    games = load_all_games()
    state = AppState(games)
    url = f"http://127.0.0.1:{args.port}"
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(state))
    print(f"Dashboard at {url} (Ctrl+C to stop)", flush=True)
    if args.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
