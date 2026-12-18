"""Check that every evidence quote in the No Man's Sky ground truth appears in its Steam post.

    python3 src/check_nms_evidence.py

The evidence column joins fragments with ";" and shortens with "..."; each fragment must appear,
word for word, in the post text of that version (data/labels/nms_patch_coding.md). Case, spacing
and curly vs straight quotes are ignored. Prints one line per row, then the total.
"""
import csv
import re
import sys

POSTS = "data/labels/nms_patch_coding.md"
TRUTH = "data/nms_patch_topics.csv"


def norm(s):
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip(" .").lower()


def main():
    md = open(POSTS, encoding="utf-8").read()
    posts = {part.split(" · ")[0]: norm(part) for part in re.split(r"\n## ", md)[1:]}
    rows = list(csv.DictReader(open(TRUTH, encoding="utf-8")))
    failed = 0
    for i, r in enumerate(rows, start=2):  # line number in the CSV
        text = posts.get(r["version"], "")
        frags = [norm(f) for f in re.split(r";|\.\.\.|:", r["evidence"])]
        missing = [f for f in frags if len(f) > 3 and f not in text]
        ok = text and not missing
        failed += not ok
        print(f"{'OK  ' if ok else 'FAIL'} line {i:3} {r['version']:13} {r['topic']:20} "
              + ("" if ok else f"not found: {missing or 'no post for this version'}"))
    print(f"\n{len(rows) - failed} of {len(rows)} rows: every quote found in its post")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
