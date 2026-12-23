"""The stated loudness is the real one."""
import numpy as np
import pytest

from p19_evals.noise import FRAME, NoisyLine, speech_level


@pytest.mark.parametrize("snr_db", [20, 10, 5])
def test_the_level_in_db(snr_db):
    random = np.random.default_rng(1)
    speech = np.concatenate([random.normal(0, 0.1, 8000), np.zeros(8000)])      # half of it is a pause
    noise = random.normal(0, 0.03, 80_000)
    line = NoisyLine(random, noise, speech_level(speech), snr_db, seed=2)
    heard = np.concatenate([line.normal(0, 0.0, FRAME) for _ in range(500)])
    assert 20 * np.log10(speech_level(speech) / np.sqrt((heard ** 2).mean())) == pytest.approx(snr_db, abs=0.1)


def test_pauses_do_not_count_as_quiet_speech():
    loud = np.random.default_rng(1).normal(0, 0.1, 16_000)
    assert speech_level(np.concatenate([loud, np.zeros(48_000)])) == pytest.approx(speech_level(loud), rel=0.01)


def test_the_room_runs_on_past_the_end_of_the_recording():
    line = NoisyLine(np.random.default_rng(1), np.ones(100), 1.0, 0.0, seed=1)
    assert np.allclose(line.normal(0, 0.0, FRAME), 1.0)
