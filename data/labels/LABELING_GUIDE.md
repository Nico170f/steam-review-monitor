# Hand labels: how to label

The 200 hand labels are our ground truth. We use them to measure precision and recall of the topic labels in `topics.py`, per topic and per language. What each topic means is defined in `TOPICS.md` at the top of the repo. Read it before you start and keep it open while labeling.

## Files

| File | What it is |
|---|---|
| `next_label_sample.csv` | The 200 reviews, made by `make_label_sample.py`. Do not edit or regenerate it. |
| `next_labels.csv` | Copy of the sample that we label in. |
| `next_labels_second.csv` | The second labeler's labels for the 40 rows with `double_label = True`. |

Start by copying the sample:

```bash
cp data/labels/next_label_sample.csv data/labels/next_labels.csv
```

Label in Google Sheets or Excel, then export back to CSV (UTF-8, comma-separated) under the same name. When done, `evaluate_labels.py` compares the hand labels with the keyword labels.

## The sample

All 200 reviews come from the NEXT window (1 May to 16 Oct 2018). They are drawn in twelve strata: before or after 24 Jul 2018, English, Simplified Chinese or another language, negative or positive.

| Language | Rows | Why |
|---|---|---|
| English | 140 | Main language, keyword patterns exist |
| Simplified Chinese | 40 | Second language with keyword patterns, enough rows for its own precision and recall |
| Other (German, French, Russian, ...) | 20 | No keyword patterns. Shows what the keyword labels miss, and tests multilingual embeddings later |

Negatives, pre-update reviews and non-English reviews are oversampled, so the sample is not a picture of the window. The `weight` column says how many reviews in the window each row stands for, and `evaluate_labels.py` uses it for whole-window numbers. Rows are shuffled, so the stratum gives no hint while labeling.

## The columns to fill

**topics**: the topic names from `TOPICS.md`, separated by `;`, for example `bugs;save_progress`. Follow the general rules and the close calls there. In short: a topic only when the review complains about it, several topics allowed, none for reviews that only say the game is bad without saying why.

**complaint**: `yes`, `no` or `unclear`.

- `yes` if the review complains about something concrete. This is `yes` even when no topic fits. Then leave `topics` empty and write the theme in `notes`, which tells us what the topic list misses.
- `no` if it does not, including "lol no", memes and "it's bad" with no reason.
- A positive review can be a complaint ("Recommended, but multiplayer is still broken" is `yes` with `multiplayer`).
- `unclear` when you cannot tell even after translating. Use it rarely.
- Every row with a topic must have `complaint = yes`.

**labeler**: your first name.

**notes**: anything that helps later: "translated", "sarcasm", "complaint is about a later update", the theme of an uncovered complaint.

## Rules

- Label what the text says, not the thumbs up or down.
- Label blind: do not run `topics.py` on a review or look at its keyword labels before you label it.
- Non-English reviews: translate with DeepL or Google Translate and write "translated" in `notes`. Label the meaning; do not look for the keywords.
- `edited_after_window = True` means the author changed the review after Oct 2018. As `TOPICS.md` says, judge the whole text as it is. Add a note if the complaint is clearly about a later update.
- Do not change a label after you have seen the keyword output for that review. If the guide or `TOPICS.md` was unclear, fix it and relabel every affected row.

## Agreement

40 rows have `double_label = True`. A second teammate labels these on their own in `next_labels_second.csv` (same columns, only those 40 rows needed) without seeing the first labels. `evaluate_labels.py` reports Cohen's kappa for `complaint` and per topic. Talk through the disagreements and sharpen `TOPICS.md` where they come from the definitions.
