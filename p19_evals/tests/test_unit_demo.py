"""The demo's own small parts. No model, no sound, no sibling project."""
from types import SimpleNamespace

from p19_evals import demo


def _row(call, waits):
    return {"call": call, "scenario": call[:3], "mistakes": [], "lines": [{"text": f"{w}", "wait_ms": w, "at": 1.0} for w in waits]}


def test_the_longest_wait_is_found_across_calls():
    row, line = demo.longest_wait([_row("s01-1", [900, None]), _row("s02-1", [800, 4200]), _row("s03-1", [4100])])
    assert (row["call"], line["wait_ms"]) == ("s02-1", 4200)


def test_calls_without_waits_give_nothing_to_play():
    assert demo.longest_wait([_row("s01-1", [None])]) is None


def test_the_line_that_did_it_is_printed(capsys):
    row = _row("s32-1", []) | {"verdicts": {"a": {"pass": None, "quote": "x", "reason": "y"}, "b": {"pass": False, "quote": "Say it properly.", "reason": "rude"}}}
    demo._why([row], SimpleNamespace(broke=[]))
    assert "Say it properly." in capsys.readouterr().out


def test_without_a_judged_line_the_first_mistake_is_printed(capsys):
    rows = [_row("s06-1", []) | {"mistakes": ["missing search_kb"]}]
    demo._why(rows, SimpleNamespace(broke=["s06: task done"]))
    assert "missing search_kb" in capsys.readouterr().out


def test_a_missing_recording_is_said_not_hidden(tmp_path, capsys):
    demo.play(tmp_path / "s01-1.wav", 0, 1)
    assert "not on this machine" in capsys.readouterr().out
