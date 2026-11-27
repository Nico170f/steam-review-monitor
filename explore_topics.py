"""Find candidate complaint topics in English negative No Man's Sky reviews (NMF on TF-IDF).

This is the discovery step behind the codebook in topics.py. NMF groups words that tend to
appear together; we read the groups and the reviews behind them, then write the topics by hand.

Run from the project folder:  .venv/bin/python explore_topics.py
Reads  data/raw/nms_reviews_<update>.jsonl.gz
Writes outputs/nmf_topics.txt
"""
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer

N_TOPICS, N_TERMS, MIN_CHARS = 18, 14, 40

frames = []
for f in sorted(Path("data/raw").glob("nms_reviews_*.jsonl.gz")):
    d = pd.read_json(f, lines=True, compression="gzip", dtype=False)
    d["window"] = f.name.removeprefix("nms_reviews_").removesuffix(".jsonl.gz")
    frames.append(d)
df = pd.concat(frames, ignore_index=True)
neg = df[(df["language"] == "english") & ~df["voted_up"].astype(bool)]
neg = neg[neg["review"].fillna("").str.len() >= MIN_CHARS]

vec = TfidfVectorizer(stop_words="english", min_df=10, max_df=0.4, ngram_range=(1, 2), max_features=8000)
X = vec.fit_transform(neg["review"])
nmf = NMF(n_components=N_TOPICS, random_state=0, init="nndsvda", max_iter=400).fit(X)
terms = np.array(vec.get_feature_names_out())
weights = nmf.transform(X)

lines = [f"{len(neg)} English negative reviews of {MIN_CHARS}+ characters, all five windows",
         f"by window: {neg['window'].value_counts().to_dict()}", ""]
for i, comp in enumerate(nmf.components_):
    n = int((weights.argmax(axis=1) == i).sum())
    lines.append(f"{i:2d} ({n:4d} reviews)  " + ", ".join(terms[comp.argsort()[::-1][:N_TERMS]]))
Path("outputs").mkdir(exist_ok=True)
Path("outputs/nmf_topics.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
