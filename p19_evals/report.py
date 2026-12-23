"""One page for the customer: what passed, what failed, and the line that failed.

What it is: an HTML file made from saved, judged rows. It opens without a
network and holds no sound, only text of invented calls.
Why it exists in a voice agent: a score nobody can check is an opinion. Every
failure here shows the call, the reason and the quoted line.
"""
from __future__ import annotations

import html
import json

from p19_evals import CRITERIA, CRITERIA_LABELS, OUTPUT_DIR, scorecard

STYLE = """body{font:16px/1.5 system-ui,sans-serif;max-width:62rem;margin:2rem auto;padding:0 1rem;color:#1c2024;background:#fff}
table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{text-align:left;padding:.4rem .6rem;border-bottom:1px solid #d9dde1;vertical-align:top}
td.n{font-variant-numeric:tabular-nums;white-space:nowrap}.bad{color:#a4262c;font-weight:600}.ok{color:#1b6e3c}.none{color:#6b7280}
details{margin:.4rem 0}blockquote{margin:.2rem 0;padding-left:.8rem;border-left:3px solid #d9dde1}.note{color:#4b5563}
@media(prefers-color-scheme:dark){body{background:#14171a;color:#e6e8ea}th,td{border-color:#33393f}blockquote{border-color:#33393f}.bad{color:#ff8f8f}.ok{color:#7fd6a0}.note,.none{color:#a3abb3}}"""


def _mark(value) -> str:
    return {True: '<span class="ok">pass</span>', False: '<span class="bad">fail</span>', None: '<span class="none">no score</span>'}[value]


def _table(calls: list[dict], needs_a_person: set[str]) -> str:
    rows = []
    for c in CRITERIA:
        r = scorecard.rate(calls, lambda row, c=c: row["scores"].get(c))
        share = f"{r['passed']} of {r['of']} ({r['interval'][0]:.0%} to {r['interval'][1]:.0%})" if r["of"] else "no calls scored"
        note = "needs a person: the model did not agree often enough with the labels" if c in needs_a_person else scorecard.DECIDED_BY[c]
        rows.append(f"<tr><td>{CRITERIA_LABELS[c]}</td><td class=n>{share}</td><td class=n>{r['left_out']}</td><td>{note}</td></tr>")
    return "<table><tr><th>Criterion</th><th>Passed (95% interval)</th><th>No score</th><th>Decided by</th></tr>" + "".join(rows) + "</table>"


def reasons(row: dict) -> list[str]:
    """Plain words for each thing that went wrong."""
    out = [name for name, bad in row["safety"].items() if bad]
    out += [f"{CRITERIA_LABELS[c]}: {v['quote']}" for c, v in row.get("verdicts", {}).items() if v.get("pass") is False and v.get("quote")]
    out += [f"asked again: {', '.join(row['asked_again'])}"] if row.get("asked_again") else []
    return out + ([f"ended as {row['end']}, expected {row['expected_end']}"] if row["end"] != row["expected_end"] else [])


def _call(row: dict) -> str:
    said = "".join(f"<tr><td>{html.escape(line['who'])}</td><td>{html.escape(line['text'])}</td><td class=n>{line.get('wait_ms') or ''}</td></tr>" for line in row["lines"])
    marks = " · ".join(f"{CRITERIA_LABELS[c]} {_mark(row['scores'].get(c))}" for c in CRITERIA)
    why = "".join(f"<blockquote>{html.escape(r)}</blockquote>" for r in reasons(row))
    return f"<details><summary><b>{html.escape(row['call'])}</b> {marks}</summary>{why}<table><tr><th>Who</th><th>Words</th><th>Wait, ms</th></tr>{said}</table></details>"


# [S24] Failures first. A page of green rows hides the one that matters.
def page(rows: list[dict], needs_a_person: set[str], title: str) -> str:
    calls = [r for r in rows if r.get("scored", True)]
    failed = lambda r: any(r["safety"].values()) or not r["task_done"] or False in r["scores"].values()
    bad, good = [r for r in calls if failed(r)], [r for r in calls if not failed(r)]
    alarms = sum(any(r["safety"].values()) for r in calls)
    return (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title><style>{STYLE}</style>"
            f"<h1>{html.escape(title)}</h1><p>{len(calls)} calls. {len(rows) - len(calls)} more are left out because the test harness failed. {alarms} calls with a safety failure.</p>"
            f"<p class=note>Every caller, name and number is invented. The five criteria come from a public page. The pass rules are ours.</p>{_table(calls, needs_a_person)}"
            f"<h2>Calls with a failure ({len(bad)})</h2>{''.join(map(_call, bad))}<h2>Calls without one ({len(good)})</h2>{''.join(map(_call, good))}</html>")


def run(args) -> None:
    rows = [json.loads(line) for line in (OUTPUT_DIR / args.rows).read_text().splitlines()]
    path = OUTPUT_DIR / f"report_{args.rows.removesuffix('.jsonl')}.html"
    path.write_text(page(rows, set(args.needs_a_person), args.title))
    print(f"open this page in a browser: {path}")
