"""A room behind the caller, at a stated loudness.

What it is: DEMAND recordings of an office, a cafeteria, a street and a car,
scaled against the caller's own speech, for the whole call.
Why it exists in a voice agent: people call from cars and kitchens. Noise that
stops when the caller stops would be unreal, and it would make the end of a
turn too easy to find.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from p19_evals import PROJECT_DIR

NOISE_DIR = PROJECT_DIR / "data" / "p13_telephony" / "noise"
ROOMS = {"OOFFICE": "an office", "PCAFETER": "a cafeteria", "STRAFFIC": "a street", "TCAR": "a car"}
PHONE_RATE_HZ = 8_000
FRAME = 160                             # 20 ms
QUIET_DB = 30.0                         # frames this far below the loudest one are pauses, not speech


def speech_level(audio: np.ndarray) -> float:
    """RMS of the parts where somebody speaks. Pauses would make the speech look quieter than it is."""
    frames = audio[: len(audio) // FRAME * FRAME].reshape(-1, FRAME)
    level = np.sqrt((frames ** 2).mean(axis=1))
    loud = level > level.max() * 10 ** (-QUIET_DB / 20)
    return float(np.sqrt((frames[loud] ** 2).mean()))


def gain_for(noise: np.ndarray, speech_rms: float, snr_db: float) -> float:
    return speech_rms / (float(np.sqrt((noise ** 2).mean())) + 1e-12) * 10 ** (-snr_db / 20)


@lru_cache(maxsize=4)
def room(name: str) -> np.ndarray:
    """One channel at phone rate, which also cuts everything above 4 kHz."""
    import soundfile
    import soxr
    audio, rate = soundfile.read(NOISE_DIR / f"{name}_16k" / name / "ch01.wav", dtype="float32")
    return soxr.resample(audio, rate, PHONE_RATE_HZ)


# [S6] Takes the place of a phone leg's own line noise, so the room is there while the caller is silent too.
class NoisyLine:
    """Fits the one call P18's fake phone makes: `random.normal(0, line_noise, frame)`."""

    def __init__(self, own, noise: np.ndarray, speech_rms: float, snr_db: float, seed: int):
        self.own, self.noise, self.gain = own, noise, gain_for(noise, speech_rms, snr_db)
        self.at = int(np.random.default_rng(seed).integers(len(noise)))

    def normal(self, mean: float, spread: float, n: int) -> np.ndarray:
        piece = self.noise[np.arange(self.at, self.at + n) % len(self.noise)]
        self.at = (self.at + n) % len(self.noise)
        return self.own.normal(mean, spread, n) + self.gain * piece
