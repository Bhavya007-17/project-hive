import asyncio
import inspect
import json
import sys
from pathlib import Path

import pytest
from hive_common import models as model_client
from hive_common.model_types import ModelAnswer

from hive_exec import draft, planner, prompt
from hive_exec.compile import compile_plan
from hive_exec.rules import PLAN_OUTPUT_TOKENS, PLAN_TEMPERATURE
from hive_exec.testing import build
from hive_exec.testing.fakes import FakeModels, FakeSlots

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import facts, fleet, frame_of, plan_1
from test_prompt import facts_of


def compiled(made):
    return compile_plan(made, frame_of(plan_1()), fleet(), facts())


def answers(*pages_or_texts) -> list[ModelAnswer]:
    return [ModelAnswer("answered", text=p if isinstance(p, str) else json.dumps(p)) for p in pages_or_texts]


def run(models, *, facts_=None, compile_=compiled, slots=None):
    return asyncio.run(planner.plan(models, slots or FakeSlots(), facts_ or facts_of(), compile_, calls_file=Path("m12/calls/executive.jsonl")))


def good() -> dict:
    return build.derive_draft(plan_1())


def without_landing() -> dict:
    page = good()
    page["tasks"] = page["tasks"][:-1]
    return page


def test_a_good_answer_is_taken_at_once():
    models = FakeModels(answers(good()))
    result = run(models)
    assert (result.kind, result.draft, result.findings) == ("draft", good(), ())
    assert result.plan["tasks"] == plan_1()["tasks"]
    assert result.model_id == build.slot("planner")["model_id"]
    [(_, ask)] = models.calls
    assert (ask.job, ask.schema, ask.max_output, ask.prompt_version) == ("planner", draft.schema(), PLAN_OUTPUT_TOKENS, prompt.PROMPT_VERSION)
    assert (ask.calls_file, ask.temperature) == (Path("m12/calls/executive.jsonl"), PLAN_TEMPERATURE)


@pytest.mark.parametrize("bad, said", [
    ("Sure, I will do that.", "The answer is not one JSON object."),
    (without_landing(), "The plan ends with the drone in the air"),
])
def test_a_wrong_answer_is_repaired_once(bad, said):
    models = FakeModels(answers(bad, good()))
    result = run(models)
    assert result.kind == "draft" and result.plan["tasks"] == plan_1()["tasks"]
    first, second = (ask.messages for _, ask in models.calls)
    assert second[:2] == first and second[2]["role"] == "assistant"
    assert said in second[3]["content"]


def test_a_check_that_does_not_exist_is_repaired_and_does_not_end_the_job():
    page = good()
    page["tasks"][3]["success"][0]["pred"] = "delivered"
    models = FakeModels(answers(page, good()))
    assert run(models).kind == "draft"
    assert "'delivered' is not in the list executive:check" in models.calls[1][1].messages[3]["content"]


def test_wrong_twice_ends_with_the_findings_of_the_last_answer():
    models = FakeModels(answers("{}", without_landing()))
    result = run(models)
    assert result.kind == "findings" and result.plan is None
    assert len(result.findings) == 1 and "The plan ends with the drone in the air" in result.findings[0]
    assert len(models.calls) == 2


@pytest.mark.parametrize(("text", "reason"), [
    ('{"schema": "hive.pl', "The answer was cut at 16000 tokens."), ("(no text)", "The answer was empty.")])
def test_an_answer_that_came_to_no_end_is_asked_again_and_shorter(text, reason):
    """Half an answer is nothing to correct. The question comes again, with the reason and the wish for a shorter way."""
    models = FakeModels([ModelAnswer("unreadable", text=text, reason=reason), *answers(good())])
    assert run(models).kind == "draft"
    first, second = (ask.messages for _, ask in models.calls)
    assert [message["role"] for message in second] == ["system", "user"] and second[0] == first[0]
    added = second[1]["content"].removeprefix(first[1]["content"])
    assert added != second[1]["content"] and reason in added and "short" in added and "hive.pl" not in added


def test_the_two_reasons_for_a_shorter_way_are_those_of_the_model_client():
    said = inspect.getsource(model_client)
    assert all(f'reason="{reason}' in said or f'reason=f"{reason}' in said for reason in planner.NO_END)


@pytest.mark.parametrize("how", ["refused", "dropped"])
def test_a_question_that_the_service_does_not_take_is_not_repeated(how):
    models = FakeModels([ModelAnswer(how, reason="The key is not valid."), *answers(good())])
    result = run(models)
    assert (result.kind, result.findings) == ("quiet", ("The key is not valid.",))
    assert len(models.calls) == 1


def test_a_silent_model_is_asked_the_same_once_more():
    models = FakeModels([ModelAnswer("quiet", reason="No answer within 180 s."), *answers(good())])
    assert run(models).kind == "draft"
    (_, first), (_, again) = models.calls
    assert first == again


def test_a_model_that_stays_silent_ends_the_job_after_its_one_repeat():
    models = FakeModels([ModelAnswer("quiet"), ModelAnswer("quiet", reason="No answer within 180 s."), *answers(good())])
    result = run(models)
    assert (result.kind, result.findings) == ("quiet", ("No answer within 180 s.",))
    assert len(models.calls) == 2


def test_a_model_that_falls_silent_in_the_repair_is_asked_once_more_too():
    silent = ModelAnswer("quiet")
    assert run(FakeModels([*answers("{}"), silent, *answers(good())])).kind == "draft"
    assert run(FakeModels([*answers("{}"), silent, silent])).kind == "quiet"


@pytest.mark.parametrize("disposition", ["clarify", "reject", "answer"])
def test_an_answer_without_a_plan_is_not_compiled(disposition):
    page = {"schema": draft.PAGE, "disposition": disposition, "words": "Which box do you mean?"}
    if disposition == "clarify":
        page["choices"] = ["The red one", "Any box"]

    def never(made):
        raise AssertionError("There is nothing to compile.")

    result = run(FakeModels(answers(page)), compile_=never)
    assert (result.kind, result.draft, result.plan) == ("draft", page, None)


def test_a_plan_that_does_not_fit_its_page_goes_back_to_the_model():
    def broken(made):
        raise ValueError("No robot can do t14. rover-01: Its skill pick is paused.")

    models = FakeModels(answers(good(), good()))
    result = run(models, compile_=broken)
    assert result.findings == ("No robot can do t14. rover-01: Its skill pick is paused.",)
    assert "Its skill pick is paused." in models.calls[1][1].messages[3]["content"]


def test_facts_that_do_not_fit_are_not_sent():
    models = FakeModels()
    result = run(models, facts_=facts_of(messages=[{"words": "a" * 200_000}]))
    assert result.kind == "too_big" and len(result.findings) == 1
    assert models.calls == []


def test_without_a_record_or_a_slot_the_model_has_no_name():
    assert run(FakeModels(answers(good())), slots=FakeSlots([])).model_id == ""
