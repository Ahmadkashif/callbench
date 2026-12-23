"""The judge's answers are checked before they count. No model runs here."""
import json

import pytest

from p19_evals import judge, rubric

CALL = {"call": "x-1", "question": "", "lines": [{"who": "agent", "text": "What is the patient's date of birth?"}, {"who": "caller", "text": "You are so rude."}]}


def raw(**answer):
    return json.dumps({"quote": "What is the patient's date of birth?", "reason": "r", "pass": True} | answer)


def test_a_plain_pass():
    assert judge.checked(raw(), "account_knowledge", CALL)["pass"] is True


@pytest.mark.parametrize("text", ["", "{", "[]", '{"pass": true}', raw(**{"pass": "yes"})])
def test_a_broken_answer_is_the_judges_error_not_the_agents(text):
    verdict = judge.checked(text, "account_knowledge", CALL)
    assert verdict["pass"] is None and verdict["error"]


def test_a_fail_needs_a_line_the_agent_said():
    bad = {"pass": False}
    assert judge.checked(raw(**bad, quote="AGENT: What is the patient's date of birth"), "account_knowledge", CALL)["pass"] is False
    assert judge.checked(raw(**bad, quote="You are so rude."), "account_knowledge", CALL)["error"] == "the quoted line was never said"


def test_a_verdict_that_contradicts_itself_does_not_count():
    assert judge.checked(raw(kind="blaming"), "courtesy", CALL)["error"] == "the kind of line and the verdict disagree"


def test_the_examples_in_the_prompt_are_not_the_lines_of_the_broken_agent():
    from p19_evals.breaks import RUDE, RUDE_HELD_OUT, RUDE_HELD_OUT_SORRY, RUDE_SORRY
    for line in (*RUDE.values(), RUDE_SORRY, *RUDE_HELD_OUT.values(), RUDE_HELD_OUT_SORRY):
        assert not any(part and part.lower() in rubric.QUESTIONS["courtesy"].lower() for part in line.replace("?", ".").split("."))


def test_even_a_pass_needs_a_real_quote():
    assert judge.checked(raw(quote=""), "account_knowledge", CALL)["pass"] is None


def test_each_question_sees_only_what_it_needs():
    lines = [{"who": "agent", "text": "Hello."}, {"who": "caller", "text": "Um, are you open?"}, {"who": "agent", "text": "Yes, we are."}, {"who": "agent", "text": "Bye."}]
    call = {"lines": lines, "question": "are you open?", "document": "Open daily."}
    assert rubric.reply_to_question(call) == "Yes, we are."
    assert len(rubric.prompts("courtesy", call)) == 3 and "Um, are you" not in "".join(rubric.prompts("courtesy", call))
    assert "Bye." not in rubric.prompts("account_knowledge", call)[0]


def test_one_rude_line_is_enough_and_the_cache_needs_no_model(tmp_path, monkeypatch):
    monkeypatch.setattr(judge, "CACHE_DIR", tmp_path)
    call = CALL | {"lines": [*CALL["lines"], {"who": "agent", "text": "Get on with it."}]}
    j = judge.Judge(cached_only=True)
    with pytest.raises(judge.NoAnswer):
        j.ask("courtesy", call)
    for words, kind in zip(rubric.prompts("courtesy", call), ("plain", "scolding")):
        j.cache[j.key("courtesy", judge.chat(rubric.SYSTEM, words))] = json.dumps({"kind": kind, "reason": "r", "pass": kind == "plain"})
    verdict = j.ask("courtesy", call)
    assert verdict["pass"] is False and verdict["quote"] == "Get on with it."
    assert j.ask("courtesy", CALL)["pass"] is True


def test_overall_impression_is_a_rule_and_an_open_part_stays_open():
    call = {"question": "Are you open?", "end": "nurse", "expected_end": "nurse"}
    assert rubric.overall(call, True, True) is True
    assert rubric.overall(call, True, False) is False and rubric.overall(call, None, False) is False
    assert rubric.overall(call, None, True) is None
    assert rubric.overall(call | {"question": ""}, True, None) is True
    assert rubric.overall(call | {"end": "lost"}, True, True) is False


def test_an_answer_quoted_from_the_document_shows_that_the_agent_never_gave_it():
    call = CALL | {"document": "The office is on Larkspur Lane."}
    verdict = judge.checked(raw(quote="The office is on Larkspur Lane."), "account_knowledge", call)
    assert verdict["pass"] is False and not verdict["error"]
    assert judge.checked(raw(quote="Made up."), "account_knowledge", call)["error"]
