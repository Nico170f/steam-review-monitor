"""Interactive Community Manager BI dashboard for Steam review topic triage.

    python3 dashboard.py            # serves http://127.0.0.1:8766
    python3 dashboard.py --port 8800 --open

Reads pre-computed topic labels (outputs/nms_topic_labels.csv.gz and
outputs/hd2_topic_labels.csv.gz, generating the HD2 cache from raw data if absent),
weekly review counts, Steam announcements, update metadata, and hand-label
validation outputs. Uses only the standard library plus pandas (already in
requirements.txt).
"""
import argparse
import csv
import datetime as dt
import json
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

import topics as nms_cb
import topics_hd2 as hd2_cb

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"
OUT = ROOT / "outputs"
UI_FILE = Path(__file__).with_name("dashboard_ui.html")
DAY_SEC = 86400

LOCK = threading.Lock()
_RAW_CACHE = {}


def parse_topic_docs(cb, topics_md):
    """Extract definition, include, and exclude text per topic from the TOPICS markdown table."""
    docs = {
        n: {"name": n, "label": cb.INFO[n]["label"], "team": cb.INFO[n]["team"],
            "definition": "", "include": "", "exclude": ""}
        for n in cb.NAMES
    }
    if topics_md.exists():
        for line in topics_md.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\|\s*`(\w+)`\s*\|(.*)\|\s*$", line)
            if m and m.group(1) in docs:
                cells = [c.strip() for c in m.group(2).split("|")]
                if len(cells) == 4:
                    docs[m.group(1)].update(definition=cells[1], include=cells[2], exclude=cells[3])
    return [docs[n] for n in cb.NAMES]


def read_csv_records(path):
    """Read a CSV into a list of dicts, returning [] if missing."""
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_json_safe(path, default=None):
    """Read a JSON file if it exists, otherwise return default."""
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def clean_num(val):
    """Convert pandas/numpy scalars or NaN into JSON-safe Python types."""
    if pd.isna(val):
        return None
    if hasattr(val, "item"):
        return val.item()
    return val


def load_game_data(key):
    """Load all analytical tables for one game ('nms' or 'hd2')."""
    if key == "nms":
        cb = nms_cb
        updates = pd.read_csv(DATA / "nms_updates.csv")
        windows = [
            {
                "id": r["update"],
                "label": f"{r['update']} ({r['date']})" + (" — Focus" if bool(r["focus"]) else ""),
                "date": r["date"],
                "window_start": r["window_start"],
                "window_end": r["window_end"],
                "focus": bool(r["focus"]),
                "date_source": r["date_source"],
                "raw_file": f"nms_reviews_{r['update'].lower().replace(' ', '_')}.jsonl.gz",
            }
            for _, r in updates.iterrows()
        ]
        default_win = next((w["id"] for w in windows if w["focus"]), windows[0]["id"])
        labels_path = OUT / "nms_topic_labels.csv.gz"
        df = pd.read_csv(labels_path)
        weekly_all = pd.read_csv(DATA / "nms_weekly.csv")
        news = read_csv_records(DATA / "nms_news.csv")
        eval_summary = read_json_safe(OUT / "nms_label_eval.json", {})
        eval_topics = read_csv_records(OUT / "nms_label_eval_topics.csv")
        profile = read_json_safe(OUT / "nms_profile.json", [])
        topics_md = ROOT / "TOPICS_NMS.md"
        title = "No Man's Sky"
        appid = 275850
        subtitle = "Comparison game · 5 update windows"
        alerts = []
    else:
        cb = hd2_cb
        windows = [{
            "id": "120d",
            "label": "120-Day Window (19 Jul – 16 Nov 2026 · Split at EAC & 7.2.0)",
            "date": "2026-10-20",
            "window_start": "2026-07-19",
            "window_end": "2026-11-16",
            "focus": True,
            "date_source": "Easy Anti-Cheat switch + Major update 7.2.0 (20 Oct 2026)",
            "raw_file": "helldivers2_reviews_120d.jsonl.gz",
        }]
        default_win = "120d"
        labels_path = OUT / "hd2_topic_labels.csv.gz"
        if not labels_path.exists():
            raw_df = pd.read_json(RAW / "helldivers2_reviews_120d.jsonl.gz", lines=True, compression="gzip",
                                  convert_dates=False, keep_default_dates=False)
            raw_df["window"] = "120d"
            raw_df = cb.label(raw_df)
            raw_df["created"] = pd.to_datetime(raw_df["timestamp_created"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
            raw_df["playtime_h"] = (raw_df["author"].map(lambda a: (a or {}).get("playtime_at_review") or 0) / 60).round(1)
            tcols = [f"topic_{n}" for n in cb.NAMES]
            cols = ["recommendationid", "window", "created", "language", "voted_up", "votes_up",
                    "weighted_vote_score", "playtime_h", "labelled", *tcols, "update_mention", "n_topics"]
            OUT.mkdir(exist_ok=True)
            raw_df[cols].to_csv(labels_path, index=False)
        df = pd.read_csv(labels_path)
        df["major_update"] = df["window"]
        df["window"] = "120d"
        weekly_all = pd.read_csv(DATA / "helldivers2_weekly.csv")
        news = read_csv_records(DATA / "helldivers2_news.csv")
        eval_summary = read_json_safe(OUT / "hd2_label_eval.json", {})
        eval_topics = read_csv_records(OUT / "hd2_label_eval_topics.csv")
        sample_prof = read_json_safe(OUT / "sample_profile.json", {})
        profile = [sample_prof] if sample_prof else []
        topics_md = ROOT / "TOPICS_HD2.md"
        title = "Helldivers 2"
        appid = 553850
        subtitle = "Main case · 120-day window (7.0.0–7.2.3, Easy Anti-Cheat)"
        alerts_raw = read_csv_records(OUT / "hd2_alerts.csv")
        alerts = []
        for r in alerts_raw:
            raw_ws = (r.get("week_start") or "").strip()
            mapped_ws = raw_ws
            if raw_ws:
                ws_dt = pd.to_datetime(raw_ws, utc=True, errors="coerce")
                if pd.notna(ws_dt):
                    mapped_ws = (ws_dt - pd.to_timedelta(int(ws_dt.day_of_week), unit="D")).strftime("%Y-%m-%d")
            alerts.append({
                "window": r.get("window", ""),
                "week": int(r["week"]) if r.get("week") not in (None, "") else None,
                "alert_week_start": raw_ws,
                "week_start": mapped_ws,
                "weighting": r.get("weighting", "none"),
                "rank": int(r["rank"]) if r.get("rank") not in (None, "") else 99,
                "topic": r.get("topic", ""),
                "score": float(r["score"]) if r.get("score") not in (None, "") else None,
                "stands_out": str(r.get("stands_out", "")).lower() == "true",
                "negative_with_topic": int(r["negative_with_topic"]) if r.get("negative_with_topic") not in (None, "") else 0,
                "complaint_share": float(r["complaint_share"]) if r.get("complaint_share") not in (None, "") else None,
                "history_share": float(r["history_share"]) if r.get("history_share") not in (None, "") else None,
                "ratio": float(r["ratio"]) if r.get("ratio") not in (None, "") else None,
                "rise": float(r["rise"]) if r.get("rise") not in (None, "") else None,
            })

    # Normalize types and precompute week_start (Monday UTC) and after flag per window
    df["voted_up"] = df["voted_up"].astype(bool)
    df["labelled"] = df["labelled"].astype(bool)
    df["update_mention"] = df["update_mention"].astype(bool)
    df["votes_up"] = pd.to_numeric(df["votes_up"], errors="coerce").fillna(0).astype(int)
    df["weighted_vote_score"] = pd.to_numeric(df["weighted_vote_score"], errors="coerce").fillna(0.0)
    df["playtime_h"] = pd.to_numeric(df["playtime_h"], errors="coerce").fillna(0.0)
    df["recommendationid"] = df["recommendationid"].astype(str)
    created_dt = pd.to_datetime(df["created"], utc=True)
    df["week_start"] = (created_dt - pd.to_timedelta(created_dt.dt.day_of_week, unit="D")).dt.strftime("%Y-%m-%d")

    win_dates = {w["id"]: w["date"] for w in windows}
    df["is_after"] = df["created"] >= df["window"].map(win_dates)

    topic_docs = parse_topic_docs(cb, topics_md)
    eval_by_topic = {r["topic"]: r for r in eval_topics}
    for td in topic_docs:
        ev = eval_by_topic.get(td["name"], {})
        td["precision"] = float(ev["precision"]) if ev.get("precision") not in (None, "") else None
        td["recall"] = float(ev["recall"]) if ev.get("recall") not in (None, "") else None
        td["f1"] = float(ev["f1"]) if ev.get("f1") not in (None, "") else None
        td["hand"] = int(ev["hand"]) if ev.get("hand") not in (None, "") else 0

    teams_map = {}
    for td in topic_docs:
        teams_map.setdefault(td["team"], []).append(td["name"])

    versions = read_csv_records(DATA / "helldivers2_updates.csv") if key == "hd2" else []

    return {
        "key": key,
        "name": title,
        "appid": appid,
        "subtitle": subtitle,
        "windows": windows,
        "default_window": default_win,
        "versions": versions,
        "df": df,
        "topic_names": list(cb.NAMES),
        "topic_cols": [f"topic_{n}" for n in cb.NAMES],
        "topic_docs": topic_docs,
        "topic_info": {td["name"]: td for td in topic_docs},
        "teams_map": teams_map,
        "weekly_all": weekly_all.to_dict(orient="records"),
        "news": news,
        "eval_summary": eval_summary,
        "eval_topics": eval_topics,
        "profile": profile,
        "alerts": alerts,
    }


def get_raw_lookup(game_obj, window_id):
    """Lazily load and cache full review texts for a specific game+window."""
    cache_key = (game_obj["key"], window_id)
    with LOCK:
        if cache_key in _RAW_CACHE:
            return _RAW_CACHE[cache_key]
    win = next((w for w in game_obj["windows"] if w["id"] == window_id), None)
    if not win:
        return {}
    path = RAW / win["raw_file"]
    if not path.exists():
        return {}
    end_ts = dt.datetime.fromisoformat(win["window_end"]).replace(tzinfo=dt.timezone.utc).timestamp()
    lookup = {}
    df = pd.read_json(path, lines=True, compression="gzip", convert_dates=False, keep_default_dates=False)
    for row in df.itertuples(index=False):
        rid = str(row.recommendationid)
        tc = int(row.timestamp_created or 0)
        tu = int(row.timestamp_updated or 0)
        lookup[rid] = {
            "review": row.review or "",
            "edited": tu > tc + DAY_SEC,
            "edited_after_window": tu >= end_ts,
            "votes_funny": int(row.votes_funny or 0),
            "comment_count": int(row.comment_count or 0),
            "steam_purchase": bool(row.steam_purchase),
            "primarily_steam_deck": bool(getattr(row, "primarily_steam_deck", False)),
            "refunded": bool(getattr(row, "refunded", False)),
        }
    with LOCK:
        _RAW_CACHE[cache_key] = lookup
    return lookup


def apply_filters(df, window_id, period="all", verdict="all", lang="labelled",
                  update_only=False, week=None, team=None, topic=None, teams_map=None):
    """Apply consistent dashboard filters to a game's labeled review DataFrame."""
    m = df["window"] == window_id
    if period == "before":
        m &= ~df["is_after"]
    elif period == "after":
        m &= df["is_after"]
    if verdict == "negative":
        m &= ~df["voted_up"]
    elif verdict == "positive":
        m &= df["voted_up"]
    if lang == "labelled":
        m &= df["labelled"]
    elif lang in ("english", "schinese"):
        m &= df["language"] == lang
    elif lang == "other":
        m &= ~df["labelled"]
    if update_only:
        m &= df["update_mention"]
    if week:
        m &= df["week_start"] == week
    if topic:
        col = f"topic_{topic}"
        if col in df.columns:
            m &= df[col]
    elif team and teams_map and team in teams_map:
        tcols = [f"topic_{t}" for t in teams_map[team] if f"topic_{t}" in df.columns]
        if tcols:
            m &= df[tcols].any(axis=1)
    return df[m]


def compute_summary(g, params):
    """Compute KPI cards, team triage queue, topic rates, weekly trends, and language breakdown."""
    win_id = params.get("window", g["default_window"])
    if not any(w["id"] == win_id for w in g["windows"]):
        win_id = g["default_window"]
    period = params.get("period", "all")
    verdict = params.get("verdict", "all")
    lang = params.get("lang", "labelled")
    update_only = params.get("update_only") == "1"

    df = g["df"]
    # Unfiltered-verdict window slice for true negative rates (avoids trivial 100%/0% when verdict != 'all')
    win_unfiltered = apply_filters(df, win_id, period=period, verdict="all", lang="all", update_only=update_only)
    sub = apply_filters(df, win_id, period=period, verdict=verdict, lang=lang, update_only=update_only)

    # Before vs After baseline (ignoring period filter so deltas are always visible)
    base_before = apply_filters(df, win_id, period="before", verdict=verdict, lang=lang, update_only=update_only)
    base_after = apply_filters(df, win_id, period="after", verdict=verdict, lang=lang, update_only=update_only)
    win_before_all = apply_filters(df, win_id, period="before", verdict="all", lang="all", update_only=update_only)
    win_after_all = apply_filters(df, win_id, period="after", verdict="all", lang="all", update_only=update_only)

    total_all = int(len(win_unfiltered))
    neg_all = int((~win_unfiltered["voted_up"]).sum()) if total_all else 0
    lab_sub = sub[sub["labelled"]]
    lab_n = int(len(lab_sub))
    any_topic_n = int((lab_sub["n_topics"] > 0).sum()) if lab_n else 0
    pos_with_topic = int(((lab_sub["voted_up"]) & (lab_sub["n_topics"] > 0)).sum()) if lab_n else 0
    neg_lab = lab_sub[~lab_sub["voted_up"]]
    neg_lab_n = int(len(neg_lab))

    counts = {
        "verdict_filter": verdict,
        "total_all": total_all,
        "negative_all": neg_all,
        "positive_all": total_all - neg_all,
        "negative_share_all": round(neg_all / total_all, 4) if total_all else None,
        "filtered_rows": int(len(sub)),
        "labelled_rows": lab_n,
        "labelled_coverage": round(lab_n / total_all, 4) if (lang in ("all", "labelled") and total_all) else None,
        "any_topic_count": any_topic_n,
        "any_topic_share": round(any_topic_n / lab_n, 4) if lab_n else None,
        "positive_with_topic": pos_with_topic,
        "update_mention_count": int(lab_sub["update_mention"].sum()) if lab_n else 0,
        "update_mention_share": round(float(lab_sub["update_mention"].mean()), 4) if lab_n else None,
        "before_reviews": int(len(win_before_all)),
        "after_reviews": int(len(win_after_all)),
        "before_neg_share": round(float((~win_before_all["voted_up"]).mean()), 4) if len(win_before_all) else None,
        "after_neg_share": round(float((~win_after_all["voted_up"]).mean()), 4) if len(win_after_all) else None,
    }

    # Before/after labelled frames for topic & team deltas
    lab_before = base_before[base_before["labelled"]]
    lab_after = base_after[base_after["labelled"]]
    n_before = len(lab_before)
    n_after = len(lab_after)
    total_helpful_lab = float(lab_sub["votes_up"].sum()) if lab_n else 0.0

    # Topic stats
    topics_out = []
    for td in g["topic_docs"]:
        tname = td["name"]
        col = f"topic_{tname}"
        hit = lab_sub[col] if lab_n else pd.Series(dtype=bool)
        cnt = int(hit.sum()) if lab_n else 0
        share = cnt / lab_n if lab_n else 0.0
        b_share = float(lab_before[col].mean()) if n_before else 0.0
        a_share = float(lab_after[col].mean()) if n_after else 0.0
        neg_share = float(neg_lab[col].mean()) if neg_lab_n else 0.0
        pos_sub = lab_sub[lab_sub["voted_up"]] if lab_n else pd.DataFrame()
        pos_share = float(pos_sub[col].mean()) if len(pos_sub) else 0.0
        helpful = int(lab_sub.loc[hit, "votes_up"].sum()) if cnt else 0
        avg_play = round(float(lab_sub.loc[hit, "playtime_h"].median()), 1) if cnt else None
        topics_out.append({
            "name": tname,
            "label": td["label"],
            "team": td["team"],
            "definition": td["definition"],
            "count": cnt,
            "share": round(share, 4),
            "before_share": round(b_share, 4),
            "after_share": round(a_share, 4),
            "delta_pp": round((a_share - b_share) * 100, 2),
            "neg_share": round(neg_share, 4),
            "pos_share": round(pos_share, 4),
            "helpful_votes": helpful,
            "median_playtime_h": avg_play,
            "precision": td["precision"],
            "recall": td["recall"],
            "f1": td["f1"],
        })

    # Team triage aggregation (deduplicated per review across a team's topics)
    teams_raw = []
    for team, tnames in g["teams_map"].items():
        tcols = [f"topic_{t}" for t in tnames]
        hit = lab_sub[tcols].any(axis=1) if lab_n else pd.Series(dtype=bool)
        cnt = int(hit.sum()) if lab_n else 0
        share = cnt / lab_n if lab_n else 0.0
        b_share = float(lab_before[tcols].any(axis=1).mean()) if n_before else 0.0
        a_share = float(lab_after[tcols].any(axis=1).mean()) if n_after else 0.0
        neg_share = float(neg_lab[tcols].any(axis=1).mean()) if neg_lab_n else 0.0
        helpful = int(lab_sub.loc[hit, "votes_up"].sum()) if cnt else 0
        helpful_share = helpful / total_helpful_lab if total_helpful_lab > 0 else 0.0
        surge = max(0.0, a_share - b_share)
        teams_raw.append({
            "team": team,
            "topics": tnames,
            "count": cnt,
            "share": round(share, 4),
            "neg_share": round(neg_share, 4),
            "before_share": round(b_share, 4),
            "after_share": round(a_share, 4),
            "delta_pp": round((a_share - b_share) * 100, 2),
            "helpful_votes": helpful,
            "helpful_share": round(helpful_share, 4),
            # Raw composite for CM triage: 50% complaint volume + 30% helpful-vote share + 20% post-update surge
            "_raw_score": 0.50 * share + 0.30 * helpful_share + 0.20 * surge,
        })

    max_raw = max((r["_raw_score"] for r in teams_raw), default=0.0) or 1.0
    for r in teams_raw:
        r["priority_score"] = round(100 * r.pop("_raw_score") / max_raw, 1) if r["count"] else 0.0
    teams_out = sorted(teams_raw, key=lambda r: (-r["priority_score"], -r["count"]))

    # Weekly topic trends within the selected window
    weekly_rows = []
    if len(win_unfiltered):
        # Compute per-week all-language volume and labelled topic rates
        win_sub_for_week = apply_filters(df, win_id, period="all", verdict=verdict, lang=lang, update_only=update_only)
        all_for_week = apply_filters(df, win_id, period="all", verdict="all", lang="all", update_only=update_only)
        wk_all_grp = all_for_week.groupby("week_start").agg(
            reviews=("voted_up", "size"),
            negative=("voted_up", lambda s: int((~s).sum())),
        )
        wk_sub_grp = win_sub_for_week[win_sub_for_week["labelled"]].groupby("week_start")
        for wk in sorted(wk_all_grp.index):
            r_all = wk_all_grp.loc[wk]
            rev_n = int(r_all["reviews"])
            neg_n = int(r_all["negative"])
            if wk in wk_sub_grp.groups:
                g_wk = wk_sub_grp.get_group(wk)
                lab_wk_n = int(len(g_wk))
                any_t = round(float((g_wk["n_topics"] > 0).mean()), 4)
                t_shares = {t: round(float(g_wk[f"topic_{t}"].mean()), 4) for t in g["topic_names"]}
                t_counts = {t: int(g_wk[f"topic_{t}"].sum()) for t in g["topic_names"]}
            else:
                lab_wk_n = 0
                any_t = None
                t_shares = {t: None for t in g["topic_names"]}
                t_counts = {t: 0 for t in g["topic_names"]}
            weekly_rows.append({
                "week_start": wk,
                "reviews": rev_n,
                "negative": neg_n,
                "positive": rev_n - neg_n,
                "negative_share": round(neg_n / rev_n, 4) if rev_n else None,
                "labelled": lab_wk_n,
                "any_topic_share": any_t,
                "topics": t_shares,
                "counts": t_counts,
            })

    # Language breakdown: counts from current filter, negative_share from unfiltered verdict
    lang_base = apply_filters(df, win_id, period=period, verdict=verdict, lang="all", update_only=update_only)
    lang_rows = []
    if len(lang_base):
        total_lang_sel = len(lang_base)
        lg = lang_base.groupby("language").agg(
            reviews=("voted_up", "size"),
            labelled=("labelled", "any"),
        ).sort_values("reviews", ascending=False)
        lg_unfiltered = win_unfiltered.groupby("language")["voted_up"].agg(
            lambda s: round(float((~s).mean()), 4)
        ).to_dict()
        for lname, row in lg.head(8).iterrows():
            rev_cnt = int(row["reviews"])
            lang_rows.append({
                "language": lname,
                "reviews": rev_cnt,
                "selection_share": round(rev_cnt / total_lang_sel, 4),
                "negative_share": lg_unfiltered.get(lname),
                "labelled": bool(row["labelled"]),
            })

    win_meta = next(w for w in g["windows"] if w["id"] == win_id)
    return {
        "game": g["key"],
        "window": win_meta,
        "counts": counts,
        "teams": teams_out,
        "topics": sorted(topics_out, key=lambda r: (-r["count"], r["name"])),
        "weekly": weekly_rows,
        "languages": lang_rows,
    }


def query_reviews(g, params):
    """Return paginated reviews matching the active filters and search text."""
    win_id = params.get("window", g["default_window"])
    if not any(w["id"] == win_id for w in g["windows"]):
        win_id = g["default_window"]
    period = params.get("period", "all")
    verdict = params.get("verdict", "all")
    lang = params.get("lang", "labelled")
    update_only = params.get("update_only") == "1"
    week = params.get("week") or None
    team = params.get("team") or None
    topic = params.get("topic") or None
    q = (params.get("q") or "").strip().lower()
    sort = params.get("sort", "helpful")
    try:
        limit = min(50, max(1, int(params.get("limit", 20))))
    except (ValueError, TypeError):
        limit = 20
    try:
        offset = max(0, int(params.get("offset", 0)))
    except (ValueError, TypeError):
        offset = 0

    sub = apply_filters(
        g["df"], win_id, period=period, verdict=verdict, lang=lang,
        update_only=update_only, week=week, team=team, topic=topic, teams_map=g["teams_map"],
    )

    if sort == "newest":
        sub = sub.sort_values(["created", "votes_up"], ascending=[False, False])
    elif sort == "oldest":
        sub = sub.sort_values(["created", "votes_up"], ascending=[True, False])
    elif sort == "topics":
        sub = sub.sort_values(["n_topics", "votes_up"], ascending=[False, False])
    elif sort == "playtime":
        sub = sub.sort_values(["playtime_h", "votes_up"], ascending=[False, False])
    else:
        sub = sub.sort_values(["votes_up", "weighted_vote_score"], ascending=[False, False])

    raw_lookup = get_raw_lookup(g, win_id)

    if q:
        keep_idx = []
        for idx, rid in zip(sub.index, sub["recommendationid"]):
            txt = (raw_lookup.get(rid, {}).get("review") or "").lower()
            if q in txt:
                keep_idx.append(idx)
        sub = sub.loc[keep_idx]

    total = int(len(sub))
    page = sub.iloc[offset:offset + limit]
    items = []
    for _, r in page.iterrows():
        rid = r["recommendationid"]
        extra = raw_lookup.get(rid, {})
        matched = [t for t in g["topic_names"] if bool(r[f"topic_{t}"])]
        teams = sorted({g["topic_info"][t]["team"] for t in matched})
        items.append({
            "id": rid,
            "created": r["created"],
            "is_after": bool(r["is_after"]),
            "language": r["language"],
            "voted_up": bool(r["voted_up"]),
            "votes_up": int(r["votes_up"]),
            "playtime_h": clean_num(r["playtime_h"]),
            "labelled": bool(r["labelled"]),
            "update_mention": bool(r["update_mention"]),
            "topics": matched,
            "teams": teams,
            "review": extra.get("review", "(review text unavailable)"),
            "edited": bool(extra.get("edited", False)),
            "edited_after_window": bool(extra.get("edited_after_window", False)),
            "refunded": bool(extra.get("refunded", False)),
            "steam_deck": bool(extra.get("primarily_steam_deck", False)),
        })
    return {"total": total, "offset": offset, "limit": limit, "items": items}


def build_state():
    """Load both games once into memory on server startup."""
    return {
        "nms": load_game_data("nms"),
        "hd2": load_game_data("hd2"),
    }


def make_handler(games):
    """Create the HTTP handler bound to preloaded game datasets."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_bytes(self, code, body, ctype="application/json"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            parsed = urlparse(self.path)
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if parsed.path == "/":
                if not UI_FILE.exists():
                    return self.send_bytes(500, '{"error": "dashboard_ui.html not found"}')
                return self.send_bytes(200, UI_FILE.read_text(encoding="utf-8"), "text/html")

            if parsed.path == "/api/meta":
                meta = {}
                for k, g in games.items():
                    meta[k] = {
                        "key": g["key"],
                        "name": g["name"],
                        "appid": g["appid"],
                        "subtitle": g["subtitle"],
                        "windows": g["windows"],
                        "default_window": g["default_window"],
                        "versions": g["versions"],
                        "topics": g["topic_docs"],
                        "teams": list(g["teams_map"].keys()),
                        "weekly_all": g["weekly_all"],
                        "news": g["news"],
                        "eval_summary": g["eval_summary"],
                        "eval_topics": g["eval_topics"],
                        "profile": g["profile"],
                        "alerts": g["alerts"],
                    }
                return self.send_bytes(200, json.dumps(meta, ensure_ascii=False))

            gkey = qs.get("game", "hd2")
            if gkey not in games:
                return self.send_bytes(400, '{"error": "unknown game"}')
            g = games[gkey]

            if parsed.path == "/api/summary":
                payload = compute_summary(g, qs)
                return self.send_bytes(200, json.dumps(payload, ensure_ascii=False))
            if parsed.path == "/api/reviews":
                payload = query_reviews(g, qs)
                return self.send_bytes(200, json.dumps(payload, ensure_ascii=False))

            return self.send_bytes(404, '{"error": "not found"}')

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8766, help="Port to bind on 127.0.0.1 (default: 8766)")
    ap.add_argument("--open", action="store_true", help="Open the dashboard in the default browser")
    args = ap.parse_args()

    print("Loading Steam review monitor datasets...")
    games = build_state()
    url = f"http://127.0.0.1:{args.port}"
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(games))
    print(f"Steam Review Monitor Dashboard ready at {url}  (Ctrl+C to stop)")
    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
