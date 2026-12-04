"""Error analysis of the Helldivers 2 backtest: why each update was hit or missed, and why
alerts fired in weeks with no update. Run backtest.py first.

    .venv/bin/python error_analysis.py

Reads  outputs/hd2_backtest.csv, hd2_backtest_alerts.csv, hd2_quiet_alerts.csv, hd2_backtest_weekly.csv
       outputs/hd2_backtest_created.json        the same backtest with reviews dated by creation
       outputs/hd2_backtest_team*.csv/json     the backtest on the team's weekly series (--series team)
       outputs/hd2_backtest_team_rule*.csv/json  the team's alert rule on the team series (--rule team)
       outputs/hd2_label_eval_topics.csv        keyword precision and recall per topic
       data/helldivers2_patch_topics.csv
Writes outputs/hd2_error_cases.csv             one row per case, with the cause and the evidence
       outputs/hd2_error_analysis.json         hypotheses, rule sensitivity, dating, weighting

The cause of each case is a judgement made by reading the reviews and the announcements; CAUSES
below holds it with a short reason, so it can be checked and changed in one place. The numbers
next to it are computed. All of this uses the unweighted series and reviews dated by last edit.

The rule sensitivity check is post hoc: the variants were chosen after seeing the misses, so they
show what limits the stand-in rule, not a better rule to report as the result.
"""
import json
from pathlib import Path

import pandas as pd

import backtest as bt

OUT = Path("outputs")

# (kind of case, cause, reason). Cause codes:
#   hit             the top alert is a headline topic
#   shared_week     a patch in the same week as a major update; its signal cannot be separated
#   fix_worked      a hotfix for a topic that was already falling; silence is the right answer
#   not_in_notes    players reacted to something the notes do not mention
#   blame_not_topic players answered the update by blaming the developers, not by naming the change
#   rule_blind      the reaction is real but the 4-week average still holds the 20 Oct wave
#   announcement    a quiet-week alert that a non-version post or in-game event explains
#   keyword_noise   a quiet-week alert built on few reviews that mostly do not complain about the topic
#   unexplained     no post and no clear reason in the reviews
CAUSES = {
    "7.0.0": ("miss", "not_in_notes",
              "Alerts anti_cheat (12 reviews, 0.7% vs 0.2%) then crashes (6.9% vs 2.7%). Dated by creation, crashes "
              "is the top alert, a lenient hit because the notes list crash fixes. Reviews say the update made the game crash or not start, "
              "several blaming a GameGuard kernel anti-cheat update. The notes list crash fixes but say nothing "
              "about the anti-cheat. The headline topics (new content, a Warhammer warbond) drew no complaints."),
    "7.0.1": ("no alert", "fix_worked",
              "Crash hotfix. Crash share falls week by week after 7.0.0 (6.9% to 5.3% to 3.9% to 2.0%). "
              "A rule that only looks for rises cannot score a fix."),
    "7.0.2": ("no alert", "fix_worked", "Second crash hotfix; crash share back to its July level two weeks later."),
    "7.1.0": ("miss", "blame_not_topic",
              "Top alert dev_trust (7.9% vs 4.8%), peaking the day after the update. The changes in the notes "
              "(enemy spawns, harder evacuation missions, weapon balance) are named less: enemies_difficulty "
              "rises 3.8% vs 2.6% (lift 1.46, just under the 1.5 bar) and balance barely moves (4.3% vs 3.5%). The rise is mostly Chinese reviews (23.6% vs 13.8%), where the "
              "Arrowhead nickname matches dev_trust; the Chinese share of reviews also rose (15% vs 12-13%)."),
    "7.1.1": ("miss", "shared_week", "Crash hotfix two days after 7.1.0, same week. Crash share flat."),
    "7.2.0": ("hit", "hit", "anti_cheat, mods and cheaters are the top three alerts, all headline topics of the "
              "update and the same-day anti-cheat post. The negative-share baseline also fires, but cannot say why."),
    "7.2.1": ("miss", "shared_week", "Crash hotfix two days after 7.2.0, same week. crashes is the 4th alert that week."),
    "7.2.2": ("miss", "rule_blind",
              "Weapon balance patch. Balance share is 8.5%, twice its pre-October level, but the 4-week average "
              "already holds the 20 Oct week (9.4%), so there is no rise. The week's alerts are connection and crashes."),
    "7.2.3": ("no alert", "rule_blind",
              "Real reaction: 1,331 reviews on 11 Nov alone, after the 10 Nov blog said gameplay mods stay banned "
              "and accounts using them may be banned, while 7.2.3 restored only cosmetic mods. mods rises to 31.6% "
              "and dev_trust to 40.5%, z well above 3, but the lift over a 4-week average of about 27% is under 1.5."),
}
QUIET = {
    ("2026-09-07", "enemies_difficulty"): ("unexplained",
        "46 reviews, most about too many enemies and stagger. The only post is a behind-the-scenes piece on "
        "the Hive Lord. Possibly an in-game event (major order, game master change), which Steam does not announce."),
    ("2026-09-14", "dev_trust"): ("announcement", "Only with vote weighting. Ironclad Democracy warbond on 15 Sep."),
    ("2026-10-12", "mods"): ("keyword_noise",
        "15 reviews, just over the minimum of 10. Several praise modders or mean cheat mods; only a few complain "
        "about mods. Keyword precision for mods is 0.71."),
    ("2026-11-02", "content"): ("announcement",
        "3 Nov post on new Terminid types and bug caves. Reviews also complain about repetitive missions and a "
        "major-order stratagem that was promised and then called a mistake."),
}


def case_rows():
    b = pd.read_csv(OUT / "hd2_backtest.csv", dtype={"version": str})
    b = b[(b["weighting"] == "none") & (b["lag"] == 0)]
    s = pd.read_csv(OUT / "hd2_backtest_weekly.csv")
    s = s[s["weighting"] == "none"]
    a = pd.read_csv(OUT / "hd2_backtest_alerts.csv")
    a = a[a["weighting"] == "none"]
    prior = prior_shares(s)
    quality = pd.read_csv(OUT / "hd2_label_eval_topics.csv").set_index("topic")
    rows = []
    for _, r in b.iterrows():
        kind, cause, reason = CAUSES[r["version"]]
        heads = r["headline_topics"].split(";")
        rows.append({"case": r["version"], "type": "update", "update_kind": r["kind"], "week": r["week"],
                     "outcome": kind, "cause": cause, "top_alert": r["top_alert"], "headline_topics": r["headline_topics"],
                     "headline_share_vs_prior": "; ".join(f"{t} {prior.at[(r['week'], t), 'share']:.3f}/{prior.at[(r['week'], t), 'prior']:.3f}" for t in heads),
                     "baseline_fired": r["baseline_fired"], "reason": reason})
    q = pd.read_csv(OUT / "hd2_quiet_alerts.csv")
    shown = set()
    for _, r in q[q["alerts"] > 0].iterrows():
        for t in r["topics"].split(";"):
            if (r["week"], t) in shown:
                continue
            shown.add((r["week"], t))
            cause, reason = QUIET.get((r["week"], t), ("unexplained", "not reviewed"))
            weights = sorted(q[(q["week"] == r["week"]) & q["topics"].fillna("").str.contains(t)]["weighting"])
            hit = a[(a["week"] == r["week"]) & (a["topic"] == t)]
            rows.append({"case": f"{r['week']} {t}", "type": "quiet week", "update_kind": "", "week": r["week"],
                         "outcome": "false alarm" if cause in ("keyword_noise", "unexplained") else "explained alarm",
                         "cause": cause, "top_alert": t, "headline_topics": "",
                         "headline_share_vs_prior": f"{t} {prior.at[(r['week'], t), 'share']:.3f}/{prior.at[(r['week'], t), 'prior']:.3f}",
                         "baseline_fired": r["baseline_fired"],
                         "reason": f"Fires with: {', '.join(weights)}. Keyword precision {quality.at[t, 'precision']}. " + reason
                         + ("" if len(hit) else " (not an alert unweighted)")})
    return pd.DataFrame(rows)


def prior_shares(s):
    """Each week's share next to its 4-week pooled prior, for every topic."""
    out = []
    for topic, g in s.groupby("topic"):
        g = g.sort_values("week").reset_index(drop=True)
        for i in range(len(g)):
            prev = g.iloc[max(0, i - bt.HISTORY):i]
            p = (prev["share"] * prev["n_eff"]).sum() / prev["n_eff"].sum() if len(prev) else float("nan")
            out.append({"week": g.at[i, "week"], "topic": topic, "share": g.at[i, "share"], "prior": p})
    return pd.DataFrame(out).set_index(["week", "topic"])


def hypotheses(d, series):
    after = d[d["week"] >= "2026-10-19"]
    neg = after[after["negative"]]
    topic_cols = [f"topic_{t}" for t in bt.TOPICS]
    shares = neg[topic_cols].mean().sort_values(ascending=False)
    s = series[series["weighting"] == "none"]
    pr = prior_shares(s).reset_index()
    wk = pr[(pr["week"] == "2026-10-19") & (pr["topic"] != "negative")].assign(lift=lambda x: x["share"] / x["prior"])
    h1 = {
        "claim": "After 20 Oct anti-cheat grows fastest, but most negative reviews are about other topics",
        "fastest_growing_topic_20oct_week": wk.sort_values("lift", ascending=False).iloc[0]["topic"],
        "lift_by_topic_20oct_week": wk.set_index("topic")["lift"].round(1).sort_values(ascending=False).to_dict(),
        "share_of_negative_reviews_after_20oct_by_topic": shares.round(3).rename(lambda c: c[6:]).to_dict(),
        "negative_reviews_after_20oct": len(neg),
        "negative_with_anti_cheat": round(neg["topic_anti_cheat"].mean(), 3),
        "negative_with_other_topic_but_not_anti_cheat": round((~neg["topic_anti_cheat"] & neg[topic_cols].any(axis=1)).mean(), 3),
        "negative_with_no_topic": round((~neg[topic_cols].any(axis=1)).mean(), 3),
    }
    tops = []
    for (w, wk_), g in series[series["topic"] != "negative"].groupby(["weighting", "week"]):
        tops.append({"weighting": w, "week": wk_, "top": g.sort_values("share", ascending=False)["topic"].iloc[0],
                     "top3": ";".join(g.sort_values("share", ascending=False)["topic"].head(3))})
    tops = pd.DataFrame(tops)
    base = tops[tops["weighting"] == "none"].set_index("week")
    h2 = {"claim": "Vote weighting changes the top topics in some weeks", "weeks": len(base)}
    for w in sorted(tops["weighting"].unique()):
        if w == "none":
            continue
        t = tops[tops["weighting"] == w].set_index("week")
        changed = [wk_ for wk_ in base.index if t.at[wk_, "top"] != base.at[wk_, "top"]]
        changed3 = [wk_ for wk_ in base.index if set(t.at[wk_, "top3"].split(";")) != set(base.at[wk_, "top3"].split(";"))]
        h2[w] = {"weeks_top_topic_differs": len(changed), "weeks_top3_set_differs": len(changed3),
                 "examples": {wk_: f"{base.at[wk_, 'top']} -> {t.at[wk_, 'top']}" for wk_ in changed[:6]}}
    v = d[d["week"].isin(base.index)]
    share_top = v.groupby("week")["w_votes"].apply(lambda x: x.max() / x.sum()).round(3)
    h2["largest_single_review_share_of_vote_weight"] = {"median_week": float(share_top.median()), "max_week": float(share_top.max())}
    b = pd.read_csv(OUT / "hd2_backtest.csv", dtype={"version": str})
    r = b[(b["weighting"] == "none") & (b["version"] == "7.0.0") & (b["lag"] == 0)].iloc[0]
    al = pd.read_csv(OUT / "hd2_backtest_alerts.csv")
    al = al[(al["weighting"] == "none") & (al["week"] == r["week"])]
    h3 = {"claim": "Update 7.0.0 triggers no large alert", "baseline_fired": bool(r["baseline_fired"]),
          "alerts": al[["topic", "lift", "z", "count"]].round(2).to_dict("records"),
          "compare_20oct_top_lift": round(float(wk["lift"].max()), 1)}
    return h1, h2, h3


def sensitivity(series, all_weeks):
    s = series[series["weighting"] == "none"]
    out = {}
    for name, kw in {"stand-in (lift >= 1.5, rank by lift)": {},
                     "lift >= 1.2, rank by lift": {"min_lift": 1.2},
                     "no lift gate, rank by z": {"min_lift": 0, "rank_by": "z"},
                     "no lift gate, rank by rise in share": {"min_lift": 0, "rank_by": "rise"}}.items():
        a, base = bt.standin_alerts(s, **kw)
        b = bt.backtest(a, base, all_weeks)
        b = b[b["lag"] == 0]
        q = bt.quiet_alerts(a, base, all_weeks)
        out[name] = {"strict_hits": int(b["strict_hit"].sum()), "lenient_hits": int(b["lenient_hit"].sum()),
                     "top3_hits": int(b["top3_hit"].sum()), "of": len(b),
                     "hits": sorted(b.loc[b["strict_hit"], "version"]),
                     "quiet_week_alerts": int(q["alerts"].sum()), "quiet_weeks_with_alert": int((q["alerts"] > 0).sum()),
                     "top_alert_by_update": dict(zip(b["version"], b["top_alert"].fillna("-")))}
    return out


def dating():
    out = {}
    for name, f in (("last edit", "hd2_backtest.json"), ("created", "hd2_backtest_created.json")):
        j = json.loads((OUT / f).read_text())["none"]
        out[name] = {"strict_hits": j["lag0"]["all"]["strict_hits"], "lenient_hits": j["lag0"]["all"]["lenient_hits"],
                     "quiet_week_alerts": j["quiet_weeks"]["alerts"]}
    return out


def team_comparison():
    """Our series against the team's (weekly_topics.py), same stand-in rule, unweighted."""
    out = {}
    for name, sfx in (("stand-in rule, own series (Monday weeks, all labelled reviews, dated by last edit)", ""),
                      ("stand-in rule, team series (weeks from 20 Oct, negative reviews only, dated by creation)", "_team"),
                      ("team rule (alert_rule.py), team series", "_team_rule")):
        b = pd.read_csv(OUT / f"hd2_backtest{sfx}.csv", dtype={"version": str})
        b = b[(b["weighting"] == "none") & (b["lag"] == 0)]
        q = pd.read_csv(OUT / f"hd2_quiet_alerts{sfx}.csv")
        q = q[(q["weighting"] == "none") & (q["alerts"] > 0)]
        j = json.loads((OUT / f"hd2_backtest{sfx}.json").read_text())
        out[name] = {"by_weighting": {w: {"strict_hits": v["lag0"]["all"]["strict_hits"], "lenient_hits": v["lag0"]["all"]["lenient_hits"],
                                          "top3_hits": v["lag0"]["all"]["top3_hits"], "quiet_week_alerts": v["quiet_weeks"]["alerts"]}
                                      for w, v in j.items()},
                     "strict_hits": sorted(b.loc[b["strict_hit"], "version"]),
                     "top_alert_by_update": dict(zip(b["version"], b["top_alert"].fillna("-"))),
                     "update_week_by_version": dict(zip(b["version"], b["week"])),
                     "quiet_week_alerts": dict(zip(q["week"], q["topics"]))}
    return out


def team_rule_notes():
    """Why the team rule stays silent where the stand-in fires (unweighted), from its own numbers."""
    import alert_rule
    w = pd.read_csv(OUT / "hd2_weekly_topics.csv")
    w = w[w["weighting"] == "none"].sort_values(["topic", "week"]).copy()
    w["history"] = w.groupby("topic")["complaint_share"].transform(alert_rule.history_mean)
    w["ratio"] = w["complaint_share"] / w["history"]
    w["rise"] = w["complaint_share"] - w["history"]
    pick = {("2026-08-11", "crashes"): "7.0.0", ("2026-09-22", "dev_trust"): "7.1.0",
            ("2026-11-10", "mods"): "7.2.3", ("2026-11-10", "dev_trust"): "7.2.3"}
    rows = {f"{v} {t} ({wk})": {k: round(float(x), 3) for k, x in
                                w[(w["week_start"] == wk) & (w["topic"] == t)][["complaint_share", "history", "ratio", "rise"]].iloc[0].items()}
            for (wk, t), v in pick.items()}
    c = w[w["topic"] == "crashes"].set_index("week_start")["complaint_share"]
    full = c[["2026-07-21", "2026-07-28", "2026-08-04"]].mean()
    return {"needs": f"ratio >= {alert_rule.RATIO}, rise >= {alert_rule.MIN_RISE}, count >= {alert_rule.MIN_COUNT}",
            "near_misses": rows,
            "partial_first_week": {"note": "history_mean() counts the 2-day bin of 14-15 Jul as a week",
                                   "crash_share_14_jul_bin": round(float(c["2026-07-14"]), 4),
                                   "7.0.0_crash_ratio_with_partial_week": rows["7.0.0 crashes (2026-08-11)"]["ratio"],
                                   "7.0.0_crash_ratio_without_it": round(float(c["2026-08-11"] / full), 3)}}


def main():
    d = bt.load_reviews()
    series = pd.read_csv(OUT / "hd2_backtest_weekly.csv")
    all_weeks = sorted(series["week"].unique())
    cases = case_rows()
    cases.to_csv(OUT / "hd2_error_cases.csv", index=False)
    h1, h2, h3 = hypotheses(d, series)
    early = d[d["timestamp_created"] < pd.Timestamp("2026-10-19").timestamp()]
    res = {
        "cases": cases.groupby(["type", "cause"]).size().reset_index(name="n").to_dict("records"),
        "edited_reviews": {"share_edited": round(float(d["edited"].mean()), 3),
                           "written_before_19_oct_edited_after": int((early["timestamp_updated"] >= pd.Timestamp("2026-10-19").timestamp()).sum()),
                           "results_by_dating": dating()},
        "hypotheses": {"H1": h1, "H2": h2, "H3": h3},
        "rule_sensitivity_post_hoc": sensitivity(series, all_weeks),
        "own_vs_team_series": team_comparison(),
        "team_rule_near_misses": team_rule_notes(),
    }
    (OUT / "hd2_error_analysis.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 70)
    print(cases[["case", "outcome", "cause", "top_alert", "headline_share_vs_prior"]].to_string(index=False))
    print(json.dumps({k: v for k, v in res.items() if k != "cases"}, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
