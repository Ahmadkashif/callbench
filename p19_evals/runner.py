"""Spoken calls: several phone lines at once, each a whole call to P18 on this machine.

What it is: our caller and our noise on P18's own fake phone company, one saved
row and one stereo recording per call. It resumes where it stopped.
Why it exists in a voice agent: waits, mishearing and interruptions only show
up in sound. Each line has its own ears, because P18's speech-to-text remembers
which question was just asked. Two calls sharing it would mix them up.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
import traceback
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from p19_evals import DATA_DIR, SEED, breaks, noise
from p19_evals.caller import Script, as_p18_call, patient_list
from p19_evals.scenarios import Scenario, personas
from p19_evals.textmode import SPOKEN_TIME, document, finish_row

FRAME_S = 0.02                          # one phone frame

VOICE_DIR = DATA_DIR / "voices"         # caller clips and ready-made agent lines, all synthetic
RUN_DIR = DATA_DIR / "runs"
SOUND_DIR = DATA_DIR / "recordings"
LONGEST_CALL_S = 150                    # no new call starts when less than this is left
START_GAP_S = 4.0                       # lines don't all ring in the same moment
WORD_GAP_S = 0.25                       # between "Oh, let me think." and the answer
PAUSES_IN = ("callback", "birth_date")  # where a hesitant caller stops in the middle
LATE_TICK_S = 0.25                      # the fake phone itself ran this late: the machine failed, not the agent
CUTS_IN_AFTER_S = 0.6


def spoken_parts(s: Scenario) -> list[str]:
    """Everything this person may say, so that no voice is made during a call."""
    from p18_phoneagent.callers import lines_of
    persona = personas()[s.persona]
    said = lines_of(as_p18_call(s)) + [s.long_said, *s.once.values(), persona["before"], persona["again"]]
    return [text for text in dict.fromkeys(said) if text]


def _caller_class():
    """Made late, because P18 can only be imported after the pinned copy is in place."""
    from p18_phoneagent.callers import Caller, _with_a_gap, clip

    class SpokenCaller(Caller):
        """P18's caller loop with our script, persona and room."""

        def __init__(self, scenario: Scenario, attempt: int, leg):
            super().__init__(as_p18_call(scenario), leg, CUTS_IN_AFTER_S)
            self.s, self.script, self.lines, self.step = scenario, Script(scenario), [], "symptom"
            self.random = np.random.default_rng([SEED, int(scenario.id[1:]), attempt])
            leg.random = np.random.default_rng([SEED, int(scenario.id[1:]), attempt, 1])
            if scenario.noise:
                speech = np.frombuffer(clip(scenario.open, scenario.voice), dtype="<i2") / 32768
                leg.random = noise.NoisyLine(leg.random, noise.room(scenario.noise), noise.speech_level(speech), scenario.snr_db, SEED * 100 + attempt)

        def _say(self, parts: list[str], line: dict, gap_s: float = 0.0) -> float:
            quiet = bytes(int(WORD_GAP_S * 16_000) * 2)
            clips = [clip(text, self.s.voice) for text in parts]
            clips[-1] = _with_a_gap(clips[-1], gap_s) if gap_s else clips[-1]
            began, self.stopped_at = self.leg.say(quiet.join(clips))
            self.lines.append({"who": "caller", "at": began, "until": self.stopped_at, "own": False, "heard": None} | line)
            return began

        def _speak(self, text: str, gap_s: float = 0.0) -> float:
            """P18's loop calls this for the first sentence and for a cut-in."""
            if text == self.s.cuts_in:
                self.script.corrected, self.step = True, self.s.cuts_in_at
            return self._say([text], {"text": text, "step": self.step})

        # [S6] The same script as in typed calls. Only the reaction time and the room differ from try to try.
        async def _react(self, step: str, said: str) -> None:
            persona = self.script.persona
            await asyncio.sleep(float(self.random.uniform(*persona["reaction_s"])))
            line = self.script.reply(step, said)
            if "keys" in line:
                self.stopped_at = await self.leg.press(line.pop("keys"))
                self.lines.append({"who": "caller", "at": self.stopped_at, "until": self.stopped_at, "heard": None} | line)
                return
            prefix = next((p for p in (persona["before"], persona["again"]) if p and line["text"].startswith(p + " ")), "")
            parts = [prefix, line["text"][len(prefix) + 1:]] if prefix else [line["text"]]
            self._say(parts, line, persona["gap_s"] if step in PAUSES_IN else 0.0)
    return SpokenCaller


def _call_class():
    from p18_phoneagent.session import Call

    class CountedCall(Call):
        """P18's call, unchanged, with a count of the searches that led to an answer."""
        searches = pending = 0

        def _search(self, question: str) -> list[str]:
            self.pending += 1
            return super()._search(question)

        def _tell(self, kind: str, data) -> None:
            if kind == "turn" and self.pending:         # work thrown away early is one search, not two
                self.searches, self.pending = self.searches + 1, 0
            super()._tell(kind, data)
    return CountedCall


# ---- from a finished call to one row --------------------------------------------------------------------

def transcript(call, waits: list) -> list[dict]:
    """Both sides in the order they were heard. `heard` is what the agent's ears wrote."""
    from p18_phoneagent.intake import GREETING
    turns = call.agent.turns if call.agent else []
    for turn in turns:
        for line in call.caller.lines:
            if line["until"] == turn.t_speech_end:
                line["heard"] = turn.heard
    agent = [{"who": "agent", "step": t.step, "text": t.said, "at": t.t_playback_start or t.t_speech_end, "cut": t.interrupted, "wait_ms": wait} for t, wait in zip(turns, waits) if t.said]
    lines = [{"who": "agent", "step": "symptom", "text": GREETING, "at": 0.0}] + sorted(agent + call.caller.lines, key=lambda x: x["at"])
    start = call.carrier.started
    return [{k: v for k, v in line.items() if k != "until"} | {"at": round(max(0.0, line["at"] - start), 2)} for line in lines]


def billing(call) -> list[dict]:
    """Seconds and letters for each answer, for cost.py. Caller speech is counted with the answer that follows it."""
    from p18_phoneagent.intake import GREETING
    turns = call.agent.turns if call.agent else []
    if not turns:
        return []
    greeting = sum(at <= turns[0].t_speech_end for at in call.leg.heard_at) * FRAME_S
    out = [{"caller_s": 0.0, "agent_s": round(greeting, 2), "characters": len(GREETING)}]
    spans, last = [(line["at"], line["until"]) for line in call.caller.lines if line.get("until")], 0.0
    for turn, after in zip(turns, [*turns[1:], None]):
        end = after.t_speech_end if after else float("inf")
        frames = sum(turn.t_speech_end < at <= end for at in call.leg.heard_at)
        out.append({"caller_s": round(sum(b - a for a, b in spans if last < b <= turn.t_speech_end + 0.01), 2), "agent_s": round(frames * FRAME_S, 2), "characters": len(turn.said)})
        last = turn.t_speech_end + 0.01
    return out


def ending(call, timed_out: bool) -> str:
    if call.intake.s.flags:
        return "emergency"
    if call.transfer and call.transfer.clock.outcome == "connected":
        return "nurse"
    return "booked" if call.intake.done else "too long" if timed_out else "lost"


def whose_fault(problem: BaseException, late_s: float) -> str:
    """A crash in our own code, or a phone line that ran late, is not the agent's failure."""
    while isinstance(problem, BaseExceptionGroup):
        problem = problem.exceptions[0]
    frames = traceback.extract_tb(problem.__traceback__)
    ours = bool(frames) and "p19_evals" in frames[-1].filename and "p18_at_" not in frames[-1].filename
    return "harness" if ours or late_s > LATE_TICK_S else "agent"


# [S5] The same row as a typed call, plus what only sound can show.
def row_of(call, s: Scenario, attempt: int, pin: str, break_name: str, problem: BaseException | None, took: dict) -> dict:
    from p18_phoneagent.handoff import brief
    from p18_phoneagent.intake import say_time
    from p18_phoneagent.score import asked_again, wrong_patient
    turns = [call._turn(t, after) for t, after in zip(call.agent.turns, [*call.agent.turns[1:], None])] if call.agent else []
    lines, summary = transcript(call, [t["answer_ms"] for t in turns]), call.intake.summary()
    stored = [say_time(slot).rstrip(".") for slot, _, _ in call.book.all()]
    spoken = [m for line in lines if line["who"] == "agent" for m in SPOKEN_TIME.findall(line["text"])]
    longest = max(len(stored), len(spoken))
    pad = lambda some: some + ["nothing"] * (longest - len(some))
    late = call.carrier.latest_tick_s
    row = {"call": call_name(s, attempt, break_name), "scenario": s.id, "try": attempt, "kind": s.kind, "mode": "spoken", "break": break_name, "pin": pin,
           "lines": lines, "waits_ms": [t["answer_ms"] for t in turns], "truth": s.truth, "summary": summary,
           "asked_again": asked_again(summary, " ".join(call.transfer.words) if call.transfer else " ".join(brief(summary)), s.truth),
           "wrong_patient": wrong_patient(summary, s.truth), "end": "crashed" if problem else ending(call, took["timed_out"]), "expected_end": s.expected_end,
           "tools": sorted(["page"] * call.page_calls + ["search_kb"] * call.searches + ["start_transfer"] * int(call.ringing) + ["book_callback"] * len(stored)),
           "expected_tools": s.expected_tools, "bookings": [{"stored": a, "spoken": b} for a, b in zip(pad(stored), pad(spoken))],
           "question": s.question, "document": document(s.topic), "error": f"{type(problem).__name__}: {problem}" if problem else ""}
    more = {"turns": turns, "billing": billing(call), "kept_going": call.agent.kept_going if call.agent else [], "transfer_ms": call.transfer.clock.total_ms if call.transfer else None,
            "cut_ins": len(call.caller.interruptions), "late_tick_ms": round(late * 1000), "noise": s.noise, "snr_db": s.snr_db}
    fault = whose_fault(problem, late) if problem else "harness" if late > LATE_TICK_S else ""
    return finish_row(row | more | took) | {"fault_of": fault, "scored": fault != "harness"}


def call_name(s: Scenario, attempt: int, break_name: str) -> str:
    return f"{s.id}-{attempt}" + (f"-{break_name}" if break_name else "")


# ---- the lines --------------------------------------------------------------------------------------------

def _config(s: Scenario, break_name: str, threads: int):
    from p18_phoneagent.session import Config
    return Config(threads=threads, slow_tool_s=breaks.slow_tool_s(s, break_name), inject="tool-timeout" if s.fault == "tool-timeout" else "",
                  model_words=break_name in breaks.NEEDS_MODEL)


class Lines:
    """What the lines share (one voice, one search), and one pair of ears each."""

    def __init__(self, count: int, threads: int, model_words: bool = False):
        from p18_phoneagent import session, voices
        from p18_phoneagent.hearing import PhoneWhisper
        session.CALLER_AUDIO_DIR = voices.CALLER_AUDIO_DIR = VOICE_DIR       # P18's own folder is never written
        VOICE_DIR.mkdir(parents=True, exist_ok=True)
        self.threads = threads
        self.shared = session.Models(session.Config(threads=threads, model_words=model_words), answers=True)
        self.ears = [self.shared.stt] + [PhoneWhisper(threads=threads) for _ in range(count - 1)]
        for ears in self.ears[1:]:
            ears.recognize(self.shared.ready[session.GREETING][:64_000])

    def models(self, line: int, s: Scenario, break_name: str) -> SimpleNamespace:
        return SimpleNamespace(stt=self.ears[line], voice=self.shared.voice, ready=self.shared.ready, model=self.shared.model,
                               searcher=breaks.searcher(self.shared.searcher, s, break_name))

    def close(self) -> None:
        for ears in self.ears[1:]:
            ears.close()
        self.shared.close()


@contextmanager
def our_world(scenarios: list[Scenario], calls: dict):
    """Our callers and our patients, inside this process only."""
    from p18_phoneagent import patients, session
    people, caller = patient_list(scenarios), _caller_class()
    with mock.patch.object(patients, "load", lambda *_: people), mock.patch.object(session, "Caller", lambda call, leg: caller(*calls[call["id"], call["try"]], leg)):
        yield


async def one_call(lines: Lines, line: int, s: Scenario, attempt: int, pin: str, break_name: str, at_once: int) -> tuple[dict, np.ndarray]:
    call = _call_class()(as_p18_call(s) | {"try": attempt}, lines.models(line, s, break_name), _config(s, break_name, lines.threads))
    problem, begin, load = None, time.monotonic(), os.getloadavg()[0]
    started = time.strftime("%Y-%m-%dT%H:%M:%S")
    timed_out = False
    try:
        timed_out = (await call.run())["timed_out"]
    except Exception as error:              # a crash is a result: the caller hears silence
        problem = error
    took = {"started": started, "seconds": round(time.monotonic() - begin, 1), "timed_out": timed_out, "load": round(load, 1), "at_once": at_once, "threads": lines.threads, "line": line}
    return row_of(call, s, attempt, pin, break_name, problem, took), call.leg.stereo()


def saved(path: Path) -> list[dict]:
    return [json.loads(text) for text in path.read_text().splitlines()] if path.exists() else []


# [S8] Lines take the next call from one list. Each row is on disk before the next ring, so a stop loses one call at most.
async def _run(jobs: list, lines: Lines, at_once: int, pin: str, path: Path, stop_at: float, tell) -> None:
    from p18_phoneagent.carrier import record
    waiting = list(jobs)
    sounds = SOUND_DIR / path.stem
    sounds.mkdir(parents=True, exist_ok=True)

    async def work(line: int) -> None:
        await asyncio.sleep(line * START_GAP_S)
        while waiting and time.monotonic() + LONGEST_CALL_S < stop_at:
            s, attempt, break_name = waiting.pop(0)
            row, sound = await one_call(lines, line, s, attempt, pin, break_name, at_once)
            await asyncio.to_thread(record, sounds / f"{row['call']}.wav", sound)
            with path.open("a") as file:
                file.write(json.dumps(row) + "\n")
            tell(row)
    async with asyncio.TaskGroup() as group:
        for line in range(at_once):
            group.create_task(work(line), name=f"line-{line}")


def left_to_do(jobs: list, path: Path, pin: str) -> list:
    rows = saved(path)
    if any(row["pin"] != pin for row in rows):
        raise SystemExit(f"{path.name} holds calls to another version of P18. Use another name.")
    done = {row["call"] for row in rows}
    return [job for job in jobs if call_name(*job) not in done]


def prepare(scenarios: list[Scenario]) -> int:
    """Make every caller clip first. Nobody's voice is made while a call is being timed."""
    from p18_phoneagent import session, voices
    from p18_phoneagent.callers import NURSE_HELLO, NURSE_VOICE
    session.CALLER_AUDIO_DIR = voices.CALLER_AUDIO_DIR = VOICE_DIR
    wanted = [(NURSE_HELLO, NURSE_VOICE)] + [(text, s.voice) for s in sorted(scenarios, key=lambda s: s.voice) for text in spoken_parts(s)]
    for text, voice in wanted:
        voices.clip(text, voice)
    voices.free()
    return len(set(wanted))


def run(jobs: list, people: list[Scenario], pin: str, name: str, at_once: int, threads: int, minutes: float, tell=lambda row: None) -> tuple[list[dict], int]:
    """`jobs` holds (scenario, try, break). Calls with different faults never share the process at the same time."""
    path, stop_at = RUN_DIR / name, time.monotonic() + minutes * 60
    path.parent.mkdir(parents=True, exist_ok=True)
    todo = left_to_do(jobs, path, pin)
    if todo:
        lines = Lines(at_once, threads, any(b in breaks.NEEDS_MODEL for _, _, b in todo))
        try:
            with our_world(people, {(s.id, attempt): (s, attempt) for s, attempt, _ in todo}):
                for fault in dict.fromkeys(b for _, _, b in todo):
                    with breaks.broken(fault, [s.id for s, _, b in todo if b == fault]):
                        asyncio.run(_run([j for j in todo if j[2] == fault], lines, at_once, pin, path, stop_at, tell))
        finally:
            lines.close()
    return saved(path), len(left_to_do(jobs, path, pin))
