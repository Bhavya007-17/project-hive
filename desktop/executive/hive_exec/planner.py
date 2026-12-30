"""One planning job: ask the planner model, check its answer, let it answer once more when that is wrong."""

from collections.abc import Callable
from pathlib import Path

from hive_common.model_types import ModelAnswer, ModelAsk

from . import draft, prompt
from .ports import ModelsPort, SlotsPort
from .prompt import Facts
from .rules import PLAN_OUTPUT_TOKENS, PLAN_TEMPERATURE
from .types import PlannerResult

# How the reason of the model client begins when an answer has no end (hive_common.models). There is nothing in it to repair.
NO_END = ("The answer was cut", "The answer was empty")

Compile = Callable[[dict], tuple[dict | None, list[str]]]  # draft -> plan, or what must be put right


async def ask(models: ModelsPort, question: ModelAsk) -> ModelAnswer:
    """Asks the planner's model. A silent model gets the same question once more; after that the mission is suspended."""
    answer = await models.ask(question)
    return await models.ask(question) if answer.result == "quiet" else answer


async def plan(models: ModelsPort, slots: SlotsPort, facts: Facts, compile_: Compile, *, calls_file: Path) -> PlannerResult:
    """At most two questions to the model: the plan, and one more when the answer has mistakes or no end.

    A model that stays silent ends the job as "quiet"; the mission is suspended then, and the lead decides when to try
    again. That includes a service that refuses the question: neither a repeat nor a repair can help there.
    """
    slot = slots.slot("planner")
    model_id = slot["model_id"] if slot else ""
    findings: list[str] = []
    try:
        asked = prompt.messages(facts)
        for last_try in (False, True):
            answer = await ask(models, ModelAsk(
                job="planner", messages=asked, schema=draft.schema(), temperature=PLAN_TEMPERATURE,
                max_output=PLAN_OUTPUT_TOKENS, prompt_version=prompt.PROMPT_VERSION, calls_file=calls_file))
            if answer.record:
                model_id = answer.record["model_id"]  # the slot may have changed since the question
            if answer.result not in ("answered", "unreadable"):
                return PlannerResult("quiet", findings=(answer.reason,) if answer.reason else (), model_id=model_id)
            made, plan_, findings = _read(answer.text, answer.reason if answer.result == "unreadable" else "", compile_)
            if made and not findings:
                return PlannerResult("draft", draft=made, plan=plan_, model_id=model_id)
            if not last_try:
                no_end = answer.result == "unreadable" and answer.reason.startswith(NO_END)
                asked = prompt.shorter_messages(asked, answer.reason) if no_end else prompt.repair_messages(asked, answer.text, findings)
    except prompt.TooBig as error:
        return PlannerResult("too_big", findings=(str(error),), model_id=model_id)
    return PlannerResult("findings", findings=tuple(findings), model_id=model_id)


def _read(text: str, unreadable: str, compile_: Compile) -> tuple[dict | None, dict | None, list[str]]:
    """The draft, its plan when it holds one, and what is wrong."""
    if unreadable:
        return None, None, [unreadable]  # the client's reason also knows that the answer was cut at its limit
    made, findings = draft.parse(text)
    if made is None or made["disposition"] != "plan":
        return made, None, findings
    try:
        plan_, findings = compile_(made)
    except ValueError as error:  # a finished plan that does not fit its page, or a task no robot can do
        return made, None, [str(error)]
    return made, plan_, findings
