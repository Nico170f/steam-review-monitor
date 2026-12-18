# Steam review monitor

Weekly complaint topics from Steam reviews, with an alert rule that flags rising topics and a
dashboard for a game studio's community manager.

- **Main case: Helldivers 2** (Steam app 553850). 42,451 reviews in 30 languages, 19 Jul to
  16 Nov 2026, nine versions (7.0.0 to 7.2.3).
- **Out-of-sample test: No Man's Sky** (Steam app 275850). About 45,800 reviews in five update
  windows from 2016 to 2021, 22 versions.

## Documents

- [Final presentation](docs/Business%20Intelligence%20Final.pdf)
- [Progress presentation](docs/Business%20Intelligence%20Progress.pdf)
- [Proposal](docs/Business%20Intelligence%20Proposal.pdf)

## Quick start

All data and outputs are in the repo, so you don't need to download or rebuild anything to look
at the results.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python dashboard.py --open     # dashboard at http://127.0.0.1:8766
```

To rerun the whole analysis, see [How to run](#how-to-run).

## Dashboard

`dashboard.py` serves `dashboard_ui.html` on http://127.0.0.1:8766 (`--port` to change it,
`--open` to open the browser). It needs only the standard library and pandas, and reads the files
in `outputs/` and `data/`. It opens on Helldivers 2 and can switch to No Man's Sky. It has four
tabs:

| Tab | Shows |
|---|---|
| Triage | the most important complaint topics, which developer team each goes to, the shift before vs. after an update, and the languages |
| Weekly | review volume with the update time line, weekly topic trends, Steam announcements, and this week's alerts |
| Reviews | the reviews behind a topic |
| Validation | keyword precision and recall per topic against the hand labels, labeller agreement, and data caveats |

## Folders and files

| Path | Contents |
|---|---|
| `*.py` (top level) | the scripts. Each one says in its docstring what it reads and writes |
| `data/raw/` | the reviews and full Steam post texts as gzipped JSON lines, plus `*_meta.json` per pull (window, pull time, pages) |
| `data/` | weekly review counts, Steam news lists, update lists and the two ground-truth files (`helldivers2_patch_topics.csv`, `nms_patch_topics.csv`) |
| `data/labels/` | hand-label samples, both labellers' files, adjudicated labels, the labelling guide, and the No Man's Sky ground-truth check |
| `outputs/` | everything the scripts write: topic labels, weekly series, alerts, monitor output, evaluations, figures |
| `TOPICS_HD2.md`, `TOPICS_NMS.md` | topic definitions for Helldivers 2 and No Man's Sky |

## Pipeline

```mermaid
flowchart LR
  A[collect_steam.py<br>reviews, weekly counts, news] --> B[label_reviews.py<br>keyword topics]
  A --> C[clean_reviews.py<br>data quality]
  B --> D[weekly_topics.py<br>weekly series + baseline]
  D --> E[alert_rule.py<br>weekly alerts]
  B --> F[monitor.py<br>daily detector, alert cards]
  E --> G[dashboard.py]
  F --> G
  B --> H[evaluate_labels.py<br>vs. hand labels]
  E --> I[backtest.py, error_analysis.py<br>Helldivers 2]
  E --> J[score_nms.py<br>No Man's Sky]
  F --> J
```

| Step | Script | Writes |
|---|---|---|
| Collect | `collect_steam.py` | `data/raw/*_reviews_*.jsonl.gz`, `data/*_weekly.csv`, `data/*_news.csv` |
| Find topics | `explore_topics.py` | `outputs/nmf_topics*.txt` (NMF groups we read to write the codebooks) |
| Label topics | `label_reviews.py` (codebooks in `topics_hd2.py`, `topics.py`) | `outputs/<game>_topic_labels.csv.gz`, `<game>_topic_counts.csv` |
| Other languages | `embed_reviews.py` (optional) | `outputs/<game>_embed_labels.csv.gz`, `<game>_embed_eval.json` |
| Cleaning | `clean_reviews.py` | `outputs/<game>_data_quality.json` |
| Weekly series | `weekly_topics.py` | `outputs/<game>_weekly_baseline.csv`, `<game>_weekly_topics.csv` |
| Weekly alerts | `alert_rule.py` | `outputs/<game>_alerts.csv` |
| Daily monitor | `monitor.py` | `outputs/<game>_monitor_episodes.csv`, `_updates.csv`, `_cards.md` |
| Hand labels | `make_label_sample.py`, `label_app.py`, `evaluate_labels.py` | `data/labels/<prefix>_*.csv`, `outputs/<game>_label_eval*.json/csv` |
| Backtest (Helldivers 2) | `backtest.py`, `error_analysis.py` | `outputs/hd2_backtest*`, `hd2_error_*` |
| Test (No Man's Sky) | `make_nms_coding_sheet.py`, `make_nms_check_tool.py`, `check_nms_evidence.py`, `score_nms.py` | `data/labels/nms_patch_coding.*`, `nms_check_tool.html`, `outputs/nms_score.*` |
| Figures | `make_progress_figures.py`, `make_figures.py` | `outputs/fig_*.png` |

`<game>` is `hd2` or `nms`. `games.py` holds each game's files, split date and sampling quotas.

## How to run

Python 3 with `requirements.txt` (pandas, matplotlib, scikit-learn). `collect_steam.py` needs only
the standard library. Every script that takes `--game` uses No Man's Sky when it is left out, so
pass `--game hd2` for Helldivers 2.

### 1. Collect (optional, the data is in the repo)

The collector waits 1 second between requests, about 2 to 4 seconds per API page.

```bash
# Helldivers 2
python3 collect_steam.py reviews --appid 553850 --start 2026-07-19 --end 2026-11-16 --out data/raw/helldivers2_reviews_120d.jsonl.gz
python3 collect_steam.py weekly  --appid 553850 --weeks 26 --out data/helldivers2_weekly.csv
python3 collect_steam.py news    --appid 553850 --count 60 --out data/helldivers2_news.csv --contents data/raw/helldivers2_news.jsonl.gz

# No Man's Sky (one reviews call per window in data/nms_updates.csv)
python3 collect_steam.py reviews --appid 275850 --start 2018-05-01 --end 2018-10-16 --out data/raw/nms_reviews_next.jsonl.gz
python3 collect_steam.py weekly  --appid 275850 --start 2016-08-08 --end 2026-11-23 --out data/nms_weekly.csv
python3 collect_steam.py news    --appid 275850 --all --out data/nms_news.csv --contents data/raw/nms_news.jsonl.gz
```

On a python.org install of Python on macOS, run `Install Certificates.command` first or set
`SSL_CERT_FILE=/etc/ssl/cert.pem`, or the requests fail with a certificate error.

### 2. Labels, series, alerts and monitor

```bash
for g in hd2 nms; do
  .venv/bin/python label_reviews.py   --game $g
  .venv/bin/python clean_reviews.py   --game $g
  .venv/bin/python weekly_topics.py   --game $g
  .venv/bin/python alert_rule.py      --game $g
  .venv/bin/python monitor.py         --game $g
  .venv/bin/python evaluate_labels.py --game $g
done
.venv/bin/python make_progress_figures.py
```

The embedding labels for languages other than English and Chinese need the extra packages:

```bash
.venv/bin/pip install -r requirements-embed.txt
.venv/bin/python embed_reviews.py --game hd2
```

### 3. Evaluate

```bash
# Helldivers 2 backtest
.venv/bin/python backtest.py --rule team      # main result: alert_rule.py on the team series
.venv/bin/python backtest.py                  # stand-in rule, reviews dated by last edit
.venv/bin/python backtest.py --date created   # stand-in rule, reviews dated by first post
.venv/bin/python backtest.py --series team    # stand-in rule on the team series
.venv/bin/python error_analysis.py            # after all four

# No Man's Sky test
python3 check_nms_evidence.py                 # every ground-truth quote is in its post
.venv/bin/python score_nms.py
```

### Hand labelling

```bash
.venv/bin/python make_label_sample.py --game hd2                    # fixed seed, refuses once labelling has started
.venv/bin/python label_app.py --game hd2 --labeler <name>            # http://127.0.0.1:8765
.venv/bin/python label_app.py --game hd2 --labeler <name> --second   # the 40 double-labelled rows
```

How to label is in `data/labels/LABELING_GUIDE.md`.

## Methodology

- **Data.** Steam's public `IUserReviewsService/GetAppReviews` and `ISteamNews/GetNewsForApp`
  APIs (no key). We drop each reviewer's Steam ID when we collect. Steam returns each review as it
  is today, so edited reviews show their new text and verdict, and deleted reviews are missing.
- **Topics.** We found candidate topics with NMF on TF-IDF of English negative reviews, read the
  groups and the reviews behind them, and wrote a codebook of 14 topics per game. Each topic is a set of keyword patterns for English and Simplified Chinese
  (about 76% of the Helldivers 2 reviews). A review can have several topics or none. An optional
  multilingual sentence-embedding model (`paraphrase-multilingual-MiniLM-L12-v2` with one logistic
  regression per topic) covers the other languages.
- **Weekly series.** For each week, topic and weighting (none, helpful votes, playtime), the
  complaint share of the labelled reviews. The **baseline** is the weekly share of negative reviews.
- **Weekly alert rule** (`alert_rule.py`). A topic alerts when its share is at least 2 times its
  mean over the previous four full weeks, at least 2 percentage points above it, and carried by at
  least 10 negative reviews. Topics that grew faster than negative reviews overall rank first.
- **Daily monitor** (`monitor.py`). A daily detector for rising and falling topics, a report for
  every Steam post, and alert cards with example reviews. It was designed after the Helldivers 2
  backtest, so its Helldivers 2 score is post hoc.
- **Ground truth.** For each version, the topics its patch notes changed, with a quote as
  evidence: *headline* if the post's intro or highlights name it, *listed* if only the body does.
  Coded from the post text before any alert was scored, and checked by two people independently.

## Evaluation

Each method is compared with a simple baseline.

**Topic labels vs. 200 hand labels per game** (`evaluate_labels.py`). Two labellers each coded
40 of the 200 reviews; disagreements were adjudicated.

| | Helldivers 2 | No Man's Sky |
|---|---|---|
| Complaint detection, keyword topics (precision / recall) | 0.92 / 0.84 | 0.93 / 0.74 |
| Complaint detection, baseline: negative review (precision / recall) | 0.80 / 0.91 | 0.78 / 0.82 |
| Topics, English and Chinese (precision / recall) | 0.68 / 0.77 | 0.71 / 0.65 |
| Labeller agreement: complaint (kappa) | 1.00 | 0.95 |
| Labeller agreement: exact same topics | 70% | 85% |

**Alerts vs. patch notes.** A *strict hit* means the top alert in the week of a version names
one of its headline topics; *lenient* means any topic it changed. Chance is the expected number of
hits if the top alert were a random topic.

| | Versions | Strict hits | Chance | Notes |
|---|---|---|---|---|
| Helldivers 2, weekly rule (`backtest.py --rule team`) | 9 | 1 (7.2.0, anti-cheat) | 1.14 | 1 more lenient hit; 0 alerts in weeks with no update |
| No Man's Sky, weekly rule (`score_nms.py`) | 22 | 1 | 3.36 (p = 0.98) | |
| No Man's Sky, daily monitor (`score_nms.py`) | 22 | 2 | 3.36 (p = 0.88) | |

The negative-share baseline fires in the anti-cheat week too, but can't say which topic caused
it. Weighting by votes or playtime gives the same hits and adds false alarms (5 and 2 quiet-week
alerts against 0), so the rule runs unweighted.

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
