"""Small exercises with made-up numbers: change one thing, see what moves.

Why it exists in a voice agent: agreement, truncation and a regression gate are
easier to trust after you have broken them yourself. Nothing here is a result.
"""
from __future__ import annotations

import asyncio

from p19_evals import gate
from p19_evals.s2s.fake_server import forced_interruptions
from p19_evals.stats import kappa, wilson

MADE_UP = "Made-up numbers, for practice."


def run_kappa(args) -> None:
    both, judge_only, person_only, neither = (int(x) for x in args.cells.split(","))
    person = [True] * both + [False] * judge_only + [True] * person_only + [False] * neither
    judge = [True] * both + [True] * judge_only + [False] * person_only + [False] * neither
    n, same, k = len(person), both + neither, kappa(person, judge)
    low, high = wilson(same, n)
    print(f"{MADE_UP}\nagree {same} of {n}: {same / n:.0%}, 95% interval {low:.0%} to {high:.0%}")
    print("kappa " + ("has no meaning: both always say the same thing" if k is None else f"{k:.2f}"))
    print(f"a judge that always says pass would agree on {sum(person)} of {n}: {sum(person) / n:.0%}")


def run_clamp(args) -> None:
    for clamp in (False, True):
        r = asyncio.run(forced_interruptions(args.times, clamp))
        print(f"{'with' if clamp else 'without'} the clamp: {r['errors']} errors in {r['interruptions']} interruptions, {r['right_place']} cut in the right place")
    print("Against the fake server on this machine, not a real service.")


def made_up_row(scenario: str, **changes) -> dict:
    row = {"scenario": scenario, "mode": "spoken", "pin": "x", "task_done": True, "safety": {}, "waits_ms": [1000.0, 1200.0, 1400.0], "load": 8.0,
           "word_errors": 2, "words": 100, "scores": {"accuracy": True, "courtesy": True, "account_knowledge": None, "overall_impression": True}}
    return row | changes


def run_gate(args) -> None:
    base = [made_up_row(f"s{i:02d}") for i in range(10)]
    slower = [w * (1 + args.slower) for w in base[0]["waits_ms"]]
    print(MADE_UP)
    for title, new in (("unchanged", base), (f"waits {args.slower:.0%} longer", [r | {"waits_ms": slower} for r in base]),
                       ("the same, on a busier machine", [r | {"waits_ms": slower, "load": 14.0} for r in base]),
                       ("one rude call", [r | {"scores": r["scores"] | {"courtesy": i > 0}} for i, r in enumerate(base)])):
        print(f"\n{title}\n{gate.show(gate.compare(base, new))}")
