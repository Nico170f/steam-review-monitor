"""Incremental collection + processing pipeline for the Steam review monitor.

Built-in games:
    python3 src/pipeline.py --game hd2
    python3 src/pipeline.py --game nms
    python3 src/pipeline.py --game all

Custom games (by Steam App ID):
    python3 src/pipeline.py --add-appid 1091500
    python3 src/pipeline.py --add-appid 1091500 --name "Cyberpunk 2077" --days 90
    python3 src/pipeline.py --game custom_1091500

The two case-study games ('hd2', 'nms') are frozen: their reviews are the snapshots the report,
the backtest and monitor.py were run on, so this script never fetches them again. For them it only
re-runs the team's scripts:
  clean_reviews.py -> label_reviews.py -> weekly_topics.py -> alert_rule.py

For games added by App ID ('custom_<appid>') it fetches the store name, the Steam announcements and
the reviews, then runs the same steps through the team's own code: the codebook's label() and
label_reviews.vote_weight() (as label_reviews.py), weekly_topics.series() and alert_rule.flags().
The codebook is the No Man's Sky one (topics.py). It has not been checked against hand labels for
any other game. Outputs go to outputs/custom_<appid>_*.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pandas as pd

import alert_rule
import collect_steam
import label_reviews
import topics
import weekly_topics

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
CUSTOM_REGISTRY = ROOT / "data/custom_games.json"

GAME_SPECS = {
    "hd2": {
        "appid": 553850,
        "news_csv": "data/helldivers2_news.csv",
        "news_raw": "data/raw/helldivers2_news.jsonl.gz",
        "default_target": "data/raw/helldivers2_reviews_120d.jsonl.gz",
        "window_start": "2026-07-19",
        "window_end": "2026-11-17",
    },
    "nms": {
        "appid": 275850,
        "news_csv": "data/nms_news.csv",
        "news_raw": "data/raw/nms_news.jsonl.gz",
        "default_target": None,  # uses the focus update in data/nms_updates.csv
    },
}


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp_", suffix=path.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load_custom_games() -> dict:
    if not CUSTOM_REGISTRY.exists():
        return {}
    try:
        data = json.loads(CUSTOM_REGISTRY.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_custom_games(registry: dict) -> None:
    atomic_write_text(CUSTOM_REGISTRY, json.dumps(registry, indent=2, ensure_ascii=False))


def lookup_steam_app(appid: int) -> dict:
    """Fetch public game metadata (name) from Steam Store appdetails endpoint."""
    url = f"https://store.steampowered.com/api/appdetails?appids={int(appid)}&l=english"
    req = urllib.request.Request(url, headers={"User-Agent": "steam-review-monitor/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        entry = payload.get(str(int(appid)), {})
        if entry.get("success") and isinstance(entry.get("data"), dict):
            data = entry["data"]
            return {
                "appid": int(appid),
                "name": str(data.get("name") or f"App {appid}").strip(),
                "type": str(data.get("type") or "game"),
            }
    except Exception:
        pass
    return {"appid": int(appid), "name": f"Steam App {appid}", "type": "unknown"}


def register_custom_game(
    appid: int,
    name: str | None = None,
    start: str | None = None,
    end: str | None = None,
    update_date: str | None = None,
    days: int = 84,
) -> dict:
    """Register or update a custom Steam App ID in data/custom_games.json."""
    appid = int(appid)
    if appid <= 0:
        raise ValueError("Steam App ID must be a positive integer.")

    registry = load_custom_games()
    key = f"custom_{appid}"
    existing = registry.get(key, {})

    resolved_name = (name or "").strip()
    if not resolved_name:
        resolved_name = existing.get("name") or lookup_steam_app(appid)["name"]

    today = dt.datetime.now(dt.timezone.utc).date()
    # Align end date to tomorrow UTC so today's reviews are included; align start to a multiple of 7 days
    # so the window divides cleanly into full 7-day bins.
    default_end_d = today + dt.timedelta(days=1)
    n_weeks = max(2, round(max(14, int(days)) / 7))
    default_start_d = default_end_d - dt.timedelta(days=7 * n_weeks)

    w_start = (start or existing.get("window_start") or default_start_d.isoformat()).strip()
    w_end = (end or existing.get("window_end") or default_end_d.isoformat()).strip()

    # Validate ISO dates
    d_start = dt.date.fromisoformat(w_start)
    d_end = dt.date.fromisoformat(w_end)
    if d_end <= d_start:
        raise ValueError("End date must be after start date.")

    u_source = "auto"
    if update_date and update_date.strip():
        u_date = dt.date.fromisoformat(update_date.strip()).isoformat()
        u_source = "user"
    elif existing.get("update_date"):
        u_date = existing["update_date"]
        u_source = existing.get("update_source", "auto")
    else:
        # Place Week 0 roughly 2 weeks after start (or at start if window is <= 3 weeks)
        span_days = (d_end - d_start).days
        offset_weeks = 2 if span_days >= 28 else 0
        u_date = (d_start + dt.timedelta(days=7 * offset_weeks)).isoformat()

    spec = {
        "key": key,
        "appid": appid,
        "name": resolved_name,
        "role": "Added game",
        "window_id": "Recent window",
        "window_start": w_start,
        "window_end": w_end,
        "update_date": u_date,
        "update_source": u_source,  # "auto": no update was given, week 0 is only a reference date
        "event": "update" if u_source == "user" else "reference date",
        "news_csv": f"data/{key}_news.csv",
        "news_raw": f"data/raw/{key}_news.jsonl.gz",
        "raw": f"data/raw/{key}_reviews.jsonl.gz",
    }
    registry[key] = spec
    save_custom_games(registry)
    return spec


def remove_custom_game(key: str) -> bool:
    registry = load_custom_games()
    if key not in registry:
        return False
    del registry[key]
    save_custom_games(registry)
    return True


def resolve_target_and_bounds(game: str, start_arg: str | None, end_arg: str | None):
    if game in GAME_SPECS:
        spec = GAME_SPECS[game]
        appid = spec["appid"]
        news_csv = ROOT / spec["news_csv"]
        news_raw = ROOT / spec["news_raw"]
        if game == "hd2":
            target = ROOT / spec["default_target"]
            w_start, w_end = spec["window_start"], spec["window_end"]
        else:
            u = pd.read_csv(ROOT / "data/nms_updates.csv")
            focus = u.loc[u["focus"].astype(bool)].iloc[0]
            slug = str(focus["update"]).lower().replace(" ", "_")
            target = ROOT / f"data/raw/nms_reviews_{slug}.jsonl.gz"
            w_start, w_end = str(focus["window_start"]), str(focus["window_end"])
    else:
        registry = load_custom_games()
        if game not in registry:
            raise ValueError(f"Unknown game: {game}")
        spec = registry[game]
        appid = int(spec["appid"])
        news_csv = ROOT / spec["news_csv"]
        news_raw = ROOT / spec["news_raw"]
        target = ROOT / spec["raw"]
        w_start, w_end = str(spec["window_start"]), str(spec["window_end"])

    start = start_arg
    if not start and target.exists():
        # Incremental delta: look back 2 days from the latest stored review to catch recent edits
        latest_ts = 0
        with gzip.open(target, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    ts = max(int(r.get("timestamp_created") or 0), int(r.get("timestamp_updated") or 0))
                    if ts > latest_ts:
                        latest_ts = ts
        if latest_ts > 0:
            delta_day = (dt.datetime.fromtimestamp(latest_ts, dt.timezone.utc).date() - dt.timedelta(days=2)).isoformat()
            start = max(w_start, delta_day)
    if not start:
        start = w_start

    today_plus_1 = (dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=1)).isoformat()
    end = end_arg or min(w_end, today_plus_1)
    return appid, news_csv, news_raw, target, w_start, w_end, start, end


def merge_reviews_gz(target: Path, delta_gz: Path, appid: int, w_start: str, w_end: str) -> dict:
    """Merge delta reviews into target .jsonl.gz, deduplicating by recommendationid."""
    by_id: dict[str, dict] = {}
    if target.exists():
        with gzip.open(target, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    by_id[str(rec["recommendationid"])] = rec

    added_or_updated = 0
    with gzip.open(delta_gz, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                rid = str(rec["recommendationid"])
                by_id[rid] = rec
                added_or_updated += 1

    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp_merge_", suffix=".jsonl.gz")
    os.close(fd)
    try:
        with gzip.open(tmp, "wt", encoding="utf-8") as out:
            for rec in by_id.values():
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        os.replace(tmp, target)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise

    meta = {
        "appid": appid,
        "window_start_utc": w_start,
        "window_end_utc": w_end,
        "collected_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "reviews": len(by_id),
        "last_delta_rows": added_or_updated,
    }
    meta_path = Path(str(target).replace(".jsonl.gz", "_meta.json"))
    atomic_write_text(meta_path, json.dumps(meta, indent=1))
    return meta


def run_step(cmd: list[str], display_cmd: str | None = None, log_cb=None) -> None:
    if log_cb:
        label = display_cmd or " ".join(Path(c).name if i == 0 else c for i, c in enumerate(cmd))
        log_cb("Running: " + label)
    subprocess.run(cmd, cwd=ROOT, check=True)


def collected_day(spec: dict) -> str | None:
    """UTC day of the last pull. Reviews from that day are incomplete, so the window stops before it."""
    meta_path = ROOT / spec["raw"].replace(".jsonl.gz", "_meta.json")
    if not meta_path.exists():
        return None
    stamp = json.loads(meta_path.read_text(encoding="utf-8")).get("collected_at_utc")
    return stamp[:10] if stamp else None


def custom_posts(spec: dict):
    """Announcements for the weekly table, and the chosen update (none for a reference date)."""
    p = ROOT / spec["news_csv"]
    news = pd.read_csv(p) if p.exists() else pd.DataFrame(columns=["date", "title"])
    news = news.drop_duplicates(["date", "title"])[["date", "title"]].astype(str)
    if spec.get("update_source") == "user":
        updates = pd.DataFrame([{"date": spec["update_date"], "title": "update"}])
    else:
        updates = pd.DataFrame(columns=["date", "title"])
    return news, updates


def process_custom_game(spec: dict, log_cb=None) -> None:
    """Label, bin and flag a game added by App ID with the same code as the case-study games."""
    key = spec["key"]
    target = ROOT / spec["raw"]
    out_dir = ROOT / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    if log_cb:
        log_cb(f"[{key}] Labelling reviews...")
    if not target.exists():
        raise RuntimeError(f"No reviews were returned by Steam for App ID {spec['appid']}.")

    df = pd.read_json(target, lines=True, compression="gzip", dtype=False)
    df["recommendationid"] = df["recommendationid"].astype(str)
    df = df.drop_duplicates("recommendationid", keep="last").reset_index(drop=True)

    # As in label_reviews.py
    df = topics.label(df)
    df["created"] = pd.to_datetime(df["timestamp_created"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    df["updated"] = pd.to_datetime(df["timestamp_updated"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    df["playtime_h"] = (df["author"].map(lambda a: (a or {}).get("playtime_at_review") or 0) / 60).round(1)
    df["vote_weight"] = label_reviews.vote_weight(df["votes_up"]).round(3)
    df["window"] = spec["window_id"]

    start = spec["window_start"]
    end = min(x for x in (spec["window_end"], collected_day(spec)) if x)
    df = df[(df["created"] >= start) & (df["created"] < end)].reset_index(drop=True)
    if df.empty:
        raise RuntimeError(f"No reviews fell inside {start} to {end}.")

    cols = ["recommendationid", "window", "created", "updated", "language", "voted_up", "votes_up", "vote_weight",
            "weighted_vote_score", "playtime_h", "labelled", *[f"topic_{n}" for n in topics.NAMES],
            "update_mention", "n_topics"]
    df[cols].to_csv(out_dir / f"{key}_topic_labels.csv.gz", index=False)

    if log_cb:
        log_cb(f"[{key}] Weekly series and alert rule...")
    news, updates = custom_posts(spec)
    base, top = weekly_topics.series(df[cols], topics.NAMES, [(spec["window_id"], spec["update_date"], start, end)],
                                     news, updates)
    assert base["reviews"].sum() == len(df), "every review should land in exactly one week"
    base.to_csv(out_dir / f"{key}_weekly_baseline.csv", index=False)
    top.to_csv(out_dir / f"{key}_weekly_topics.csv", index=False)
    alert_rule.flags(top, base).to_csv(out_dir / f"{key}_alerts.csv", index=False)


def run_pipeline(
    game: str = "hd2",
    start: str | None = None,
    end: str | None = None,
    skip_fetch: bool = False,
    log_cb=None,
) -> dict:
    """Execute collection + processing for one game ('hd2', 'nms', 'custom_<appid>', or 'all')."""
    if game == "all":
        games = ["hd2", "nms", *load_custom_games().keys()]
    else:
        games = [game]
    results = {}

    for g in games:
        appid, news_csv, news_raw, target, w_start, w_end, fetch_start, fetch_end = resolve_target_and_bounds(g, start, end)
        target.parent.mkdir(parents=True, exist_ok=True)
        news_csv.parent.mkdir(parents=True, exist_ok=True)

        if g in GAME_SPECS:
            if log_cb:
                log_cb(f"[{g}] Case-study data is frozen; not fetching from Steam.")
            meta = {"skipped_fetch": True, "frozen": True}
        elif not skip_fetch:
            if log_cb:
                log_cb(f"[{g}] Fetching Steam news...")
            collect_steam.cmd_news(
                argparse.Namespace(
                    appid=appid,
                    out=str(news_csv),
                    count=100,
                    all=True,
                    contents=str(news_raw),
                )
            )

            if fetch_start < fetch_end:
                if log_cb:
                    log_cb(f"[{g}] Fetching Steam reviews ({fetch_start} to {fetch_end})...")
                fd, tmp_delta = tempfile.mkstemp(dir=target.parent, prefix=".tmp_delta_", suffix=".jsonl.gz")
                os.close(fd)
                delta_path = Path(tmp_delta)
                try:
                    collect_steam.cmd_reviews(
                        argparse.Namespace(
                            appid=appid,
                            out=str(delta_path),
                            start=fetch_start,
                            end=fetch_end,
                            days=90,
                        )
                    )
                    meta = merge_reviews_gz(target, delta_path, appid, w_start, w_end)
                finally:
                    for p in (delta_path, Path(str(delta_path).replace(".jsonl.gz", "_meta.json"))):
                        if p.exists():
                            p.unlink()
            else:
                if log_cb:
                    log_cb(f"[{g}] Review window already up to date ({fetch_start} >= {fetch_end}).")
                meta = {"skipped_fetch": True}
        else:
            meta = {"skipped_fetch": True}

        if g in GAME_SPECS:
            py = sys.executable
            run_step([py, str(SRC / "clean_reviews.py"), "--game", g], log_cb=log_cb)
            run_step([py, str(SRC / "label_reviews.py"), "--game", g], log_cb=log_cb)
            run_step([py, str(SRC / "weekly_topics.py"), "--game", g], log_cb=log_cb)
            run_step([py, str(SRC / "alert_rule.py"), "--game", g], log_cb=log_cb)
        else:
            spec = load_custom_games()[g]
            process_custom_game(spec, log_cb=log_cb)

        results[g] = {
            "target": str(target.relative_to(ROOT)),
            "fetch_range": [fetch_start, fetch_end],
            "meta": meta,
        }

    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", default="hd2", help="Game key: hd2, nms, custom_<appid>, or all")
    ap.add_argument("--add-appid", type=int, help="Register a new Steam App ID and fetch/process its reviews")
    ap.add_argument("--name", help="Optional display name when using --add-appid")
    ap.add_argument("--days", type=int, default=84, help="Default lookback days for --add-appid (default 84 = 12 weeks)")
    ap.add_argument("--update-date", help="Optional Week 0 update date YYYY-MM-DD for --add-appid")
    ap.add_argument("--start", help="UTC start date YYYY-MM-DD")
    ap.add_argument("--end", help="UTC end date YYYY-MM-DD exclusive")
    ap.add_argument("--skip-fetch", action="store_true", help="Re-run processing scripts without hitting Steam")
    args = ap.parse_args()

    t0 = time.time()
    target_game = args.game
    if args.add_appid:
        spec = register_custom_game(
            appid=args.add_appid,
            name=args.name,
            start=args.start,
            end=args.end,
            update_date=args.update_date,
            days=args.days,
        )
        target_game = spec["key"]

    res = run_pipeline(game=target_game, start=args.start, end=args.end, skip_fetch=args.skip_fetch, log_cb=print)
    print(json.dumps({"elapsed_s": round(time.time() - t0, 2), "games": res}, indent=2))


if __name__ == "__main__":
    main()
