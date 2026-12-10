"""Score the daily monitor (monitor.py) on the nine Helldivers 2 updates. Post hoc: see MONITOR_SCORING.md.

    .venv/bin/python score_monitor.py

Reads  outputs/hd2_monitor_updates.csv, outputs/hd2_monitor_episodes.csv,
       data/helldivers2_updates.csv, data/helldivers2_patch_topics.csv
Writes outputs/hd2_monitor_score.csv   one row per version
       outputs/hd2_monitor_score.json  totals
"""
import json
from pathlib import Path

import pandas as pd

import topics_hd2

OUT = Path("outputs")
TOPICS = list(topics_hd2.NAMES)
AWAY_DAYS = 7  # a rising episode starting more than this many days after the last release is "away from updates"


def main():
    rep = pd.read_csv(OUT / "hd2_monitor_updates.csv")
    eps = pd.read_csv(OUT / "hd2_monitor_episodes.csv")
    ups = pd.read_csv("data/helldivers2_updates.csv", dtype=str)
    truth = pd.read_csv("data/helldivers2_patch_topics.csv", dtype=str)

    rows = []
    for u in ups.itertuples():
        t = truth[truth["version"] == u.version]
        headline = set(t[t["role"] == "headline"]["topic"])
        changed = set(t["topic"])
        r = rep[rep["post"] == f"Devoid of Liberty: {u.version}"]
        if r.empty:
            raise SystemExit(f"no monitor report for {u.version}")
        rising = r[r["moved"] == "rising"].sort_values("z", ascending=False)
        falling = r[r["moved"] == "falling"]
        top = rising["topic"].iloc[0] if len(rising) else None
        top3 = list(rising["topic"].head(3))
        rows.append({
            "version": u.version, "kind": u.kind, "date": u.date,
            "top_alert": top or "",
            "top_z": round(float(rising["z"].iloc[0]), 1) if top else None,
            "rising_top3": "; ".join(top3),
            "headline_topics": "; ".join(sorted(headline)),
            "strict_hit": top in headline,
            "lenient_hit": top in changed,
            "headline_in_top3": bool(headline & set(top3)),
            "fix_confirmed": "; ".join(sorted(set(falling["topic"]) & changed)),
            "overlaps": "" if r["overlaps"].isna().all() else str(r["overlaps"].dropna().iloc[0]),
            "chance_strict": len(headline) / len(TOPICS),
            "chance_lenient": len(changed) / len(TOPICS),
        })
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "hd2_monitor_score.csv", index=False)

    rise = eps[eps["direction"] == "rising"].copy()
    rise["start"] = pd.to_datetime(rise["start"])
    rel = pd.to_datetime(ups["date"])
    def days_since_release(d):
        past = [(d - x).days for x in rel if x <= d]
        return min(past) if past else None
    rise["days_since_release"] = rise["start"].map(days_since_release)
    no_trigger = rise["likely_triggers"].isna() | (rise["likely_triggers"].astype(str).str.strip() == "")
    away = rise["days_since_release"].isna() | (rise["days_since_release"] > AWAY_DAYS)

    total = {
        "versions": len(s),
        "strict_hits": int(s["strict_hit"].sum()),
        "lenient_hits": int(s["lenient_hit"].sum()),
        "headline_in_top3": int(s["headline_in_top3"].sum()),
        "versions_with_alert": int((s["top_alert"] != "").sum()),
        "versions_with_fix_confirmed": int((s["fix_confirmed"] != "").sum()),
        "expected_strict_by_chance": round(s["chance_strict"].sum(), 2),
        "expected_lenient_by_chance": round(s["chance_lenient"].sum(), 2),
        "rising_episodes": len(rise),
        "rising_without_trigger": int(no_trigger.sum()),
        "rising_away_from_updates": int(away.sum()),
        "rising_away_and_without_trigger": int((away & no_trigger).sum()),
        "strict_hit_versions": list(s[s["strict_hit"]]["version"]),
        "lenient_hit_versions": list(s[s["lenient_hit"]]["version"]),
    }
    (OUT / "hd2_monitor_score.json").write_text(json.dumps(total, indent=1))
    print(s.drop(columns=["chance_strict", "chance_lenient"]).to_string(index=False))
    print(json.dumps(total, indent=1))
    print("\nAway from updates:")
    print(rise[away][["topic", "start", "days_since_release", "likely_triggers"]].to_string(index=False))


if __name__ == "__main__":
    main()
