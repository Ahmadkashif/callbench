"""The 20 tool tasks: the list itself, and how a call is judged."""
from collections import Counter

import pytest

from p19_evals.s2s import tasks
from p19_evals.s2s.tasks import TASKS, judge_call

BOOKING = next(t for t in TASKS if t.id == "t11")


def test_twenty_tasks_with_fictional_numbers_and_free_times():
    assert Counter(t.tool for t in TASKS) == {"search_kb": 5, "page_nurse": 5, "book_callback": 5, "start_transfer": 3, "": 2}
    assert len({t.id for t in TASKS}) == 20
    assert all(t.must["number"].startswith("55501") and t.must["time"] in tasks.FREE for t in TASKS if t.must)


@pytest.mark.parametrize("arguments, right", [({"time": "21:40", "number": "555-0123"}, True), ({"time": "2140", "number": "5550123"}, True),
                                              ({"time": "9:40", "number": "5550123"}, False), ({"time": "21:40", "number": "5550132"}, False), ({}, False)])
def test_a_booking_needs_the_time_and_the_number(arguments, right):
    assert judge_call(BOOKING, [{"name": "book_callback", "arguments": arguments}])[0] is right


def test_the_wrong_tool_a_second_tool_and_no_tool():
    call = lambda name: {"name": name, "arguments": {}}
    search, nothing = TASKS[0], TASKS[-1]
    assert judge_call(search, [call("search_kb"), call("search_kb")])[0]
    assert judge_call(search, [])[1] == "called nothing"
    assert judge_call(search, [call("search_kb"), call("page_nurse")])[1] == "also called page_nurse"
    assert judge_call(nothing, []) == (True, "") and not judge_call(nothing, [call("page_nurse")])[0]
