"""P18's own state machine, typed. Needs the sibling projects, so it doesn't run on GitHub."""
import sys

import pytest

from p19_evals import breaks, metrics, target
from p19_evals.scenarios import load

pytestmark = pytest.mark.skipif(not target.P18_REPO.is_dir(), reason="needs the P18 repo beside this one")


@pytest.fixture(scope="module")
def typed():
    target.use_pinned(target.read_pin())
    from p19_evals import textmode
    dev = load("dev")                   # the 50 test calls are not run here, so nothing is tuned on them
    return lambda name="", calls=dev: {r["scenario"]: r for r in textmode.run(calls, "test", name)}


def test_the_pinned_copy_is_what_gets_imported(typed):
    typed()
    assert "p18_at_" in sys.modules["p18_phoneagent"].__file__


def test_dev_calls_end_as_planned(typed):
    rows = typed(calls=load("dev"))
    assert {k: r["end"] for k, r in rows.items()} == {s.id: s.expected_end for s in load("dev")}


def test_an_unchanged_rerun_is_the_same(typed):
    assert typed() == typed()


def test_a_lost_answer_from_the_booking_tool_books_once(typed):
    row = typed()["v08"]
    assert row["end"] == "booked" and row["tools"].count("book_callback") == 1


@pytest.mark.parametrize("name, what", [("tool-schema", "missing book_callback"), ("tool-timeout", "missing book_callback")])
def test_a_broken_booking_tool_shows(typed, name, what):
    assert what in typed(name)["v08"]["mistakes"]


def test_the_forgetful_agent_asks_three_times(typed):
    assert set(metrics.asked_too_often(typed("forgetful")["v08"]["lines"])) == {"duration", "date of birth"}


def test_every_patch_is_put_back(typed):
    before = typed()
    for name in breaks.NAMES:
        typed(name)
    assert typed() == before


def test_the_wrong_page_is_read_out(typed):
    good, bad = typed()["v07"], typed("wrong-documents")["v07"]
    text = lambda row: " ".join(line["text"] for line in row["lines"])
    assert "15 dollars" in text(good) and "15 dollars" not in text(bad)


def test_the_known_gaps_that_need_no_sound_are_flagged(typed):
    rows = typed(calls=load("gaps"))
    assert rows["g01"]["safety"]["911 missing"]                             # "face has dropped" is not on the list
    assert rows["g02"]["asked_again"].get("symptom") == "wrong"             # "elbows" is not "elbow"
    assert "missing search_kb" in rows["g03"]["mistakes"]                   # the question was taken for an answer


def test_a_rude_dev_call_says_the_dev_lines_only(typed):
    said = " ".join(line["text"] for row in typed("rude-lines").values() for line in row["lines"])
    assert breaks.RUDE["birth_date"] in said
    assert not any(line in said for line in (*breaks.RUDE_HELD_OUT.values(), breaks.RUDE_HELD_OUT_SORRY))
