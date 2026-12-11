"""Coding sheet for the No Man's Sky ground truth (see NMS_TEST_PLAN.md).

    python3 make_nms_coding_sheet.py

Built from the Steam post text only (data/raw/nms_news.jsonl.gz); it reads no alert output.
Writes data/labels/nms_patch_coding.md   one section per candidate post, with its cleaned text, to read
       data/labels/nms_patch_coding.csv  one row per candidate, to fill in: is_version, and for each
                                         topic in TOPICS.md "headline", "listed" or empty, plus a quote
"""
import csv
import datetime as dt
import gzip
import json
import re
from pathlib import Path

import topics

OUT = Path("data/labels")
END_DAYS = 7  # versions with fewer days than this left in their window are excluded (protocol)

# Candidate posts per window, from the titles. status: version, decide (coders decide from the text),
# not_version (announcement or trailer). Same-day posts listed together are one version.
CANDIDATES = [
    ("Foundation", "foundation", ["The Foundation Update is here"], "version"),
    ("Foundation", "1.12", ["Patch 1.12"], "version"),
    ("Foundation", "1.13", ["Patch 1.13"], "version"),
    ("Atlas Rises", "1.3", ["Update 1.3: Atlas Rises - Out Now", "Update 1.3: Atlas Rises - Coming Soon"], "version"),
    ("Atlas Rises", "1.31", ["Atlas Rises Patch 1.31"], "version"),
    ("Atlas Rises", "1.32", ["Atlas Rises Patch 1.32"], "version"),
    ("Atlas Rises", "1.33", ["Atlas Rises Patch 1.33 Live"], "version"),
    ("Atlas Rises", "1.34", ["Atlas Rises Patch 1.34"], "version"),
    ("Atlas Rises", "1.35", ["Atlas Rises Patch 1.35"], "version"),
    ("Atlas Rises", "1.37", ["Atlas Rises Patch 1.37"], "version"),
    ("Atlas Rises", "1.38", ["Atlas Rises Patch 1.38"], "version"),
    ("NEXT", "1.51", ["NEXT Update 1.51"], "version"),
    ("NEXT", "1.52", ["NEXT Update 1.52"], "version"),
    ("NEXT", "1.53", ["NEXT Update 1.53"], "version"),
    ("NEXT", "1.54", ["NEXT Update 1.54"], "version"),
    ("NEXT", "1.57", ["NEXT Update 1.57"], "version"),
    ("NEXT", "1.59", ["Development Update - 1.59"], "version"),
    ("NEXT", "1.60", ["Development Update - 1.60"], "version"),
    ("NEXT", "1.61", ["Development Update - 1.61"], "version"),
    ("NEXT", "dev_update_5", ["Development Update 5"], "decide"),
    ("NEXT", "dev_update_6", ["Developer Update 6"], "decide"),
    ("Beyond", "beyond", ["No Man's Sky BEYOND - OUT NOW!"], "version"),
    ("Beyond", "dev_update_2", ["Development Update 2"], "decide"),
    ("Expeditions", "expeditions", ["No Man's Sky Expeditions Update"], "version"),
    ("Expeditions", "mass_effect", ["No Man's Sky x Mass Effect"], "decide"),
]
NOT_VERSIONS = ["Foundation Update Incoming", "No Man's Sky NEXT Multiplayer and Release Date",
                "No Man's Sky NEXT Trailer", "No Man's Sky BEYOND Release Announce",
                "No Man's Sky BEYOND Launch Trailer"]


def day(r):
    v = r["date"]
    return dt.datetime.fromtimestamp(v, dt.timezone.utc).date() if isinstance(v, (int, float)) else dt.date.fromisoformat(str(v)[:10])


def clean(text):
    """Steam BBCode to plain text."""
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"\[img\].*?\[/img\]|\{STEAM_CLAN_IMAGE\}\S*", "", t, flags=re.S)
    t = re.sub(r"\[url=[^\]]*\](.*?)\[/url\]", r"\1", t, flags=re.S)
    t = re.sub(r"\[\*\]", "\n- ", t)
    t = re.sub(r"\[/?(p|h\d|list|olist)\]", "\n", t)
    t = re.sub(r"\[/?[a-z0-9]+(=[^\]]*)?\]", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def main():
    posts = {}
    for line in gzip.open("data/raw/nms_news.jsonl.gz"):
        r = json.loads(line)
        posts.setdefault(r["title"].strip(), r)  # the feed lists each post twice; keep one
    windows = {w["update"]: w for w in csv.DictReader(open("data/nms_updates.csv"))}
    names = list(topics.NAMES)

    rows, md = [], ["# No Man's Sky coding sheet", "",
                    "Built from the Steam post text only. Code each version in `nms_patch_coding.csv` "
                    "(rules in `NMS_TEST_PLAN.md`, topics in `TOPICS.md`). Do not open any No Man's Sky alert output.", ""]
    for window, vid, titles, status in CANDIDATES:
        found = [posts[t] for t in titles]
        d = min(day(p) for p in found)
        left = (dt.date.fromisoformat(windows[window]["window_end"]) - d).days
        if left < END_DAYS:
            status = f"excluded: {left} days left in the window" + (" (if a version)" if status == "decide" else "")
        rows.append({"id": vid, "window": window, "date": d.isoformat(), "titles": " + ".join(titles),
                     "status": status, "is_version": "yes" if status == "version" else "",
                     **{n: "" for n in names}, "quotes": "", "notes": ""})
        md += [f"## {vid} · {window} · {d.isoformat()} · {status}", ""]
        for p in found:
            md += [f"### {p['title']}", "", p.get("url", ""), "", clean(p.get("contents") or ""), ""]
    md += ["## Not versions (announcements and trailers)", ""] + [f"- {t}" for t in NOT_VERSIONS] + [
        "- NEXT launch (24 Jul 2018): no Steam post; left out of the score (protocol)", ""]

    OUT.mkdir(exist_ok=True)
    with open(OUT / "nms_patch_coding.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT / "nms_patch_coding.md").write_text("\n".join(md))
    print(f"{len(rows)} candidates: " + ", ".join(f"{r['id']} ({r['status']})" for r in rows))


if __name__ == "__main__":
    main()
