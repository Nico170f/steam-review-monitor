"""Collect Steam review data for the BI team project (standard library only).

Commands
  weekly   review counts per week (all and negative), one small request per week and type
  news     the game's official announcements, with patch-note tags and dates
  reviews  every review created in a date window, written as gzipped JSON lines

Examples
  python src/collect_steam.py weekly  --appid 553850 --weeks 26 --out data/helldivers2_weekly.csv
  python src/collect_steam.py news    --appid 553850 --out data/helldivers2_news.csv --contents data/raw/helldivers2_news.jsonl.gz
  python src/collect_steam.py reviews --appid 553850 --days 90 --out data/raw/helldivers2_reviews.jsonl.gz
  python src/collect_steam.py weekly  --appid 275850 --start 2016-08-08 --end 2026-11-23 --out data/nms_weekly.csv
  python src/collect_steam.py news    --appid 275850 --all --out data/nms_news.csv
  python src/collect_steam.py reviews --appid 275850 --start 2018-05-01 --end 2018-11-01 --out data/raw/nms_reviews_next.jsonl.gz

--start and --end are UTC dates (YYYY-MM-DD); --end is exclusive. Without them, windows count back from now.

Source: IUserReviewsService/GetAppReviews and ISteamNews/GetNewsForApp, both public and keyless.
Privacy: the author's steamid is dropped at collection time. We keep only the review, its votes,
its language and the author's playtime and review count (Week 9 lecture p.33, data minimization).
"""
import argparse, csv, datetime as dt, gzip, http.client, json, os, sys, time, urllib.error, urllib.parse, urllib.request

UA = {"User-Agent": "cau-bi-course-project (student research)"}
REVIEWS = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/?input_json="
NEWS = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
PAUSE = 1.0  # seconds between requests; keyless callers share a rate limit


def get(url, tries=6):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:  # 429 = rate limit, 5xx = Steam having trouble
            if (e.code == 429 or e.code >= 500) and i < tries - 1:
                time.sleep(30 * (i + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            if i < tries - 1:  # network blips: timeouts, resets, DNS failures
                print("retrying after", repr(e), file=sys.stderr)
                time.sleep(10 * 2 ** i)
                continue
            raise


def review_page(appid, start, end, cursor="*", n=100, review_type=0):
    q = {"appid": appid, "filter": 1, "languages": ["all"], "num_per_page": n, "cursor": cursor,
         "review_type": review_type, "purchase_type": 1, "filter_offtopic_activity": False,
         "date_range_start": int(start), "date_range_end": int(end)}
    return get(REVIEWS + urllib.parse.quote(json.dumps(q)))["response"]


def to_ts(d):
    return int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp())


def window(a, default_days):
    end = to_ts(a.end) if a.end else int(time.time())
    start = to_ts(a.start) if a.start else end - default_days * 86400
    return start, end


def day(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).date().isoformat()


def cmd_weekly(a):
    start, end = window(a, a.weeks * 7)
    fields = ["week_start", "week_end", "reviews", "negative", "negative_share"]
    done = set()
    if a.resume and os.path.exists(a.out):  # keep the weeks already written, pull the rest
        with open(a.out, newline="") as f:
            done = {r["week_start"] for r in csv.DictReader(f)}
    with open(a.out, "a" if done else "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if not done:
            w.writeheader()
        for s in range(start, end, 7 * 86400):
            if day(s) in done:
                continue
            e = min(s + 7 * 86400, end)
            total = review_page(a.appid, s, e, n=1).get("total_matching", 0); time.sleep(PAUSE)
            neg = review_page(a.appid, s, e, n=1, review_type=2).get("total_matching", 0); time.sleep(PAUSE)
            row = {"week_start": day(s), "week_end": day(e), "reviews": total, "negative": neg,
                   "negative_share": round(neg / total, 4) if total else ""}
            w.writerow(row); f.flush()  # each week is saved as soon as it is pulled
            print(row, file=sys.stderr)


def cmd_news(a):
    url = f"{NEWS}?appid={a.appid}&count={a.count}&feeds=steam_community_announcements"
    items, seen, enddate = [], set(), None
    while True:  # with --all, page back in time until the feed runs out
        batch = get(url + (f"&enddate={enddate}" if enddate else ""))["appnews"]["newsitems"]
        batch = [n for n in batch if n["gid"] not in seen]
        seen.update(n["gid"] for n in batch); items += batch
        if not a.all or not batch:
            break
        enddate = min(n["date"] for n in batch) - 1; time.sleep(PAUSE)
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["date", "title", "is_patchnotes", "url"])
        for n in items:
            w.writerow([day(n["date"]), n["title"], "patchnotes" in (n.get("tags") or []), n["url"]])
    if a.contents:  # full post text, for coding what each update changed
        with gzip.open(a.contents, "wt", encoding="utf-8") as f:
            for n in items:
                f.write(json.dumps({"date": day(n["date"]), "gid": n["gid"], "title": n["title"], "tags": n.get("tags") or [],
                                    "url": n["url"], "contents": n.get("contents", "")}, ensure_ascii=False) + "\n")
    print(len(items), "announcements", file=sys.stderr)


def cmd_reviews(a):
    start, end = window(a, a.days)
    cursor, seen, pages = "*", set(), 0
    with gzip.open(a.out, "wt", encoding="utf-8") as f:
        while True:
            r = review_page(a.appid, start, end, cursor=cursor); pages += 1
            batch = r.get("reviews", [])
            new = 0
            for x in batch:
                if x["recommendationid"] in seen:
                    continue
                seen.add(x["recommendationid"]); new += 1
                au = x.get("author", {})
                x["author"] = {k: au.get(k) for k in ("num_reviews", "playtime_forever", "playtime_at_review")}
                x["appid"] = a.appid
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
            if pages % 20 == 0:
                print(pages, "pages,", len(seen), "reviews", file=sys.stderr)
            if not batch or new == 0 or r.get("cursor") in (None, cursor):
                break
            cursor = r["cursor"]; time.sleep(PAUSE)
    meta = {"appid": a.appid, "window_start_utc": day(start), "window_end_utc": day(end),
            "collected_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "reviews": len(seen), "pages": pages}
    with open(a.out.replace(".jsonl.gz", "_meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print(meta, file=sys.stderr)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("weekly", "news", "reviews"):
        s = sub.add_parser(name); s.add_argument("--appid", type=int, required=True); s.add_argument("--out", required=True)
        if name != "news":
            s.add_argument("--start"); s.add_argument("--end")
    sub.choices["weekly"].add_argument("--weeks", type=int, default=26)
    sub.choices["weekly"].add_argument("--resume", action="store_true", help="skip weeks already in --out")
    sub.choices["news"].add_argument("--count", type=int, default=100)
    sub.choices["news"].add_argument("--all", action="store_true", help="page back through every announcement")
    sub.choices["news"].add_argument("--contents", help="also save each post's full text to this .jsonl.gz")
    sub.choices["reviews"].add_argument("--days", type=int, default=90)
    a = p.parse_args()
    {"weekly": cmd_weekly, "news": cmd_news, "reviews": cmd_reviews}[a.cmd](a)
