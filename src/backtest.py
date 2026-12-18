"""Backtest the weekly topic alerts against the Helldivers 2 patch notes.

    .venv/bin/python src/backtest.py                    reviews dated by their last edit (default)
    .venv/bin/python src/backtest.py --date created     reviews dated by when they were first posted
    .venv/bin/python src/backtest.py --series team      on the team's weekly series from weekly_topics.py
    .venv/bin/python src/backtest.py --rule team        the team's alert rule (alert_rule.py) on the team
                                                    series: the pipeline the dashboard shows

Primary outcome (fixed in the proposal): for how many updates does the top alert in the week of
the update match a topic the update changed? Also: how many alerts fire in weeks with no update.

Reads  data/raw/helldivers2_reviews_120d.jsonl.gz   reviews (19 Jul to 16 Nov 2026)
       data/helldivers2_updates.csv                the nine versions (3 major, 6 patch)
       data/helldivers2_patch_topics.csv           topics each version changed, coded from the
                                                   notes before any alert was computed
       data/helldivers2_news.csv                   every announcement, to explain quiet-week alerts
Writes outputs/hd2_backtest_weekly.csv    week x weighting x topic: reviews, weight, share
       outputs/hd2_backtest_alerts.csv           every alert, ranked within its week
       outputs/hd2_backtest.csv         one row per update x weighting x lag
       outputs/hd2_quiet_alerts.csv     alerts in weeks with no version, with that week's announcements
       outputs/hd2_backtest.json        hit counts per weighting

Dates: Steam gives us each review's text as last edited. Many reviews written before 20 Oct were
edited after it ("EDIT: now with Easy Anti-Cheat ..."), so dating them by creation puts post-change
complaints into earlier weeks. By default a review is dated by its last edit (timestamp_updated),
which is when the text we have was written. --date created gives the other version, with
outputs ending in _created.

--series team reads outputs/hd2_weekly_topics.csv and hd2_weekly_baseline.csv (Nicolai's
weekly_topics.py) instead, and writes outputs ending in _team. That series differs in four ways:
weeks are 7-day bins starting on 20 Oct (Tuesdays), topic shares count only negative reviews
(complaint_share), reviews are dated by creation, and the weightings are none, votes and playtime.
Its weighted rows have no effective sample size, so z uses the labelled review count for every
weighting (slightly too large for weighted rows). The 2-day bin starting 14 Jul is dropped.

--rule team ranks topics with alert_rule.alerts() (Viktor) instead of the stand-in rule. It
needs the team series, so it implies --series team, and writes outputs ending in _team_rule. The
negative-share baseline still uses the stand-in rule, so it is the same as with --series team.

Weeks in our own series run Monday to Sunday (UTC), 20 Jul to 15 Nov: 17 full weeks. Only English and Simplified
Chinese reviews have keyword topics, so shares are over those reviews.

Weightings
    none        every review counts once
    votes       1 + log(1 + helpful votes)
    lam=<x>     (1 - x) * votes + x * expertise, expertise = mean of log(1 + playtime at review in
                hours) and log(1 + reviews the author has written). Both parts are scaled to mean 1
                first, so lam = 0 is votes only and lam = 1 is expertise only.
Helpful votes are counted on the day of the pull (16 Nov), so older reviews have had longer to
collect them. A live monitor would see fewer votes; that is a look-ahead the report has to state.

Stand-in alert rule (until the team's rule lands; kept afterwards as a comparison)
    For each topic, prior = its pooled share over the previous 4 weeks (at least 3).
    Alert when share >= 1.5 x prior, z >= 3 and at least 10 reviews have the topic that week.
    z uses the binomial standard error of the prior share with the week's effective sample size.
    Alerts are ranked by lift (share / prior); the top alert is rank 1.
The negative-review baseline uses the same rule on the weekly share of negative reviews. It cannot
name a topic, so for it we only ask whether it fired.

Hits
    strict   the top alert is one of the update's headline topics
    lenient  the top alert is any topic the notes changed
    top3     any of the top three alerts is one of the headline topics
lag 0 is the week the version came out in, lag 1 the week after. 7.0.1, 7.1.1 and 7.2.1 share a
week with an earlier version, so a week can count for two updates.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

import topics_hd2

OUT = Path("outputs")
FIRST_WEEK, LAST_WEEK = "2026-07-20", "2026-11-09"
HISTORY, MIN_HISTORY = 4, 3
MIN_LIFT, MIN_Z, MIN_COUNT = 1.5, 3.0, 10
LAMBDAS = [0.0, 0.25, 0.5, 0.75, 1.0]
TOPICS = list(topics_hd2.NAMES)
WEEK_ANCHOR = "2026-07-20"  # a Monday; set to 2026-10-20 for the team series


def week_of(date):
    """Start of the 7-day bin that holds date."""
    d, a = pd.Timestamp(date), pd.Timestamp(WEEK_ANCHOR)
    return (d - pd.Timedelta(days=(d - a).days % 7)).strftime("%Y-%m-%d")


def team_series():
    """The team's weekly series (weekly_topics.py) in the shape weekly() returns."""
    base = pd.read_csv(OUT / "hd2_weekly_baseline.csv")
    base = base[base["days"] == 7]
    top = pd.read_csv(OUT / "hd2_weekly_topics.csv")
    top = top.merge(base[["week_start", "labelled"]], on="week_start")
    s = pd.DataFrame({"week": top["week_start"], "weighting": top["weighting"], "topic": top["topic"],
                      "reviews": top["labelled"], "n_eff": top["labelled"], "count": top["negative_with_topic"],
                      "share": top["complaint_share"]})
    neg = pd.concat([pd.DataFrame({"week": base["week_start"], "weighting": w, "topic": "negative",
                                   "reviews": base["reviews"], "n_eff": base["reviews"], "count": base["negative"],
                                   "share": base["negative_share"]}) for w in top["weighting"].unique()])
    return pd.concat([s, neg], ignore_index=True)


def load_reviews(date="updated"):
    d = pd.read_json("data/raw/helldivers2_reviews_120d.jsonl.gz", lines=True, compression="gzip", dtype=False)
    d = topics_hd2.label(d)
    d = d[d["labelled"]].copy()
    d["edited"] = d["timestamp_updated"] > d["timestamp_created"] + 3600
    t = pd.to_datetime(d[f"timestamp_{date}"], unit="s")
    d["week"] = (t.dt.normalize() - pd.to_timedelta(t.dt.day_of_week, unit="D")).dt.strftime("%Y-%m-%d")
    d = d[(d["week"] >= FIRST_WEEK) & (d["week"] <= LAST_WEEK)]
    d["negative"] = ~d["voted_up"].astype(bool)
    author = d["author"].map(lambda a: a or {})
    hours = author.map(lambda a: a.get("playtime_at_review") or 0) / 60
    n_reviews = author.map(lambda a: a.get("num_reviews") or 1)
    votes = 1 + np.log1p(d["votes_up"].astype(float))
    expertise = (np.log1p(hours) / np.log1p(hours).mean() + np.log1p(n_reviews) / np.log1p(n_reviews).mean()) / 2
    votes = votes / votes.mean()
    d["w_none"] = 1.0
    d["w_votes"] = votes
    for lam in LAMBDAS:
        d[f"w_lam={lam:g}"] = (1 - lam) * votes + lam * expertise
    return d


def weightings(d):
    return [c[2:] for c in d.columns if c.startswith("w_")]


def weekly(d):
    """One row per week x weighting x topic (plus the negative share as topic 'negative')."""
    rows = []
    cols = [f"topic_{t}" for t in TOPICS] + ["negative"]
    for wname in weightings(d):
        w = d[f"w_{wname}"]
        for week, g in d.groupby("week"):
            gw = w.loc[g.index]
            n_eff = gw.sum() ** 2 / (gw ** 2).sum()
            for c in cols:
                x = g[c].astype(bool)
                rows.append({"week": week, "weighting": wname, "topic": c.removeprefix("topic_"),
                             "reviews": len(g), "n_eff": round(n_eff, 1), "count": int(x.sum()),
                             "share": gw[x].sum() / gw.sum()})
    return pd.DataFrame(rows)


def standin_alerts(series, min_lift=MIN_LIFT, rank_by="lift"):
    """Flag a topic when its share is well above its pooled share in the previous weeks.

    min_lift and rank_by ("lift", "z" or "rise" = share minus prior) are only changed by
    error_analysis.py for its sensitivity check; the backtest uses the defaults."""
    out = []
    for (wname, topic), g in series.groupby(["weighting", "topic"]):
        g = g.sort_values("week").reset_index(drop=True)
        for i in range(MIN_HISTORY, len(g)):
            prev = g.iloc[max(0, i - HISTORY):i]
            prior = (prev["share"] * prev["n_eff"]).sum() / prev["n_eff"].sum()
            row = g.iloc[i]
            if prior <= 0:
                prior = 0.5 / prev["n_eff"].sum()  # topic never seen before: half a review
            se = np.sqrt(prior * (1 - prior) / row["n_eff"])
            z, lift = (row["share"] - prior) / se, row["share"] / prior
            out.append({"week": row["week"], "weighting": wname, "topic": topic, "share": row["share"],
                        "prior": prior, "lift": lift, "z": z, "count": row["count"],
                        "alert": lift >= min_lift and z >= MIN_Z and row["count"] >= MIN_COUNT})
    a = pd.DataFrame(out)
    a = a[a["alert"]].drop(columns="alert")
    a["rise"] = a["share"] - a["prior"]
    baseline = a[a["topic"] == "negative"]
    a = a[a["topic"] != "negative"].sort_values(["weighting", "week", rank_by], ascending=[True, True, False])
    a["rank"] = a.groupby(["weighting", "week"]).cumcount() + 1
    return a, baseline


def team_rule_alerts(all_weeks):
    """Alerts from alert_rule.py on the team series, in the shape standin_alerts() returns."""
    import alert_rule
    a = alert_rule.flags(pd.read_csv(OUT / "hd2_weekly_topics.csv"))  # alerts() plus the numbers behind each flag
    a = a.rename(columns={"week": "week_number", "week_start": "week", "complaint_share": "share",
                          "history_share": "prior", "ratio": "lift", "negative_with_topic": "count"})
    return a[a["week"].isin(all_weeks)]


def backtest(alerts, baseline, all_weeks):
    updates = pd.read_csv("data/helldivers2_updates.csv", dtype={"version": str})
    coded = pd.read_csv("data/helldivers2_patch_topics.csv", dtype={"version": str})
    rows = []
    for wname in sorted(alerts["weighting"].unique()):
        a = alerts[alerts["weighting"] == wname]
        b = set(baseline.loc[baseline["weighting"] == wname, "week"])
        for _, u in updates.iterrows():
            c = coded[coded["version"] == u["version"]]
            headline, changed = set(c.loc[c["role"] == "headline", "topic"]), set(c["topic"])
            for lag in (0, 1):
                wk = (pd.Timestamp(week_of(u["date"])) + pd.Timedelta(weeks=lag)).strftime("%Y-%m-%d")
                if wk not in all_weeks:
                    continue
                ranked = a[a["week"] == wk].sort_values("rank")["topic"].tolist()
                top = ranked[0] if ranked else None
                rows.append({"weighting": wname, "version": u["version"], "kind": u["kind"], "lag": lag, "week": wk,
                             "alerts": len(ranked), "top_alert": top, "top3": ";".join(ranked[:3]),
                             "headline_topics": ";".join(sorted(headline)), "changed_topics": ";".join(sorted(changed)),
                             "strict_hit": top in headline, "lenient_hit": top in changed,
                             "top3_hit": bool(set(ranked[:3]) & headline), "baseline_fired": wk in b,
                             "chance_strict": round(len(headline) / len(TOPICS), 3),
                             "chance_lenient": round(len(changed) / len(TOPICS), 3)})
    return pd.DataFrame(rows)


def quiet_alerts(alerts, baseline, all_weeks):
    """Alerts in weeks with no version post, and the announcements that could explain them."""
    updates = pd.read_csv("data/helldivers2_updates.csv")
    update_weeks = {week_of(d) for d in updates["date"]}
    news = pd.read_csv("data/helldivers2_news.csv")
    news = news[~news["title"].str.match(r"Devoid of Liberty: 7\.")]
    news["week"] = news["date"].map(week_of)
    quiet = [w for w in all_weeks if w not in update_weeks]
    rows = []
    for wname in sorted(alerts["weighting"].unique()):
        a = alerts[(alerts["weighting"] == wname) & alerts["week"].isin(quiet)]
        b = set(baseline.loc[baseline["weighting"] == wname, "week"])
        for wk in quiet:
            prev = (pd.Timestamp(wk) - pd.Timedelta(weeks=1)).strftime("%Y-%m-%d")
            posts = news[news["week"].isin([wk, prev])]
            g = a[a["week"] == wk]
            rows.append({"weighting": wname, "week": wk, "alerts": len(g), "topics": ";".join(g["topic"]),
                         "baseline_fired": wk in b, "after_update_week": prev in update_weeks,
                         "announcements_this_or_last_week": " | ".join(posts["date"] + " " + posts["title"])})
    return pd.DataFrame(rows)


def summary(bt, quiet):
    s = {}
    for wname, g in bt.groupby("weighting"):
        s[wname] = {}
        for lag, h in g.groupby("lag"):
            s[wname][f"lag{lag}"] = {
                kind: {"updates": len(k), "any_alert": int((k["alerts"] > 0).sum()),
                       "strict_hits": int(k["strict_hit"].sum()), "lenient_hits": int(k["lenient_hit"].sum()),
                       "top3_hits": int(k["top3_hit"].sum()), "baseline_fired": int(k["baseline_fired"].sum()),
                       "expected_strict_by_chance": round(k["chance_strict"].sum(), 2),
                       "expected_lenient_by_chance": round(k["chance_lenient"].sum(), 2)}
                for kind, k in [("all", h), ("major", h[h["kind"] == "major"]), ("patch", h[h["kind"] == "patch"])]}
        q = quiet[quiet["weighting"] == wname]
        s[wname]["quiet_weeks"] = {"weeks": len(q), "weeks_with_alert": int((q["alerts"] > 0).sum()),
                                   "alerts": int(q["alerts"].sum()), "baseline_fired": int(q["baseline_fired"].sum()),
                                   "weeks_with_alert_and_announcement": int(((q["alerts"] > 0) & (q["announcements_this_or_last_week"] != "")).sum()),
                                   "weeks_with_alert_right_after_update_week": int(((q["alerts"] > 0) & q["after_update_week"]).sum())}
    return s


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--date", choices=["updated", "created"], default="updated")
    p.add_argument("--series", choices=["own", "team"], default="own")
    p.add_argument("--rule", choices=["standin", "team"], default="standin")
    a = p.parse_args()
    global WEEK_ANCHOR
    if a.rule == "team":
        a.series = "team"
    if a.series == "team":
        sfx, WEEK_ANCHOR = ("_team_rule" if a.rule == "team" else "_team"), "2026-10-20"
        series = team_series()
    else:
        sfx = "" if a.date == "updated" else "_created"
        d = load_reviews(a.date)
        print(f"{len(d)} reviews in the window, {d['edited'].mean():.1%} edited more than an hour after posting")
        series = weekly(d)
    all_weeks = sorted(series["week"].unique())
    alerts, baseline = standin_alerts(series)
    if a.rule == "team":
        alerts = team_rule_alerts(all_weeks)
    bt = backtest(alerts, baseline, all_weeks)
    quiet = quiet_alerts(alerts, baseline, all_weeks)
    OUT.mkdir(exist_ok=True)
    series.round(5).to_csv(OUT / f"hd2_backtest_weekly{sfx}.csv", index=False)
    pd.concat([alerts, baseline.assign(rank=0)]).round(4).to_csv(OUT / f"hd2_backtest_alerts{sfx}.csv", index=False)
    bt.to_csv(OUT / f"hd2_backtest{sfx}.csv", index=False)
    quiet.to_csv(OUT / f"hd2_quiet_alerts{sfx}.csv", index=False)
    s = summary(bt, quiet)
    (OUT / f"hd2_backtest{sfx}.json").write_text(json.dumps(s, indent=1))
    cols = ["version", "kind", "week", "alerts", "top_alert", "top3", "headline_topics", "strict_hit", "lenient_hit", "baseline_fired"]
    for wname in [w for w in ("none", "votes", "lam=0.5", "playtime") if w in set(bt["weighting"])]:
        print(f"\n== {wname}, lag 0")
        print(bt[(bt["weighting"] == wname) & (bt["lag"] == 0)][cols].to_string(index=False))
    print(json.dumps({k: {"lag0_all": v["lag0"]["all"], "quiet": v["quiet_weeks"]} for k, v in s.items()}, indent=1))


if __name__ == "__main__":
    main()
