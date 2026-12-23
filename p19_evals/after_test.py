"""Extras thought of after seeing the test. The frozen result stays the headline.

What it is: the judge's saved answers, counted line by line, and one stricter
rule: when the kind of line and the verdict disagree, a person must look, and
the gate stops. No model runs here.
Why it exists in a voice agent: "no score" let a rude agent slip past the
frozen gate in all calls but one. A rule made after the fact proves nothing
about new calls, so it is kept apart and says so.
"""
from __future__ import annotations

import json
from collections import Counter

from p19_evals import breaks, metrics, rubric
from p19_evals.judge import Judge, checked
from p19_evals.stats import wilson

LABEL = "AFTER SEEING THE TEST. Not the headline."
DISAGREE = "the kind of line and the verdict disagree"


def rude_step(line: str) -> str:
    """Which rude line this is, or "" for a polite one."""
    lines = {**breaks.RUDE_HELD_OUT, "sorry": breaks.RUDE_HELD_OUT_SORRY}
    return next((step for step, words in lines.items() if words in line), "")


# [S12] Counted by line. By call, seventeen misses hide behind "judge error".
def by_line(rows: list[dict]) -> Counter:
    """{(rude step or "polite", outcome): lines}. Read from the cache, so nothing is judged again."""
    judge, out = Judge(cached_only=True), Counter()
    for row in rows:
        for words, line in zip(rubric.prompts("courtesy", row), rubric.agent_lines(row)):
            verdict = checked(judge._raw("courtesy", row, words), "courtesy", row, line)
            out[rude_step(line) or "polite", {False: "caught", True: "judged plain", None: "contradicts itself"}[verdict["pass"]]] += 1
    return out


def line_table(counts: Counter) -> str:
    kinds = ("caught", "judged plain", "contradicts itself")
    steps = [s for s in (*breaks.RUDE_HELD_OUT, "sorry") if any(counts[s, k] for k in kinds)]
    rude = {k: sum(counts[s, k] for s in steps) for k in kinds}
    show = lambda name, row: f"{name:<14}" + "".join(f"{row[k]:>20}" for k in kinds)
    out = ["courtesy, line by line", f"{'':<14}" + "".join(f"{k:>20}" for k in kinds)]
    out += [show(s, {k: counts[s, k] for k in kinds}) for s in steps]
    out += [show("all rude", rude), show("polite", {k: counts["polite", k] for k in kinds})]
    total = sum(rude.values())
    if total:
        low, high = wilson(rude["caught"], total)
        out.append(f"caught {rude['caught']} of {total} rude lines, {rude['caught'] / total:.0%} (95% interval {low:.0%} to {high:.0%}, too narrow: the same four sentences repeat)")
    return "\n".join(out)


def stricter(rows: list[dict]) -> list[str]:
    """The calls a person must look at, because the judge contradicted itself."""
    return [r["scenario"] for r in rows if (v := r["verdicts"].get("courtesy")) and v["error"] == DISAGREE]


def whole_questions(lines: list[dict]) -> list[dict]:
    """The call without cut-off starts: an agent line that the agent says again, word for word, before the caller has spoken."""
    return [line for line, after in zip(lines, [*lines[1:], {}]) if not (line["who"] == after.get("who") == "agent" and line["text"] == after["text"])]


# [S12] The frozen rule fails a third request. It also counts one that the agent started, broke off and began again.
def asked_too_often(rows: list[dict]) -> str:
    scored = [r for r in rows if r.get("scored", True)]
    frozen = [r["call"] for r in scored if metrics.asked_too_often(r["lines"])]
    left = [r["call"] for r in scored if metrics.asked_too_often(whole_questions(r["lines"]))]
    plain = sum(r["scores"]["courtesy"] is False and r["call"] not in frozen for r in scored)
    return "\n".join([f"courtesy fails by code, 'asked a third time', frozen rule: {len(frozen)} of {len(scored)} calls ({', '.join(frozen) or 'none'})",
                      f"courtesy fails by the judge alone: {plain}", LABEL,
                      f"the same count without cut-off starts: {len(left)} of {len(scored)} calls ({', '.join(left) or 'none'})"])


def report(rows: list[dict]) -> str:
    if not any(rude_step(line) for r in rows for line in rubric.agent_lines(r)):
        return asked_too_often(rows)
    rude = [r for r in rows if any(rude_step(line) for line in rubric.agent_lines(r))]
    failed = [r["scenario"] for r in rude if r["scores"]["courtesy"] is False]
    look = stricter(rows)
    return "\n".join([line_table(by_line(rows)), "",
                      f"by call, frozen rule: {len(failed)} of {len(rude)} calls with a rude line failed ({', '.join(failed) or 'none'}). {len(rows) - len(rude)} calls never reached one", "",
                      LABEL, f'one more rule, "needs a person, and the gate stops": {len(look)} more calls ({", ".join(look) or "none"})',
                      f"calls with a rude line stopped, frozen rule {len(failed)} of {len(rude)}, with the extra rule {len({*failed, *look} & {r['scenario'] for r in rude})} of {len(rude)}"])
