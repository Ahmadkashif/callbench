"""Quiet inside an answer, on made-up sound."""
import numpy as np
import pytest

from p19_evals.quiet import longest_inside, lookups, whose_lookup

RATE = 8000


def _tone(seconds):
    return 0.3 * np.sin(2 * np.pi * 440 * np.arange(int(seconds * RATE)) / RATE)


def test_a_filler_no_longer_hides_the_wait():
    sound = np.concatenate([_tone(1.5), np.zeros(9 * RATE), _tone(4)])
    assert longest_inside(sound, RATE) == pytest.approx(9, abs=0.05)


def test_quiet_before_and_after_the_answer_is_not_counted():
    sound = np.concatenate([np.zeros(5 * RATE), _tone(1), np.zeros(RATE // 2), _tone(1), np.zeros(7 * RATE)])
    assert longest_inside(sound, RATE) == pytest.approx(0.5, abs=0.05)


def test_no_sound_at_all_is_zero():
    assert longest_inside(np.zeros(RATE), RATE) == 0


def _call(name, start, question=""):
    lines = [{"who": "caller", "at": 10.0, "text": question or "Yes."}, {"who": "agent", "at": 12.0, "text": "..."}, {"who": "caller", "at": 30.0, "text": "Thanks."}]
    return {"call": name, "started": f"2026-01-01T10:00:{start:02d}", "question": question, "seconds": 40.0, "lines": lines}


def test_a_lookup_is_blamed_on_the_right_line():
    asks, near, later = _call("a", 0, "Where can I park?"), _call("b", 5), _call("c", 50)
    busy = lookups([asks, near, later])
    assert [c for c, _, _ in busy] == ["a"]
    assert [whose_lookup(r, 12.0, 5.0, busy) for r in (asks, near, later)] == ["own", "other line", "none"]
