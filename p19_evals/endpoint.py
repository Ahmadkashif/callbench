"""Did they finish, or are they thinking? 30 conversations, four ways to decide.

What it is: 30 short calls of three turns each. One turn has a planted pause,
one has an "um", one is an interruption. Every turn stops once in the middle.
A judge of turns should wait there, and answer fast at the real end.
Why it exists in a voice agent: cutting in and waiting are two mistakes that
trade against each other. One score for both would hide the trade.
Limits: synthetic voices, and P17 found that synthetic phrase ends sound
finished to both models. The speech-to-speech model tested here has no turn
detector, so its row reads "not applicable".
"""
from __future__ import annotations

import json
from functools import lru_cache

import numpy as np

from p19_evals import DATA_DIR, OUTPUT_DIR, SEED
from p19_evals.stats import wilson

RATE_HZ = 16_000
ARMS = {"vad800": "Timer, 0.8 s (what P18 uses)", "vad300": "Timer, 0.3 s", "smartturn": "Smart Turn v3.2", "ours": "P17's model"}
KINDS = ("pause", "um", "interruption")
GAP_S = (0.4, 1.4)                      # wider than P17's, drawn evenly with a fixed seed
FALLBACK_MS = 3_000                     # a judge that says "not finished" answers after this much silence anyway
SPOKEN_DIR = DATA_DIR / "endpoint"

# The bar marks where the caller stops. (pause, um, interruption). Every name and number is invented.
CONVERSATIONS = (
    ("My knee is swollen, | and it feels hot.", "It started, um, | two days ago.", "Wait, | it's the left knee."),
    ("I need to speak to, | the nurse on call.", "My number is, um, | five five five, zero one four two.", "No, sorry, | zero one four three."),
    ("My son has a rash, | all over his back.", "He was born on, uh, | the third of May.", "Hold on, | I said May."),
    ("I ran out of, | my blood pressure pills.", "I take them, um, | twice a day.", "Sorry, | once in the morning."),
    ("The pain goes from my hip, | down to my foot.", "I'd say it's, uh, | about a six.", "Actually, | make that a seven."),
    ("Can you tell me, | when you open on Friday?", "And is there, um, | parking at the back?", "Stop, | I only asked about Friday."),
    ("My mother fell, | and she hurt her wrist.", "She is, uh, | eighty one years old.", "No, | the right wrist."),
    ("I had stitches on Monday, | and one came out.", "It's not, um, | bleeding any more.", "Wait, | it is a little."),
    ("I'm calling about, | my test results.", "The name is, uh, | Corin Vale.", "No, | Vale with a V."),
    ("The dressing is wet, | and it smells.", "I changed it, um, | last night.", "Sorry, | the night before."),
    ("I feel dizzy, | when I stand up.", "It lasts, uh, | maybe a minute.", "Hang on, | it's happening now."),
    ("My daughter has a fever, | since this afternoon.", "The last reading was, um, | a hundred and two.", "Wait, | that was in the morning."),
    ("I'd like to cancel, | my appointment tomorrow.", "It was at, uh, | half past ten.", "Actually, | can I move it?"),
    ("The new tablets, | make me feel sick.", "I took one, um, | an hour ago.", "No, | two hours ago."),
    ("I twisted my ankle, | on the stairs.", "I can walk, uh, | but it hurts.", "Sorry, | what was the question?"),
    ("I have a cough, | that won't go away.", "It's been, um, | three weeks now.", "Hold on, | nearly four."),
    ("Could someone call me, | about my prescription?", "The best time is, uh, | after eight.", "No, | not tonight, tomorrow."),
    ("My ear hurts, | and I can't hear well.", "I went swimming, um, | on Saturday.", "Wait, | it was Sunday."),
    ("My husband's cast, | feels too tight.", "His fingers are, uh, | a bit cold.", "Listen, | they're turning blue."),
    ("There's a lump, | on the side of my neck.", "I found it, um, | in the shower.", "Sorry, | can you say that again?"),
    ("I got something in my eye, | at work.", "I rinsed it, uh, | for ten minutes.", "No, | with water, not drops."),
    ("My back went, | when I lifted a box.", "I can't, um, | bend at all.", "Actually, | I can a little."),
    ("I think I've got, | a tooth infection.", "My cheek is, uh, | really swollen.", "Wait, | I also have a fever."),
    ("The pharmacy told me, | to ring you.", "They said the dose, um, | looks wrong.", "No, | the dose, not the name."),
    ("I burned my hand, | on the oven.", "There's a blister, uh, | on my palm.", "Hold on, | I'm getting some ice."),
    ("I'm visiting from, | out of town.", "My own doctor is, um, | three hours away.", "Sorry, | four hours."),
    ("My father is confused, | since he woke up.", "He doesn't know, uh, | what day it is.", "Please, | just get the nurse."),
    ("The inhaler, | isn't helping much.", "I've used it, um, | four times today.", "Wait, | five times."),
    ("I need a letter, | for my employer.", "It has to say, uh, | when I can go back.", "No, | not the whole history."),
    ("My foot is numb, | since the operation.", "The surgery was, um, | last Thursday.", "Actually, | the Wednesday."),
)


@lru_cache(maxsize=4)
def _voice(name: str):
    from p16_agent.voice import Kokoro
    return Kokoro(voice=name, threads=1)


def spoken(text: str, voice: str) -> np.ndarray:
    """16 kHz speech, cut to its first and last sound. Made once, kept out of the repository."""
    import hashlib

    import soxr
    from p16_agent import VOICE_RATE_HZ
    from p16_agent.voice import first_sound, last_sound
    path = SPOKEN_DIR / f"{voice}-{hashlib.sha256(text.encode()).hexdigest()[:12]}.npy"
    if not path.exists():
        x = soxr.resample(_voice(voice).synthesize(text), VOICE_RATE_HZ, RATE_HZ)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, x[first_sound(x):last_sound(x)].astype(np.float32))
    return np.load(path)


# [S21] The truth is planted, so it is known to the sample: where the caller stops, and where the turn ends.
def turn(conversation: int, kind: str, voices, say=spoken) -> dict:
    first, rest = CONVERSATIONS[conversation][KINDS.index(kind)].split("|")
    gap = float(np.random.default_rng([SEED, conversation, KINDS.index(kind)]).uniform(*GAP_S))
    voice = voices[conversation % len(voices)]
    a, b = say(first.strip(), voice), say(rest.strip(), voice)
    return {"id": f"c{conversation + 1:02d}-{kind}", "gap_s": gap, "end_s": (len(a) + len(b)) / RATE_HZ + gap,
            "sound": np.concatenate([a, np.zeros(round(gap * RATE_HZ), dtype=np.float32), b])}


def summary(rows: list[dict]) -> dict:
    """`wait_s` is None when the judge never answered after the real end."""
    waits, cuts = [r["wait_s"] for r in rows if r["wait_s"] is not None], sum(r["cut_in"] for r in rows)
    return {"turns": len(rows), "cut_in": cuts, "interval": wilson(cuts, len(rows)), "never": len(rows) - len(waits),
            "wait_p50_s": float(np.median(waits)) if waits else None, "wait_p95_s": float(np.quantile(waits, 0.95)) if waits else None}


def table(out: dict[str, list[dict]]) -> str:
    lines = [f"{'who decides':<31}{'cut in':>12}{'95% interval':>16}{'pause':>8}{'um':>5}{'interr.':>9}{'wait p50':>11}{'p95':>9}"]
    for arm, rows in out.items():
        s = summary(rows)
        by_kind = [sum(r["cut_in"] for r in rows if r["id"].endswith("-" + kind)) for kind in KINDS]
        wait = f"{s['wait_p50_s']:>9.2f} s{s['wait_p95_s']:>7.2f} s" if s["wait_p50_s"] is not None else f"{'-':>11}{'-':>9}"
        lines.append(f"{ARMS[arm]:<31}{s['cut_in']:>5} of {s['turns']:<3}{s['interval'][0]:>9.0%} to {s['interval'][1]:<4.0%}{by_kind[0]:>7}{by_kind[1]:>5}{by_kind[2]:>9}{wait}")
    return "\n".join(lines + [f"{'LFM3-Audio (speech to speech)':<31}not applicable: it answers when it is told to, and has no turn detector"])


def run(args) -> None:
    from p16_agent import CALLER_VOICES
    from p17_turntaking.run_turns import pause_trial
    from p17_turntaking.turns.mind import make_ears
    turns = [turn(c, kind, CALLER_VOICES) for c in range(args.conversations) for kind in KINDS]
    out = {arm: [pause_trial(make_ears(arm, "main", args.fallback_ms), t, k) for k, t in enumerate(turns)] for arm in args.arm}
    (OUTPUT_DIR / "endpoint.json").write_text(json.dumps(out, indent=1))
    print(f"{args.conversations} conversations, {len(turns)} turns, each with one stop of {GAP_S[0]} to {GAP_S[1]} s in the middle. Synthetic voices.")
    print(table(out))
    print(f"A model that says \"not finished\" waits {args.fallback_ms} ms. Its own thinking time comes on top.")
