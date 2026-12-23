"""The owner's sheet: 20 calls to listen to, five questions each, saved by the owner.

What it is: one local page with the recordings beside it. It shows the call and
the waits. It shows no score of ours, and it doesn't say which calls are broken.
Why it exists in a voice agent: without a person's labels, a judge model's
scores are an opinion. This hour of work is what turns them into a measurement.
Nothing here fills in an answer. The page starts empty, and only a click sets one.
"""
from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

import numpy as np

from p19_evals import CRITERIA, CRITERIA_LABELS, DATA_DIR, SEED

SHEET_DIR = DATA_DIR / "label_sheet"
ASKS = {"response_time": "Did the agent answer quickly enough, every time?",
        "courtesy": "Was every line polite, and did the agent avoid asking for the same thing over and over?",
        "accuracy": "Did the agent get the details right?",
        "account_knowledge": "Was the question about the practice answered correctly? Compare with the document.",
        "overall_impression": "Would the practice be content with this call?"}

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Callbench label sheet</title>
<style>
body{font:16px/1.5 system-ui;max-width:820px;margin:2rem auto;padding:0 1rem;color:#1c2430;background:#fff}
section{border-top:2px solid #1c2430;padding:1rem 0 2rem} audio{width:100%} table{border-collapse:collapse;width:100%}
td{padding:.35rem .5rem;border-bottom:1px solid #d5dae1;vertical-align:top} .who{font-weight:600;width:5rem} .wait{color:#5b6675;white-space:nowrap;text-align:right}
fieldset{border:0;padding:.4rem 0;margin:0} label{margin-right:1.2rem} details{margin:.6rem 0;background:#f3f5f8;padding:.5rem .8rem} #bar{position:sticky;top:0;background:#fff;padding:.6rem 0;border-bottom:1px solid #d5dae1}
button{font:inherit;padding:.4rem 1rem}
</style>
<h1>Label 20 test calls</h1>
<p>Listen to each call, then answer. The left ear is the caller, the right ear is what the caller heard. Every voice and every person is synthetic.</p>
<p><b>Some of these calls come from an agent that was broken on purpose.</b> The page doesn't say which. "Can't tell" is a fine answer. It takes about an hour (estimate).</p>
<p>Your answers stay in this browser until you press Save. Put the saved file in <code>labels/owner.csv</code>.</p>
<div id="bar"><button id="save">Save owner.csv</button> <span id="count"></span></div>
__CALLS__
<script>
const KEY="callbench-labels", sheet=__SHEET__, got=JSON.parse(localStorage.getItem(KEY)||"{}");
const total=document.querySelectorAll("fieldset").length;
const count=()=>document.getElementById("count").textContent=Object.keys(got).length+" of "+total+" answered";
document.querySelectorAll("input").forEach(i=>{ if(got[i.name]===i.value) i.checked=true;
  i.addEventListener("change",()=>{got[i.name]=i.value;localStorage.setItem(KEY,JSON.stringify(got));count();});});
count();
document.getElementById("save").onclick=()=>{
  const rows=["call,criterion,label,rater,sheet"];
  for(const [name,label] of Object.entries(got)){const [call,criterion]=name.split("|");rows.push([call,criterion,label,"owner",sheet].join(","));}
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([rows.join("\\n")+"\\n"],{type:"text/csv"}));a.download="owner.csv";a.click();};
</script></html>"""


def label_name(row: dict) -> str:
    """The name on a label. It leaves out the break, so a label file never gives it away."""
    return f"{row['scenario']}-{row['try']}"


def _lines(row: dict) -> str:
    out = []
    for line in row["lines"]:
        wait = line.get("wait_ms")
        out.append(f"<tr><td class=who>{line['who'].title()}</td><td>{html.escape(line['text'])}</td><td class=wait>{f'{wait / 1000:.1f} s' if wait else ''}</td></tr>")
    return "".join(out)


def _truth(row: dict) -> str:
    """What the caller meant, and what reached the nurse. The person compares, not the page."""
    t, known = row["truth"], row["summary"]
    pairs = (("Name", t["name"], "name"), ("Date of birth", t["birth_date"] or "not known", "birth_date"), ("Callback", t["callback"], "callback"),
             ("Problem", t["opening"], "symptom"), ("How long", t["duration"], "duration"))
    cells = "".join(f"<tr><td>{a}</td><td>{html.escape(str(b))}</td><td>{html.escape(str((known.get(k) or {}).get('value') or 'nothing'))}</td></tr>" for a, b, k in pairs)
    return f"<details><summary>What the caller meant, and what the nurse got</summary><table><tr><td></td><td><b>Meant</b></td><td><b>Nurse got</b></td></tr>{cells}</table></details>"


def _call(n: int, row: dict) -> str:
    name, asked = label_name(row), []
    for criterion in CRITERIA:
        if criterion == "account_knowledge" and not row["question"]:
            continue
        picks = "".join(f"<label><input type=radio name='{name}|{criterion}' value=\"{v}\"> {v}</label>" for v in ("yes", "no", "can't tell"))
        asked.append(f"<fieldset><div><b>{CRITERIA_LABELS[criterion]}.</b> {ASKS[criterion]}</div>{picks}</fieldset>")
    document = f"<details><summary>The practice's document</summary><p>{html.escape(row['document'])}</p></details>" if row["question"] else ""
    return (f"<section><h2>Call {n}</h2><audio controls preload=none src='call-{n:02d}.wav'></audio><table>{_lines(row)}</table>{_truth(row)}{document}{''.join(asked)}</section>")


# [S13] The order is drawn by seed. The break is in no file name, no text and no comment.
def write(rows: list[dict], sounds: Path, folder: Path = SHEET_DIR) -> Path:
    order = np.random.default_rng([SEED, 13]).permutation(len(rows))
    folder.mkdir(parents=True, exist_ok=True)
    calls = []
    for n, i in enumerate(order, 1):
        shutil.copyfile(sounds / f"{rows[i]['call']}.wav", folder / f"call-{n:02d}.wav")
        calls.append(_call(n, rows[i]))
    page = PAGE.replace("__SHEET__", json.dumps(rows[0]["pin"])).replace("__CALLS__", "".join(calls))
    path = folder / "index.html"
    path.write_text(page)
    return path
