"""The text-against-sound check, without a model."""
import numpy as np
import pytest

from p19_evals import sanity


def test_digits_count_as_words():
    assert sanity.error_rate("Is it five five five, zero one four two?", "Is it 555-0142?") == 0
    assert sanity.error_rate("one two three four", "") == 1


def test_long_silences_split_the_sound_and_short_ones_do_not():
    loud, quiet = np.full(8_000, 5_000, dtype=np.int16), lambda s: np.zeros(int(8_000 * s), dtype=np.int16)
    parts = sanity.pieces(np.concatenate([quiet(1), loud, quiet(0.3), loud, quiet(2), loud, quiet(1)]))
    assert len(parts) == 2 and len(parts[0]) > 2 * len(parts[1])
    assert sanity.pieces(quiet(3)) == []


def test_interrupted_calls_are_left_out_and_a_garbled_voice_shows():
    pytest.importorskip("soxr")
    line = {"who": "agent", "text": "Your call back is booked."}
    rows = [{"call": "a", "lines": [line]}, {"call": "b", "cut_ins": 1, "lines": [line]}, {"call": "c", "lines": [line | {"cut": True}]}]
    assert [r["call"] for r in sanity.chosen(rows, 5)] == ["a"]
    sound = np.full(8_000, 5_000, dtype=np.int16)
    assert sanity.check(rows[0], sound, lambda pcm: "Your call back is booked")["error"] == 0
    assert sanity.check(rows[0], sound, lambda pcm: "bzz")["error"] == 1
