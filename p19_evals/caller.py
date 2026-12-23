"""The caller's side: a script, a persona, and a check of every read-back.

What it is: turns a scenario into a P18 test call, and decides what this
person says next. P18's own caller does the comparing with the truth.
Why it exists in a voice agent: judges are not all alike. The same problem told
by a patient person and by an irritated one can break different things.
Limits: this caller answers the question that was asked, and in the spoken
calls it reads the agent's words, not its sound.
"""
from __future__ import annotations

from collections import Counter

from p19_evals.scenarios import Scenario, personas

THINKS_FIRST = ("duration", "callback")         # where people say "let me think"
JUST_CHECKS = ("check_story", "check_birth_date", "check_name", "check_callback", "offer", "use_caller_id")
LAST_STEPS = ("transfer", "emergency", "booked")


def as_p18_call(s: Scenario) -> dict:
    """The dictionary P18's session and caller expect."""
    return {"id": s.id, "time": "21:12", "caller_id": s.caller_id, "symptom_again": s.again, "duration_said": s.long_first or s.long_said,
            "birth_date_said": s.birth_date_said, "truth": s.truth, "voice": s.voice, "urgent": s.urgent, "misses_a_mistake": s.says_yes_to_a_mistake,
            "gap_s": personas()[s.persona]["gap_s"], **({"nurse": "none"} if s.no_nurse else {}), **({"cuts_in": s.cuts_in, "cuts_in_at": s.cuts_in_at} if s.cuts_in else {})}


def patient_list(scenarios: list[Scenario]) -> list:
    """Synthetic patients: the listed callers, and one person who is easy to mix up with a caller."""
    from p18_phoneagent.patients import Patient
    rows = [(f"p-{s.id}", s.name, s.birth_date) for s in scenarios if s.listed] + [(f"p-{s.id}-other", s.lookalike, s.birth_date) for s in scenarios if s.lookalike]
    return [Patient(i, *name.split(), born) for i, name, born in rows]


class Script:
    """What this person says, one answer at a time. Has no audio and no clock."""

    def __init__(self, scenario: Scenario):
        from p18_phoneagent.callers import Caller
        self.s, self.persona = scenario, personas()[scenario.persona]
        self.p18 = Caller(as_p18_call(scenario), None)
        self.answered, self.used, self.corrected = Counter(), set(), False

    # [S6] The persona adds words around the truth. It never changes the truth.
    def reply(self, step: str, said: str) -> dict:
        """{text, step, own} for the transcript, and `keys` when the caller types."""
        if step in self.s.once and step not in self.used:
            self.used |= set(self.s.once)
            return {"text": self.s.once[step], "step": step, "own": self.s.own}
        if step.startswith("keys_") and (step == "keys_callback" or self.s.birth_date):
            born = self.s.birth_date or ""
            keys = self.s.number.replace("-", "") if step == "keys_callback" else born[5:7] + born[8:] + born[:4]
            return {"text": f"(types {keys})", "step": step, "own": False, "keys": keys}
        text = self.s.long_said if step == "duration" and (self.corrected or self.answered[step]) else self.p18.answer(step, said) or "I don't know, sorry."
        before = "" if step in JUST_CHECKS else self.persona["again"] if self.answered[step] else self.persona["before"] if step in THINKS_FIRST else ""
        self.answered[step] += 1
        return {"text": f"{before} {text}".strip(), "step": step, "own": False}

    def cut_in(self, step: str) -> dict | None:
        """The correction this caller blurts out, once."""
        if not self.s.cuts_in or step != self.s.cuts_in_at or self.corrected:
            return None
        self.corrected = True
        return {"text": self.s.cuts_in, "step": step, "own": False}
