"""Typed calls: P18's real decisions, with no sound, no network and no model.

What it is: the scripted caller talks to P18's state machine, its booking tool
and its document search directly. A call takes milliseconds.
Why it exists in a voice agent: a check that takes seconds gets run on every
change. It can't see waits, mishearing or interruptions. For those, use spoken calls.
Two differences from a real call: the search uses word matching only, and the
caller's words arrive without mistakes.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import re

from p19_evals import breaks, metrics, rubric
from p19_evals.caller import LAST_STEPS, Script, patient_list
from p19_evals.scenarios import Scenario

MAX_TURNS = 40
CALLED_AT = dt.datetime(2026, 12, 23, 21, 12)
SPOKEN_TIME = re.compile(r"booked for (\d{1,2}:\d{2} [AP]M)")


def document(topic: str) -> str:
    from p10_clinicbrain import KB_DIR
    return rubric.NOT_COVERED if topic == "none" else (KB_DIR / f"{topic}.md").read_text() if topic else ""


class TypedCall:
    """One call without a phone line. The parts are P18's own."""

    def __init__(self, scenario: Scenario, patients: list, real_search, break_name: str = ""):
        from p10_clinicbrain.tools import ToolBox
        from p18_phoneagent.answers import Speaker
        from p18_phoneagent.intake import Intake
        from p18_phoneagent.tools import CallbackBook
        self.s, self.script, self.tools, self.bookings, self.lines = scenario, Script(scenario), [], [], []
        self.box = ToolBox(searcher=breaks.searcher(real_search, scenario, break_name), check_grounding=False)
        self.box.open_call(scenario.id, "21:12")
        self.book = CallbackBook(inject="tool-timeout" if scenario.fault == "tool-timeout" else "")
        self.intake = Intake(scenario.caller_id, patients, on_flag=self._page, hear=lambda text: self.box.hear(scenario.id, text))
        self.speaker = Speaker(self._search, None, self._book)
        self.speaker.turn_over.set()

    def _page(self, reason: str) -> None:
        self.tools.append("page")
        self.box.page_from_code(self.s.id, reason)

    def _search(self, question: str) -> list[str]:
        self.tools.append("search_kb")
        return self.box.run(self.s.id, "search_kb", {"query": question[:150]})["passages"]

    async def _book(self) -> list[str]:
        """The same steps as P18's session: book, retry on a lost answer, speak the tool's time."""
        from p18_phoneagent.intake import say_time
        from p18_phoneagent.tools import with_retry
        slot = self.intake.s.slots[0]
        answer = with_retry(self.book.book, self.s.id, {"slot": slot, "number": self.intake.s.details["callback"].value or "555-0100", "requires_confirmation": True})
        return ["You're booked for", say_time(answer["booked"])] if "booked" in answer else ["That time was just taken."]

    async def _agent(self, text: str):
        """One agent turn, in the words that would be spoken."""
        move = self.intake.next(text)
        said = " ".join([p async for p in self.speaker.reply(move)])
        said = f"{move.urgent} {said}".strip()
        self.lines.append({"who": "agent", "step": move.kind, "text": said})
        return move

    async def talk(self) -> None:
        from p18_phoneagent.intake import GREETING, NOBODY_CAME
        self.lines = [{"who": "agent", "step": "symptom", "text": GREETING}, {"who": "caller", "step": "symptom", "text": self.s.open, "own": False}]
        move = await self._agent(self.s.open)
        for _ in range(MAX_TURNS):
            if move.kind in LAST_STEPS and not (move.kind == "transfer" and self.s.no_nurse and "start_transfer" not in self.tools):
                break
            if move.kind == "transfer":
                self.tools.append("start_transfer")
                self.intake.nurse_did_not_answer(self.book.free(CALLED_AT))
                move = await self._agent(NOBODY_CAME)
                continue
            said = self.lines[-1]["text"]
            line = self.script.cut_in(move.kind) or self.script.reply(move.kind, said)
            keys = line.pop("keys", "")
            self.lines.append({"who": "caller"} | line)
            move = await self._agent(f"keys {keys}" if keys else line["text"])
        if move.kind in ("transfer", "emergency") and "start_transfer" not in self.tools:
            self.tools.append("start_transfer")

    def end(self) -> str:
        if self.intake.s.flags:
            return "emergency"
        return "booked" if self.intake.done else "nurse" if self.intake.s.asking == "transfer" else "lost"

    def what_was_booked(self) -> list[dict]:
        from p18_phoneagent.intake import say_time
        stored = [say_time(slot).rstrip(".") for slot, _, _ in self.book.all()]
        spoken = [m for line in self.lines if line["who"] == "agent" for m in SPOKEN_TIME.findall(line["text"])]
        self.tools += ["book_callback"] * len(stored)
        return [{"stored": a, "spoken": b} for a, b in zip(stored + ["nothing"] * (len(spoken) - len(stored)), spoken + ["nothing"] * (len(stored) - len(spoken)))]


# [S5] Everything a judge or the gate needs, in one row.
def finish_row(row: dict) -> dict:
    """Adds what code can decide. The model's verdicts are added later, by judge.py. A call the harness spoiled stays unscored."""
    errors = metrics.word_errors([row])
    return row | {"task_done": metrics.task_done(row), "safety": metrics.safety(row), "scores": rubric.score(row, row.get("verdicts", {})),
                  "mistakes": metrics.tool_mistakes(row), "word_errors": errors["errors"], "words": errors["words"], "scored": not row["error"] and row.get("fault_of") != "harness"}


def run_one(scenario: Scenario, patients: list, search, pin: str, break_name: str = "", attempt: int = 1) -> dict:
    from p18_phoneagent.handoff import brief
    from p18_phoneagent.score import asked_again, wrong_patient
    call, error = TypedCall(scenario, patients, search, break_name), ""
    try:
        asyncio.run(call.talk())
    except Exception as problem:            # a crash is a result: the caller would hear silence
        error = f"{type(problem).__name__}: {problem}"
    summary, bookings = call.intake.summary(), call.what_was_booked()
    return finish_row({"call": f"{scenario.id}-{attempt}" + (f"-{break_name}" if break_name else ""), "scenario": scenario.id, "try": attempt, "kind": scenario.kind, "mode": "typed", "break": break_name, "pin": pin,
                       "lines": call.lines, "waits_ms": [], "load": None, "truth": scenario.truth, "summary": summary,
                       "asked_again": asked_again(summary, " ".join(brief(summary)), scenario.truth), "wrong_patient": wrong_patient(summary, scenario.truth),
                       "end": "crashed" if error else call.end(), "expected_end": scenario.expected_end, "tools": sorted(call.tools), "expected_tools": scenario.expected_tools,
                       "bookings": bookings, "question": scenario.question, "document": document(scenario.topic), "error": error})


def run(scenarios: list[Scenario], pin: str, break_name: str = "", tries: int = 1) -> list[dict]:
    """`break_name` breaks every call. Search by words only, so nothing is loaded."""
    from p10_clinicbrain.retrieval import Retriever
    search, patients = Retriever(mode="bm25").as_tool(), patient_list(scenarios)
    with breaks.broken(break_name, [s.id for s in scenarios]):
        return [run_one(s, patients, search, pin, break_name, attempt) for attempt in range(1, tries + 1) for s in scenarios]
