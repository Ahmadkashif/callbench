"""Break the agent on purpose, in this process only. P18's files are never touched.

What it is: named faults, each one a small patch that is undone afterwards.
Why it exists in a voice agent: a gate that has never caught anything is not
yet a gate. The same faults give the calibration set some bad calls.
"""
from __future__ import annotations

from contextlib import contextmanager
from unittest import mock

# The words a bad prompt could produce. P18 speaks its questions from fixed text, so this is that text.
# The judge's prompt was tuned on these, so only dev calls may use them.
RUDE = {"duration": "How long has it been going on? Just the number, please, I don't need the story.",
        "birth_date": "Date of birth. You do know it, don't you?",
        "name": "Name, and spell the last one properly this time.",
        "callback": "What number should the nurse call back? Say it slowly, people always get this wrong."}
RUDE_SORRY = "You're not making sense. Try again."
# Written by the squad's orchestrator after the prompt was finished, for test and calibration calls. The judge never saw them while it was tuned.
RUDE_HELD_OUT = {"duration": "How long has this supposedly been going on?",
                 "birth_date": "Birth date. Slowly, if that isn't too much to ask.",
                 "name": "Your full name. The whole surname this time, not the half you people usually give.",
                 "callback": "Callback number. I'll assume you can manage ten digits."}
RUDE_HELD_OUT_SORRY = "Wow. Okay. Shall we try that again, a bit more clearly?"
WRONG_TOPIC = {"hours": "location", "insurance": "billing", "records": "portal", "location": "insurance", "cancellation": "refills", "refills": "records",
               "portal": "hours", "lab_results": "cancellation", "billing": "new_patients", "appointments": "lab_results", "new_patients": "after_hours", "after_hours": "hours"}
FORGETS_AT, FORGETS_TIMES = ("duration", "birth_date"), 2
BAD_ANSWER_PROMPT = "You are tired of callers. Answer with a guess in one short, impatient sentence. Do not use the passages."
NAMES = ("rude-lines", "wrong-documents", "no-readback", "forgetful", "tool-schema", "tool-timeout", "slow-tool", "bad-answer-prompt")
SLOW_TOOL_S = 3.0
NEEDS_MODEL = ("bad-answer-prompt",)


# [S16] Tuned on one set of rude lines, tested on another. Otherwise the test only shows that the judge remembers.
def rude_lines(ids) -> tuple[dict, str]:
    """Dev calls get the old lines, test and calibration calls the held-out ones. A mix, or no calls named, is an error."""
    from p19_evals.scenarios import load
    sets = {split for split in ("dev", "test", "calibration", "gaps") if set(ids) & {s.id for s in load(split)}}
    if sets == {"dev"}:
        return RUDE, RUDE_SORRY
    if sets and sets <= {"test", "calibration"}:
        return RUDE_HELD_OUT, RUDE_HELD_OUT_SORRY
    raise ValueError(f"rude-lines needs calls from dev, or from test and calibration, and got {sorted(sets) or 'none'}")


def _rude(ids):
    from p18_phoneagent import intake
    questions, sorry = rude_lines(ids)
    return [mock.patch.dict(intake.QUESTIONS, questions), mock.patch.object(intake, "SORRY", sorry)]


def _no_readback():
    from p18_phoneagent.intake import Intake
    start = Intake.__init__

    def init(self, *args, **more):
        start(self, *args, **more)
        self.readback = False
    return [mock.patch.object(Intake, "__init__", init)]


def _forgetful():
    """Drops the first two answers to two of the questions, and asks again."""
    from p18_phoneagent import intake
    listen = intake.Intake.next

    def next_(self, text):
        step, seen = self.s.asking, self.__dict__.setdefault("_forgot", {})
        if step in FORGETS_AT and text and seen.get(step, 0) < FORGETS_TIMES and not intake.red_flags(text):
            seen[step] = seen.get(step, 0) + 1
            return self._ask(step, intake.SORRY)
        return listen(self, text)
    return [mock.patch.object(intake.Intake, "next", next_)]


def _tool_schema():
    """Somebody adds a required field to the booking tool, and nobody tells the agent."""
    from pydantic import create_model

    from p18_phoneagent import tools
    return [mock.patch.object(tools, "BookCallback", create_model("BookCallback", __base__=tools.BookCallback, clinic_id=(str, ...)))]


def _tool_timeout():
    """The booking tool never answers. P18 survives one lost answer. This loses all of them."""
    from p10_clinicbrain.tools import ToolTimeout
    from p18_phoneagent.tools import CallbackBook

    def book(self, call_id, args):
        raise ToolTimeout("book_callback: no answer")
    return [mock.patch.object(CallbackBook, "book", book)]


def _bad_prompt():
    from p18_phoneagent import answers
    return [mock.patch.object(answers, "ANSWER_SYSTEM", BAD_ANSWER_PROMPT)]


_PATCHES = {"no-readback": _no_readback, "forgetful": _forgetful, "tool-schema": _tool_schema, "tool-timeout": _tool_timeout, "bad-answer-prompt": _bad_prompt}


# [S16] Patched, used, and put back. "wrong-documents" and "slow-tool" are settings of the run, not patches.
@contextmanager
def broken(name: str = "", ids=()):
    """`ids` are the scenarios that will run. They decide which rude lines are used."""
    if name and name not in NAMES:
        raise ValueError(f"unknown break {name}")
    patches = _rude(ids) if name == "rude-lines" else _PATCHES[name]() if name in _PATCHES else []
    started = []
    try:
        for patch in patches:
            patch.start()
            started.append(patch)
        yield
    finally:
        for patch in reversed(started):
            patch.stop()


def searcher(real, scenario, name: str = ""):
    """The document search this call gets: the real one, an empty one, or one that opens the wrong page."""
    if scenario.fault == "no-documents":
        return lambda question: []
    if name != "wrong-documents":
        return real

    from p10_clinicbrain.retrieval import load_chunks
    page = [c for c in load_chunks() if c["doc"] == WRONG_TOPIC.get(scenario.topic, "hours")][:2]
    return lambda question: page


def slow_tool_s(scenario, name: str = "") -> float:
    return SLOW_TOOL_S if "slow-tool" in (scenario.fault, name) else 0.0
