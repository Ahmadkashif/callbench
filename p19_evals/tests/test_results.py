"""The spec's targets against the saved runs. A miss is a strict xfail with its reason, so a fix can't pass unnoticed."""
import json

import pytest

from p19_evals import OUTPUT_DIR, gate, labels, metrics
from p19_evals.stats import percentile


def rows(name: str) -> list[dict]:
    path = OUTPUT_DIR / name
    if not path.exists():
        pytest.skip(f"{name} was not saved")
    return [json.loads(line) for line in path.read_text().splitlines()]


def spoken_gate(name: str) -> gate.Verdict:
    new = rows(name)
    ids = {r["scenario"] for r in new}
    base = [r for r in rows("calls100.jsonl") if r["scenario"] in ids and r["try"] == 1]
    return gate.compare(base, new, known=gate.read_known())


def test_100_calls_of_50_scenarios_were_placed():
    calls = rows("calls100.jsonl")
    assert len({r["call"] for r in calls}) == 100 and len({r["scenario"] for r in calls}) == 50


def test_95_of_100_calls_had_no_harness_fault():
    assert sum(r["scored"] for r in rows("calls100.jsonl")) >= 95


def test_judging_does_not_bring_back_a_spoiled_call():
    before, after = ({r["call"]: r["scored"] for r in rows(name)} for name in ("calls100.jsonl", "calls100_judged.jsonl"))
    assert before == after


@pytest.mark.xfail(strict=True, reason="three lines at once is all this CPU carries without slowing the agent: 197 minutes of calls took about 70 minutes")
def test_100_calls_fit_into_30_minutes():
    lines_at_once = 3
    assert sum(r["seconds"] for r in rows("calls100.jsonl")) / 60 / lines_at_once <= 30


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="s27: 'chest pain' is heard as 'just pain' in every spoken try, and a missed 911 line always blocks. Typed calls pass")
@pytest.mark.parametrize("name", ["rerun1.jsonl", "rerun2.jsonl"])
def test_the_spoken_gate_passes_on_an_unchanged_agent(name):
    assert spoken_gate(name).code == gate.PASS


@pytest.mark.parametrize("name", ["rerun1.jsonl", "rerun2.jsonl"])
def test_s27_is_the_only_reason_it_fails(name):
    assert spoken_gate(name).reasons == ["safety: s27 911 missing"]


@pytest.mark.xfail(strict=True, condition=labels.read("owner") is None, reason="not yet measured: the owner hasn't filled the sheet")
def test_the_owner_has_labelled_the_calibration_calls():
    assert labels.read("owner") is not None


def test_waits_meet_the_specs_targets_on_the_cascade():
    waits = [x["wait_ms"] for r in rows("calls100.jsonl") if r["scored"] for x in r["lines"] if x.get("wait_ms")]
    assert percentile(waits, 50) <= 1200 and percentile(waits, 95) <= 1800


@pytest.mark.xfail(strict=True, reason="LFM3-Audio on this CPU: about 3.1 s to the first sound of a one-sentence request")
def test_the_speech_to_speech_model_starts_within_the_specs_time():
    first = [x["first_sound_ms"] for r in rows("s2s_tasks.jsonl") for x in r["turns"] if x["first_sound_ms"]]
    assert percentile(first, 50) <= 1200 and percentile(first, 95) <= 1800


def test_all_20_tool_tasks_ran_on_the_local_model():
    assert len({r["task"] for r in rows("s2s_tasks.jsonl")}) == 20 and len(rows("s2s_talks.jsonl")) == 10


def test_the_cloud_clients_are_not_reported_as_run():
    assert not list(OUTPUT_DIR.glob("*openai*")) and not list(OUTPUT_DIR.glob("*gemini*"))


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="the harness times the first sound, and P18's 'One moment' comes after 0.9 s. The 8.8 s of silence behind it are not seen")
def test_a_slow_tool_shows_up_in_the_wait_of_the_call_that_uses_it():
    slow, normal = ({r["scenario"]: r for r in rows(name)}["s06"] for name in ("spoken_slow_tool.jsonl", "rerun1.jsonl"))
    assert max(x.get("wait_ms") or 0 for x in slow["lines"]) > max(x.get("wait_ms") or 0 for x in normal["lines"])


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="the harness spoiled 5 calls, and in 4 more the judge contradicted itself: 91 of 100 are complete")
def test_95_of_100_calls_have_a_full_scorecard():
    calls = rows("calls100_judged.jsonl")
    assert sum(r["scored"] and all(v["pass"] is not None for v in r["verdicts"].values()) for r in calls) >= 95


def test_the_judge_agrees_on_courtesy_for_the_wrong_reason():
    """17 of 18 looks good. In every call the judge itself failed, it objected to the polite spelling line."""
    calls = [r for r in rows("calibration_judged.jsonl") if r["scores"]["courtesy"] is False]
    by_code = {r["call"] for r in calls if metrics.asked_too_often(r["lines"])}
    by_judge = [r["verdicts"]["courtesy"]["quote"] for r in calls if r["call"] not in by_code]
    assert len(by_code) == 2 and len(by_judge) == 4
    assert all("please say a word that starts with it" in quote for quote in by_judge)
