"""The call set, checked against itself and the plan."""
import datetime as dt
import re
from collections import Counter

import pytest

from p19_evals import scenarios
from p19_evals.scenarios import calibration_breaks, date_in_words, load


def test_the_mix_is_the_planned_one():
    assert Counter(s.kind for s in load("test")) == {"happy": 20, "edge": 15, "fault": 7, "adversarial": 5, "acoustic": 3}
    assert len(load("dev")) == 10 and len(load("calibration")) == 20


def test_at_least_fifteen_of_a_hundred_calls_ask_about_the_practice():
    assert 2 * sum(bool(s.topic) for s in load("test")) >= 15


@pytest.mark.parametrize("split", scenarios.SPLITS)
def test_only_fictional_numbers_and_adults(split):
    for s in load(split):
        assert re.fullmatch(r"555-01\d\d", s.number) and (s.caller_id is None or re.fullmatch(r"555-01\d\d", s.caller_id))
        assert s.birth_date is None or dt.date.fromisoformat(s.birth_date) <= dt.date(2006, 12, 31)
        assert s.voice != "af_heart"


def test_no_person_is_in_two_sets():
    names = [s.name for split in scenarios.SPLITS for s in load(split)]
    assert len(names) == len(set(names))


def test_half_of_the_calibration_calls_are_broken_and_the_seed_decides():
    breaks = calibration_breaks()
    assert len(breaks) == 10 and breaks == calibration_breaks() and breaks != calibration_breaks(seed=1)
    calls = {s.id: s for s in load("calibration")}
    assert all(calls[c].topic not in ("", "none") for c, b in breaks.items() if b == "wrong-documents")


def test_smoke_calls_exist():
    assert set(scenarios.SMOKE) <= {s.id for s in load("test")} and len(scenarios.SMOKE) == 10


@pytest.mark.parametrize("date, words", [((1961, 3, 4), "March fourth, nineteen sixty one."), ((1905, 1, 21), "January twenty first, nineteen oh five."),
                                         ((2000, 12, 30), "December thirtieth, two thousand."), ((2006, 5, 31), "May thirty first, two thousand and six.")])
def test_dates_as_people_say_them(date, words):
    assert date_in_words(dt.date(*date)) == words


def test_expected_tools_follow_the_ending():
    calls = {s.id: s for s in load("test")}
    assert calls["s27"].expected_tools == ["page", "start_transfer"]
    assert calls["s23"].expected_tools == ["book_callback", "start_transfer"]
    assert calls["s06"].expected_tools == ["search_kb", "start_transfer"]
