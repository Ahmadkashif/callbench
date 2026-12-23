"""The extras after the test: contradictions are found, misses are not, and the label is there."""
from collections import Counter

from p19_evals import after_test, breaks


def _row(name, error="", passed=True, text="Hello."):
    return {"scenario": name, "lines": [{"who": "agent", "text": text}], "scores": {"courtesy": passed}, "verdicts": {"courtesy": {"pass": passed, "error": error}}}


def test_only_a_contradiction_calls_for_a_person():
    rows = [_row("s1"), _row("s2", after_test.DISAGREE, None), _row("s3", "the quoted line was never said", None), _row("s4", passed=False)]
    assert after_test.stricter(rows) == ["s2"]


def test_a_rude_line_is_known_inside_a_longer_one():
    assert after_test.rude_step("Thanks. " + breaks.RUDE_HELD_OUT["name"]) == "name"
    assert after_test.rude_step("What is your full name?") == ""


def test_misses_are_counted_apart_from_contradictions_and_the_label_is_there(monkeypatch):
    counts = Counter({("name", "judged plain"): 3, ("name", "caught"): 1, ("birth_date", "contradicts itself"): 2, ("polite", "judged plain"): 9})
    monkeypatch.setattr(after_test, "by_line", lambda rows: counts)
    rows = [_row("s1", text=breaks.RUDE_HELD_OUT["name"]), _row("s2", after_test.DISAGREE, None, breaks.RUDE_HELD_OUT["birth_date"]), _row("s3")]
    text = after_test.report(rows)
    assert "caught 1 of 6 rude lines" in text and after_test.LABEL in text
    assert "frozen rule 0 of 2, with the extra rule 1 of 2" in text and "1 calls never reached one" in text


def _ask(text="Type the date.", step="keys_birth_date"):
    return {"who": "agent", "step": step, "text": text}


def test_a_cut_off_start_is_left_out_but_a_real_repeat_is_kept():
    caller = {"who": "caller", "text": "July tenth"}
    cut_off = [_ask("What is the date of birth?", "birth_date"), caller, _ask(), _ask(), caller]
    real = [_ask("What is the date of birth?", "birth_date"), caller, _ask(), caller, _ask(), caller]
    rows = [{"call": name, "lines": lines, "scores": {"courtesy": False}} for name, lines in (("s1-1", cut_off), ("s2-1", real))]
    text = after_test.asked_too_often(rows)
    assert "frozen rule: 2 of 2" in text and "1 of 2 calls (s2-1)" in text and after_test.LABEL in text
