"""The ten conversations: the script, and what counts as booked."""
import pytest

from p19_evals.s2s import bench, talks

TALK = talks.TALKS[0]
GOOD = {"name": "Hugo Ramsey", "time": "21:40", "number": "555-0134"}


def _book(**change):
    return {"name": "book_callback", "arguments": GOOD | change}


def test_ten_conversations_with_fictional_numbers():
    assert len({t.id for t in talks.TALKS}) == len({t.number for t in talks.TALKS}) == 10
    assert all(t.number.startswith("55501") and t.time in talks.FREE for t in talks.TALKS)


def test_the_caller_spells_the_name_and_says_every_digit():
    assert TALK.says[1] == "My name is Hugo Ramsey. R, A, M, S, E, Y."
    assert TALK.says[2] == "Nine forty is good. My number is five five five, zero one three four."


@pytest.mark.parametrize("change, wrong", [({}, None), ({"name": "Hugo Ramsay"}, "name"), ({"time": "22:00"}, "time"), ({"number": "5550143"}, "number")])
def test_each_part_is_judged_alone(change, wrong):
    found = talks.judge_talk(TALK, [_book(**change)])
    assert [p for p in talks.PARTS if not found[p]] == ([wrong] if wrong else [])
    assert found["right"] is (wrong is None)


def test_nothing_booked_two_bookings_and_a_page_are_all_wrong():
    assert not talks.judge_talk(TALK, [])["right"]
    assert not talks.judge_talk(TALK, [_book(), _book()])["right"]
    assert not talks.judge_talk(TALK, [_book(), {"name": "page_nurse", "arguments": {}}])["right"]


def test_the_last_booking_is_the_one_that_counts():
    found = talks.judge_talk(TALK, [_book(number="1"), _book()])
    assert found["number"] and found["bookings"] == 2 and not found["right"]


def test_saved_rows_are_not_run_again():
    rows = [{"task": "t01"}]
    assert bench.run(["t01"], done=rows) == (rows, {}, 0)
