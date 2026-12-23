"""What a minute would cost on cloud services. A formula and list prices, not a bill.

What it is: takes the seconds, turns and characters of our own recorded calls,
and works out what the same calls would cost elsewhere.
Why it exists in a voice agent: a speech-to-speech model reads the whole
conversation again for every answer. Long calls cost more per minute, unless
the old part is billed at the cached price.
Limits: every figure this prints is an estimate. It leaves out the phone line,
the servers, tool calls and thinking tokens.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from p19_evals import OUTPUT_DIR, PACKAGE_DIR

PRICES = PACKAGE_DIR / "prices.json"
CHARACTERS_PER_TOKEN = 4.0              # a common rule of thumb for English, not a count
PER_M = 1e-6


@dataclass(frozen=True)
class CallShape:
    """One call as numbers: (caller seconds, agent seconds, agent characters) for each turn."""
    seconds: float
    turns: tuple[tuple[float, float, int], ...]
    prompt_tokens: int


# [S22] Every answer bills everything said so far. `cached` decides at which price.
def speech_to_speech(call: CallShape, price: dict, cached: bool = True) -> float:
    dollars, old_audio, new_audio = 0.0, 0.0, 0.0
    for n, (caller_s, agent_s, _) in enumerate(call.turns):
        new_audio += caller_s * price["tokens_per_s_in"]
        old = price["audio_cached_per_m"] if cached else price["audio_in_per_m"]
        text = price["text_cached_per_m"] if cached and n else price["text_in_per_m"]
        dollars += PER_M * (new_audio * price["audio_in_per_m"] + old_audio * old + call.prompt_tokens * text)
        spoken = agent_s * price["tokens_per_s_out"]
        dollars += PER_M * spoken * price["audio_out_per_m"]
        old_audio, new_audio = old_audio + new_audio, spoken * price["tokens_per_s_in"] / price["tokens_per_s_out"]
    return dollars


def cascade(call: CallShape, prices: dict, model: str, words_per_s: float = 2.5) -> float:
    """Hears the whole line, reads the transcript again for every answer, and pays for each spoken letter."""
    llm, dollars, history = prices["models"][model], call.seconds / 60 * prices["speech_to_text"]["per_min"], 0.0
    for n, (caller_s, _, characters) in enumerate(call.turns):
        heard, said = caller_s * words_per_s * 4 / 3, characters / CHARACTERS_PER_TOKEN
        prompt = call.prompt_tokens * (llm["cached_per_m"] if n else llm["in_per_m"]) + history * llm["cached_per_m"] + heard * llm["in_per_m"]
        dollars += PER_M * (prompt + said * llm["out_per_m"]) + characters / 1000 * prices["text_to_speech"]["per_1k_characters"]
        history += heard + said
    return dollars


def table(calls: list[CallShape], prices: dict) -> str:
    minutes = sum(c.seconds for c in calls) / 60
    rows = [(f"cascade, {m}", sum(cascade(c, prices["cascade"], m) for c in calls)) for m in prices["cascade"]["models"]]
    for name, price in prices["speech_to_speech"].items():
        rows += [(f"{name}, old turns cached", sum(speech_to_speech(c, price) for c in calls)), (f"{name}, nothing cached", sum(speech_to_speech(c, price, cached=False) for c in calls))]
    cheapest = min(d for _, d in rows)
    head = f"{len(calls)} calls, {minutes:.1f} minutes. ESTIMATES from list prices read on {prices['read_on']}. No service was called.\n"
    return head + f"{'':<46}{'$ per minute':>13}{'$ per call':>12}{'times the cheapest':>20}\n" + "\n".join(
        f"{name:<46}{d / minutes:>13.4f}{d / len(calls):>12.4f}{d / cheapest:>19.1f}x" for name, d in rows)


def shape(row: dict, prompt_tokens: int) -> CallShape:
    """From a spoken run: `billing` holds the seconds and characters that the runner measured."""
    return CallShape(row["seconds"], tuple((t["caller_s"], t["agent_s"], t["characters"]) for t in row["billing"]), prompt_tokens)


def run(args) -> None:
    rows = [json.loads(line) for line in (OUTPUT_DIR / args.rows).read_text().splitlines()]
    calls = [shape(r, args.prompt_tokens) for r in rows if r.get("billing")]
    if not calls:
        raise SystemExit("no spoken calls in this file: a typed call has no seconds to bill")
    print(table(calls, json.loads(PRICES.read_text())))
