"""The longest quiet inside an answer, read from the recording. Added after the test.

What it is: it looks at the agent's side of a recording, between the first and
the last sound of each answer, and finds the longest stretch with no sound.
Why it exists in a voice agent: the frozen measure stops at the first sound.
An agent that says "one moment" and then thinks for nine seconds looks quick.
The caller hears nine seconds of nothing.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np

AGENT_SIDE = 1                  # the stereo channel the agent is on
STEP_S = 0.02
SILENT_PEAK = 0.01              # of full scale. The agent's side holds no room noise
QUESTION_LETTERS = 15           # enough to find the question in the script
LABEL = "ADDED AFTER THE TEST. The frozen response time stays the headline."


# [S9] Only quiet with sound on both sides counts. The end of an answer is the caller's turn.
def longest_inside(sound: np.ndarray, rate: int) -> float:
    """Seconds."""
    step = int(rate * STEP_S)
    peaks = np.abs(sound[:len(sound) // step * step]).reshape(-1, step).max(axis=1)
    loud = np.flatnonzero(peaks > SILENT_PEAK)
    return float(max(np.diff(loud) - 1, default=0) * STEP_S)


def answers(row: dict, path: Path) -> list[tuple[float, float, str]]:
    """(longest quiet in seconds, when the answer starts, the words) for every answer the caller replied to."""
    import soundfile
    sound, rate = soundfile.read(path)
    pairs = [(a, b) for a, b in zip(row["lines"], row["lines"][1:]) if a["who"] == "agent" and b["who"] == "caller"]
    return [(longest_inside(sound[int(a["at"] * rate):int(b["at"] * rate), AGENT_SIDE], rate), a["at"], a["text"]) for a, b in pairs]


def clock(row: dict, at: float) -> float:
    """A moment in a call as time of day. The start is saved in whole seconds, so this is good to about one."""
    return datetime.fromisoformat(row["started"]).timestamp() + at


def lookups(rows: list[dict]) -> list[tuple[str, float, float]]:
    """(call, from, to): from a caller's question about the practice to that caller's next line."""
    out = []
    for row in rows:
        lines, asked = row["lines"], row["question"].lower()[:QUESTION_LETTERS]
        for i, line in enumerate(lines):
            if asked and line["who"] == "caller" and asked in line["text"].lower():
                end = next((x["at"] for x in lines[i + 1:] if x["who"] == "caller"), row["seconds"])
                out.append((row["call"], clock(row, line["at"]), clock(row, end)))
    return out


def whose_lookup(row: dict, at: float, quiet: float, busy: list) -> str:
    """Was this call, or another line, answering a question about the practice at that moment?"""
    start, end = clock(row, at), clock(row, at) + quiet
    during = [call for call, a, b in busy if a - 1 < end and start < b]
    return "own" if row["call"] in during else "other line" if during else "none"


def report(rows: list[dict], folder: Path, over_s: float) -> str:
    busy = lookups(rows)
    found = [(quiet, r["call"], whose_lookup(r, at, quiet, busy), text) for r in rows if r.get("scored", True)
             for quiet, at, text in answers(r, folder / f"{r['call']}.wav")]
    found.sort(reverse=True)
    long = [f for f in found if f[0] > over_s]
    count = lambda some: ", ".join(f"{who} {sum(f[2] == who for f in some)}" for who in ("own", "other line", "none"))
    out = [LABEL, f"{len({f[1] for f in found})} calls, {len(found)} answers. With a quiet stretch over {over_s:g} s inside: {len(long)}, in {len({f[1] for f in long})} calls",
           f"  a lookup was running during them: {count(long)}", f"  the same for all answers:          {count(found)}"]
    return "\n".join(out + [f"  {call:<18}{quiet:5.1f} s   {who:<12}{text[:60]}" for quiet, call, who, text in long or found[:1]])
