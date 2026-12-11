"""Incremental collection + processing pipeline for the Steam review monitor.

Built-in games:
    python3 pipeline.py --game hd2
    python3 pipeline.py --game nms
    python3 pipeline.py --game all

Custom games (by Steam App ID):
    python3 pipeline.py --add-appid 1091500
    python3 pipeline.py --add-appid 1091500 --name "Cyberpunk 2077" --days 90
    python3 pipeline.py --game custom_1091500

For built-in games ('hd2', 'nms'), it runs the team's existing scripts:
  clean_reviews.py -> label_reviews.py -> weekly_topics.py -> alert_rule.py

For custom games ('custom_<appid>'), it fetches Steam Store metadata (name),
Steam announcements, and Steam reviews, then runs a self-contained processing
pipeline using the general topic codebook (`topics.py`) and `alert_rule.flags()`
to produce identical outputs in `outputs/custom_<appid>_*`.
"""
import argparse
import datetime as dt
import gzip
import json
import math
import os
import re
import runpy
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

import alert_rule
import clean_reviews
import collect_steam
import topics

ROOT = Path(__file__).resolve().parent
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

    if update_date and update_date.strip():
        u_date = dt.date.fromisoformat(update_date.strip()).isoformat()
    elif existing.get("update_date"):
        u_date = existing["update_date"]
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
        "event": f"tracking window for {resolved_name}",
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


def run_clean_reviews(py: str, game: str, log_cb=None) -> None:
    """Run clean_reviews.py while keeping Unix timestamp columns as integers (convert_dates=False)."""
    shim = (
        "import pandas as pd, runpy, sys; "
        "_orig = pd.read_json; "
        "pd.read_json = lambda *a, **kw: _orig(*a, **{**kw, 'convert_dates': kw.get('convert_dates', False)}); "
        f"sys.argv = ['clean_reviews.py', '--game', {game!r}]; "
        "runpy.run_path('clean_reviews.py', run_name='__main__')"
    )
    run_step([py, "-c", shim], display_cmd=f"python3 clean_reviews.py --game {game}", log_cb=log_cb)


def _compile_topic_patterns(cb) -> dict[str, list[re.Pattern]]:
    """Extract compiled regexes for each topic from a codebook module (such as topics.py)."""
    compiled: dict[str, list[re.Pattern]] = {n: [] for n in cb.NAMES}
    # Check common codebook attributes: PATTERNS, KEYWORDS, RULES, or INFO[n] fields
    raw_map = None
    for attr in ("PATTERNS", "KEYWORDS", "REGEXES", "RULES"):
        if hasattr(cb, attr) and isinstance(getattr(cb, attr), dict):
            raw_map = getattr(cb, attr)
            break

    for name in cb.NAMES:
        items = []
        if raw_map and name in raw_map:
            val = raw_map[name]
            items = list(val.values()) if isinstance(val, dict) else (val if isinstance(val, (list, tuple, set)) else [val])
        else:
            info = cb.INFO.get(name, {})
            for k in ("patterns", "keywords", "regex", "terms"):
                if k in info:
                    v = info[k]
                    items = list(v.values()) if isinstance(v, dict) else (v if isinstance(v, (list, tuple, set)) else [v])
                    break

        for item in items:
            if isinstance(item, re.Pattern):
                compiled[name].append(item)
            elif isinstance(item, str) and item.strip():
                try:
                    compiled[name].append(re.compile(item, re.IGNORECASE))
                except re.error:
                    compiled[name].append(re.compile(re.escape(item), re.IGNORECASE))
    return compiled


def process_custom_game(spec: dict, log_cb=None) -> None:
    """Clean, topic-label, bin weekly, and run alert rules for a custom game."""
    key = spec["key"]
    target = ROOT / spec["raw"]
    out_dir = ROOT / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    if log_cb:
        log_cb(f"[{key}] Cleaning and labelling reviews...")

    rows = []
    if target.exists():
        with gzip.open(target, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rows.append(json.loads(line))

    if not rows:
        raise RuntimeError(f"No reviews were returned by Steam for App ID {spec['appid']} in {spec['window_start']}..{spec['window_end']}.")

    df = pd.DataFrame(rows)
    df["recommendationid"] = df["recommendationid"].astype(str)
    df = df.drop_duplicates(subset=["recommendationid"], keep="last").copy()

    ts_created = pd.to_numeric(df["timestamp_created"], errors="coerce").fillna(0).astype("int64")
    created_dt = pd.to_datetime(ts_created, unit="s", utc=True)
    df["created"] = created_dt.dt.strftime("%Y-%m-%d")
    df["voted_up"] = df["voted_up"].astype(bool)
    df["language"] = df["language"].fillna("").astype(str)
    df["votes_up"] = pd.to_numeric(df.get("votes_up", 0), errors="coerce").fillna(0).astype(int)
    df["weighted_vote_score"] = pd.to_numeric(df.get("weighted_vote_score", 0.0), errors="coerce").fillna(0.0)

    # Extract playtime in hours from author dict if present
    def extract_playtime_h(author):
        if isinstance(author, dict):
            mins = author.get("playtime_at_review") or author.get("playtime_forever") or 0
            return round(float(mins) / 60.0, 2)
        return 0.0

    df["playtime_h"] = df["author"].apply(extract_playtime_h) if "author" in df.columns else 0.0
    df["window"] = spec["window_id"]

    # Filter to window bounds [window_start, window_end)
    df = df[(df["created"] >= spec["window_start"]) & (df["created"] < spec["window_end"])].copy()
    if df.empty:
        raise RuntimeError(f"No reviews fell inside {spec['window_start']} to {spec['window_end']}.")

    langs = set(getattr(topics, "LANGS", {"english", "schinese"}))
    df["labelled"] = df["language"].isin(langs)

    # Clean text for keyword matching
    raw_texts = df["review"].fillna("").astype(str).tolist()
    cleaned_texts = [clean_reviews.MARKUP.sub(" ", t) for t in raw_texts]

    patterns = _compile_topic_patterns(topics)
    is_neg = (~df["voted_up"]).tolist()
    is_lab = df["labelled"].tolist()

    for name in topics.NAMES:
        pats = patterns.get(name, [])
        col = []
        for txt, neg, lab in zip(cleaned_texts, is_neg, is_lab):
            if not (neg and lab and pats):
                col.append(False)
            else:
                col.append(any(p.search(txt) is not None for p in pats))
        df[f"topic_{name}"] = col

    label_cols = [
        "recommendationid", "window", "created", "language", "voted_up",
        "labelled", "votes_up", "weighted_vote_score", "playtime_h",
        *[f"topic_{n}" for n in topics.NAMES],
    ]
    df[label_cols].to_csv(out_dir / f"{key}_topic_labels.csv.gz", index=False, compression="gzip")

    if log_cb:
        log_cb(f"[{key}] Aggregating weekly series and running alert rules...")

    update_d = dt.date.fromisoformat(spec["update_date"])
    created_dates = pd.to_datetime(df["created"]).dt.date
    day_offsets = (created_dates - update_d).apply(lambda td: td.days)
    df["week"] = (day_offsets // 7).astype(int)

    # Compute distinct days with reviews per week bin so partial edge weeks match weekly_topics.py
    baseline_rows = []
    for wk, grp in df.groupby("week", sort=True):
        wk_start = (update_d + dt.timedelta(days=7 * int(wk))).isoformat()
        n_rev = int(len(grp))
        n_neg = int((~grp["voted_up"]).sum())
        n_lab = int(grp["labelled"].sum())
        n_lab_neg = int((grp["labelled"] & ~grp["voted_up"]).sum())
        days_present = int(grp["created"].nunique())
        baseline_rows.append({
            "window": spec["window_id"],
            "week": int(wk),
            "week_start": wk_start,
            "days": days_present,
            "reviews": n_rev,
            "negative": n_neg,
            "negative_share": (n_neg / n_rev) if n_rev else np.nan,
            "labelled": n_lab,
            "labelled_negative": n_lab_neg,
        })

    baseline_df = pd.DataFrame(baseline_rows).sort_values("week").reset_index(drop=True)
    baseline_df.to_csv(out_dir / f"{key}_weekly_baseline.csv", index=False)

    # Build weekly topic shares across all three weightings ('none', 'votes', 'playtime')
    weekly_rows = []
    for wk, grp in df.groupby("week", sort=True):
        wk_start = (update_d + dt.timedelta(days=7 * int(wk))).isoformat()
        lab_grp = grp[grp["labelled"]]
        neg_lab_grp = lab_grp[~lab_grp["voted_up"]]

        for weighting in ("none", "votes", "playtime"):
            if weighting == "none":
                w_all = np.ones(len(lab_grp), dtype=float)
                w_neg = np.ones(len(neg_lab_grp), dtype=float)
            elif weighting == "votes":
                w_all = 1.0 + lab_grp["votes_up"].to_numpy(dtype=float)
                w_neg = 1.0 + neg_lab_grp["votes_up"].to_numpy(dtype=float)
            else:
                w_all = np.log1p(np.maximum(0.0, lab_grp["playtime_h"].to_numpy(dtype=float))) + 1.0
                w_neg = np.log1p(np.maximum(0.0, neg_lab_grp["playtime_h"].to_numpy(dtype=float))) + 1.0

            denom_all = float(w_all.sum())
            denom_neg = float(w_neg.sum())

            for tname in topics.NAMES:
                col = f"topic_{tname}"
                mask = neg_lab_grp[col].to_numpy(dtype=bool)
                n_with = int(mask.sum())
                num_w = float(w_neg[mask].sum()) if len(mask) else 0.0
                weekly_rows.append({
                    "window": spec["window_id"],
                    "weighting": weighting,
                    "topic": tname,
                    "week": int(wk),
                    "week_start": wk_start,
                    "negative_with_topic": n_with,
                    "complaint_share": (num_w / denom_all) if denom_all > 0 else np.nan,
                    "share_of_negative": (num_w / denom_neg) if denom_neg > 0 else np.nan,
                })

    weekly_df = pd.DataFrame(weekly_rows).sort_values(["weighting", "topic", "week"]).reset_index(drop=True)
    weekly_df.to_csv(out_dir / f"{key}_weekly_topics.csv", index=False)

    alerts_df = alert_rule.flags(weekly_df, baseline_df)
    alerts_df.to_csv(out_dir / f"{key}_alerts.csv", index=False)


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

        if not skip_fetch:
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
            run_clean_reviews(py, g, log_cb=log_cb)
            run_step([py, "label_reviews.py", "--game", g], log_cb=log_cb)
            run_step([py, "weekly_topics.py", "--game", g], log_cb=log_cb)
            run_step([py, "alert_rule.py", "--game", g], log_cb=log_cb)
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
