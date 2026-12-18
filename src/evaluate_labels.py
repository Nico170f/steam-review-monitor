"""Compare the hand labels with the keyword topic labels of one game's codebook.

    .venv/bin/python src/evaluate_labels.py --game hd2     # Helldivers 2, topics_hd2.py
    .venv/bin/python src/evaluate_labels.py --game nms     # No Man's Sky, topics.py (default)

Reads  data/labels/<prefix>_labels.csv              (hand labels, see data/labels/LABELING_GUIDE.md)
       data/labels/<prefix>_labels_second.csv       (optional, second labeler on the double_label rows)
       data/labels/<prefix>_labels_adjudicated.csv  (optional, final labels the two labelers agreed
                                                     for rows where they disagreed)
Writes outputs/<game>_label_eval.json         headline numbers, per language, agreement
       outputs/<game>_label_eval_topics.csv   precision and recall per topic
       outputs/<game>_label_errors.csv        every false positive and false negative, for error analysis

Agreement always compares the two independent label files as they were labeled, before any
adjudication. Precision and recall use the first labels with the adjudicated rows put in their
place. The two label files are never changed.

Only rows with `complaint` filled in are used, so it can be run while labeling is still going on.
"Weighted" numbers use the sample weights, so they estimate the whole review window instead of
the oversampled sample.
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from games import add_game_arg, codebook, game

# Set in main() from --game: the codebook's topic names, labeling function and languages,
# and the label files.
NAMES = label = LANGS = LABELS = SECOND = ADJUDICATED = None
OUT = Path("outputs")
COMPLAINT_VALUES = {"yes", "no", "unclear"}


def parse_topics(s):
    return {t.strip() for t in str(s).split(";") if t.strip()} if pd.notna(s) else set()


def read_labels(path):
    d = pd.read_csv(path, dtype={c: str for c in ["recommendationid", "complaint", "topics", "labeler", "notes"]})
    d["complaint"] = d["complaint"].fillna("").astype(str).str.strip().str.lower()
    d["topic_set"] = d["topics"].map(parse_topics)
    return d


def check(d, path):
    """Stop with a list of every problem rather than evaluate on bad labels."""
    problems = []
    for _, r in d.iterrows():
        if r["complaint"] and r["complaint"] not in COMPLAINT_VALUES:
            problems.append(f"{r['label_id']}: complaint '{r['complaint']}' is not yes/no/unclear")
        unknown = r["topic_set"] - set(NAMES)
        if unknown:
            problems.append(f"{r['label_id']}: unknown topic(s) {sorted(unknown)}")
        if r["topic_set"] and r["complaint"] != "yes":
            problems.append(f"{r['label_id']}: has topics but complaint is '{r['complaint'] or 'empty'}'")
    if problems:
        raise SystemExit(f"{path}: {len(problems)} problem(s)\n  " + "\n  ".join(problems))


def adjudicate(d):
    """Put the adjudicated labels in place of the first labels. Returns the new frame and a summary."""
    if not ADJUDICATED.exists():
        return d, {"rows": 0, "changed": []}
    adj = read_labels(ADJUDICATED)
    check(adj, ADJUDICATED)
    unknown = sorted(set(adj["label_id"]) - set(d["label_id"]))
    if unknown:
        raise SystemExit(f"{ADJUDICATED}: label_id(s) not in {LABELS}: {unknown}")
    d = d.copy()
    changed = []
    for _, a in adj.iterrows():
        i = d.index[d["label_id"] == a["label_id"]][0]
        if (d.at[i, "complaint"], d.at[i, "topic_set"]) != (a["complaint"], a["topic_set"]):
            changed.append(a["label_id"])
        d.at[i, "complaint"] = a["complaint"]
        d.at[i, "topic_set"] = a["topic_set"]
        d.at[i, "topics"] = ";".join(n for n in NAMES if n in a["topic_set"])
    return d, {"file": str(ADJUDICATED), "rows": len(adj), "changed": changed}


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else None
    return p, r, f


def rnd(x):
    return None if x is None else round(float(x), 3)


def kappa(a, b):
    """Cohen's kappa for two equal-length label sequences."""
    a, b = pd.Series(list(a)), pd.Series(list(b))
    n = len(a)
    if n == 0:
        return None
    po = (a == b).mean()
    pe = sum((a == c).mean() * (b == c).mean() for c in set(a) | set(b))
    return None if pe == 1 else (po - pe) / (1 - pe)


def topic_table(d):
    rows = []
    for t in NAMES:
        hand = d["topic_set"].map(lambda s, t=t: t in s)
        kw = d[f"topic_{t}"]
        w = d["weight"]
        tp, fp, fn = int((hand & kw).sum()), int((~hand & kw).sum()), int((hand & ~kw).sum())
        p, r, f = prf(tp, fp, fn)
        wp, wr, _ = prf(w[hand & kw].sum(), w[~hand & kw].sum(), w[hand & ~kw].sum())
        rows.append({"topic": t, "hand": int(hand.sum()), "keyword": int(kw.sum()), "tp": tp, "fp": fp,
                     "fn": fn, "precision": rnd(p), "recall": rnd(r), "f1": rnd(f),
                     "precision_weighted": rnd(wp), "recall_weighted": rnd(wr)})
    return pd.DataFrame(rows)


def micro(d):
    """Precision and recall over all (review, topic) pairs."""
    tp = fp = fn = 0
    for t in NAMES:
        hand = d["topic_set"].map(lambda s, t=t: t in s)
        kw = d[f"topic_{t}"]
        tp += int((hand & kw).sum()); fp += int((~hand & kw).sum()); fn += int((hand & ~kw).sum())
    p, r, f = prf(tp, fp, fn)
    return {"reviews": len(d), "hand_topic_pairs": tp + fn, "keyword_topic_pairs": tp + fp,
            "precision": rnd(p), "recall": rnd(r), "f1": rnd(f)}


def complaint_detection(d):
    """How well do 'any keyword topic' and the baseline 'negative review' find complaints?"""
    sure = d[d["complaint"] != "unclear"]
    truth = sure["complaint"] == "yes"
    out = {"reviews": len(sure), "complaints": int(truth.sum()),
           "complaints_weighted_share": rnd(sure.loc[truth, "weight"].sum() / sure["weight"].sum())}
    for name, pred in [("any_keyword_topic", sure["n_topics"] > 0),
                       ("negative_review_baseline", sure["verdict"] == "negative")]:
        tp, fp, fn = int((truth & pred).sum()), int((~truth & pred).sum()), int((truth & ~pred).sum())
        p, r, f = prf(tp, fp, fn)
        out[name] = {"precision": rnd(p), "recall": rnd(r), "f1": rnd(f)}
    out["complaints_in_positive_reviews"] = int((truth & (sure["verdict"] == "positive")).sum())
    out["complaints_without_topic"] = int((truth & (sure["topic_set"].map(len) == 0)).sum())
    return out


def errors(d):
    rows = []
    for _, r in d.iterrows():
        kw = {t for t in NAMES if r[f"topic_{t}"]}
        for kind, topics in [("false_positive", kw - r["topic_set"]), ("false_negative", r["topic_set"] - kw)]:
            for t in sorted(topics):
                rows.append({"label_id": r["label_id"], "language": r["language"], "verdict": r["verdict"],
                             "topic": t, "error": kind, "hand_topics": ";".join(sorted(r["topic_set"])),
                             "keyword_topics": ";".join(sorted(kw)), "notes": r.get("notes", ""),
                             "review": r["review"]})
    return pd.DataFrame(rows, columns=["label_id", "language", "verdict", "topic", "error", "hand_topics",
                                       "keyword_topics", "notes", "review"])


def agreement(first):
    if not SECOND.exists():
        return None
    second = read_labels(SECOND)
    check(second, SECOND)
    m = first.merge(second[["label_id", "complaint", "topic_set"]], on="label_id", suffixes=("", "_2"))
    m = m[(m["complaint"] != "") & (m["complaint_2"] != "")]
    out = {"reviews": len(m), "complaint_kappa": rnd(kappa(m["complaint"], m["complaint_2"])),
           "exact_topic_match": rnd((m["topic_set"] == m["topic_set_2"]).mean()) if len(m) else None,
           "topic_kappa": {}}
    for t in NAMES:
        a, b = m["topic_set"].map(lambda s, t=t: t in s), m["topic_set_2"].map(lambda s, t=t: t in s)
        if a.any() or b.any():
            out["topic_kappa"][t] = rnd(kappa(a, b))
    return out


def main():
    global NAMES, label, LANGS, LABELS, SECOND, ADJUDICATED
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_game_arg(ap)
    g = game(ap.parse_args().game)
    cb = codebook(g)
    NAMES, label, LANGS = cb.NAMES, cb.label, cb.LANGS
    LABELS, SECOND, ADJUDICATED = g["labels"], g["second"], g["adjudicated"]
    prefix = f"{g['key']}_"

    if not LABELS.exists():
        raise SystemExit(f"{LABELS} not found. Label with label_app.py --game {g['key']} first.")
    d = read_labels(LABELS)
    check(d, LABELS)
    agree = agreement(d)            # the two independent label files, before adjudication
    final, adj = adjudicate(d)      # first labels with the agreed final labels in place
    done = final[final["complaint"] != ""].copy()
    if done.empty:
        raise SystemExit("no labeled rows yet (complaint column is empty)")
    done = label(done)
    done["lang_group"] = done["language"].where(done["language"].isin(LANGS), "other")

    topics = topic_table(done[done["labelled"]])
    result = {
        "labeled_rows": len(done), "of": len(d),
        "topics_keyword_languages": micro(done[done["labelled"]]),
        "topics_by_language": {g: micro(x) for g, x in done.groupby("lang_group")},
        "complaint_detection": complaint_detection(done),
        "agreement_before_adjudication": agree,
        "adjudication": adj,
    }
    OUT.mkdir(exist_ok=True)
    (OUT / f"{prefix}label_eval.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    topics.to_csv(OUT / f"{prefix}label_eval_topics.csv", index=False)
    errs = errors(done[done["labelled"]])
    errs.to_csv(OUT / f"{prefix}label_errors.csv", index=False)

    print(f"{g['name']}: {len(done)} of {len(d)} rows labeled\n")
    print("Per topic, English and Simplified Chinese reviews:")
    print(topics.to_string(index=False))
    print("\n" + json.dumps({k: v for k, v in result.items() if k not in ("labeled_rows", "of")}, indent=1))
    print(f"\n{len(errs)} errors written to {OUT / f'{prefix}label_errors.csv'}")


if __name__ == "__main__":
    main()
