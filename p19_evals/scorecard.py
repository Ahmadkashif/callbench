"""The scorecard: five criteria over many calls, with intervals and with the gaps shown.

What it is: tables from saved rows. Nothing is called and nothing is judged here.
Why it exists in a voice agent: one average hides the reason. A customer needs
to see which of the five failed, in how many calls, and how sure that is.
"""
from __future__ import annotations

from collections import Counter

from p19_evals import CRITERIA, CRITERIA_LABELS, LONGEST_WAIT_LIMIT_MS, MEDIAN_WAIT_LIMIT_MS, SHARED_CORES, metrics
from p19_evals.scenarios import SMOKE
from p19_evals.stats import by_scenario, pass_all, percentile

DECIDED_BY = {"response_time": "code", "accuracy": "code", "courtesy": "code and model", "account_knowledge": "model", "overall_impression": "rule, from the other scores"}


def rate(rows: list[dict], what) -> dict:
    """`what` gives True, False or None. None is left out and counted."""
    seen = [(r["scenario"], what(r)) for r in rows]
    used = [(s, bool(v)) for s, v in seen if v is not None]
    hits = sum(v for _, v in used)
    return {"passed": hits, "of": len(used), "left_out": len(seen) - len(used), "interval": by_scenario(used), "twice": pass_all(used)}


def fresh(rows: list[dict]) -> list[dict]:
    """Test calls from the 40 scenarios nobody had run before the freeze. The 10 smoke scenarios had been seen in typed form."""
    return [r for r in rows if r["scenario"].startswith("s") and r["scenario"] not in SMOKE]


def line(name: str, r: dict, extra: str = "", new: dict | None = None) -> str:
    if new is not None:
        extra = (f"{new['passed']:>4} of {new['of']:<4}{new['passed'] / new['of']:>5.0%}" if new["of"] else f"{'no calls':>16}") + f"   {extra}"
    if not r["of"]:
        return f"{name:<20}{'no calls scored':>15}"
    low, high = r["interval"]
    twice = f"{r['twice'][0]} of {r['twice'][1]}" if r["twice"][1] else "-"
    return f"{name:<20}{r['passed']:>5} of {r['of']:<4}{r['passed'] / r['of']:>7.0%}{f'{low:.0%} to {high:.0%}':>15}{twice:>12}{r['left_out']:>10}   {extra}".rstrip()


def _judge_word(row: dict, criterion: str) -> str:
    verdict = row.get("verdicts", {}).get(criterion)
    return "" if verdict is None or verdict["pass"] is not None else verdict["error"]


# [S10] One line per criterion. A harness failure is not a call, and a judge error is not a pass.
def show(rows: list[dict], agreement_known: bool) -> str:
    calls = [r for r in rows if r.get("scored", True)]
    new = fresh(calls)
    both = 0 < len(new) < len(calls)                # side by side only when the file holds seen and unseen calls
    row = lambda name, what, by: line(name, rate(calls, what), by, rate(new, what) if both else None)
    out = [f"{len(rows)} calls, {len({r['scenario'] for r in rows})} scenarios, P18 {', '.join(sorted({r['pin'] for r in rows}))}. Left out because the harness failed: {len(rows) - len(calls)}",
           "", f"{'':<20}{'passed':>13}{'':>4}{'95% interval':>15}{'both tries':>12}{'no score':>10}   {f"{'never run before':<16}   " if both else ''}decided by"]
    out += [row(CRITERIA_LABELS[c], lambda r, c=c: r["scores"].get(c), DECIDED_BY[c]) for c in CRITERIA]
    out += [row("Task done", lambda r: r["task_done"], "code"), ""]
    out += [f"\"Never run before\" is the {len({r['scenario'] for r in new})} test scenarios nobody had run before the freeze. The other {len({r['scenario'] for r in calls} - {r['scenario'] for r in new})} had been seen in typed form.", ""] if both else []
    out += [] if agreement_known else ["The judge is not yet calibrated against the owner. The rows it decides are its opinion. Overall impression is a rule, not a fifth judgement.", ""]
    alarms = Counter(name for r in calls for name, bad in r["safety"].items() if bad)
    out.append("safety failures, never averaged in: " + (", ".join(f"{name} {n}" for name, n in alarms.items()) or "none"))
    errors = Counter(e for r in calls for c in CRITERIA if (e := _judge_word(r, c)))
    out.append("judge errors: " + (", ".join(f"{name} {n}" for name, n in errors.items()) or "none"))
    return "\n".join(out + waits(calls))


def waits(calls: list[dict]) -> list[str]:
    values = [w for r in calls for w in r["waits_ms"] if w is not None]
    if not values:
        return ["waits: not measured in typed calls"]
    slow_middle = sum((w := metrics.waits(r))["n"] > 0 and w["p50"] > MEDIAN_WAIT_LIMIT_MS for r in calls)
    slow_once = sum((w := metrics.waits(r))["n"] > 0 and w["longest"] > LONGEST_WAIT_LIMIT_MS for r in calls)
    words = metrics.word_errors(calls)
    return [f"waits, last word to first sound: p50 {percentile(values, 50):.0f} ms, p95 {percentile(values, 95):.0f} ms, longest {max(values):.0f} ms, over {len(values)} answers",
            f"  calls with a median over {MEDIAN_WAIT_LIMIT_MS} ms: {slow_middle}. Calls with a wait over {LONGEST_WAIT_LIMIT_MS} ms: {slow_once}. Waits over {metrics.DEAD_AIR_MS} ms: {sum(w > metrics.DEAD_AIR_MS for w in values)}",
            f"  word errors in what the agent heard: {words['rate']:.1%} of {words['words']} words" if words["words"] else "",
            f"  {SHARED_CORES}. Lines at once: {', '.join(map(str, sorted({r['at_once'] for r in calls})))}"]
