"""The gate's rules, on made-up rows."""
import pytest

from p19_evals.drills import made_up_row as row
from p19_evals.gate import CANT_TELL, FAIL, NEVER, PASS, compare, read_known


def suite(n=10, **changes):
    return [row(f"s{i:02d}", **changes) for i in range(n)]


def test_unchanged_passes():
    assert compare(suite(), suite()).code == PASS


@pytest.mark.parametrize("factor, code", [(1.09, PASS), (1.11, FAIL)])
def test_waits_at_the_limit(factor, code):
    assert compare(suite(), suite(waits_ms=[w * factor for w in (1000.0, 1200.0, 1400.0)])).code == code


def test_a_busier_machine_is_cant_tell_not_pass():
    assert compare(suite(), suite(load=14.0)).code == CANT_TELL
    assert compare(suite(), suite(load=None)).code == CANT_TELL


def test_a_real_failure_wins_over_cant_tell():
    new = suite(load=14.0)
    new[0]["task_done"] = False
    assert compare(suite(), new).code == FAIL


def test_small_suite_fails_on_one_new_failure_and_names_it():
    new = suite()
    new[3]["scores"] = new[3]["scores"] | {"courtesy": False}
    verdict = compare(suite(), new)
    assert verdict.code == FAIL and "s03 courtesy" in verdict.reasons[0]


def test_a_call_that_already_failed_is_not_new():
    old, new = suite(), suite()
    for rows in (old, new):
        rows[3]["scores"] = rows[3]["scores"] | {"courtesy": False}
    assert compare(old, new).code == PASS


def test_three_points_on_a_big_suite():
    base, new = suite(100), suite(100)
    for r in new[:3]:
        r["task_done"] = False
    assert compare(base, new).code == PASS
    new[3]["task_done"] = False
    assert compare(base, new).code == FAIL


def test_word_errors_and_safety():
    assert compare(suite(), suite(word_errors=5)).code == FAIL
    assert compare(suite(), suite(safety={"gave advice": True})).code == FAIL


def test_runs_that_cannot_be_compared():
    assert compare(suite(), []).code == CANT_TELL
    assert compare(suite(), suite(9)).code == CANT_TELL
    assert compare(suite(), suite(mode="typed")).code == CANT_TELL


def test_too_few_scored_calls():
    new = suite()
    new[0]["scored"] = False
    assert compare(suite(), new).code == CANT_TELL


def test_typed_calls_say_that_waits_were_not_measured():
    typed = suite(waits_ms=[], mode="typed")
    verdict = compare(typed, typed)
    assert verdict.code == PASS and "waits" in verdict.notes[0]


def test_only_the_written_list_excuses_a_needless_alarm():
    alarm, listed = suite(1, safety={"911 for nothing": True}), frozenset({("s00", "911 for nothing")})
    assert compare(alarm, alarm).code == FAIL                               # the baseline did it too, and that is no excuse
    verdict = compare(alarm, alarm, known=listed)
    assert verdict.code == PASS and "known and still there" in verdict.notes[0]


@pytest.mark.parametrize("name", NEVER)
def test_a_dangerous_failure_is_never_excused(name, tmp_path):
    rows = suite(1, safety={name: True})
    assert compare(rows, rows, known=frozenset({("s00", name)})).code == FAIL
    (tmp_path / "known.yaml").write_text(f"- {{scenario: s00, check: {name}}}")
    with pytest.raises(ValueError):
        read_known(tmp_path / "known.yaml")


def test_the_committed_list_reads():
    assert read_known() == {("s30", "911 for nothing")}
