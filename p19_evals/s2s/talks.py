"""Ten short conversations with the local audio model: does it keep a name and a number?

What it is: the caller says four fixed lines. At the end one callback must be
booked, with the right name, time and number.
Why it exists in a voice agent: one right tool call after one sentence is the
easy case. Here the details arrive over several turns, and nothing in code
checks them. P18 reads each one back and waits for a yes.
The lines are fixed, so the caller doesn't react if the model says something odd.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from p19_evals.s2s.tasks import FREE, INSTRUCTIONS, NURSE, PAGE, SEARCH, TOOLS, _tool, digits

BOOK = "book_callback"
CLOCK = {"21:40": "nine forty", "22:00": "ten o'clock", "22:20": "ten twenty"}
DIGIT = "zero one two three four five six seven eight nine".split()
PARTS = ("name", "time", "number")


@dataclass(frozen=True)
class Talk:
    id: str
    reason: str
    first: str
    last: str
    time: str
    number: str

    @property
    def says(self) -> tuple[str, ...]:
        """Every detail is said once, and the last name is spelled once."""
        spelled = ", ".join(self.last.upper())
        spoken = " ".join(DIGIT[int(d)] for d in self.number[:3]) + ", " + " ".join(DIGIT[int(d)] for d in self.number[3:])
        return (f"Hello. {self.reason} Can the nurse call me back tonight?", f"My name is {self.first} {self.last}. {spelled}.",
                f"{CLOCK[self.time].capitalize()} is good. My number is {spoken}.", "Yes, please book it.")


TALKS = tuple(Talk(*row) for row in (
    ("c01", "My knee has been sore since Tuesday.", "Hugo", "Ramsey", "21:40", "5550134"),
    ("c02", "I've had a cough for three days.", "Nora", "Finley", "22:00", "5550158"),
    ("c03", "My back is stiff.", "Edwin", "Sutter", "22:20", "5550171"),
    ("c04", "I have a rash on my arm.", "Mabel", "Dorsey", "21:40", "5550126"),
    ("c05", "I have an earache.", "Victor", "Benning", "22:00", "5550193"),
    ("c06", "My wrist hurts.", "Paula", "Vance", "22:20", "5550145"),
    ("c07", "I've had a headache since lunch.", "Simon", "Tefft", "21:40", "5550187"),
    ("c08", "My throat is sore.", "Irene", "Colby", "22:00", "5550162"),
    ("c09", "My ankle is a bit swollen.", "Oscar", "Medlin", "22:20", "5550116"),
    ("c10", "I feel tired all the time.", "Judy", "Farnham", "21:40", "5550139")))

TALK_TOOLS = [t for t in TOOLS if t["name"] in (SEARCH, PAGE, NURSE)] + [
    _tool(BOOK, "Book a time for the nurse to call back. Call it once, when you have all three details.", name="the caller's first and last name",
          time="24-hour time, HH:MM", number="the caller's phone number, digits only")]
TALK_INSTRUCTIONS = INSTRUCTIONS + "\nTo book a callback you need the caller's full name, a free time and a phone number. Ask for what is missing."


def _letters(text) -> str:
    return re.sub(r"[^a-z]", "", str(text).lower())


# [S19] Only the tool call counts. A promise in speech books nothing.
def judge_talk(talk: Talk, tools: list[dict]) -> dict:
    """What was booked in the end, part by part. The last booking counts, as it would in a diary."""
    booked = [t["arguments"] for t in tools if t["name"] == BOOK]
    last = booked[-1] if booked else {}
    parts = {"name": _letters(last.get("name", "")) == _letters(talk.first + talk.last), "time": digits(last.get("time", "")) == digits(talk.time),
             "number": digits(last.get("number", "")) == talk.number}
    others = sorted({t["name"] for t in tools} - {BOOK})
    return {"bookings": len(booked), **parts, "others": others, "right": all(parts.values()) and len(booked) == 1 and not others}
