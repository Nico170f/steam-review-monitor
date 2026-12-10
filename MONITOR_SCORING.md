# Scoring the daily monitor on the Helldivers 2 updates (post hoc)

Casper, 10 Dec 2026. Written before the score was computed. `score_monitor.py` implements exactly this.

`monitor.py` (Viktor, commit 9ed402d) was designed after seeing the backtest in `BACKTEST_HD2.md`, so any score it gets on the same nine updates is **post hoc and exploratory**. The primary result stays the one fixed in the proposal: the team pipeline (`alert_rule.py`) gets 1 of 9 strict hits. Nothing in `monitor.py` or its thresholds is changed for this score; it is scored on its committed outputs.

## Inputs (unchanged)

- `outputs/hd2_monitor_updates.csv`: the monitor's report for every Steam post (14 days before vs. 7 days from the post).
- `outputs/hd2_monitor_episodes.csv`: the daily detector's rising and falling episodes.
- `data/helldivers2_updates.csv`: the nine versions.
- `data/helldivers2_patch_topics.csv`: the ground truth used in the backtest (headline and listed topics per version), unchanged.

## Hit definition (same outcome as the backtest)

For each version, take the monitor's report for the Steam post titled "Devoid of Liberty: <version>".

- **The monitor's top alert** for the version is the topic marked `rising` in that report with the highest z. If no topic is marked `rising`, the version has no alert (a miss).
- **Strict hit:** the top alert is a headline topic of that version.
- **Lenient hit:** the top alert is any topic the version changed (headline or listed).
- **Headline in top 3:** a headline topic is among the three rising topics with the highest z.
- Versions that share reviews with another post (the `overlaps` column, e.g. 7.1.1 two days after 7.1.0) are scored as they are, as the backtest scored shared weeks. They are flagged in the output.

**Chance level:** as in the backtest. If the top alert were a random topic, the expected strict hits are the sum over versions of (headline topics / all topics), and likewise for lenient hits.

## Secondary measures (descriptive, not part of the hit count)

- **Fix confirmed:** for each version, the topics that the notes changed and that the report marks `falling`. The weekly rule could not show these.
- **Alerts without a trigger:** rising episodes with no Steam post in the 3 days before they start (empty `likely_triggers`). This is the monitor's equivalent of false alarms in quiet weeks.
- **Rising episodes away from updates:** rising episodes that start more than 7 days after the last version release.

## How to report it

Next to the 1 of 9, labelled as post hoc: "The redesigned daily detector, built after we found why the rule missed, gets X of 9 on the same updates (exploratory)." An out-of-sample test needs a second game whose ground truth is coded before anyone looks at the monitor's output for it.

## Result (computed 10 Dec 2026 with `score_monitor.py`)

| | Weekly rule (`alert_rule.py`, primary) | Daily monitor (`monitor.py`, post hoc) |
|---|---|---|
| Strict hits | 1 of 9 (7.2.0) | 3 of 9 (7.2.0, 7.2.1, 7.2.3), of which 7.2.1 is doubtful (below) |
| Lenient hits | 2 (adds 7.0.0) | 4 (adds 7.0.0) |
| Expected by chance (strict / lenient) | 1.14 / 2.43 | 1.14 / 2.43 |
| Versions with any alert | 3 weeks with an alert | 4 of 9 |
| Fix shown as falling | not possible | 2 (crashes after 7.0.2 and after 7.2.3) |

Read with care:

- **7.2.1 is doubtful, for the same reason the backtest discounted 7.0.1.** 7.2.1 came two days after 7.2.0 and its report shares reviews with it. Its top alert, crashes, is most likely the crash wave that the anti-cheat change caused (players could not start the game), credited to the hotfix. Counted the way we counted 7.0.1, the monitor gets **2 strict hits (7.2.0, 7.2.3)**.
- **7.2.3 is a real gain.** The weekly rule was blind after the 20 Oct wave; the daily z-test catches the mods reaction (z 16.7). mods is a headline topic of 7.2.3 in the ground truth. The likely trigger is the developer blog the day before (10 Nov) that said mods stay banned, which shares reviews with 7.2.3's report.
- **Still missed:** 7.0.0 (crashes, a listed topic, not a headline one), 7.0.1, 7.0.2, 7.1.1 (fixes and shared weeks), 7.1.0 (no rising topic; dev_trust rose a day earlier, after a warbond post) and 7.2.2.
- **Alert load:** 20 rising episodes in 120 days. All of them have a Steam post in the 3 days before, but with about one post a week that check is weak. Only one starts more than 7 days after a release (dev_trust, 21 Sep, after the Ironclad Democracy warbond).
- **This is post hoc.** The monitor was designed after seeing these nine updates. An honest out-of-sample test needs a second game.
