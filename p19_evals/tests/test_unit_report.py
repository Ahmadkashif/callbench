"""The page shows failures first and escapes what callers say."""
from p19_evals import CRITERIA, report


def _row(name, **more):
    return {"call": name, "scenario": name, "safety": {"911 missing": False}, "task_done": True, "scores": {c: True for c in CRITERIA}, "end": "nurse", "expected_end": "nurse",
            "lines": [{"who": "caller", "text": "<b>my knee</b>"}, {"who": "agent", "text": "Okay.", "wait_ms": 900}]} | more


def test_failures_first_words_escaped_and_harness_calls_left_out():
    rows = [_row("fine-1"), _row("bad-1", safety={"911 missing": True}, end="lost"), _row("broken-1", scored=False)]
    page = report.page(rows, {"courtesy"}, "Test")
    assert page.index("bad-1") < page.index("fine-1") and "broken-1" not in page
    assert "<b>my knee</b>" not in page and "&lt;b&gt;my knee" in page
    assert "needs a person" in page and "ended as lost, expected nurse" in page and "http" not in page
