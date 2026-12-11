"""Review page for checking the No Man's Sky ground truth (see NMS_TEST_PLAN.md).

    python3 make_nms_check_tool.py
    open data/labels/nms_check_tool.html

Builds one self-contained HTML page from the post text (data/labels/nms_patch_coding.md), the draft
(data/nms_patch_topics.csv) and the topic definitions (TOPICS.md). It reads no alert output.
For each version the page shows the post with every quote highlighted next to the draft rows. The
checker marks each row, answers the judgement calls and adds missing rows; answers are kept in the
browser under the checker's name and exported as a CSV to send in.
"""
import csv
import json
import re
from pathlib import Path

POSTS = Path("data/labels/nms_patch_coding.md")
TRUTH = Path("data/nms_patch_topics.csv")
TOPICS = Path("TOPICS.md")
OUT = Path("data/labels/nms_check_tool.html")

# The judgement calls in data/labels/nms_patch_check.md, by version.
CALLS = [  # (number, versions, question, what to look at, draft, alternative)
    (1, ["foundation"],
     "Is the new Survival mode a change to the survival layer (survival_onboarding), and if so is it a main feature of the update?",
     "The paragraph starting \"First of all we've introduced three game modes\", and the survival_onboarding definition. If a harder optional mode is just new content, content_depth already covers it.",
     "survival_onboarding, headline", "listed, or no survival_onboarding row"),
    (2, ["1.12"],
     "The post has no intro saying what the patch is about. Are crashes and bugs equally the main point, or is it mainly a crash patch?",
     "Count the items: the crash ones (SLI, rare crashes, Steam Init errors, maybe monitor detection) against the bug ones (NPC dialogue, core items, underwater buildings).",
     "crashes and bugs both headline", "crashes headline, bugs listed"),
    (3, ["1.34"],
     "Is the save-size fix the main point of this patch?",
     "The first item (portal visits filling the save file, \"We're aware there are still some players experiencing this issue\") against the many bug fixes after it.",
     "bugs headline, save_progress listed", "save_progress headline too"),
    (4, ["1.51", "1.52", "1.53"],
     "These posts open with save fixes but contain more crash or bug fixes. Should save_progress be headline?",
     "The first items of each post (savegames that would not load, restored savegames) against the rest of the list.",
     "save_progress listed", "save_progress headline"),
    (5, ["1.57"],
     "The intro names stability and gameplay fixes. Should performance, with four items, be headline too?",
     "The intro sentence, then the items \"Various performance improvements\", load times, shader generation.",
     "crashes and bugs headline, performance listed", "performance headline too"),
    (6, ["1.3"],
     "Is \"We have been quiet, but we have been listening intently\" a change to developer communication (trust_hype)?",
     "That sentence near the top. The draft codes changes to the game, not the post's tone.",
     "no trust_hype row", "trust_hype listed"),
    (7, ["dev_update_5", "dev_update_2"],
     "Is this post a version, i.e. does it list changes shipped to the game that day?",
     "Whether the post contains its own patch notes (Patch 1.63 / Patch 2.12 is live today) or only news.",
     "both are versions", "not versions"),
    (8, ["dev_update_5"],
     "Are larger exocraft inventories and easier summoning a grind change, and is it main?",
     "The intro: \"inventory sizes have been increased, and summoning has been made easier\". grind covers inventory space; controls_ui covers menus and handling.",
     "grind, headline", "controls_ui, or grind listed"),
    (9, ["beyond"],
     "Do \"Technology trees\" and \"Gameplay Balance\" in the highlight list amount to a grind change?",
     "Those two items in the bullet list, and the grind definition (economy, resources, progress taking too much work).",
     "grind, headline", "no grind row"),
    (10, ["expeditions"],
     "Are early-game balance and combat enhancements main features of this update, or side mentions?",
     "\"BALANCE AND QUALITY OF LIFE CHANGES - Improvements to early game balance\" and \"to combat enhancements\" in the intro paragraph.",
     "survival_onboarding and combat, headline", "listed"),
    (11, ["1.59", "1.61", "dev_update_2"],
     "Are the community research missions and Quicksilver items new content (content_depth) that the post leads with?",
     "The Community Research and Quicksilver sections at the top of the post, against the patch notes below.",
     "content_depth, headline", "content_depth listed"),
]


def normalise(text):
    """Lowercase, straight quotes, one space; returns the string and a map back to the original indices."""
    out, idx, prev_space = [], [], False
    for i, ch in enumerate(text):
        ch = {"’": "'", "‘": "'", "“": '"', "”": '"'}.get(ch, ch).lower()
        if ch.isspace():
            if prev_space:
                continue
            ch, prev_space = " ", True
        else:
            prev_space = False
        out.append(ch)
        idx.append(i)
    return "".join(out), idx


def topic_definitions():
    defs = {}
    for line in TOPICS.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| `([a-z_]+)` \| [^|]+ \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", line)
        if m:
            defs[m[1]] = {"def": m[2].strip(), "inc": m[3].strip(), "exc": m[4].strip()}
    return defs


def main():
    sections = {}
    for part in re.split(r"\n## ", POSTS.read_text(encoding="utf-8"))[1:]:
        head, _, body = part.partition("\n")
        vid = head.split(" · ")[0]
        if vid.startswith("Not versions"):
            continue
        sections[vid] = {"head": head, "text": re.sub(r"^### ", "", body.strip(), flags=re.M)}

    rows = list(csv.DictReader(open(TRUTH, encoding="utf-8")))
    versions, order = {}, []
    for i, r in enumerate(rows):
        v = r["version"]
        if v not in versions:
            order.append(v)
            versions[v] = {"id": v, "date": r["date"], "kind": r["kind"], "head": sections[v]["head"],
                           "text": sections[v]["text"], "rows": [], "spans": []}
        versions[v]["rows"].append({"n": i, "line": i + 2, "topic": r["topic"], "role": r["role"], "evidence": r["evidence"]})

    missing = 0
    for v in versions.values():
        norm, idx = normalise(v["text"])
        for k, r in enumerate(v["rows"]):
            for frag in re.split(r";|\.\.\.|:", r["evidence"]):
                f = normalise(frag)[0].strip(" .")
                if len(f) <= 3:
                    continue
                pos = norm.find(f)
                if pos < 0:
                    missing += 1
                    continue
                v["spans"].append([idx[pos], idx[pos + len(f) - 1] + 1, k])

    data = {"versions": [versions[v] for v in order], "topics": topic_definitions(),
            "calls": [{"n": n, "versions": vs, "q": q, "look": lk, "draft": d, "alt": a} for n, vs, q, lk, d, a in CALLS],
            "excluded": [s["head"] for k, s in sections.items() if k not in versions]}
    OUT.write_text(PAGE.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False)), encoding="utf-8")
    print(f"Wrote {OUT}: {len(order)} versions, {len(rows)} rows, {missing} fragments not found")


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>No Man's Sky ground truth check</title>
<style>
:root{--ink:#1b1f2a;--muted:#667085;--line:#e4e7ec;--bg:#f7f8fa;--accent:#e26a2c;--ok:#1a7f4b;--bad:#c2410c}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 -apple-system,Segoe UI,Calibri,sans-serif;color:var(--ink);background:var(--bg);height:100vh;display:flex;flex-direction:column}
header{display:flex;gap:12px;align-items:center;padding:8px 14px;background:var(--ink);color:#fff}
header h1{font-size:15px;margin:0 12px 0 0;font-weight:600}header input{padding:4px 8px;border-radius:4px;border:0;width:140px}
header button{background:var(--accent);color:#fff;border:0;border-radius:4px;padding:5px 10px;cursor:pointer}
header .prog{margin-left:auto;font-size:13px;opacity:.85}
main{flex:1;display:grid;grid-template-columns:190px 1fr 470px;min-height:0}
nav{overflow:auto;border-right:1px solid var(--line);background:#fff}
nav div{padding:7px 10px;border-bottom:1px solid var(--line);cursor:pointer;display:flex;justify-content:space-between}
nav div.on{background:#fdf0e8;font-weight:600}nav small{color:var(--muted)}nav .done small{color:var(--ok)}
#post{overflow:auto;padding:16px 22px;background:#fff;white-space:pre-wrap;font-size:13.5px}
#post h2{white-space:normal;font-size:16px;margin:0 0 10px}
mark{border-radius:2px;padding:0 1px;cursor:pointer}mark.flash{outline:2px solid var(--ink)}
#side{overflow:auto;padding:12px;border-left:1px solid var(--line)}
.card{background:#fff;border:1px solid var(--line);border-radius:6px;padding:9px 10px;margin-bottom:8px;border-left:5px solid #ccc}
.card .t{display:flex;justify-content:space-between;align-items:center}.card b{font-size:14px}
.role{font-size:11px;text-transform:uppercase;letter-spacing:.04em;padding:1px 6px;border-radius:9px;background:#eef}
.role.headline{background:#1b1f2a;color:#fff}
.ev{color:#344054;font-size:12.5px;margin:5px 0;cursor:pointer}.def{color:var(--muted);font-size:11.5px;margin-bottom:6px}
.btns{display:flex;gap:4px;flex-wrap:wrap}.btns button{border:1px solid var(--line);background:#fff;border-radius:4px;padding:3px 7px;cursor:pointer;font-size:12px}
.btns button.sel{background:var(--ink);color:#fff;border-color:var(--ink)}.btns button.sel.ok{background:var(--ok);border-color:var(--ok)}
textarea,select,input.q{width:100%;margin-top:5px;font:12px inherit;border:1px solid var(--line);border-radius:4px;padding:4px}
h3{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);margin:14px 0 6px}
.call{background:#fff8f3;border:1px solid #f5d0b9;border-radius:6px;padding:8px 10px;margin-bottom:8px;font-size:12.5px}
.foot{display:flex;justify-content:space-between;margin-top:10px}.foot button{padding:6px 12px;border-radius:4px;border:1px solid var(--line);background:#fff;cursor:pointer}
</style></head><body>
<header><h1>No Man's Sky ground truth check</h1>
<label>Checker <input id="who" placeholder="your name"></label>
<button id="export">Export my answers (CSV)</button><span class="prog" id="prog"></span></header>
<main><nav id="nav"></nav><div id="post"></div><div id="side"></div></main>
<script>
const D=/*DATA*/null;
const COLORS=['#ffe08a','#b9e6ff','#c8f2c2','#ffc9de','#e3d2ff','#ffd2b0','#c6f0ec','#f6f0a6','#d9e2ff','#f9c6c6'];
const MEM={};const LS={get:k=>{try{return localStorage.getItem(k)}catch(e){return MEM[k]??null}},set:(k,v)=>{try{localStorage.setItem(k,v)}catch(e){MEM[k]=v;NOSAVE=true}}};
let NOSAVE=false;try{localStorage.getItem('x')}catch(e){NOSAVE=true}
let cur=0, who=LS.get('nmsCheck.who')||'';
const $=s=>document.querySelector(s); $('#who').value=who;
const key=()=> 'nmsCheck.'+(who||'unnamed');
let A=load();
function load(){try{return JSON.parse(LS.get(key()))||{rows:{},calls:{},extra:[]}}catch(e){return{rows:{},calls:{},extra:[]}}}
function save(){LS.set(key(),JSON.stringify(A));renderNav();prog()}
$('#who').onchange=e=>{who=e.target.value.trim();LS.set('nmsCheck.who',who);A=load();render()};
const esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;');
const total=D.versions.reduce((a,v)=>a+v.rows.length,0);
function done(v){return v.rows.filter(r=>A.rows[r.n]&&A.rows[r.n].v).length}
function prog(){const d=D.versions.reduce((a,v)=>a+done(v),0);const c=Object.values(A.calls).filter(x=>x&&x.v).length;
 $('#prog').textContent=`${d}/${total} rows · ${c}/${D.calls.length} calls`+(who?'':' · enter your name first')+(NOSAVE?' · this browser does not save: export before closing':'')}
function renderNav(){$('#nav').innerHTML=D.versions.map((v,i)=>{const d=done(v);
 return `<div class="${i==cur?'on':''} ${d==v.rows.length?'done':''}" onclick="go(${i})"><span>${v.id}</span><small>${d}/${v.rows.length}</small></div>`}).join('')}
function go(i){cur=i;render();$('#post').scrollTop=0;$('#side').scrollTop=0}
function renderPost(v){const t=v.text, own=new Array(t.length).fill(-1);
 for(const [s,e,k] of v.spans) for(let i=s;i<e;i++) if(own[i]<0) own[i]=k;
 let h='',i=0;while(i<t.length){const k=own[i];let j=i;while(j<t.length&&own[j]==k)j++;const seg=esc(t.slice(i,j));
  h+=k<0?seg:`<mark data-k="${k}" style="background:${COLORS[k%COLORS.length]}" title="${v.rows[k].topic} (${v.rows[k].role})" onclick="toCard(${k})">${seg}</mark>`;i=j}
 $('#post').innerHTML=`<h2>${esc(v.head)}</h2>`+h}
function toCard(k){const c=document.getElementById('card'+k);c.scrollIntoView({behavior:'smooth',block:'center'})}
function toMark(k){const m=document.querySelector(`mark[data-k="${k}"]`);if(!m)return;m.scrollIntoView({behavior:'smooth',block:'center'});
 document.querySelectorAll(`mark[data-k="${k}"]`).forEach(x=>{x.classList.add('flash');setTimeout(()=>x.classList.remove('flash'),1200)})}
const VERDICTS=[['ok','OK'],['role','Wrong role'],['topic','Wrong topic'],['drop','Remove row']];
function renderSide(v){let h='';
 const calls=D.calls.filter(c=>c.versions.includes(v.id));
 if(calls.length){h+='<h3>Judgement calls</h3>'+calls.map(c=>{const a=A.calls[c.n]||{};return `<div class="call"><b>Call ${c.n}</b> (${c.versions.join(', ')})<div style="margin:4px 0"><b>Question:</b> ${esc(c.q)}</div><div style="margin:4px 0;color:#475467"><b>Look at:</b> ${esc(c.look)}</div>Agree with draft = <b>${esc(c.draft)}</b><br>Alternative = <b>${esc(c.alt)}</b>
  <div class="btns" style="margin-top:5px">${[['agree','Agree with draft'],['alt','Alternative'],['other','Other']].map(([x,l])=>`<button class="${a.v==x?'sel'+(x=='agree'?' ok':''):''}" onclick="setCall(${c.n},'${x}')">${l}</button>`).join('')}</div>
  <textarea rows="1" placeholder="note" oninput="noteCall(${c.n},this.value)">${esc(a.note||'')}</textarea></div>`}).join('')}
 h+=`<h3>Draft rows (${v.rows.length}) · click a quote to find it</h3>`;
 v.rows.forEach((r,k)=>{const a=A.rows[r.n]||{}, d=D.topics[r.topic]||{};
  h+=`<div class="card" id="card${k}" style="border-left-color:${COLORS[k%COLORS.length]}"><div class="t"><b>${r.topic}</b><span class="role ${r.role}">${r.role}</span></div>
  <div class="def">${esc(d.def||'')} · includes: ${esc(d.inc||'')} · excludes: ${esc(d.exc||'')}</div>
  <div class="ev" onclick="toMark(${k})">“${esc(r.evidence)}”</div>
  <div class="btns">${VERDICTS.map(([x,l])=>`<button class="${a.v==x?'sel'+(x=='ok'?' ok':''):''}" onclick="setRow(${r.n},'${x}')">${l}</button>`).join('')}</div>
  ${a.v&&a.v!='ok'?`<textarea rows="2" placeholder="why, and what it should be" oninput="noteRow(${r.n},this.value)">${esc(a.note||'')}</textarea>`:''}</div>`});
 const extra=A.extra.filter(x=>x.version==v.id);
 h+=`<h3>Missing rows${extra.length?' ('+extra.length+')':''}</h3>`+extra.map(x=>`<div class="card"><b>${x.topic}</b> <span class="role ${x.role}">${x.role}</span><div class="ev">“${esc(x.quote)}”</div><div class="btns"><button onclick="delExtra(${A.extra.indexOf(x)})">Delete</button></div></div>`).join('')+
 `<div class="card"><select id="xt">${Object.keys(D.topics).map(t=>`<option>${t}</option>`).join('')}</select>
  <select id="xr"><option>listed</option><option>headline</option></select>
  <input class="q" id="xq" placeholder="paste the quote from the post (select text on the left first)"><div class="btns" style="margin-top:5px"><button onclick="addExtra()">Add missing row</button></div></div>`;
 h+=`<div class="foot"><button onclick="go(Math.max(0,cur-1))">← Previous</button><button onclick="go(Math.min(D.versions.length-1,cur+1))">Next →</button></div>`;
 $('#side').innerHTML=h}
function setRow(n,x){A.rows[n]={...(A.rows[n]||{}),v:x};save();renderSide(D.versions[cur])}
function noteRow(n,t){A.rows[n]={...(A.rows[n]||{}),note:t};save()}
function setCall(n,x){A.calls[n]={...(A.calls[n]||{}),v:x};save();renderSide(D.versions[cur])}
function noteCall(n,t){A.calls[n]={...(A.calls[n]||{}),note:t};save()}
function addExtra(){const q=$('#xq').value.trim();if(!q){alert('Add the quote first');return}
 A.extra.push({version:D.versions[cur].id,topic:$('#xt').value,role:$('#xr').value,quote:q});save();renderSide(D.versions[cur])}
function delExtra(i){A.extra.splice(i,1);save();renderSide(D.versions[cur])}
document.addEventListener('mouseup',()=>{const s=String(window.getSelection()).trim();const q=$('#xq');if(s&&q&&$('#post').contains(window.getSelection().anchorNode))q.value=s.replace(/\s+/g,' ')});
$('#export').onclick=()=>{if(!who){alert('Enter your name first');return}
 const out=[['checker','kind','version','topic','draft_role','verdict','note','quote']], c=s=>'"'+String(s??'').replace(/"/g,'""')+'"';
 D.versions.forEach(v=>v.rows.forEach(r=>{const a=A.rows[r.n]||{};out.push([who,'row',v.id,r.topic,r.role,a.v||'unchecked',a.note,r.evidence])}));
 D.calls.forEach(k=>{const a=A.calls[k.n]||{};out.push([who,'call',k.versions.join('+'),'call '+k.n,'',a.v||'unanswered',a.note,k.draft])});
 A.extra.forEach(x=>out.push([who,'missing',x.version,x.topic,x.role,'add','',x.quote]));
 const blob=new Blob([out.map(r=>r.map(c).join(',')).join('\n')+'\n'],{type:'text/csv'});
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=`nms_check_${who.toLowerCase().replace(/\W+/g,'_')}.csv`;a.click()};
function render(){renderNav();renderPost(D.versions[cur]);renderSide(D.versions[cur]);prog()}
render();
</script></body></html>
"""

if __name__ == "__main__":
    main()
