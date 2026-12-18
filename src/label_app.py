"""Local page for hand labeling the 200 sample reviews, one review at a time.

    .venv/bin/python src/label_app.py --game hd2 --labeler Casper
    .venv/bin/python src/label_app.py --game hd2 --labeler Viktor --second   # the 40 double_label rows

--game is hd2 (Helldivers 2) or nms (No Man's Sky, the default); see games.py.
Then open http://127.0.0.1:8765. Every save writes straight to the CSV
(data/labels/<prefix>_labels.csv, or <prefix>_labels_second.csv with --second), which is
created from <prefix>_label_sample.csv the first time. The sample file is never changed.

The page hides the thumbs up/down and the stratum, so you label what the text says.
Topic definitions come from the game's TOPICS file. Only the standard library is needed.

Keys: y / n / u set complaint, 1-9 0 q w e r toggle topics, Enter saves and goes
to the next unlabeled review, left/right arrows move without saving.
"""
import argparse
import csv
import json
import os
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from games import add_game_arg, codebook, game

EDITABLE = ["complaint", "topics", "labeler", "notes"]
SHOWN = ["label_id", "language", "created_utc", "votes_up", "playtime_at_review_h",
         "edited_after_window", "double_label", "review"]
KEYS = list("1234567890qwer")
LOCK = threading.Lock()


def topic_docs(cb, topics_md):
    """Definition, include and exclude text per topic from the table in the TOPICS file."""
    docs = {n: {"label": cb.INFO[n]["label"], "team": cb.INFO[n]["team"], "definition": "", "include": "",
                "exclude": ""} for n in cb.NAMES}
    if topics_md.exists():
        for line in topics_md.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\|\s*`(\w+)`\s*\|(.*)\|\s*$", line)
            if m and m.group(1) in docs:
                cells = [c.strip() for c in m.group(2).split("|")]
                if len(cells) == 4:
                    docs[m.group(1)].update(definition=cells[1], include=cells[2], exclude=cells[3])
    return docs


def read(path):
    with path.open(newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


def write(path, fields, rows):
    """Write to a temp file and swap it in, so a crash never leaves half a CSV."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def prepare(sample, path, second):
    if path.exists():
        return
    if not sample.exists():
        raise SystemExit(f"{sample} not found. Draw it first with make_label_sample.py.")
    fields, rows = read(sample)
    if second:
        rows = [r for r in rows if r["double_label"] == "True"]
    write(path, fields, rows)
    print(f"created {path} with {len(rows)} rows from {sample}")


def validate(row, names):
    complaint = row.get("complaint", "")
    topics = [t for t in row.get("topics", "").split(";") if t]
    if complaint not in ("yes", "no", "unclear"):
        return "complaint must be yes, no or unclear"
    unknown = [t for t in topics if t not in names]
    if unknown:
        return f"unknown topic(s): {', '.join(unknown)}"
    if topics and complaint != "yes":
        return "a review with topics must have complaint = yes"
    return None


def make_handler(g, path, labeler, second):
    cb = codebook(g)
    NAMES = cb.NAMES
    docs = topic_docs(cb, Path(g["topics_md"]))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body, ctype="application/json"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                self.send(200, PAGE, "text/html")
            elif self.path == "/api/state":
                with LOCK:
                    _, rows = read(path)
                state = {
                    "file": str(path), "labeler": labeler, "second": second, "game": g["name"],
                    "topics_md": g["topics_md"],
                    "topics": [{"name": n, "key": KEYS[i], **docs[n]} for i, n in enumerate(NAMES)],
                    "rows": [{**{k: r.get(k, "") for k in SHOWN}, **{k: r.get(k, "") for k in EDITABLE}}
                             for r in rows],
                }
                self.send(200, json.dumps(state, ensure_ascii=False))
            else:
                self.send(404, '{"error": "not found"}')

        def do_POST(self):
            if self.path != "/api/save":
                return self.send(404, '{"error": "not found"}')
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            except (ValueError, json.JSONDecodeError):
                return self.send(400, '{"error": "bad request"}')
            order = {n: k for k, n in enumerate(NAMES)}
            topics = sorted({str(t).strip() for t in body.get("topics", []) if str(t).strip()},
                            key=lambda t: order.get(t, len(NAMES)))
            update = {"complaint": str(body.get("complaint", "")).strip().lower(),
                      "topics": ";".join(topics), "labeler": labeler,
                      "notes": str(body.get("notes", "")).replace("\r", " ").replace("\n", " ").strip()}
            error = validate(update, NAMES)
            if error:
                return self.send(400, json.dumps({"error": error}))
            with LOCK:
                fields, rows = read(path)
                hit = [r for r in rows if r["label_id"] == body.get("label_id")]
                if not hit:
                    return self.send(404, '{"error": "unknown label_id"}')
                hit[0].update(update)
                write(path, fields, rows)
            self.send(200, json.dumps({"ok": True, **update}))

    return Handler


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hand labels</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--muted:#646b7a;--line:#dde1e8;--accent:#2a6fdb;--accent-soft:#e8f0fd;
--ok:#1f8a4c;--warn:#b26a00;--bad:#c0392b}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--card:#1d2128;--ink:#e6e9ef;--muted:#9aa2b1;--line:#2e343e;
--accent:#6ea2ff;--accent-soft:#1f2d45;--ok:#4cc38a;--warn:#e0a040;--bad:#ff7a6b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
header{position:sticky;top:0;z-index:2;background:var(--card);border-bottom:1px solid var(--line);padding:10px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header b{font-size:16px}.muted{color:var(--muted)}.bar{flex:1;min-width:160px;height:8px;background:var(--line);border-radius:4px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--ok)}main{max-width:1200px;margin:0 auto;padding:20px;display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:20px}
@media (max-width:860px){main{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px}
.meta{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}.pill{font-size:12px;padding:2px 8px;border-radius:99px;background:var(--accent-soft);color:var(--accent)}
.pill.warn{background:transparent;border:1px solid var(--warn);color:var(--warn)}
.review{white-space:pre-wrap;word-wrap:break-word;font-size:16px;max-height:60vh;overflow:auto}
.links a{color:var(--accent);margin-right:12px;font-size:13px}
h3{margin:0 0 8px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.seg{display:flex;gap:8px;margin-bottom:16px}.seg button{flex:1}
button{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:8px;padding:7px 10px;cursor:pointer}
button.on{background:var(--accent);border-color:var(--accent);color:#fff}button.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
.topics{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:14px}
.topic{display:flex;gap:8px;align-items:flex-start;text-align:left;padding:6px 8px}.topic kbd{flex:none}
.topic small{display:block;color:var(--muted);font-size:11.5px;line-height:1.3}.topic.on small{color:#e8eefc}
kbd{font:11px ui-monospace,monospace;border:1px solid var(--line);border-radius:4px;padding:0 4px;color:var(--muted);background:var(--bg)}
.on kbd{color:var(--ink)}
textarea{width:100%;font:inherit;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);resize:vertical}
.actions{display:flex;gap:8px;margin-top:12px;align-items:center;flex-wrap:wrap}
#msg{font-size:13px}#msg.err{color:var(--bad)}#msg.ok{color:var(--ok)}
#help{margin-bottom:14px;font-size:13.5px;border:1px solid var(--line);border-radius:8px;padding:8px 12px;background:var(--bg)}
#help summary{cursor:pointer;font-weight:600}#help ol{margin:8px 0;padding-left:20px}#help li{margin-bottom:4px}#help p{margin:4px 0 0;font-size:12.5px}
#doc{margin-top:12px;font-size:13px;border-top:1px solid var(--line);padding-top:10px;min-height:5em}#doc b{color:var(--ink)}
.grid{display:flex;flex-wrap:wrap;gap:3px;margin-top:8px}.grid span{width:12px;height:12px;border-radius:2px;background:var(--line);cursor:pointer}
.grid span.done{background:var(--ok)}.grid span.cur{outline:2px solid var(--accent)}
</style></head><body>
<header><b id="title">Hand labels</b><span class="muted" id="who"></span><div class="bar"><i id="prog"></i></div>
<span id="count" class="muted"></span><button id="jump">Next unlabeled</button></header>
<main>
<section class="card">
 <div class="meta" id="meta"></div>
 <div class="review" id="review"></div>
 <div class="links" style="margin-top:12px" id="links"></div>
 <div class="grid" id="grid" title="Green = labeled. Click to jump."></div>
</section>
<section class="card">
 <details id="help"><summary>How to label</summary><ol>
  <li><b>Complaint: yes</b> if the review complains about something concrete. A positive review can be a complaint ("love it, but it crashes every other mission").</li>
  <li><b>No</b> for praise, jokes, and "it's bad / garbage" with no reason given. <b>Unclear</b> only if you cannot tell even after translating.</li>
  <li><b>Topics</b> only for complaints: pick every topic the review complains about. A plain mention is not a complaint ("it runs great now" gets no topic). Hover a topic for what it includes and excludes.</li>
  <li>Label what the text says, not the thumbs up or down (it is hidden on purpose). Do not look at anyone else's labels or the keyword labels.</li>
  <li>Non-English: use the translate links and write "translated" in notes. If a complaint fits no topic, choose Yes and write the theme in notes.</li>
 </ol><p class="muted">Full rules: <span class="topics-md">the TOPICS file</span> and data/labels/LABELING_GUIDE.md. Every save goes straight to the CSV; you can stop and come back.</p></details>
 <h3>Complaint</h3>
 <div class="seg" id="complaint">
  <button data-v="yes">Yes <kbd>y</kbd></button><button data-v="no">No <kbd>n</kbd></button><button data-v="unclear">Unclear <kbd>u</kbd></button>
 </div>
 <h3>Topics <span class="muted" style="text-transform:none;letter-spacing:0">(hover for the definition)</span></h3>
 <div class="topics" id="topics"></div>
 <h3>Notes</h3>
 <textarea id="notes" rows="2" placeholder="translated, sarcasm, uncovered theme ..."></textarea>
 <div class="actions"><button id="prev">&larr; Prev</button><button class="primary" id="save">Save &amp; next <kbd>Enter</kbd></button>
  <button id="next">Next &rarr;</button><span id="msg"></span></div>
 <div id="doc" class="muted">Hover a topic to see what it includes and excludes (from <span class="topics-md">the TOPICS file</span>).</div>
</section>
</main>
<script>
let S, i = 0, cur = {complaint: "", topics: new Set(), notes: ""}, dirty = false;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

async function load() {
  S = await (await fetch("/api/state")).json();
  $("title").textContent = `${S.game} hand labels` + (S.second ? ": second labeler" : "");
  document.title = $("title").textContent;
  document.querySelectorAll(".topics-md").forEach(e => e.textContent = S.topics_md);
  $("who").textContent = `${S.labeler} → ${S.file}`;
  $("topics").innerHTML = S.topics.map(t =>
    `<button class="topic" data-t="${t.name}"><kbd>${t.key}</kbd><span>${esc(t.name)}<small>${esc(t.label)}</small></span></button>`).join("");
  document.querySelectorAll(".topic").forEach(b => {
    b.onclick = () => toggle(b.dataset.t);
    b.onmouseenter = () => showDoc(b.dataset.t);
  });
  $("help").open = !S.rows.some(r => r.complaint);   // open for a new labeler, folded once they have started
  const first = S.rows.findIndex(r => !r.complaint);
  show(first < 0 ? 0 : first);
}

function showDoc(name) {
  const t = S.topics.find(x => x.name === name);
  $("doc").innerHTML = `<b>${esc(t.name)}</b> · ${esc(t.team)}<br>${esc(t.definition)}` +
    (t.include ? `<br><b>Include:</b> ${esc(t.include)}` : "") + (t.exclude ? `<br><b>Exclude:</b> ${esc(t.exclude)}` : "");
}

function show(n) {
  i = Math.max(0, Math.min(S.rows.length - 1, n));
  const r = S.rows[i];
  cur = {complaint: r.complaint, topics: new Set(r.topics.split(";").filter(Boolean)), notes: r.notes};
  dirty = false;
  const pills = [r.label_id, r.language, r.created_utc, `${r.playtime_at_review_h} h played`, `${r.votes_up} helpful`];
  $("meta").innerHTML = pills.map(p => `<span class="pill">${esc(p)}</span>`).join("") +
    (r.edited_after_window === "True" ? `<span class="pill warn">edited after Oct 2018</span>` : "") +
    (r.complaint ? `<span class="pill" style="background:transparent;border:1px solid var(--ok);color:var(--ok)">labeled</span>` : "");
  $("review").textContent = r.review;
  $("review").scrollTop = 0;
  const q = encodeURIComponent(r.review.slice(0, 4500));
  $("links").innerHTML = r.language === "english" ? "" :
    `<a href="https://translate.google.com/?sl=auto&tl=en&text=${q}&op=translate" target="_blank" rel="noopener">Google Translate</a>` +
    `<a href="https://www.deepl.com/translator#auto/en/${q}" target="_blank" rel="noopener">DeepL</a>`;
  $("notes").value = cur.notes;
  $("msg").textContent = "";
  paint();
}

function paint() {
  document.querySelectorAll("#complaint button").forEach(b => b.classList.toggle("on", b.dataset.v === cur.complaint));
  document.querySelectorAll(".topic").forEach(b => b.classList.toggle("on", cur.topics.has(b.dataset.t)));
  const done = S.rows.filter(r => r.complaint).length;
  $("count").textContent = `${done} / ${S.rows.length} labeled · review ${i + 1}`;
  $("prog").style.width = `${100 * done / S.rows.length}%`;
  $("grid").innerHTML = S.rows.map((r, k) => `<span class="${r.complaint ? "done" : ""} ${k === i ? "cur" : ""}" data-k="${k}" title="${r.label_id}"></span>`).join("");
  document.querySelectorAll("#grid span").forEach(s => s.onclick = () => go(+s.dataset.k));
}

function setComplaint(v) {
  cur.complaint = v; dirty = true;
  if (v !== "yes") cur.topics.clear();   // topics only go with complaint = yes
  paint();
}
function toggle(t) {
  cur.topics.has(t) ? cur.topics.delete(t) : cur.topics.add(t);
  if (cur.topics.size) cur.complaint = "yes";
  dirty = true; paint(); showDoc(t);
}

async function save() {
  cur.notes = $("notes").value;
  if (!cur.complaint) { msg("Pick complaint: yes, no or unclear", true); return false; }
  const r = S.rows[i];
  const res = await fetch("/api/save", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({label_id: r.label_id, complaint: cur.complaint, topics: [...cur.topics], notes: cur.notes})});
  const out = await res.json();
  if (!res.ok) { msg(out.error, true); return false; }
  Object.assign(r, {complaint: out.complaint, topics: out.topics, notes: out.notes, labeler: out.labeler});
  dirty = false;
  return true;
}
function msg(t, err) { $("msg").textContent = t; $("msg").className = err ? "err" : "ok"; }

function nextUnlabeled() {
  for (let k = 1; k <= S.rows.length; k++) { const j = (i + k) % S.rows.length; if (!S.rows[j].complaint) return j; }
  return -1;
}
function go(n) {
  if (dirty && !confirm("This review has unsaved changes. Leave without saving?")) return;
  show(n);
}
async function saveNext() {
  if (!(await save())) return;
  const j = nextUnlabeled();
  if (j < 0) { paint(); show(i); msg("All reviews are labeled. Run evaluate_labels.py."); }
  else { show(j); msg("Saved", false); }
}

document.querySelectorAll("#complaint button").forEach(b => b.onclick = () => setComplaint(b.dataset.v));
$("save").onclick = saveNext;
$("prev").onclick = () => go(i - 1);
$("next").onclick = () => go(i + 1);
$("jump").onclick = () => { const j = nextUnlabeled(); if (j >= 0) go(j); };
$("notes").oninput = () => { dirty = true; };
document.addEventListener("keydown", e => {
  if (e.target.tagName === "TEXTAREA") {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); saveNext(); }
    if (e.key === "Escape") e.target.blur();
    return;
  }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const k = e.key.toLowerCase();
  if (k === "enter") { e.preventDefault(); saveNext(); }
  else if (k === "arrowleft") go(i - 1);
  else if (k === "arrowright") go(i + 1);
  else if (k === "y") setComplaint("yes");
  else if (k === "n") setComplaint("no");
  else if (k === "u") setComplaint("unclear");
  else { const t = S.topics.find(t => t.key === k); if (t) toggle(t.name); }
});
window.addEventListener("beforeunload", e => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
load();
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_game_arg(ap)
    ap.add_argument("--labeler", required=True, help="your first name, written to the labeler column")
    ap.add_argument("--second", action="store_true", help="label the double_label rows into <prefix>_labels_second.csv")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    g = game(a.game)
    path = g["second"] if a.second else g["labels"]
    prepare(g["sample"], path, a.second)
    server = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(g, path, a.labeler.strip(), a.second))
    print(f"{g['name']}: labeling {path} as {a.labeler}: open http://127.0.0.1:{a.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
