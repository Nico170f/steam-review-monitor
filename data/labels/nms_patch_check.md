# No Man's Sky ground truth: draft and checks

The draft is `data/nms_patch_topics.csv`: 124 rows for 22 versions (50 headline, 74 listed). Claude drafted it on 11 Dec 2026 from the Steam post text in `nms_patch_coding.md`, following `NMS_TEST_PLAN.md`. No alert or monitor output was read. A script confirmed that every quoted fragment appears in its post.

## How the draft was coded

- **Versions:** the 19 posts marked `version` in the coding sheet, plus Development Update 5 (Patch 1.63) and Development Update 2 (Patch 2.12), because both list changes shipped that day. The three posts with fewer than 7 days left in their window (1.38, Developer Update 6 and the Mass Effect post) are not coded. Neither is the NEXT launch.
- **Headline:** a topic named in the post's intro or highlight list. If a post is only a list of fixes and its intro names no focus, the topic with the most items is headline. Two topics with about the same number of items are both headline.
- **Listed:** a topic that appears only in the body.
- **Mapping the changes to topics in `TOPICS.md`:**
  - New modes, story, missions, items and creatures → `content_depth`.
  - Economy, prices, rewards, resource costs and inventory space → `grind`.
  - Ship handling, key bindings, controllers, menus, HUD and the galaxy map → `controls_ui`.
  - Hazards, tutorials and help for new or returning players → `survival_onboarding`.
  - Fixes for saves that won't load or for lost items → `save_progress`.
  - Memory use, optimisation and load times → `performance`.
  - Translation and text fixes → `localisation`.
  - The mod warning in 1.12 and audio-only fixes get no topic.
  - `price_value` and `trust_hype` are never coded: no post changes the price, and a post's tone is not a change to the game.

## Judgement calls (each checker answers these)

| # | Version | Call in the draft | Alternative |
|---|---|---|---|
| 1 | Foundation | `survival_onboarding` headline (Survival mode) | listed, or none |
| 2 | 1.12 | `crashes` and `bugs` both headline (3–4 items each) | `crashes` alone headline |
| 3 | 1.34 | `bugs` headline, `save_progress` listed, even though the save-size fix comes first and is stressed | `save_progress` headline too |
| 4 | 1.51, 1.52, 1.53 | `save_progress` listed, even though save fixes come first in each post | `save_progress` headline |
| 5 | 1.57 | `crashes` and `bugs` headline (the intro names stability and gameplay fixes); `performance` listed, even though it has four items | `performance` headline too |
| 6 | 1.3 | Not coding `trust_hype` for "We have been quiet, but we have been listening intently" | `trust_hype` listed |
| 7 | Development Update 5 and 2 | Both are versions | not versions |
| 8 | Development Update 5 | `grind` headline (larger exocraft inventories, easier summoning) | `controls_ui`, or listed |
| 9 | Beyond | `grind` headline from "Technology trees; Gameplay Balance" | none |
| 10 | Expeditions | `survival_onboarding` headline ("early game balance ... get back into playing") and `combat` headline ("combat enhancements" in the intro) | listed |
| 11 | 1.59, 1.61, Development Update 2 | Community research missions and Quicksilver items → `content_depth` headline | listed |

## Check form

Each checker works alone and does not see the other's answers. For each row in the CSV, check that the quote is in the post, that the topic fits, and that the role is right. Then look for changes the draft missed, and answer the 11 calls above.

| Checker | Date | Rows OK / 124 | Rows disputed (version, topic, why) | Missing rows proposed | Calls 1–11 (agree / alternative) |
|---|---|---|---|---|---|
| Casper | | | | | |
| Nicolai | 11 Dec 2026 | 123 | Expeditions, `survival_onboarding`: headline → listed (no reason given) | None (read all posts) | Agree with 1–9 and 11. Call 10: alternative (listed) for `survival_onboarding`, agree on `combat` |

Agreement and the final changes go in `BACKTEST_NMS.md` when scoring is done.
