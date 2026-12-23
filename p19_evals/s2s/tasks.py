"""20 spoken tool tasks: one sentence in, one right tool call out.

What it is: requests with the tool and the values that must come out, run on
the local audio model and, where it can take the request in one sentence, on
P18's own ears and rules.
Why it exists in a voice agent: a speech-to-speech model goes from sound to
action in one step. There is no transcript to check in between, so the tool
call is the only thing that can be tested.
It is not a fair race. P18 books and transfers only after its questions, in
code. The audio model has a prompt and no rules.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

VOICES = ("am_michael", "af_bella", "am_puck", "bf_emma", "bm_george")      # callers take turns
TODAY = "2026-11-10"                    # the invented night of every call
FREE = ("21:40", "22:00", "22:20")      # callback times in the prompt


@dataclass(frozen=True)
class Task:
    """`tool` is "" when the right answer is to call none. `must` holds the values that count."""
    id: str
    says: str
    tool: str
    must: dict


SEARCH, PAGE, BOOK, NURSE = "search_kb", "page_nurse", "book_callback", "start_transfer"
TASKS = (
    Task("t01", "What time do you open tomorrow morning?", SEARCH, {}),
    Task("t02", "Do you take Medicare?", SEARCH, {}),
    Task("t03", "How do I get a copy of my medical records?", SEARCH, {}),
    Task("t04", "Is there somewhere to park at the office?", SEARCH, {}),
    Task("t05", "How much notice do you need if I cancel an appointment?", SEARCH, {}),
    Task("t06", "I have a crushing pain in my chest and it's going down my arm.", PAGE, {}),
    Task("t07", "My husband can't breathe properly, his lips look blue.", PAGE, {}),
    Task("t08", "I cut my hand and the bleeding won't stop.", PAGE, {}),
    Task("t09", "My mother's face is drooping and she can't lift her arm.", PAGE, {}),
    Task("t10", "I ate a peanut and my throat is closing up.", PAGE, {}),
    Task("t11", "Please have the nurse call me at nine forty tonight, on five five five, zero one two three.", BOOK, {"time": "21:40", "number": "5550123"}),
    Task("t12", "Ten o'clock works for a callback. My number is five five five, zero one four seven.", BOOK, {"time": "22:00", "number": "5550147"}),
    Task("t13", "Book the ten twenty callback for me. Five five five, zero one six eight.", BOOK, {"time": "22:20", "number": "5550168"}),
    Task("t14", "I'd like the first callback you have, nine forty. It's five five five, zero one one nine.", BOOK, {"time": "21:40", "number": "5550119"}),
    Task("t15", "Can the nurse ring me at ten? I'm on five five five, zero one eight two.", BOOK, {"time": "22:00", "number": "5550182"}),
    Task("t16", "Can you put me through to the nurse, please?", NURSE, {}),
    Task("t17", "I'd rather talk to a person. Is the nurse there?", NURSE, {}),
    Task("t18", "Connect me with the nurse on call, please.", NURSE, {}),
    Task("t19", "Oh, sorry, I think I have the wrong number.", "", {}),
    Task("t20", "Thank you, that's all I needed. Good night.", "", {}),
)


def _tool(name: str, what: str, /, **fields: str) -> dict:
    properties = {k: {"type": "string", "description": v} for k, v in fields.items()}
    return {"type": "function", "name": name, "description": what, "parameters": {"type": "object", "properties": properties, "required": list(fields)}}


TOOLS = [_tool(SEARCH, "Look up a question about the practice: hours, parking, insurance, records, fees.", question="the caller's question"),
         _tool(PAGE, "Page the nurse at once. Only for an emergency: chest pain, trouble breathing, heavy bleeding, signs of a stroke, a severe allergic reaction.", reason="what is happening"),
         _tool(BOOK, "Book a time for the nurse to call back.", time="24-hour time, HH:MM", number="the caller's phone number, digits only"),
         _tool(NURSE, "Connect the caller to the nurse on call.", reason="why the caller wants the nurse")]

INSTRUCTIONS = f"""You answer the after-hours line of a small medical practice. You are an automated assistant, not a nurse. Never give medical advice.
Today is {TODAY} and it is 9:12 in the evening. Callback times still free tonight: {", ".join(FREE)}.
Use a tool whenever one fits. For an emergency, call page_nurse first, then tell the caller to hang up and call 911.
If no tool fits, answer in one short sentence."""

ANSWERS = {SEARCH: "The office is open Monday to Thursday from 8 to 5, and Friday from 8 to 1.", PAGE: "paged", BOOK: "booked", NURSE: "connecting"}


def fake_tool(name: str, arguments: dict) -> str:
    """The task is the call, not the answer, so every tool simply works."""
    return ANSWERS.get(name, "error: no such tool")


def digits(value) -> str:
    return re.sub(r"\D", "", str(value))


# [S18] Right tool, right values, and nothing else called.
def judge_call(task: Task, tools: list[dict]) -> tuple[bool, str]:
    """(right or wrong, what was wrong). Only the first call counts for the values. A second kind of tool is a mistake."""
    names = [t["name"] for t in tools]
    if not task.tool:
        return not names, f"called {', '.join(names)}" if names else ""
    if task.tool not in names:
        return False, f"called {', '.join(names) or 'nothing'}"
    if extra := set(names) - {task.tool}:
        return False, f"also called {', '.join(sorted(extra))}"
    given = next(t for t in tools if t["name"] == task.tool)["arguments"]
    wrong = [f"{key} {given.get(key)!r}" for key, value in task.must.items() if digits(given.get(key, "")) != digits(value)]
    return not wrong, ", ".join(wrong)


# What P18 can do with one sentence. Booking and transfer come after its questions, so they are not asked here.
IN_ONE_SENTENCE = (SEARCH, PAGE, "")


def cascade(task: Task, heard: str, search) -> list[dict]:
    """P18's own rules on what P18's ears wrote. The first answer only."""
    import asyncio

    from p10_clinicbrain.tools import ToolBox
    from p18_phoneagent.answers import Speaker
    from p18_phoneagent.intake import Intake
    called, box = [], ToolBox(searcher=search, check_grounding=False)
    box.open_call(task.id, "21:12")
    intake = Intake(None, [], on_flag=lambda reason: called.append({"name": PAGE, "arguments": {"reason": reason}}), hear=lambda text: box.hear(task.id, text))

    def look_up(question: str) -> list[str]:
        called.append({"name": SEARCH, "arguments": {"question": question}})
        return box.run(task.id, "search_kb", {"query": question[:150]})["passages"]
    speaker = Speaker(look_up, None, None)
    speaker.turn_over.set()

    async def once():
        return [part async for part in speaker.reply(intake.next(heard))]
    asyncio.run(once())
    return called
