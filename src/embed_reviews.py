"""Topic labels from multilingual sentence embeddings, for every review in every language.

    .venv/bin/python src/embed_reviews.py              No Man's Sky
    .venv/bin/python src/embed_reviews.py --game hd2   Helldivers 2

The keyword labels only cover English and Simplified Chinese. This step covers the rest:
1. Embed every review with paraphrase-multilingual-MiniLM-L12-v2, which puts the same meaning in
   any of 50+ languages in the same place. The model reads 128 tokens at a time, so longer reviews
   are cut into pieces of up to 128 tokens (at most 8) and their embeddings averaged.
2. For each topic, train a logistic regression on the embeddings of English and Chinese reviews,
   with the keyword labels as targets. Reviews in the hand-label sample are left out of training.
3. Flag a topic when the predicted probability is above a threshold set so the topic is flagged as
   often as the keywords flag it in the training reviews.
4. Predict for every review. "Combined" labels keep the keyword labels for English and Chinese and
   use the embedding labels for every other language.

Scores against the hand labels use the scoring code in evaluate_labels.py, with the settled
disputes in place, so they compare directly with the keyword scores.

Reads  the raw reviews (as label_reviews.py), data/labels/<prefix>_labels*.csv
Writes outputs/<game>_embed_labels.csv.gz   one row per review: id, language, then emb_topic_<name>
                                            and topic_<name> (combined) per topic
       outputs/<game>_embed_eval.json       keyword, embedding and combined scores against the hand labels
       cache/<game>_embeddings.npy          the embeddings (not in git; rebuilt when missing)
Needs the packages in requirements-embed.txt (PyTorch and sentence-transformers), which the other
scripts do not. First run downloads the model (about 470 MB) to ~/.cache/huggingface.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

import evaluate_labels as ev
from games import codebook, game
from label_reviews import GAMES as LOADERS

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MAX_CHUNKS = 8
OUT, CACHE = Path("outputs"), Path("cache")


def chunks(text, tokenizer, size):
    """Cut text into pieces of at most `size` tokens, keeping the original characters."""
    offsets = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
    if len(offsets) <= size:
        return [text]
    return [text[offsets[i][0]:offsets[min(i + size, len(offsets)) - 1][1]]
            for i in range(0, min(len(offsets), size * MAX_CHUNKS), size)]


def embed(texts):
    from sentence_transformers import SentenceTransformer  # slow import, only when needed
    import torch
    model = SentenceTransformer(MODEL, device="mps" if torch.backends.mps.is_available() else "cpu")
    size = model.max_seq_length - 2  # room for the start and end tokens
    pieces, owner = [], []
    for i, t in enumerate(texts):
        for c in chunks(t, model.tokenizer, size):
            pieces.append(c)
            owner.append(i)
    print(f"embedding {len(pieces)} pieces from {len(texts)} reviews")
    e = model.encode(pieces, batch_size=64, normalize_embeddings=True, show_progress_bar=True)
    owner = np.array(owner)
    out = np.zeros((len(texts), e.shape[1]), dtype=np.float32)
    np.add.at(out, owner, e)
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
    return out


def load_embeddings(key, df):
    path, ids_path = CACHE / f"{key}_embeddings.npy", CACHE / f"{key}_embedding_ids.txt"
    ids = df["recommendationid"].astype(str).tolist()
    if path.exists() and ids_path.exists() and ids_path.read_text().split() == ids:
        return np.load(path)
    e = embed(df["review"].fillna("").tolist())
    CACHE.mkdir(exist_ok=True)
    np.save(path, e)
    ids_path.write_text("\n".join(ids) + "\n")
    return e


def score(done, cols):
    """Casper's scores for one set of labels (cols: topic name -> boolean column)."""
    d = done.copy()
    for n in ev.NAMES:
        d[f"topic_{n}"] = d[cols[n]].astype(bool)
    d["n_topics"] = d[[f"topic_{n}" for n in ev.NAMES]].sum(axis=1)
    return {"all_languages": ev.micro(d),
            "by_language": {g: ev.micro(x) for g, x in d.groupby("lang_group")},
            "complaint_detection": {k: v for k, v in ev.complaint_detection(d).items()
                                    if k in ("any_keyword_topic", "negative_review_baseline")},
            "topics": ev.topic_table(d)[["topic", "hand", "keyword", "precision", "recall", "f1"]]
                        .rename(columns={"keyword": "flagged"}).to_dict(orient="records")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", choices=sorted(LOADERS), default="nms",
                    help="nms = No Man's Sky (default), hd2 = Helldivers 2")
    key = ap.parse_args().game
    g, cb = game(key), codebook(game(key))
    load, _ = LOADERS[key]

    df, _ = load()
    df = df.drop_duplicates("recommendationid").reset_index(drop=True)
    df["recommendationid"] = df["recommendationid"].astype(str)
    df = cb.label(df)
    X = load_embeddings(key, df)

    sample = set(pd.read_csv(g["sample"], dtype={"recommendationid": str})["recommendationid"])
    has_text = df["review"].fillna("").str.strip() != ""
    train = (df["labelled"] & has_text & ~df["recommendationid"].isin(sample)).to_numpy()
    for n in cb.NAMES:
        y = df[f"topic_{n}"].to_numpy(bool)
        clf = LogisticRegression(max_iter=2000).fit(X[train], y[train])
        p = clf.predict_proba(X)[:, 1]
        threshold = np.quantile(p[train], 1 - y[train].mean())
        df[f"emb_topic_{n}"] = (p >= threshold) & has_text.to_numpy()
        df[f"combined_{n}"] = np.where(df["labelled"], df[f"topic_{n}"], df[f"emb_topic_{n}"])
        print(f"  {n:20s} keyword share {y[train].mean():.3f}  threshold {threshold:.3f}")

    OUT.mkdir(exist_ok=True)
    keep = ["recommendationid", "language"] + [f"emb_topic_{n}" for n in cb.NAMES]
    out = df[keep].copy()
    for n in cb.NAMES:
        out[f"topic_{n}"] = df[f"combined_{n}"]
    out.to_csv(OUT / f"{key}_embed_labels.csv.gz", index=False)

    # Score against the hand labels, the same way evaluate_labels.py scores the keywords
    ev.NAMES, ev.LANGS = cb.NAMES, cb.LANGS
    ev.LABELS, ev.ADJUDICATED = g["labels"], g["adjudicated"]
    hand, _ = ev.adjudicate(ev.read_labels(g["labels"]))
    hand = hand[hand["complaint"] != ""]
    pred = df[["recommendationid", "labelled"] + [f"{p}{n}" for p in ("topic_", "emb_topic_", "combined_")
                                                  for n in cb.NAMES]]
    done = hand.merge(pred, on="recommendationid", how="left", validate="one_to_one")
    done["lang_group"] = done["language"].where(done["language"].isin(cb.LANGS), "other")
    result = {"model": MODEL, "train_reviews": int(train.sum()), "hand_labels": len(done)}
    for name, prefix in [("keyword", "topic_"), ("embedding", "emb_topic_"), ("combined", "combined_")]:
        result[name] = score(done, {n: f"{prefix}{n}" for n in cb.NAMES})
    (OUT / f"{key}_embed_eval.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    for name in ("keyword", "embedding", "combined"):
        r = result[name]
        print(f"{name:10s} all {r['all_languages']['f1']}  " +
              "  ".join(f"{k} {v['f1']}" for k, v in r["by_language"].items()) +
              f"  complaint {r['complaint_detection']['any_keyword_topic']['f1']}")


if __name__ == "__main__":
    main()
