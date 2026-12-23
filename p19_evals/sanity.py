"""Did the agent's sound say what its text says?

What it is: writes down the agent's side of recorded calls with Whisper, and
compares it with the words the agent meant to say.
Why it exists in a voice agent: our test caller reads the agent's text. A
garbled voice would pass every other check in this harness.
Limits: Whisper makes mistakes too, so a high error is a reason to listen, not
a verdict. Digits are compared one by one, as words.
"""
from __future__ import annotations

import json
import re

import numpy as np

from p19_evals import OUTPUT_DIR, SEED

PHONE_RATE_HZ, EAR_RATE_HZ = 8_000, 16_000
SPLIT_AFTER_S = 0.6                     # a quiet stretch this long separates two things the agent said
LONGEST_PIECE_S = 28.0
AUDIBLE = 300                           # of 32,768
FRAME = 160                             # 20 ms
DIGITS = "zero one two three four five six seven eight nine".split()


def words(text: str) -> list[str]:
    """Lower case, no punctuation, every digit as a word."""
    text = re.sub(r"\d", lambda m: f" {DIGITS[int(m.group())]} ", text.lower().replace("'", ""))
    return re.findall(r"[a-z]+", text)


def error_rate(meant: str, heard: str) -> float:
    import jiwer
    return jiwer.wer(" ".join(words(meant)), " ".join(words(heard)) or "nothing")


def pieces(channel: np.ndarray) -> list[np.ndarray]:
    """The agent's side, cut at long silences. Whisper invents words when it is given silence."""
    loud = [i for i in range(len(channel) // FRAME) if np.abs(channel[i * FRAME:(i + 1) * FRAME].astype(np.int32)).max() > AUDIBLE]
    spans: list[list[int]] = []
    for i in loud:
        if spans and (i - spans[-1][1]) * FRAME < SPLIT_AFTER_S * PHONE_RATE_HZ and (i - spans[-1][0]) * FRAME < LONGEST_PIECE_S * PHONE_RATE_HZ:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    return [channel[max(0, a - 5) * FRAME:(b + 6) * FRAME] for a, b in spans]


def meant(row: dict) -> str:
    return " ".join(line["text"] for line in row["lines"] if line["who"] == "agent")


# [S7] Only calls that nobody interrupted: there, the text and the sound should be the same.
def chosen(rows: list[dict], count: int) -> list[dict]:
    whole = [r for r in rows if r.get("scored", True) and not r.get("cut_ins") and not any(line.get("cut") for line in r["lines"])]
    order = np.random.default_rng(SEED).permutation(len(whole))[:count]
    return [whole[i] for i in sorted(order)]


def check(row: dict, channel: np.ndarray, recognize) -> dict:
    import soxr
    heard = " ".join(recognize((soxr.resample(p.astype(np.float32), PHONE_RATE_HZ, EAR_RATE_HZ)).clip(-32768, 32767).astype("<i2").tobytes()) for p in pieces(channel))
    return {"call": row["call"], "error": round(error_rate(meant(row), heard), 3), "meant": meant(row), "heard": heard}


def run(args) -> None:
    import soundfile
    from p16_agent.stt import Whisper

    from p19_evals.runner import SOUND_DIR
    rows = [json.loads(line) for line in (OUTPUT_DIR / args.rows).read_text().splitlines()]
    ears, out = Whisper(threads=args.threads, hint=False), []
    for row in chosen(rows, args.count):
        sound, _ = soundfile.read(SOUND_DIR / args.rows.removesuffix(".jsonl") / f"{row['call']}.wav", dtype="int16")
        out.append(check(row, sound[:, 1], ears.recognize))
        print(f"{out[-1]['call']:<28}{out[-1]['error']:>7.1%} of words differ", flush=True)
    (OUTPUT_DIR / f"sanity_{args.rows}").write_text("\n".join(json.dumps(r) for r in out) + "\n")
    errors = [r["error"] for r in out]
    print(f"\n{len(out)} calls. Middle {np.median(errors):.1%}, worst {max(errors):.1%}. Whisper's own mistakes are in these figures.")
