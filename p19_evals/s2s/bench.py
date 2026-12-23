"""Runs the local audio model: does it work here, and does it call the right tool?

What it is: a probe (memory, time to first sound, speed), the 20 tool tasks and
10 short conversations. Each row is saved as soon as it is there.
Why it exists in a voice agent: a model page says "real time" for its own
machine. This measures it on this one, a CPU shared with other projects.
Callers are synthetic voices, sent as clean 16 kHz audio with no phone line.
That is kinder than P18's 8 kHz calls.
"""
from __future__ import annotations

import asyncio
import json
import time
import urllib.request

import numpy as np

from p19_evals import DATA_DIR, OUTPUT_DIR
from p19_evals.s2s import local_audio, talks, tasks
from p19_evals.s2s.events import BYTES_PER_SAMPLE
from p19_evals.stats import percentile, wilson

SOUND_DIR = DATA_DIR / "recordings" / "s2s"
PROBE_TASKS = ("t01", "t11", "t20")
MOST_FOR_ONE_S = {"t": 60, "c": 150}      # estimates. Nothing starts that could end after the time is up


def clips(which) -> dict[str, list[bytes]]:
    """{id: 16 kHz speech, one clip for each line}. Made before the server starts, so two models are never in memory together."""
    from p18_phoneagent import session, voices

    from p19_evals.runner import VOICE_DIR
    session.CALLER_AUDIO_DIR = voices.CALLER_AUDIO_DIR = VOICE_DIR
    lines = {t.id: (tasks.VOICES[i % len(tasks.VOICES)], [t.says]) for i, t in enumerate(tasks.TASKS)}
    lines |= {t.id: (tasks.VOICES[i % len(tasks.VOICES)], t.says) for i, t in enumerate(talks.TALKS)}
    out = {name: [voices.clip(text, voice) for text in says] for name, (voice, says) in lines.items() if name in which}
    voices.free()
    return out


def save_sound(name: str, pcm: bytes, rate_hz: int) -> None:
    import soundfile
    SOUND_DIR.mkdir(parents=True, exist_ok=True)
    soundfile.write(SOUND_DIR / f"{name}.wav", np.frombuffer(bytes(pcm), dtype="<i2"), rate_hz)


# [S17] A fresh conversation for each row, so that one mistake doesn't lead to the next.
async def converse(url: str, name: str, speech: list[bytes], instructions: str, tools: list[dict]) -> dict:
    """The caller's lines one after the other. An error ends the conversation and is kept."""
    from websockets.asyncio.client import connect
    turns, error = [], ""
    async with connect(url, max_size=None) as ws:
        client = local_audio.LocalRealtime(ws, tasks.fake_tool)
        await client.start(instructions, tools)
        for n, pcm in enumerate(speech, 1):
            began, out = time.monotonic(), local_audio.Turn()
            try:
                out = await client.turn(pcm)
            except (RuntimeError, TimeoutError) as problem:
                error = f"{type(problem).__name__}: {problem}"
            caller_s, answer_s = len(pcm) / BYTES_PER_SAMPLE / 16_000, len(out.pcm) / BYTES_PER_SAMPLE / client.out_hz
            save_sound(f"{name}-{n}", out.pcm, client.out_hz)
            turns.append({"text": out.text.strip(), "called": out.tools, "first_sound_ms": out.first_audio_ms, "caller_s": round(caller_s, 2),
                          "answer_s": round(answer_s, 2), "work_s": round(time.monotonic() - began - caller_s, 2), "errors": out.errors})
            if error:
                break
    return {"turns": turns, "called": [c for t in turns for c in t["called"]], "error": error}


def one(url: str, name: str, speech: list[bytes]) -> dict:
    if name.startswith("c"):
        talk = next(t for t in talks.TALKS if t.id == name)
        row = asyncio.run(converse(url, name, speech, talks.TALK_INSTRUCTIONS, talks.TALK_TOOLS))
        found = talks.judge_talk(talk, row["called"])
        wrong = "" if found["bookings"] else "booked nothing"
        wrong = wrong or ", ".join([p for p in talks.PARTS if not found[p]] + found["others"] + (["booked twice or more"] if found["bookings"] > 1 else []))
        return {"task": name, "says": " / ".join(talk.says), "tool": talks.BOOK, **row, "found": found, "right": found["right"] and not row["error"], "wrong": row["error"] or wrong}
    task = next(t for t in tasks.TASKS if t.id == name)
    row = asyncio.run(converse(url, name, speech, tasks.INSTRUCTIONS, tasks.TOOLS))
    right, wrong = tasks.judge_call(task, row["called"])
    return {"task": name, "says": task.says, "tool": task.tool, **row, "right": right and not row["error"], "wrong": row["error"] or wrong}


def run(which, threads: int = local_audio.MOST_THREADS, tell=lambda row: None, minutes: float = 60.0, done: list[dict] = ()) -> tuple[list[dict], dict, int]:
    """(rows, facts about the server, how many are left). Rows in `done` are first tries and are not run again."""
    began, rows = time.monotonic(), list(done)
    todo = [name for name in which if name not in {r["task"] for r in rows}]
    if not todo:
        return rows, {}, 0
    speech, loading = clips(set(todo)), time.monotonic()
    with local_audio.server(threads) as (url, pid):
        facts = {"ready_s": round(time.monotonic() - loading, 1), "threads": threads}
        while todo and time.monotonic() - began + MOST_FOR_ONE_S[todo[0][0]] < minutes * 60:
            rows.append(one(url, todo[0], speech[todo.pop(0)]))
            tell(rows[-1])
        facts["peak_gb"] = round(local_audio.peak_gb(pid), 2)
    return rows, facts, len(todo)


def typed(url: str, task: tasks.Task) -> dict:
    """The same request as text, to the same model. Added after seeing the spoken result: is it the ears, or the decision? First answer only."""
    tools = [{"type": "function", "function": {k: v for k, v in t.items() if k != "type"}} for t in tasks.TOOLS]
    body = {"messages": [{"role": "system", "content": tasks.INSTRUCTIONS}, {"role": "user", "content": task.says}], "tools": tools, "temperature": 0, "max_tokens": local_audio.MOST_TOKENS}
    request = urllib.request.Request(url.replace("ws://", "http://").split("/v1/")[0] + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=local_audio.ANSWER_LIMIT_S) as reply:
        message = json.load(reply)["choices"][0]["message"]
    called, errors = [], []
    for call in message.get("tool_calls") or []:
        try:
            called.append({"name": call["function"]["name"], "arguments": json.loads(call["function"]["arguments"])})
        except json.JSONDecodeError:
            errors.append(f"{call['function']['name']}: arguments are not JSON")
    right, wrong = tasks.judge_call(task, called)
    return {"task": task.id, "says": task.says, "tool": task.tool, "called": called, "text": (message.get("content") or "").strip(), "errors": errors, "right": right, "wrong": wrong}


def run_typed(threads: int) -> list[dict]:
    with local_audio.server(threads) as (url, _):
        return [typed(url, task) for task in tasks.TASKS]


def line(row: dict) -> str:
    called = ", ".join(f"{t['name']}({', '.join(map(str, t['arguments'].values()))})" for t in row["called"]) or "no tool"
    out = [f"{row['task']} {'right' if row['right'] else 'WRONG':<6}{called}" + (f"   <- {row['wrong']}" if row["wrong"] else "")]
    for t in row["turns"]:
        sound = f"{t['first_sound_ms']} ms" if t["first_sound_ms"] is not None else "no sound"
        out.append(f"{sound:>13}  {t['answer_s']:>5.1f} s of speech in {t['work_s']:>5.1f} s  \"{t['text'][:150]}\"")
    return "\n".join(out)


def _part(rows: list[dict], title: str) -> list[str]:
    hits, n = sum(r["right"] for r in rows), len(rows)
    low, high = wilson(hits, n)
    return [f"{title}: {hits} of {n} ({low:.0%} to {high:.0%})"]


def summary(rows: list[dict], facts: dict) -> str:
    single, long = [r for r in rows if r["task"].startswith("t")], [r for r in rows if r["task"].startswith("c")]
    out = _part(single, "one sentence, right tool and values") if single else []
    if long:
        out += _part(long, "four turns, one right booking")
        out += [f"  {part} right in {sum(r['found'][part] for r in long)} of {len(long)}" for part in talks.PARTS]
        out += [f"  booked nothing in {sum(not r['found']['bookings'] for r in long)} of {len(long)}"]
    turns = [t for r in rows for t in r["turns"]]
    first, spoken = [t["first_sound_ms"] for t in turns if t["first_sound_ms"] is not None], [t for t in turns if t["answer_s"] > 0]
    if first:
        out.append(f"last word to first sound: p50 {percentile(first, 50):.0f} ms, p95 {percentile(first, 95):.0f} ms, over {len(first)} answers with sound")
        out.append(f"work for each second of speech: {sum(t['work_s'] for t in spoken) / sum(t['answer_s'] for t in spoken):.2f} s. Under 1 is live")
    if facts:
        out.append(f"server: peak {facts['peak_gb']} GB, ready after {facts['ready_s']} s, {facts['threads']} threads. LFM3-Audio-2B Q4_K_M, llama.cpp b11960, CPU only")
    return "\n".join(out)


def cascade_rows() -> list[dict]:
    """P18's ears and rules on the tasks it can take in one sentence. The same clips, through its phone filter."""
    from p10_clinicbrain.retrieval import Retriever
    from p18_phoneagent.hearing import PhoneWhisper
    from p18_phoneagent.voices import over_the_phone
    todo = [t for t in tasks.TASKS if t.tool in tasks.IN_ONE_SENTENCE]
    speech, ears, search = clips({t.id for t in todo}), PhoneWhisper(threads=4), Retriever(mode="bm25").as_tool()
    rows = []
    for task in todo:
        heard = ears.recognize(over_the_phone(speech[task.id][0]))
        called = tasks.cascade(task, heard, search)
        right, wrong = tasks.judge_call(task, called)
        rows.append({"task": task.id, "says": task.says, "heard": heard, "tool": task.tool, "called": called, "right": right, "wrong": wrong})
    ears.close()
    return rows


def load(name: str) -> list[dict]:
    path = OUTPUT_DIR / name
    return [json.loads(row) for row in path.read_text().splitlines()] if name and path.exists() else []


def save(rows: list[dict], name: str) -> None:
    (OUTPUT_DIR / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
