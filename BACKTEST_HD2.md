# Backtest and error analysis: Helldivers 2

Casper, 4 Dec 2026. The main result is the team pipeline: Nicolai's weekly series (`weekly_topics.py`) with Viktor's alert rule (`alert_rule.py`), run with `backtest.py --rule team`. The stand-in rule I wrote while the team rule was not yet in is kept as a comparison; the error analysis below was done on it first, and its causes hold for the team rule (see "The team's alert rule").
Numbers come from `backtest.py` and `error_analysis.py`. Outputs are in `outputs/hd2_backtest*.csv/json`,
`outputs/hd2_error_cases.csv` and `outputs/hd2_error_analysis.json`. The backtest's own weekly series is
`outputs/hd2_backtest_weekly.csv`; the team's series from `weekly_topics.py` is `outputs/hd2_weekly_topics.csv`.

## Set-up

- Nine versions between 12 Aug and 11 Nov 2026: three major updates (7.0.0, 7.1.0, 7.2.0) and six patches.
- Ground truth: for each version, the topics its patch notes changed, coded from the full text before any alert was computed (`data/helldivers2_patch_topics.csv`). 34 rows: 32 in the first draft, 2 added after the check (below).
  - Headline: a topic named in the post's intro or highlights. A post with neither (7.0.1, 7.0.2, 7.1.0, 7.2.2) counts its main changes as headline. Listed: a topic that appears only in the body.
  - Same-day posts: an official post about the update on the same day counts as part of its notes. This brings in "Changing anti-cheat in HELLDIVERS 2" for 7.2.0.
  - Checked by Casper and, independently, by Viktor on 4 Dec, both after the alert rule was final. Casper had seen the results; Viktor had not. All 32 draft rows: quote found and topic fits, for both (32 of 32 agreed). The six judgement calls (7.1.0 headline topics; 7.2.0 mods, cheaters and monetisation as headline; 7.0.0 performance, 7.1.0 connection and content kept): same answer from both (6 of 6), all as drafted. Missing changes: Casper found none; Viktor proposed two, which Casper accepted: 7.2.0 connection (sync and disconnect fixes) and 7.1.0 players (the Melta Mine change names griefing), both listed.
  - Effect of the two additions: the main result (team pipeline, week of the update) does not change. With the stand-in rule, the week after 7.2.0 has connection as its top alert, so 7.2.0 becomes a lenient hit at a one-week lag.
- Weekly topic shares are taken over English and Simplified Chinese reviews (Monday to Sunday, 20 Jul to 15 Nov, 17 weeks).
- Stand-in rule: a topic alerts when its share is at least 1.5 times its average over the previous four weeks, with z ≥ 3 and at least 10 reviews. Alerts are ranked by that ratio (lift).
- Baseline: the same rule on the weekly share of negative reviews.
- A hit means the top alert in the week of the update is a headline topic.

## Main result: the team pipeline

Viktor's rule (`alert_rule.py`, version of 4 Dec, commit a3dbe96): a topic alerts when its complaint share is at least 2 times its mean over the previous four full weeks, at least 2 percentage points above it, and carried by at least 10 negative reviews. Partial weeks are left out. Topics that grew faster than negative reviews overall rank first, then by the rise.

| Weighting | Top alert = headline topic | Top alert = any changed topic | Alerts in weeks with no update |
|---|---|---|---|
| none | 2 of 9 (7.0.1, 7.2.0) | 3 (7.0.0, 7.0.1, 7.2.0) | 0 |
| votes | 2 of 9 (7.0.1, 7.2.0) | 3 | 5 |
| playtime | 2 of 9 (7.0.1, 7.2.0) | 3 | 2 |

**Read the 7.0.1 hit with care: it is not real.** In weeks that start on Tuesdays, 7.0.1 (Mon 17 Aug) shares a week with 7.0.0, so the crash wave 7.0.0 caused is credited to the hotfix that fixed it. Counted honestly, the team pipeline gets **1 of 9 strict hits (7.2.0) and 1 more lenient hit (7.0.0: crashes, which the notes list as fixed)**. Chance alone would give about 1.1 strict hits.

Unweighted, the team rule fires in only three weeks: 11 Aug (crashes), 20 Oct (anti_cheat, mods, cheaters as the top three) and the week after 20 Oct. It never fires in a week with no update. The baseline (negative share) fires only in the 20 Oct week, and cannot say why. The weightings give the same hits; votes and playtime add quiet-week alerts (see "The team's alert rule").

## The stand-in rule on our own series

| | Updates | Top alert = headline topic | Top alert = any changed topic | Baseline fired |
|---|---|---|---|---|
| Major | 3 | 1 (7.2.0) | 1 | 1 |
| Patch | 6 | 0 | 0 | 1 (same week as 7.2.0) |
| All | 9 | 1 | 1 | 2 |

Chance alone would give about 1.1 strict hits. The rule therefore found the one big event and nothing else. In the ten weeks with no version, it fired three times (unweighted). Two of those are explained by other posts or events (see below).

The result is the same under every weighting (unweighted, votes, and votes plus expertise for λ from 0 to 1). Every strict variant of the rule we tried also gives one hit (see "Rule sensitivity").

## Why each update was missed

| Version | Outcome | Cause | What happened |
|---|---|---|---|
| 7.0.0 | miss | reaction to something not in the notes | Alerts: anti_cheat, then crashes (6.9% vs 2.7%). Players say the update made the game crash or not start, several blaming a GameGuard kernel anti-cheat update. The notes do not mention the anti-cheat. The headline topics (new content, a Warhammer warbond) drew no complaints. |
| 7.0.1 | no alert | the fix worked | Crash hotfix. Crash share falls each week: 6.9%, 5.3%, 3.9%, 2.0%. |
| 7.0.2 | no alert | the fix worked | Second crash hotfix. Crash share back to its July level. |
| 7.1.0 | miss | players blame the developers, not the change | Top alert dev_trust (7.9% vs 4.8%), peaking the day after the update. enemies_difficulty rises (3.8% vs 2.6%) but stays just under the 1.5 bar. The dev_trust rise comes mostly from Chinese reviews (23.6% vs 13.8%). |
| 7.1.1 | miss | shared week | Crash hotfix two days after 7.1.0, in the same week. |
| 7.2.0 | **hit** | | anti_cheat, mods and cheaters are the top three alerts: all headline topics. |
| 7.2.1 | miss | shared week | Crash hotfix two days after 7.2.0. crashes is the 4th alert that week. |
| 7.2.2 | miss | rule blind after the wave | Balance patch. Balance share is 8.5%, twice its September level, but the four-week average already contains the 20 Oct week. |
| 7.2.3 | no alert | rule blind after the wave | A real reaction: 1,331 reviews on 11 Nov alone, the day after the developer blog said gameplay mods stay banned and accounts using them may be banned. mods rises to 31.6% and dev_trust to 40.5% (z far above 3), but the lift over an average near 27% is under 1.5. |

Summary of causes: 1 hit, 2 shared weeks, 2 fixes that worked, 1 reaction not in the notes, 1 reaction aimed at the developers, 2 cases where the rule is blind after the 20 Oct wave.

## Alerts in weeks with no update

| Week | Topic | Verdict | Why |
|---|---|---|---|
| 7 Sep | enemies_difficulty | unexplained | 46 reviews, most about too many enemies and stagger. No matching post. Possibly an in-game event (major order, game master change), which Steam does not announce. |
| 14 Sep | dev_trust | explained (weighted only) | Fires only with vote or expertise weighting. Ironclad Democracy warbond on 15 Sep. |
| 12 Oct | mods | false alarm | 15 reviews, just over the minimum of 10. Several praise modders or mean cheat mods. Keyword precision for mods is 0.71. |
| 2 Nov | content | explained | 3 Nov post on new Terminid types and bug caves. Reviews also complain about a major-order stratagem that was promised and then called a mistake. |

The baseline never fired in a quiet week. It fired only once in the whole window (the 20 Oct week).

## Lessons

1. **Patch notes are an incomplete ground truth.** In 7.0.0 the reaction was to an anti-cheat change the notes leave out. In 7.2.3 the reaction was to a blog post the day before. The 20 Oct anti-cheat change itself was in an untagged announcement. Reactions come from announcements and policy, not only from patches.
2. **Players often answer an update by blaming the developers.** After 20 Oct, dev_trust is in 37.7% of negative reviews, more than anti_cheat (35.3%). After 7.1.0 it was the only alert.
3. **A rule that only looks for rises cannot score a fix.** After the 7.0.1 and 7.0.2 hotfixes, crash complaints fell back. That is a success the primary outcome counts as a miss. A "falling" signal would let the dashboard show this.
4. **After one huge wave the rule goes blind for about a month.** The four-week average absorbs the 20 Oct week, so 7.2.2 and 7.2.3 cannot reach a 1.5× lift. Options: leave alert weeks out of the average, or use a rise in percentage points instead of a ratio when shares are high.
5. **Patches that land in the same week as a major update cannot be scored separately** with weekly data (7.1.1, 7.2.1). Daily data or a window starting on the update day would fix this.
6. **Edited reviews leak the future.** 8.7% of reviews were edited, and 781 written before 19 Oct were edited after it ("EDIT: now with Easy Anti-Cheat…"). Dated by creation, they put anti-cheat complaints into September and early October. We date reviews by their last edit, which is when the text we have was written. Under creation dating the strict hits are the same (1), and quiet-week alerts change from 3 to 1.
7. **Keyword noise matters at low counts.** The 12 Oct mods alert rests on 15 reviews, several of which are not complaints. A higher minimum count, or weighting by topic precision, would remove it.
8. **The Chinese Arrowhead nickname drives dev_trust.** 箭头 matches dev_trust in Chinese reviews, including about half of the positive ones. A rise in the share of Chinese reviews can raise dev_trust on its own.

## The three hypotheses from the proposal

- **H1: after 20 Oct anti-cheat grows fastest, but most negative reviews are about other topics. Supported.** anti_cheat has the largest rise in the 20 Oct week (110×, against 37× for mods and 14× for cheaters). But of 15,345 negative reviews after 20 Oct, 35% mention anti_cheat. 41% name another topic without anti_cheat, and 23% name no topic. The most common topic is dev_trust (38%).
- **H2: vote weighting changes the top topics in some weeks. Weak support.** The top topic changes in 1 of 17 weeks (20 Oct: anti_cheat → mods with votes). The top-three set changes in 3 weeks. Vote weighting adds quiet-week alerts (4 vs 3), and expertise weighting (λ = 1) changes the top topic in a different week (7 Sep). No single review carries more than 1% of a week's vote weight, so this is not one viral review. Votes were counted on 16 Nov, so older reviews had more time to collect them. A live monitor would see fewer.
- **H3: update 7.0.0 triggers no large alert. Partly supported.** The negative-share baseline does not fire. The topic rule does fire on crashes (2.6× over the four-week average, 122 reviews) and on anti_cheat (12 reviews), but these are small next to the 110× rise on 20 Oct. 7.0.0 also has only three weeks of history before it.

## Rule sensitivity (post hoc)

These variants were chosen after seeing the misses. They show what limits the rule, not a better result.

| Variant | Strict hits | Any changed topic | Headline in top 3 | Quiet-week alerts |
|---|---|---|---|---|
| Stand-in (lift ≥ 1.5, rank by lift) | 1 | 1 | 1 | 3 |
| lift ≥ 1.2 | 1 | 1 | 2 | 5 |
| no lift bar, rank by z | 1 | 3 | 3 | 6 |
| no lift bar, rank by rise in share | 1 | 2 | 3 | 6 |

Dropping the lift bar catches the 7.2.3 reaction (mods in the top three, dev_trust first) and puts crashes first after 7.0.0, with content (a headline topic) in the top three. It costs twice as many quiet-week alerts. Strict hits stay at 1 because dev_trust tops most weeks after 20 Oct.

## The team's alert rule

The team rule misses the other updates for the same reasons as the stand-in. Unweighted, the near misses show where:

| Update | Topic | Share vs 4-week mean | Ratio (needs 2.0) | Rise |
|---|---|---|---|---|
| 7.1.0 | dev_trust | 7.1% vs 4.5% | 1.57 | +2.6 pp |
| 7.2.3 | mods | 30.3% vs 18.5% | 1.63 | +11.7 pp |
| 7.2.3 | dev_trust | 38.7% vs 23.3% | 1.66 | +15.3 pp |

- **7.0.0 is caught since the 4 Dec fix.** The first version counted the 2-day bin of 14–15 Jul as a full week of history; its crash share (6.1%) lifted the mean before 7.0.0 from 2.9% to 3.7%, so the crash wave reached only 1.78×. Viktor's fix leaves partial weeks out, and crashes now alerts at 2.27×. The fix corrects a data error; the thresholds did not change.
- **7.2.3 is "rule blind after the wave" again.** mods rose by 11.7 points on the day of the mods-ban blog, but a ratio of 2 cannot be reached from a base of 18%. A rise-only test (it already asks for 2 points) would catch it.
- **The quiet weeks are clean unweighted.** The 2× ratio and the 2-point minimum remove the small alerts the stand-in raised (enemies_difficulty on 7 Sep, mods on 12 Oct). With vote weighting the team rule still fires on 15 Sep (monetisation, warbond release), 29 Sep (anti_cheat and mods) and 13 Oct (mods and cheaters). The last two are the edited-review leak: reviews dated by creation carry text written after 20 Oct.

## On the team's weekly series

`backtest.py --series team` runs the stand-in rule on Nicolai's series from `weekly_topics.py`. That series differs in four ways. Its weeks start on 20 Oct, a Tuesday. Topic shares count only negative reviews. Reviews are dated by creation. The weightings are votes and playtime. The vote weight is the same in both series (1 + ln(1 + helpful votes)).

| | Own series | Team series |
|---|---|---|
| Strict hits | 1 (7.2.0) | 2 (7.0.1, 7.2.0) |
| Top alert after 7.0.0 | anti_cheat | crashes |
| Quiet-week alerts (unweighted) | 3 | 7, in 3 weeks |

The second hit on the team series is not real. 7.0.1 came out on Monday 17 Aug, which in Tuesday-based weeks falls in the same week as 7.0.0. The crash wave that 7.0.0 caused is credited to the hotfix that fixed it.

The extra quiet-week alerts have two sources:
- **Warbond releases (15 Sep, 13 Oct).** Monetisation alerts fire after both. With only negative reviews counted, paid-content complaints stand out more. These are explained alarms.
- **Edited reviews (29 Sep, partly 13 Oct).** anti_cheat and mods fire before the anti-cheat change. This is the leak from dating reviews by creation: reviews edited after 20 Oct carry text from after the change.

Weighting by playtime gives the same strict hits. It adds account_platform to the 20 Oct top three (Linux and Steam Deck players).

Suggestion for the team series: date reviews by last edit (`timestamp_updated`), or at least report the effect. This removes the false anti-cheat alerts before 20 Oct. `outputs/hd2_topic_labels.csv.gz` would need the timestamp column for that.

## Limits to state in the report

- Nine cases, three of them major. These are cases, not a statistical test.
- The ground truth was drafted from the notes before any alert was computed. Two people checked it after the alert rule was final and agreed on every draft row and every judgement call; two listed topics were added. One checker (Casper) had seen the results.
- Topic shares rest on keywords with precision 0.68 and recall 0.77 (English and Chinese). Those numbers come after Viktor tuned the keywords on the same 200 hand labels, so they are optimistic. Before tuning: 0.645 and 0.697.
- Other languages (about 25% of reviews) have no topics.
- 7.0.0 has three weeks of history before it in the window.
