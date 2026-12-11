"""Score both frozen alert rules once on No Man's Sky, as fixed in NMS_TEST_PLAN.md.

    .venv/bin/python score_nms.py

Rules, as committed in 9ed402d: the weekly rule (alert_rule.py, unweighted) and the daily monitor
(monitor.py). Ground truth: data/nms_patch_topics.csv, fixed after two independent checks.

Reads  outputs/nms_alerts.csv, outputs/nms_weekly_baseline.csv     weekly rule
       outputs/nms_monitor_updates.csv, outputs/nms_monitor_episodes.csv  monitor
       data/nms_patch_topics.csv, data/labels/nms_patch_coding.csv, data/raw/nms_news.jsonl.gz
Writes outputs/nms_score.csv    one row per version and rule
       outputs/nms_score.json   totals, chance levels and tests against chance per rule and count
"""
import datetime as dt
import gzip
import json
from pathlib import Path

import pandas as pd

import topics

OUT = Path("outputs")
N_TOPICS = len(topics.NAMES)  # 14
SECONDARY_DAYS = 7  # secondary count: drop versions with another version in the 7 days before
NO_POST_DAYS = 3    # monitor: a rising episode with no Steam post in the 3 days before is "with no update"


def poisson_binomial_tail(ps, k):
    """P(at least k successes) for independent trials with success probabilities ps, exactly."""
    dist = [1.0]
    for p in ps:
        new = [0.0] * (len(dist) + 1)
        for i, q in enumerate(dist):
            new[i] += q * (1 - p)
            new[i + 1] += q * p
        dist = new
    return sum(dist[k:])


def versions():
    sheet = pd.read_csv("data/labels/nms_patch_coding.csv", dtype=str)
    truth = pd.read_csv("data/nms_patch_topics.csv", dtype=str)
    v = sheet[sheet["id"].isin(truth["version"])][["id", "window", "date", "titles"]].rename(columns={"id": "version"})
    v["post"] = v["titles"].str.split(" \\+ ").str[0]  # same-day posts: the first title is the launch post
    v["kind"] = v["version"].map(truth.drop_duplicates("version").set_index("version")["kind"])
    v["date"] = pd.to_datetime(v["date"])
    # earlier versions: every post that ships changes (coded or excluded) and the NEXT launch
    shipped = list(pd.to_datetime(sheet["date"])) + [pd.Timestamp("2018-07-24")]
    v["follows_version"] = v["date"].map(lambda d: any(0 < (d - e).days <= SECONDARY_DAYS for e in shipped))
    for role in ("headline", "changed"):
        t = truth if role == "changed" else truth[truth["role"] == "headline"]
        v[role] = v["version"].map(t.groupby("version")["topic"].agg(set))
    return v.reset_index(drop=True)


def full_weeks():
    b = pd.read_csv(OUT / "nms_weekly_baseline.csv")
    b = b[b["days"] >= 7]
    return b[["window", "week_start"]].assign(start=lambda d: pd.to_datetime(d["week_start"]))


def weekly_top(v, weeks, alerts):
    """Top unweighted alert in the full week of the window that contains the version's date."""
    w = weeks[(weeks["window"] == v.window) & (weeks["start"] <= v.date) & (v.date < weeks["start"] + pd.Timedelta(days=7))]
    if w.empty:
        return None, [], "no full week"
    wk = w["week_start"].iloc[0]
    ranked = alerts[(alerts["window"] == v.window) & (alerts["week_start"] == wk)].sort_values("rank")["topic"].tolist()
    return (ranked[0] if ranked else None), ranked, wk


def monitor_top(v, rep):
    r = rep[(rep["post"] == v.post) & (pd.to_datetime(rep["post_date"]).dt.normalize() == v.date)]
    if r.empty:
        raise SystemExit(f"no monitor report for {v.version} ({v.post})")
    rising = r[r["moved"] == "rising"].sort_values("z", ascending=False)["topic"].tolist()
    falling = set(r[r["moved"] == "falling"]["topic"])
    return (rising[0] if rising else None), rising, falling


def totals(s):
    out = {}
    counts = {"primary": s, "secondary": s[~s["follows_version"]]}
    for cname, c in counts.items():
        for part, d in (("all", c), ("major", c[c["kind"] == "major"]), ("patch", c[c["kind"] == "patch"])):
            ps_s, ps_l = list(d["chance_strict"]), list(d["chance_lenient"])
            hs, hl = int(d["strict_hit"].sum()), int(d["lenient_hit"].sum())
            out[f"{cname}_{part}"] = {
                "versions": len(d), "versions_with_alert": int(d["top_alert"].notna().sum()),
                "strict_hits": hs, "expected_strict_by_chance": round(sum(ps_s), 2),
                "p_strict_vs_chance": round(poisson_binomial_tail(ps_s, hs), 3),
                "lenient_hits": hl, "expected_lenient_by_chance": round(sum(ps_l), 2),
                "p_lenient_vs_chance": round(poisson_binomial_tail(ps_l, hl), 3),
                "headline_in_top3": int(d["headline_in_top3"].sum()),
                "strict_hit_versions": list(d[d["strict_hit"]]["version"]),
                "lenient_hit_versions": list(d[d["lenient_hit"]]["version"]),
            }
    return out


def main():
    v = versions()
    weeks = full_weeks()
    alerts = pd.read_csv(OUT / "nms_alerts.csv")
    alerts = alerts[alerts["weighting"] == "none"]
    rep = pd.read_csv(OUT / "nms_monitor_updates.csv")

    rows = []
    for x in v.itertuples():
        base = {"version": x.version, "window": x.window, "date": x.date.date().isoformat(), "kind": x.kind,
                "follows_version": bool(x.follows_version), "headline_topics": ";".join(sorted(x.headline)),
                "changed_topics": ";".join(sorted(x.changed)),
                "chance_strict": len(x.headline) / N_TOPICS, "chance_lenient": len(x.changed) / N_TOPICS}
        top, ranked, wk = weekly_top(x, weeks, alerts)
        rows.append({**base, "rule": "weekly", "where": wk, "top_alert": top, "top3": ";".join(ranked[:3]),
                     "strict_hit": top in x.headline, "lenient_hit": top in x.changed,
                     "headline_in_top3": bool(set(ranked[:3]) & x.headline), "fix_confirmed": ""})
        top, rising, falling = monitor_top(x, rep)
        rows.append({**base, "rule": "monitor", "where": x.post, "top_alert": top, "top3": ";".join(rising[:3]),
                     "strict_hit": top in x.headline, "lenient_hit": top in x.changed,
                     "headline_in_top3": bool(set(rising[:3]) & x.headline),
                     "fix_confirmed": ";".join(sorted(falling & x.changed))})
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "nms_score.csv", index=False)

    result = {r: totals(s[s["rule"] == r]) for r in ("weekly", "monitor")}

    # Alerts with no update. Weekly: alerts in full weeks with no post that ships changes (the coded
    # versions, the three excluded ones and the NEXT launch). Monitor: rising episodes with no Steam
    # post of any kind in the 3 days before they start.
    sheet = pd.read_csv("data/labels/nms_patch_coding.csv", dtype=str)
    ship_dates = list(pd.to_datetime(sheet["date"])) + [pd.Timestamp("2018-07-24")]
    wk_has_version = weeks.apply(lambda w: any(w.start <= d < w.start + pd.Timedelta(days=7) for d in ship_dates), axis=1)
    quiet = weeks[~wk_has_version]
    qa = alerts.merge(quiet[["window", "week_start"]], on=["window", "week_start"])
    result["weekly"]["alerts_total"] = len(alerts)
    result["weekly"]["full_weeks"] = len(weeks)
    result["weekly"]["weeks_without_version"] = len(quiet)
    result["weekly"]["alerts_in_weeks_without_version"] = qa[["window", "week_start", "topic"]].to_dict("records")

    posts = sorted({dt.date.fromisoformat(str(json.loads(l)["date"])[:10])
                    for l in gzip.open("data/raw/nms_news.jsonl.gz")})
    eps = pd.read_csv(OUT / "nms_monitor_episodes.csv")
    rise = eps[eps["direction"] == "rising"].copy()
    rise["start_d"] = pd.to_datetime(rise["start"]).dt.date
    rise["post_in_3_days_before"] = rise["start_d"].map(
        lambda d: any(0 <= (d - p).days <= NO_POST_DAYS for p in posts))
    result["monitor"]["rising_episodes"] = len(rise)
    result["monitor"]["rising_with_no_post_3_days_before"] = rise[~rise["post_in_3_days_before"]][
        ["window", "topic", "start"]].to_dict("records")
    result["monitor"]["versions_with_fix_confirmed"] = int((s[s["rule"] == "monitor"]["fix_confirmed"] != "").sum())

    (OUT / "nms_score.json").write_text(json.dumps(result, indent=1, default=str))
    cols = ["rule", "version", "kind", "follows_version", "where", "top_alert", "top3", "headline_topics",
            "strict_hit", "lenient_hit", "headline_in_top3", "fix_confirmed"]
    print(s[cols].to_string(index=False))
    for r in ("weekly", "monitor"):
        for k in ("primary_all", "secondary_all", "primary_major", "primary_patch"):
            t = result[r][k]
            print(f"{r:8} {k:14} n={t['versions']:2} alerts={t['versions_with_alert']:2} "
                  f"strict={t['strict_hits']} (chance {t['expected_strict_by_chance']}, p={t['p_strict_vs_chance']}) "
                  f"lenient={t['lenient_hits']} (chance {t['expected_lenient_by_chance']}, p={t['p_lenient_vs_chance']}) "
                  f"top3={t['headline_in_top3']}")
    print(json.dumps({k: result["weekly"][k] for k in ("alerts_total", "full_weeks", "weeks_without_version",
                                                         "alerts_in_weeks_without_version")}, default=str))
    print(json.dumps({k: result["monitor"][k] for k in ("rising_episodes", "rising_with_no_post_3_days_before",
                                                          "versions_with_fix_confirmed")}, default=str))


if __name__ == "__main__":
    main()
