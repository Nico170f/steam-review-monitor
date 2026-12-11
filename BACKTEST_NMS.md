# No Man's Sky out-of-sample test: result

Scored once on 11 Dec 2026, following `NMS_TEST_PLAN.md`. Script: `score_nms.py`. Outputs: `outputs/nms_score.csv` (one row per version and rule) and `outputs/nms_score.json` (totals).

## Summary

Neither rule beats chance on No Man's Sky. Both stay silent for most versions: the weekly rule has an alert in the week of 3 of 22 versions, and the monitor has a rising topic after 5 of 22. When they do fire, the top alert names a headline topic for 1 of 3 (weekly) and 2 of 5 (monitor). Every hit is on a NEXT patch in the four weeks after NEXT launched, and none survives the secondary count. On Helldivers 2 the weekly rule scored 1 of 9, close to its chance level of 1.14, so the out-of-sample result agrees with the backtest: the rules are quiet, and when they speak it is mostly about bugs and crashes after a busy launch.

## What was tested

- **Rules:** `alert_rule.py` (unweighted) and `monitor.py`, both as committed in 9ed402d and unchanged since. Rerunning both on No Man's Sky reproduced the committed outputs exactly, so the scores come from the frozen code.
- **Ground truth:** `data/nms_patch_topics.csv`. Drafted by Claude (an AI assistant) from the Steam post text, checked independently by Casper and Nicolai (118 of 124 rows and 9 of 11 judgement calls agreed), and settled before any No Man's Sky alert was opened. 122 rows for 22 versions: 4 major updates and 18 patches. Details in `data/labels/nms_patch_check.md`.
- **Outcome**, as fixed in the protocol:
  - The top unweighted weekly alert in the full week that contains the version's date.
  - The monitor's rising topic with the highest z in its report for the version's post.
  - **Strict hit:** that topic is a headline topic. **Lenient hit:** it is any topic the version changed.
  - **Chance level:** the expected number of hits if every version's top alert were a random one of the 14 topics. **p:** the exact probability of at least the observed number of hits under that chance model.
  - **Secondary count:** only versions with no other version, or the NEXT launch, in the 7 days before them.

## Result

| Rule | Count | Versions | With an alert | Strict hits (chance, p) | Lenient hits (chance, p) | Headline in top 3 |
|---|---|---|---|---|---|---|
| Weekly | primary | 22 | 3 | **1** (3.36, p = 0.98) | 1 (8.71, p = 1.00) | 2 |
| Weekly | secondary | 11 | 1 | 0 (2.36) | 0 (5.07) | 0 |
| Monitor | primary | 22 | 5 | **2** (3.36, p = 0.88) | 3 (8.71, p = 1.00) | 4 |
| Monitor | secondary | 11 | 1 | 0 (2.36) | 0 (5.07) | 1 |

By kind (primary count):

| Rule | Major updates (4) | Patches (18) |
|---|---|---|
| Weekly | 0 strict, 0 lenient (chance 1.29) | 1 strict, 1 lenient (chance 2.07) |
| Monitor | 0 strict, 0 lenient (chance 1.29) | 2 strict, 3 lenient (chance 2.07) |

### The versions where a rule fired

| Version | Headline topics | Weekly top 3 | Monitor rising (by z) |
|---|---|---|---|
| 1.51 (26 Jul 2018) | crashes | — | bugs (lenient hit) |
| 1.52 (27 Jul 2018) | bugs | — | bugs (**strict hit**) |
| 1.53 (2 Aug 2018) | bugs, save_progress | bugs (**strict hit**) | bugs (**strict hit**), grind, crashes |
| 1.54 (7 Aug 2018) | crashes | bugs, crashes, grind (headline in top 3) | bugs, crashes, grind (headline in top 3) |
| Beyond (15 Aug 2019) | content_depth, controls_ui, grind, multiplayer, performance, vr | crashes, bugs | bugs, crashes, controls_ui (headline in top 3) |

All four NEXT patches came within two weeks of NEXT's launch on 24 Jul 2018, and each followed another version within 7 days. So the secondary count drops all of them, and with them every hit. 1.52 came one day after 1.51, so its monitor report shares reviews with 1.51's: the same problem as 7.2.1 on Helldivers 2.

For Beyond, both rules point at bugs and crashes, while the post announced VR, multiplayer and new content. Players complained about what broke, not about what was announced. The Steam post's full notes were on the game's website, and they may list the fixes behind those complaints; coding from the Steam post alone, as fixed in the protocol, misses them.

### Other measures

- **Fix shown as falling (monitor):** 1 version. After Foundation, `content_depth` complaints fell. That is the update's headline topic: it added base building, freighters and game modes, and "not enough to do" complaints went down.
- **Weekly alerts in weeks without a version:** 2 alerts in 50 such weeks: `grind` in Foundation (week of 13 Nov 2016, two weeks before the update) and `bugs` in NEXT (week of 11 Sep 2018).
- **Monitor rising episodes with no Steam post in the 3 days before:** 10 of 15. Four are in Beyond 6 to 18 days after its launch (`controls_ui`, `grind`, `content_depth` twice), four in NEXT in the weeks after its launch, and two are `bugs` in Expeditions. Most look like continued reaction to a big update rather than new events, but that is a reading, not a test.

## Why the rules are quiet

This is descriptive, after the scores, and changes no score.

- **Not too few reviews.** Foundation, Atlas Rises and Expeditions each had 1,100 to 1,840 labelled reviews in the week after their launch, yet the monitor's highest z for any topic was 0.4 to 1.1, far below its threshold of 3. The mix of complaints barely moved.
- **Big content updates change how many players complain more than what they complain about.** After Foundation the weekly negative share fell from 0.52 (mean of the weeks before) to 0.27, and after Atlas Rises from 0.31 to 0.11, while review volume rose 3 to 30 times. After Expeditions it stayed flat (0.09 to 0.10). The mix of complaint topics among the negative reviews barely moved, and that mix is what our rules watch. For launches like these the review score is the better signal; our rules are built for the case where it moves and cannot say why. Beyond is the counter-case: its negative share rose from 0.18 to 0.29, and both rules fired, on bugs and crashes.
- **Small windows for the weekly rule.** A full week has a median of 21 to 74 labelled negative reviews, depending on the window, so few topics can stand out.
- **NEXT is the exception.** Its launch brought a wave of new players and broken saves and crashes (patches 1.51–1.54), the kind of event the rules are built for, and both rules fired there.

## Compared with Helldivers 2

| | Helldivers 2 (backtest) | No Man's Sky (out of sample) |
|---|---|---|
| Versions | 9 | 22 |
| Weekly rule, strict | 1 (chance 1.14) | 1 (chance 3.36) |
| Monitor, strict | 3, or 2 counting 7.2.1 honestly (post hoc) | 2 (chance 3.36), 0 in the secondary count |
| Hits come from | the anti-cheat change and its patches | the NEXT launch patches |

On both games the rules catch one kind of event: a change that breaks things for many players at once. On both they miss most updates. No Man's Sky's headline topics are also broader (Beyond has six), which raises the chance level; a rule that names one topic has little room to beat it.

## Limits

- 22 versions, of which only 11 count in the secondary count; with so few alerts, no test here could show a small effect.
- The chance model assumes a top alert every time. A rule that stays silent scores below chance by design, so p near 1 says "quiet", not "wrong". When the rules did fire (3 weekly, 5 monitor), the top alert was a headline topic 1 and 2 times; that is not part of the protocol and is too few to test.
- The ground truth comes from Steam posts only; the big updates' full notes on the game's website were not used (protocol).
- The draft was made by an AI assistant. Two people checked every row, independently, and settled disagreements before scoring.
