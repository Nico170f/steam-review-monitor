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
| `outputs/` | Profiles (`*_profile.json`) and figures |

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

Draw the 200 reviews for hand labeling (fixed seed, so it always gives the same reviews):

```bash
.venv/bin/python make_label_sample.py
```

It writes `data/labels/next_label_sample.csv`: 200 reviews from the NEXT window in twelve strata (before/after the update; English, Simplified Chinese or other; negative/positive), with a weight per row. How to label them is in `data/labels/LABELING_GUIDE.md`, and the topics are defined in `TOPICS.md`. Label them on a local page (standard library only) at http://127.0.0.1:8765:

```bash
.venv/bin/python label_app.py --labeler <your name>
```

Compare the hand labels with the keyword labels (works on a partly labeled file too):

```bash
.venv/bin/python evaluate_labels.py
```

It writes precision and recall per topic to `outputs/label_eval_topics.csv`, the totals per language, complaint detection against the negative-review baseline and labeler agreement to `outputs/label_eval.json`, and every false positive and false negative to `outputs/label_errors.csv`.

Tested with Python 3.14.7, pandas 3.0.6 and matplotlib 3.11.2 on macOS.
