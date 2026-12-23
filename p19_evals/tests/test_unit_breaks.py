"""The judge was tuned on dev calls, so dev and test never share rude lines."""
import pytest

from p19_evals import breaks, scorecard
from p19_evals.scenarios import SMOKE, load


def _words(lines):
    questions, sorry = lines
    return {*questions.values(), sorry}


def test_dev_never_gets_the_held_out_lines_and_test_never_gets_the_tuned_ones():
    dev = _words(breaks.rude_lines([s.id for s in load("dev")]))
    held_out = {*breaks.RUDE_HELD_OUT.values(), breaks.RUDE_HELD_OUT_SORRY}
    assert not dev & held_out
    for split in ("test", "calibration"):
        assert _words(breaks.rude_lines([s.id for s in load(split)])) == held_out
    assert set(breaks.RUDE) == set(breaks.RUDE_HELD_OUT)


@pytest.mark.parametrize("ids", [[], ["v01", "s01"], ["g01"], ["nobody"]])
def test_a_mix_or_an_unnamed_call_is_refused(ids):
    with pytest.raises(ValueError):
        breaks.rude_lines(ids)


def test_the_never_run_calls_stand_beside_all_of_them():
    row = lambda s: {"call": s.id, "scenario": s.id, "try": 1, "pin": "p", "scores": {"courtesy": s.id in SMOKE}, "task_done": True, "safety": {}, "waits_ms": []}
    rows = [row(s) for s in load("test")]
    assert len(scorecard.fresh(rows)) == 40 and len(rows) == 50
    text = scorecard.show(rows, agreement_known=False)
    courtesy = next(line for line in text.splitlines() if line.startswith("Courtesy"))
    assert "10 of 50" in courtesy and "0 of 40" in courtesy
    assert "never run before" not in scorecard.show(rows[:1], False).lower()
