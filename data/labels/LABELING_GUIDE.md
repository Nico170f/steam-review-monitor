# Hand labels: how to label

The hand labels are our ground truth. We use them to measure precision and recall of the keyword topic labels, per topic and per language. We label 200 reviews per game:

| Game | `--game` | Topics defined in | Keyword patterns | Files in this folder | Status |
|---|---|---|---|---|---|
| Helldivers 2 (main case) | `hd2` | `TOPICS_HD2.md` | `topics_hd2.py` | `hd2_label_sample.csv`, `hd2_labels.csv`, `hd2_labels_second.csv` | To label |
| No Man's Sky (comparison game) | `nms` | `TOPICS_NMS.md` | `topics.py` | `next_label_sample.csv`, `next_labels.csv`, `next_labels_second.csv` | Done |

Read the game's TOPICS file before you start and keep it open while labeling. Every command below takes `--game`; without it, the scripts use No Man's Sky.

## Files

| File | What it is |
|---|---|
| `<prefix>_label_sample.csv` | The 200 reviews, made by `make_label_sample.py`. Do not edit it. The script refuses to redraw it once labeling has started. |
| `<prefix>_labels.csv` | Copy of the sample that we label in. |
| `<prefix>_labels_second.csv` | The second labeler's labels for the 40 rows with `double_label = True`. |
| `<prefix>_labels_adjudicated.csv` | The final labels both labelers agreed on for the rows where they disagreed, with both original labels and the reason. |

## Labeling

Label with the local labeling page (from the repo root):

```bash
.venv/bin/python label_app.py --game hd2 --labeler Casper
```

Open http://127.0.0.1:8765. The page shows one review at a time and saves every label straight to `<prefix>_labels.csv`, which it creates from the sample the first time. You can stop and come back; it opens at the first unlabeled review. It hides the thumbs up/down and the stratum, shows the TOPICS definition when you hover a topic, and has translate links for non-English reviews.

| Key | Does |
|---|---|
| `y` / `n` / `u` | complaint yes / no / unclear (no and unclear clear the topics) |
| `1`–`9`, `0`, `q`, `w`, `e`, `r` | toggle a topic (the key is on each button). Picking a topic sets complaint to yes |
| `Enter` | save and go to the next unlabeled review (also from the notes box) |
| `←` / `→` | previous / next review without saving |

The second labeler runs `.venv/bin/python label_app.py --game hd2 --labeler <name> --second`, which only shows the 40 double-label rows and writes `<prefix>_labels_second.csv`.

A spreadsheet works too: copy the sample to `<prefix>_labels.csv`, fill the columns below and export back to CSV (UTF-8, comma-separated). When done, `evaluate_labels.py --game <game>` compares the hand labels with the keyword labels.

## The samples

Each sample has 200 reviews in twelve strata: before or after the game's key update, English, Simplified Chinese or another language, negative or positive. The quotas are in `games.py`.

| | Helldivers 2 | No Man's Sky |
|---|---|---|
| Window | 19 Jul to 16 Nov 2026 (the 120-day pull) | 1 May to 16 Oct 2018 (NEXT window) |
| Split at | 20 Oct 2026, anti-cheat change and update 7.2.0 | 24 Jul 2018, NEXT |
| Before / after | 100 / 100. Before holds updates 7.0.0 and 7.1.0 | 75 / 125 |
| Negative / positive | 126 / 74 | 119 / 81 |

| Language | Rows | Why |
|---|---|---|
| English | 140 | Main language, keyword patterns exist |
| Simplified Chinese | 40 | Second language with keyword patterns, enough rows for its own precision and recall |
| Other (Russian, Portuguese, French, ...) | 20 | No keyword patterns. Shows what the keyword labels miss, and tests multilingual embeddings later |

Negatives and the smaller strata are oversampled, so the sample is not a picture of the window. The `weight` column says how many reviews in the window each row stands for, and `evaluate_labels.py` uses it for whole-window numbers. Rows are shuffled, so the stratum gives no hint while labeling. Helldivers 2 reviews are short (median 57 characters in the window), so expect many quick `no` labels.

## The columns to fill

**topics**: the topic names from the game's TOPICS file, separated by `;`, for example `anti_cheat;mods`. Follow the general rules and the close calls there. In short: a topic only when the review complains about it, several topics allowed, none for reviews that only say the game is bad without saying why.

**complaint**: `yes`, `no` or `unclear`.

- `yes` if the review complains about something concrete. This is `yes` even when no topic fits. Then leave `topics` empty and write the theme in `notes`, which tells us what the topic list misses.
- `no` if it does not, including "lol no", memes, insults with no reason ("fuck arrowhead") and "it's bad" with no reason.
- A positive review can be a complaint ("Recommended, but it crashes every other mission" is `yes` with `crashes`).
- `unclear` when you cannot tell even after translating. Use it rarely.
- Every row with a topic must have `complaint = yes`.

**labeler**: your first name.

**notes**: anything that helps later: "translated", "sarcasm", "complaint is about a later update", the theme of an uncovered complaint.

## Rules

- Label what the text says, not the thumbs up or down.
- Label blind: do not run the keyword patterns on a review or look at its keyword labels before you label it.
- Non-English reviews: translate with DeepL or Google Translate and write "translated" in `notes`. Label the meaning; do not look for the keywords. `TOPICS_HD2.md` lists the Chinese nicknames (箭头 is Arrowhead, 小蓝熊 is Easy Anti-Cheat, 债券 are warbonds).
- `edited_after_window = True` means the author changed the review after the window ended. Judge the whole text as it is, and add a note if the complaint is clearly about a later update.
- Do not change a label after you have seen the keyword output for that review. If the guide or the TOPICS file was unclear, fix it and relabel every affected row.

## Agreement

40 rows have `double_label = True`. A second teammate labels these on their own in `<prefix>_labels_second.csv` without seeing the first labels. `evaluate_labels.py` reports Cohen's kappa for `complaint` and per topic. Talk through the disagreements and sharpen the TOPICS file where they come from the definitions.

### Settling disagreements (adjudication)

Never edit `<prefix>_labels.csv` or `<prefix>_labels_second.csv` after the second labeler has finished. They are the two independent labelings, and agreement is always measured between them. Editing one to match the other would raise agreement without either labeler having been more consistent.

Instead, write the final label for each disputed row in `<prefix>_labels_adjudicated.csv`:

| Column | What goes in it |
|---|---|
| `label_id`, `complaint`, `topics` | The final label, same rules as above |
| `first_labeler`, `first_topics`, `second_labeler`, `second_topics` | What each labeler gave, for the record |
| `first_revised_topics` | Optional. The first labeler's view after looking at the disputed rows again. Kept here, not in `<prefix>_labels.csv`, because the disagreements were already known |
| `status` | `proposed` until both labelers have agreed, then `agreed` |
| `reason` | Why, usually with reference to the TOPICS file |

`evaluate_labels.py` reports agreement from the two original files (`agreement_before_adjudication`), then puts the adjudicated rows in place of the first labels for precision and recall, and lists which rows changed (`adjudication`). Report both: agreement before adjudication, and the number of rows settled.
