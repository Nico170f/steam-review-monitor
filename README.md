# Steam review monitor

BI team project, Business Intelligence, Fall 2026, Chung-Ang University.
Team: David Djarahi (team leader), Nicolai Steen Hansen, Viktor Pyndt Tost, Casper Holm Bach.

We build weekly complaint topics from Steam reviews. The goal is to help a game studio's community manager decide which player feedback goes to the developers first. The case is **No Man's Sky** (Steam app ID 275850), and the focus is the **NEXT** update from 24 Jul 2018. The Helldivers 2 data from the proposal is kept in `data/` as well.

## Data

| File | What it is |
|---|---|
| `data/nms_updates.csv` | The five updates we study, their dates and the review window pulled for each |
| `data/nms_news.csv` | Every Steam announcement for No Man's Sky (156 posts, Aug 2016 onwards) |
| `data/nms_weekly.csv` | Reviews and negative reviews per week since launch |
| `data/raw/nms_reviews_<update>.jsonl.gz` | Every review written inside one update's window (foundation, atlas_rises, next, beyond, expeditions) |
| `data/raw/*_meta.json` | Window, pull time, number of reviews and API pages for each raw file |
| `data/helldivers2_*.csv`, `data/raw/helldivers2_reviews_120d.jsonl.gz` | Helldivers 2 data from the proposal (16 Nov 2026) |
| `data/helldivers2_updates.csv` | The nine Helldivers 2 versions in the window, major or patch, for the backtest |
| `data/labels/` | Hand-label samples and labels for both games, and the labeling guide |
| `outputs/` | Profiles (`*_profile.json`), topic labels, data quality, weekly series and figures |

Update windows (UTC dates; the end date is exclusive):

| Update | Date | Window | Reviews |
|---|---|---|---|
| Foundation | 27 Nov 2016 | 4 weeks before to 8 weeks after | 7,091 |
| Atlas Rises | 11 Aug 2017 | 4 weeks before to 8 weeks after | 5,207 |
| NEXT (focus) | 24 Jul 2018 | 12 weeks before to 12 weeks after | 18,316 |
| Beyond | 15 Aug 2019 | 4 weeks before to 8 weeks after | 7,758 |
| Expeditions | 31 Mar 2021 | 4 weeks before to 8 weeks after | 7,401 |

Pulled on 27 Nov 2026.

The dates come from Steam's announcement posts. NEXT is the exception: the feed has no launch post. The daily review counts in `outputs/nms_profile.json` confirm 24 Jul 2018, with about 80 reviews a day before, 699 on 24 Jul and 1,838 on 25 Jul.

Each raw file has one review per line as JSON, gzipped. Fields: review text, language, `voted_up`, created and updated timestamps, helpful and funny votes, comment count, purchase flags, and the author's playtime and number of reviews.

Things to know about the data:

- It comes from Steam's public `IUserReviewsService/GetAppReviews` and `ISteamNews/GetNewsForApp` APIs. Neither needs a key.
- We drop each reviewer's Steam ID when we collect and never look up profiles.
- Steam returns each review as it is today. A review edited later shows its new verdict, and deleted reviews are missing. `nms_profile.json` reports how many reviews were edited.
- We include reviews that Steam marks as off-topic review activity. None of the No Man's Sky windows is marked, so the counts are the same with or without Steam's filter.
- Steam's Web API Terms allow 100,000 calls a day. They ask for credit to Valve and a link to Steam, and the data must not be presented as endorsed by Valve.

## How to run

Python 3 with the packages in `requirements.txt`. `collect_steam.py` needs only the standard library.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Collect (about 2 to 4 seconds per API page, since the collector waits 1 second between requests):

```bash
python3 collect_steam.py news    --appid 275850 --all --out data/nms_news.csv
python3 collect_steam.py weekly  --appid 275850 --start 2016-08-08 --end 2026-11-23 --out data/nms_weekly.csv
python3 collect_steam.py reviews --appid 275850 --start 2018-05-01 --end 2018-10-16 --out data/raw/nms_reviews_next.jsonl.gz
```

The windows for the other updates are in `data/nms_updates.csv`. Profile the windows:

```bash
.venv/bin/python profile_nms.py
```

`profile_sample.py` and `make_figures.py` are the Helldivers 2 profile and chart from the proposal.

### Hand labels

We hand label 200 reviews per game. The three scripts take `--game hd2` (Helldivers 2) or `--game nms` (No Man's Sky, the default); `games.py` holds each game's files, split date and sampling quotas. How to label is in `data/labels/LABELING_GUIDE.md`; the topics are defined in `TOPICS_HD2.md` and `TOPICS.md`.

Draw the sample (fixed seed, so it always gives the same reviews; it refuses once labeling has started):

```bash
.venv/bin/python make_label_sample.py --game hd2
```

It writes `data/labels/hd2_label_sample.csv` (`next_label_sample.csv` for No Man's Sky): 200 reviews in twelve strata (before/after the key update; English, Simplified Chinese or other; negative/positive), with a weight per row. Label them on a local page (standard library only) at http://127.0.0.1:8765:

```bash
.venv/bin/python label_app.py --game hd2 --labeler <your name>
```

Compare the hand labels with the keyword labels (works on a partly labeled file too):

```bash
.venv/bin/python evaluate_labels.py --game hd2
```

It writes precision and recall per topic to `outputs/<game>_label_eval_topics.csv`, the totals per language, complaint detection against the negative-review baseline and labeler agreement to `outputs/<game>_label_eval.json`, and every false positive and false negative to `outputs/<game>_label_errors.csv`. Agreement compares the two labelers' original files; rows they disagreed on are settled in `data/labels/<prefix>_labels_adjudicated.csv`, which precision and recall use instead of the first labels (see the labeling guide).

### Cleaning, weekly series and baseline

Run these after `label_reviews.py` for each game (`--game hd2` or `--game nms`):

```bash
.venv/bin/python clean_reviews.py --game hd2
.venv/bin/python weekly_topics.py --game hd2
.venv/bin/python make_progress_figures.py
```

`clean_reviews.py` writes `outputs/<game>_data_quality.json`: how many reviews are duplicates, empty, under 20 characters, carry Steam formatting tags, were edited more than a day later, have no playtime, were free or refunded, or are in a language without keyword patterns. It also counts how many keyword topics would change if the text were cleaned first (`clean_text()` strips the formatting tags and can be imported).

`weekly_topics.py` writes two tables. `outputs/<game>_weekly_baseline.csv` has one row per week: reviews, the negative share (the baseline), labelled reviews, and the updates and Steam posts in that week. `outputs/<game>_weekly_topics.csv` has one row per week, topic and weighting (`none`, `votes`, `playtime`), with the complaint share, the share of negative reviews and the count behind them. Weeks are 7-day bins counted from the key update, so week 0 starts on the update day. The script's docstring defines both shares and the weights. Helpful votes are counted on the day of the pull, not in the week of the review, so vote weighting can see votes from the future; playtime at review does not have that problem.

`make_progress_figures.py` draws the baseline above the three fastest-growing complaint topics for Helldivers 2 and for the No Man's Sky NEXT window (`outputs/fig_weekly_topics_*.png`).

`data/helldivers2_updates.csv` lists the nine Helldivers 2 versions in the window (7.0.0 to 7.2.3) for the backtest. Steam tags only the six patches as patch notes; the three major updates (7.0.0, 7.1.0 and 7.2.0 with the anti-cheat change) are untagged, so the list marks each as `major` or `patch`.

### Backtest

`data/helldivers2_patch_topics.csv` records which topics each version changed, with a quote from the notes as evidence. It was coded before any alert was computed. `headline` topics are in the post's intro or highlights (or the same-day anti-cheat announcement), `listed` topics only in the body. The full text of each announcement comes from:

```bash
python3 collect_steam.py news --appid 553850 --count 60 --out data/helldivers2_news.csv --contents data/raw/helldivers2_news.jsonl.gz
```

(On a python.org install of Python on macOS, run `Install Certificates.command` first or set `SSL_CERT_FILE=/etc/ssl/cert.pem`, or the request fails with a certificate error.)

```bash
.venv/bin/python backtest.py                  # reviews dated by their last edit
.venv/bin/python backtest.py --date created   # dated by when they were first posted
.venv/bin/python backtest.py --series team    # stand-in rule on the team series from weekly_topics.py
.venv/bin/python backtest.py --rule team      # the team pipeline: alert_rule.py on that series (main result)
```

It builds the weekly topic shares (unweighted, vote-weighted, and votes plus reviewer expertise for λ from 0 to 1), runs a stand-in alert rule and the negative-share baseline, and checks the top alert in each update's week against the coded topics. Outputs: `outputs/hd2_backtest_weekly.csv`, `hd2_backtest_alerts.csv`, `hd2_backtest.csv`, `hd2_quiet_alerts.csv` (alerts in weeks with no version, with that week's announcements) and `hd2_backtest.json`. The docstring in `backtest.py` gives the rule and the hit definitions.

```bash
.venv/bin/python error_analysis.py   # after backtest.py, both --date versions
```

It writes the cause of each hit, miss and quiet-week alert to `outputs/hd2_error_cases.csv`, and the hypothesis checks, a post-hoc rule sensitivity check and the effect of review dating to `outputs/hd2_error_analysis.json`. `BACKTEST_HD2.md` is the write-up.

### Dashboard

```bash
python3 dashboard.py                    # http://127.0.0.1:8766 (use .venv/bin/python outside the venv)
python3 dashboard.py --port 8800 --open
```

The community manager opens it once a week to decide which complaint topics go to the developers, which get a public answer and which to keep watching. You pick a game (for No Man's Sky also one of the five update windows), a weighting and a week. The page opens on week 0, the week of the key update. For that week it shows:

- the weekly negative share and the complaint share of up to three topics, with the update dates from `data/helldivers2_updates.csv` and `data/nms_updates.csv` drawn as lines
- the week's alerts from `alert_rule.py` in rank order, each with its most helpful negative reviews from that week. Topics that only follow the overall mood are folded away under the ones that stand out
- every topic's complaint share that week and the week before, with its keyword precision from the hand labels

The dashboard does not compute its own numbers. It reads `outputs/<game>_weekly_baseline.csv`, `_weekly_topics.csv`, `_alerts.csv`, `_topic_labels.csv.gz`, `_label_eval.json` and `_label_eval_topics.csv`, so run those scripts first. At start-up it runs `alert_rule.flags()` on the weekly series and prints a warning if `_alerts.csv` no longer matches. Weeks are the 7-day bins from `weekly_topics.py`, and partial weeks at the edge of a window are left out, as in the alert rule. The example reviews for a topic are the negative, labelled reviews with that topic in the week's bin, so their count equals `negative_with_topic`.

It needs only the standard library and pandas, and it loads no CDN. The Helldivers 2 and No Man's Sky reviews are frozen: the report, the backtest and `monitor.py` were run on them, so the page never pulls them again. "+ Add game" (or `python3 pipeline.py --add-appid <id>`) tracks another Steam game, and "Fetch & process" pulls that game's newest reviews. `pipeline.py` labels an added game with the team's own code (the codebook's `label()` and `vote_weight()` as in `label_reviews.py`, then `weekly_topics.series()` and `alert_rule.flags()`). It uses the No Man's Sky codebook, which has not been checked against hand labels for any other game, and it stops the series before the day of the last pull, whose reviews are incomplete. If no update date is given, week 0 is only a reference date. `python3 pipeline.py --game hd2` re-runs the scripts for a case-study game without fetching. Review IDs and Steam IDs never reach the page. The JSON endpoints are `/api/meta`, `/api/series?game=hd2&window=120 days&weighting=none`, `/api/reviews?game=hd2&window=120 days&week=0&topic=anti_cheat`, `POST /api/games` and `POST /api/refresh?game=<added game>`.

Tested with Python 3.14.7, pandas 3.0.6 and matplotlib 3.11.2 on macOS.
