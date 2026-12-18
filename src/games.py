"""The two games we hand label, and where each one's files live.

make_label_sample.py, label_app.py and evaluate_labels.py take --game nms or --game hd2
and read everything game-specific from here.
"""
import importlib
from pathlib import Path

LABELS = Path("data/labels")

GAMES = {
    "nms": {
        "name": "No Man's Sky",
        "raw": "data/raw/nms_reviews_next.jsonl.gz",
        "codebook": "topics",            # module with NAMES, INFO, LANGS and label()
        "topics_md": "docs/TOPICS_NMS.md",
        "update": "2018-07-24",          # NEXT; splits the sample into before and after
        "window_end": "2018-10-16",
        "prefix": "next",                # data/labels/next_label_sample.csv and so on
        "id_letter": "L",
        "seed": 20181024,
        # (period, language group, verdict) -> rows. Sums to 200.
        "quotas": {
            ("after", "english", "negative"): 50, ("after", "english", "positive"): 32,
            ("before", "english", "negative"): 33, ("before", "english", "positive"): 25,
            ("after", "schinese", "negative"): 16, ("after", "schinese", "positive"): 10,
            ("before", "schinese", "negative"): 8, ("before", "schinese", "positive"): 6,
            ("after", "other", "negative"): 8, ("after", "other", "positive"): 5,
            ("before", "other", "negative"): 4, ("before", "other", "positive"): 3,
        },
    },
    "hd2": {
        "name": "Helldivers 2",
        "raw": "data/raw/helldivers2_reviews_120d.jsonl.gz",
        "codebook": "topics_hd2",
        "topics_md": "docs/TOPICS_HD2.md",
        "update": "2026-10-20",          # anti-cheat change and update 7.2.0
        "window_end": "2026-11-16",
        "prefix": "hd2",
        "id_letter": "H",
        "seed": 20261020,
        # Before 20 Oct the window holds updates 7.0.0 and 7.1.0, so it gets more rows than
        # its share of negatives would give it. Sums to 200.
        "quotas": {
            ("after", "english", "negative"): 50, ("after", "english", "positive"): 20,
            ("before", "english", "negative"): 40, ("before", "english", "positive"): 30,
            ("after", "schinese", "negative"): 14, ("after", "schinese", "positive"): 6,
            ("before", "schinese", "negative"): 10, ("before", "schinese", "positive"): 10,
            ("after", "other", "negative"): 7, ("after", "other", "positive"): 3,
            ("before", "other", "negative"): 5, ("before", "other", "positive"): 5,
        },
    },
}


def game(key):
    g = dict(GAMES[key], key=key)
    p = g["prefix"]
    g["sample"] = LABELS / f"{p}_label_sample.csv"
    g["labels"] = LABELS / f"{p}_labels.csv"
    g["second"] = LABELS / f"{p}_labels_second.csv"
    g["adjudicated"] = LABELS / f"{p}_labels_adjudicated.csv"
    return g


def codebook(g):
    return importlib.import_module(g["codebook"])


def add_game_arg(parser):
    parser.add_argument("--game", choices=sorted(GAMES), default="nms",
                        help="nms = No Man's Sky (default), hd2 = Helldivers 2")
