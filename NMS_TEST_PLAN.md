# No Man's Sky out-of-sample test: protocol

Agreed and committed 11 Dec 2026, **before** any No Man's Sky ground truth is coded and before anyone scores an alert. After that commit, nothing in this file, in `alert_rule.py` or in `monitor.py` changes.

## Question

Do the two alert rules, frozen as they are after the Helldivers 2 work, point at what an update changed on a game they were not built on?

- **Weekly rule:** `alert_rule.py`, unweighted, as in the Helldivers 2 backtest's main result.
- **Daily monitor:** `monitor.py`, as committed in 9ed402d.

Both are scored once on their outputs for No Man's Sky. Neither is changed, re-run with other settings or re-tuned after the scores are seen.

Amended 11 Dec 2026, before any coding: the ground truth is drafted by Claude and checked by two people, the same procedure as for Helldivers 2 (see `BACKTEST_HD2.md`). The first version named Casper as coder.

## Blinding

- The ground truth is drafted by Claude (an AI assistant) from the post text, then checked independently by Casper and by Nicolai, as the Helldivers 2 ground truth was. None of the three has seen any No Man's Sky alert, and none opens `outputs/nms_alerts.csv`, `outputs/nms_monitor_*` or the dashboard's No Man's Sky view until the ground truth is committed.
- Viktor and David have seen or produced those outputs, so they do not draft or check, and they do not discuss No Man's Sky alerts with the checkers until then.
- Drafting and checking use only the text of the Steam posts (`data/raw/nms_news.jsonl.gz`) and `TOPICS.md`.

## Versions

A version is a Steam post that lists changes shipped to the game on that day: the launch post of each of the five updates and every patch post in its window. Same-day duplicate posts count once, and an official post about the update on the same day counts as part of its notes, as for Helldivers 2. Announcements, trailers and posts without changes to the game are not versions. Whether a "Development Update" post or the Mass Effect post is a version is decided by the coders from its text, before the ground truth is committed and before any scoring.

Proposed list, from the post titles (to be confirmed from the text):

| Window | Versions |
|---|---|
| Foundation | Foundation (27 Nov 2016), Patch 1.12 (7 Dec), Patch 1.13 (12 Dec) |
| Atlas Rises | 1.3 Atlas Rises (11 Aug 2017), Patches 1.31, 1.32, 1.33, 1.34, 1.35, 1.37, 1.38 |
| NEXT | 1.51, 1.52, 1.53, 1.54, 1.57, 1.59, 1.60, 1.61; Development Update 5 and Developer Update 6 if they list changes |
| Beyond | 2.0 Beyond (15 Aug 2019); Development Update 2 if it lists changes |
| Expeditions | Expeditions (31 Mar 2021); the Mass Effect post if it lists changes |

- **NEXT launch (24 Jul 2018):** the Steam feed has no launch post, so it has no notes in our source. **Decided:** it is left out of the score, consistent with using Steam posts only, and reported separately as a descriptive case.
- **Versions too close to the end of a window** (fewer than 7 days of reviews after the post inside the window) are left out, since neither rule can see a full week after them. This applies to 1.38, Developer Update 6 and the Mass Effect post if they count as versions.

A known limit: Steam's launch posts for the big updates are short and may link to fuller notes elsewhere. Coding from the Steam post alone is consistent with Helldivers 2 but may under-count what those updates changed; the report states this.

## Ground truth

`data/nms_patch_topics.csv`, in the same format as `data/helldivers2_patch_topics.csv` (version, date, kind, topic, role, source, evidence), using the topics in `TOPICS.md`:

- **headline:** a topic named in the post's intro or highlights. A post with neither counts its main changes as headline.
- **listed:** a topic that appears only in the body.
- Each row quotes the text that supports it.

Casper and Nicolai each check every draft row (quote found, topic fits, role right) and look for missing changes, independently of each other. The draft lists its judgement calls, and each checker answers them. Agreement with the draft and between the checkers is reported. Disagreements are settled by discussion and recorded in the file's history. The report states that the draft was made with an AI assistant and checked by two people, for both games.

## Scoring (fixed now)

The same outcome as the Helldivers 2 backtest:

- **Weekly rule:** the top-ranked unweighted alert in the week that contains the version's date. No alert in that week means a miss.
- **Daily monitor:** in the monitor's report for the version's post, the `rising` topic with the highest z. No rising topic means a miss.
- **Strict hit:** that topic is a headline topic of the version. **Lenient hit:** it is any topic the version changed. **Headline in top 3** is reported too.
- **Chance level:** if the top alert were a random topic, the expected strict hits are the sum over versions of (headline topics / 14 topics), and likewise for lenient hits.
- **Test against chance:** the probability of at least the observed number of strict hits if each version's top alert were a random topic (a Poisson-binomial tail, computed exactly). Reported for each rule.
- **Primary count:** every version as it is. **Secondary count, also fixed now:** only versions with no other version in the 7 days before them, so a hotfix cannot get credit for the update before it (the problem with 7.0.1 and 7.2.1 on Helldivers 2).
- Results are reported for major updates and patches separately as well as together.
- **Alerts with no update:** for the weekly rule, alerts in full weeks with no version; for the monitor, rising episodes with no Steam post in the 3 days before. Reported, not part of the hit count.

## What gets reported

The scores of both rules against chance, whatever they are, in the report and on the results slides, as the out-of-sample test. Helldivers 2's 1 of 9 stays the main backtest. If the rules do no better than chance on No Man's Sky, that is the result.

## Schedule

| Day | Step | Who |
|---|---|---|
| 1 | Agree on and commit this protocol; pull the post text | team, Casper |
| 2 | Draft the ground truth | Claude |
| 2–3 | Independent checks | Casper, Nicolai |
| 3 | Commit the ground truth | Casper |
| 4 | Score both rules once | Casper |
| 5 | Write-up, report section, slides | Casper |
