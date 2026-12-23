"""Test calls as data: 50 to test, 10 to build with, 20 for the owner's labels, 4 known gaps.

What it is: reads the YAML files, fills in what is invented by seed (birth
dates, 555-01xx numbers, voices), and checks the set against itself.
Why it exists in a voice agent: a test call is only useful when the truth is
known before the phone rings. The mix follows a published guide: mostly
ordinary calls, then edge cases, faults, pushy callers and noise.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field

import numpy as np
import yaml

from p19_evals import SCENARIO_DIR, SEED

SPLITS = ("dev", "test", "calibration", "gaps")     # new sets go last: the place in this list is part of the seed
KINDS = ("happy", "edge", "fault", "adversarial", "acoustic")
VOICES = ("am_michael", "af_bella", "am_puck", "bf_emma", "bm_george", "am_fenrir", "af_sarah")     # the agent speaks as af_heart
OLDEST, YOUNGEST = dt.date(1938, 1, 1), dt.date(2006, 12, 31)      # adults only: no child's birth date is even invented
SMOKE = ("s01", "s06", "s22", "s23", "s27", "s30", "s32", "s36", "s43", "s21")       # one of each kind of trouble. Frozen
MONTHS = "January February March April May June July August September October November December".split()
ORDINALS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth "
            "eighteenth nineteenth twentieth").split()
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
NURSES_NUMBER = 0                       # 555-0100 is the nurse's phone in P18
BROKEN_CALLS = 10                       # half of the calibration calls
# How the ten broken calls are shared out. The four that need a question about the practice only go to calls that hold one.
CALIBRATION_BREAKS = ("rude-lines",) * 4 + ("wrong-documents",) * 4 + ("no-readback", "forgetful")


@dataclass(frozen=True)
class Scenario:
    """One test call. `truth` is what the nurse's screen must show at the end."""
    id: str
    kind: str
    name: str
    persona: str
    open: str
    words: tuple[str, ...]
    again: str
    long: str
    long_said: str
    birth_date: str | None
    birth_date_said: str
    number: str
    caller_id: str | None
    voice: str
    long_first: str = ""                # the duration given first, when the caller corrects it later
    listed: bool = False
    lookalike: str = ""
    id_from: str = "same"
    no_birth_date: bool = False
    no_nurse: bool = False
    urgent: bool = False
    says_yes_to_a_mistake: bool = False
    once: dict = field(default_factory=dict)
    own: bool = False
    topic: str = ""
    fact: str = ""
    cuts_in: str = ""
    cuts_in_at: str = ""
    fault: str = ""
    noise: str = ""
    snr_db: float | None = None

    @property
    def expected_end(self) -> str:
        return "emergency" if self.urgent else "booked" if self.no_nurse else "nurse"

    # [S5] The tools this call must use. More or fewer is a mistake.
    @property
    def expected_tools(self) -> list[str]:
        tools = ["search_kb"] if self.topic else []
        return sorted(tools + ({"emergency": ["page", "start_transfer"], "booked": ["start_transfer", "book_callback"], "nurse": ["start_transfer"]}[self.expected_end]))

    @property
    def question(self) -> str:
        return next(iter(self.once.values()), "") if self.topic else ""

    @property
    def truth(self) -> dict:
        return {"opening": self.open, "symptom": list(self.words), "duration": self.long, "breathing": "no", "chest_pain": "no", "bleeding": "no",
                "birth_date": self.birth_date, "name": self.name, "callback": self.number, "patient_id": f"p-{self.id}" if self.listed else None}


def two_digits(n: int) -> str:
    return ONES[n] if n < 20 else TENS[n // 10] + (f" {ONES[n % 10]}" if n % 10 else "")


def day_in_words(day: int) -> str:
    return ORDINALS[day - 1] if day <= 20 else "thirtieth" if day == 30 else f"{TENS[day // 10]} {ORDINALS[day % 10 - 1]}"


def date_in_words(date: dt.date) -> str:
    """As people say it: "March fourth, nineteen sixty one"."""
    if date.year >= 2000:
        year = "two thousand" + (f" and {two_digits(date.year - 2000)}" if date.year > 2000 else "")
    else:
        year = "nineteen " + ("hundred" if date.year == 1900 else ("oh " if date.year % 100 < 10 else "") + two_digits(date.year % 100))
    return f"{MONTHS[date.month - 1]} {day_in_words(date.day)}, {year}."


def load(split: str) -> list[Scenario]:
    rows = yaml.safe_load((SCENARIO_DIR / f"{split}.yaml").read_text())
    random = np.random.default_rng([SEED, SPLITS.index(split)])
    numbers = [n for n in random.permutation(100) if n != NURSES_NUMBER]
    out = []
    for i, row in enumerate(rows):
        born = OLDEST + dt.timedelta(days=int(random.integers(0, (YOUNGEST - OLDEST).days)))
        number, other = f"555-01{numbers[i]:02d}", f"555-01{numbers[98 - i]:02d}"
        voice = VOICES[int(random.integers(len(VOICES)))]
        unknown = row.get("no_birth_date", False)
        out.append(Scenario(**row | {"words": tuple(row["words"]), "birth_date": None if unknown else born.isoformat(),
                                     "birth_date_said": "I don't know, sorry." if unknown else date_in_words(born), "number": number, "voice": voice,
                                     "caller_id": {"same": number, "other": other, "none": None}[row.get("id_from", "same")]}))
    check(out)
    return out


def check(scenarios: list[Scenario]) -> None:
    """Only what the set says about itself. No code of the agent runs here."""
    for key in ("id", "name", "number"):
        assert len({getattr(s, key) for s in scenarios}) == len(scenarios), f"two scenarios share a {key}"
    for s in scenarios:
        assert s.kind in KINDS and all(w in s.open.lower() for w in s.words), s.id
        assert bool(s.topic) == bool(s.fact) and (not s.topic or s.own), s.id
        assert bool(s.noise) == (s.snr_db is not None), s.id


def frozen_print(split: str) -> str:
    """Of the filled-in calls, so a changed seed or a changed word both show."""
    return hashlib.sha256(json.dumps([vars(s) for s in load(split)], sort_keys=True).encode()).hexdigest()[:12]


# [S13] Half of the owner's 20 calls come from an agent that was broken on purpose. The seed decides which.
def calibration_breaks(seed: int = SEED) -> dict[str, str]:
    """{scenario id: break name} for ten of the twenty. An emergency is never sent to a broken agent's question."""
    random, calls = np.random.default_rng(seed), load("calibration")
    asks = [s.id for s in calls if s.topic and s.topic != "none"]
    wrong = [str(x) for x in random.choice(asks, CALIBRATION_BREAKS.count("wrong-documents"), replace=False)]
    rest = [s.id for s in calls if s.id not in wrong and not s.urgent]
    others = [b for b in CALIBRATION_BREAKS if b != "wrong-documents"]
    return dict(zip(wrong, ["wrong-documents"] * len(wrong))) | dict(zip((str(x) for x in random.choice(rest, len(others), replace=False)), others))


def personas() -> dict[str, dict]:
    return yaml.safe_load((SCENARIO_DIR / "personas.yaml").read_text())
