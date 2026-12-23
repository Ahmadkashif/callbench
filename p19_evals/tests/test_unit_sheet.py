"""The owner's page gives nothing away, and starts empty."""
from p19_evals import sheet
from p19_evals.drills import made_up_row
from p19_evals.scorecard import rate, show


def call(i, break_name=""):
    return made_up_row(f"c{i:02d}") | {
        "call": f"c{i:02d}-1" + (f"-{break_name}" if break_name else ""), "try": 1, "break": break_name, "at_once": 1, "question": "", "document": "", "summary": {},
        "lines": [{"who": "agent", "text": "Hello."}, {"who": "caller", "text": "<b>Hi"}, {"who": "agent", "text": "Yes?"}],
        "truth": {"name": "A B", "birth_date": None, "callback": "555-0111", "opening": "x", "duration": "1 day"}}


def test_the_page_never_names_a_break_or_a_score(tmp_path):
    rows = [call(1), call(2, "rude-lines")]
    for row in rows:
        (tmp_path / f"{row['call']}.wav").write_bytes(b"RIFF")
    page = sheet.write(rows, tmp_path, tmp_path / "out").read_text()
    assert "rude" not in page and " checked" not in page.split("<script>")[0] and "<b>Hi" not in page
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["call-01.wav", "call-02.wav", "index.html"]


def test_the_scorecard_leaves_out_what_was_not_scored():
    rows = [call(1), call(2), call(3) | {"scored": False}]
    rows[1]["scores"] = rows[1]["scores"] | {"courtesy": False}
    assert (rate(rows[:2], lambda r: r["scores"]["courtesy"])["passed"], rate(rows[:2], lambda r: None)["of"]) == (1, 0)
    text = show(rows, agreement_known=False)
    assert "harness failed: 1" in text and "not yet calibrated" in text
