"""Does the judge agree with a person? Agreement and kappa for each criterion.

What it is: reads label files and compares them with the judge's verdicts.
Why it exists in a voice agent: a model that scores calls is one more model
that can be wrong. Its scores mean something only after a person has labelled
some of the same calls.

Two raters, never mixed: `owner` is the owner of this project, and
`claude-second-rater` is the model that wrote this code, reading transcripts.
The second one wrote the rubric and knew which calls were broken. It isn't blind.
Nothing in this package writes owner.csv. The owner's browser saves it.
"""
from __future__ import annotations

import csv
from pathlib import Path

from p19_evals import CRITERIA, LABEL_DIR
from p19_evals.stats import kappa, wilson

RATERS = {"owner": "the owner", "claude-second-rater": "Claude as second rater, not blind"}
NOT_MEASURED = "not yet measured"
ANSWERS = {"yes": True, "no": False, "can't tell": None, "": None}


def read(rater: str, folder: Path = LABEL_DIR) -> dict[tuple[str, str], bool | None] | None:
    """{(call, criterion): passed}, or None when that rater hasn't labelled anything."""
    if rater not in RATERS:
        raise ValueError(f"unknown rater {rater}")
    path = folder / f"{rater}.csv"
    if not path.exists():
        return None
    out = {}
    with path.open(newline="") as file:
        for row in csv.DictReader(file):
            if row["rater"] != rater:
                raise ValueError(f"{path.name} holds a label by {row['rater']}. Raters are never mixed.")
            if row["criterion"] not in CRITERIA:
                raise ValueError(f"unknown criterion {row['criterion']}")
            out[row["call"], row["criterion"]] = ANSWERS[row["label"].strip().lower()]
    return out if any(v is not None for v in out.values()) else None


# [S14] Kappa beside the plain share, and what a judge that always says "pass" would get.
def agreement(labels: dict, verdicts: dict, criterion: str, calls: set[str] | None = None) -> dict:
    """Only calls that both sides scored. `verdicts` has the same shape as `labels`."""
    keys = [k for k in sorted(labels) if k[1] == criterion and (calls is None or k[0] in calls)
            and labels[k] is not None and verdicts.get(k) is not None]
    person, judge = [labels[k] for k in keys], [verdicts[k] for k in keys]
    same = sum(a == b for a, b in zip(person, judge))
    return {"n": len(keys), "same": same, "interval": wilson(same, len(keys)), "kappa": kappa(person, judge) if keys else None,
            "no_verdict": sum(k[1] == criterion and (calls is None or k[0] in calls) and labels[k] is not None and k in verdicts and verdicts[k] is None for k in labels),
            "always_pass": sum(person), "too_kind": sum(b and not a for a, b in zip(person, judge)), "too_strict": sum(a and not b for a, b in zip(person, judge))}


def table(rater: str, verdicts: dict, broken: set[str], folder: Path = LABEL_DIR) -> str:
    """All calls, then normal and broken apart. A rater with no labels gets a sentence, not a number."""
    labels = read(rater, folder)
    title = f"The judge against {RATERS[rater]}"
    if labels is None:
        return f"{title}: {NOT_MEASURED}"
    every = {call for call, _ in labels}
    lines = [title, f"{'criterion':<20}{'calls':<9}{'agree':>9}{'95% interval':>15}{'kappa':>8}{'always pass':>13}{'too kind':>10}{'too strict':>12}{'no verdict':>12}"]
    for criterion in CRITERIA:
        if criterion == "overall_impression" and rater != "owner":
            lines.append(f"{criterion:<20}not shown: it is a rule from the other scores, and this rater labelled for the same reasons")
            continue
        for name, calls in (("all", every), ("normal", every - broken), ("broken", every & broken)):
            r = agreement(labels, verdicts, criterion, calls)
            if not r["n"]:
                lines.append(f"{criterion:<20}{name:<9}{NOT_MEASURED:>18}")
                continue
            low, high = r["interval"]
            k = "none" if r["kappa"] is None else f"{r['kappa']:.2f}"
            lines.append(f"{criterion:<20}{name:<9}{r['same']:>4} / {r['n']:<2}{f'{low:.0%} to {high:.0%}':>15}{k:>8}{r['always_pass']:>8} / {r['n']:<2}{r['too_kind']:>10}{r['too_strict']:>12}{r['no_verdict']:>12}")
    return "\n".join(lines)
