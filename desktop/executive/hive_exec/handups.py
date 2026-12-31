"""Who answers the question of an agent: a fresh fact, a look by another robot, the model, and last the lead."""

import json
import logging
from pathlib import Path

from hive_common import pages
from hive_common.model_types import ModelAsk

from . import envelope, planner, repair, worldq
from .ctx import Ctx
from .errors import Refused
from .events import HandUpModelDone
from .margins import Margins
from .ports import ModelsPort
from .prompt import box_line, zone_line
from .rules import RELATION_CONFIDENCE
from .types import AttemptRec, MissionView, PlanFrame

log = logging.getLogger(__name__)

PROMPT_VERSION = "hand-up@1"
MODEL_OUTPUT_TOKENS = 300  # one or two sentences of at most 300 characters, and the JSON around them
WORDS_MAX = 300  # hive.answer/v1, words

_PLACES = ("on", "in", "held_by")  # list perception:relation
# The facts that can settle a question, for the questions whose list entry says settled_by "look".
_SETTLES = {
    "which_object": ("color",), "result_not_seen": _PLACES, "facts_disagree": ("color", *_PLACES),
    "fact_too_weak": ("color", *_PLACES), "cannot_see_it": ("color", *_PLACES),
}
_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["kind", "words"],
    "properties": {"kind": {"type": "string", "enum": ["clarify", "give_up", "ask_the_lead"]},
                   "words": {"type": "string", "minLength": 1, "maxLength": WORDS_MAX}},
}
_SYSTEM = """You answer one question of a robot's agent in a mission. Use only the facts below. Never invent a place or a thing.
Answer with JSON: {"kind": ..., "words": ...}.
clarify: the words say in one or two short sentences where the robot shall go or search next. Name only places from the facts.
give_up: the facts show that nothing is left to try. The words say why.
ask_the_lead: the facts are not enough. The words say what is missing."""


async def settle(ctx: Ctx, attempt_id: str) -> None:
    """One step toward the answer. Without one the question stays open for the lead, who sees it as long as it is open."""
    attempt = ctx.state.attempts.get(attempt_id)
    if attempt is None or not _asks(attempt) or _look_on_its_way(ctx, attempt_id):
        return
    asked = attempt.hand_up
    question = asked.get("question")
    if question in _SETTLES:
        facts = await _facts(ctx, attempt)
        looked = ctx.mem.hand_looks.pop(attempt_id, None)
        if answer := by_code(attempt, facts, ctx.margins, ctx.clock.now()):
            from . import dispatch  # package `engine`; a step function of another package

            await dispatch.send_answer(ctx, attempt_id, answer)
            return
        if looked is None and await _send_look(ctx, attempt):
            return
    ctx.mem.waits[f"handup:{attempt_id}"] = ctx.clock.mono()  # from here on the model or the lead has it
    if question == "where_next" and not asked["irreversible_next"]:
        ctx.start_job(f"handup:{attempt_id}", _model_job(ctx, attempt, await _world_in_words(ctx)))


def by_code(attempt: AttemptRec, facts: list[dict], margins: Margins, now: float) -> dict | None:
    """The answer when exactly one of `facts` holds: observed, sure, and newer than the question or fresh by its margin.

    `facts` are the beliefs that could settle the question. Before a grasp, a release or a place only a fact that is newer
    than the question counts, because then only a look or the lead may answer (list executive:question_kind).
    """
    if len(facts) != 1:
        return None
    fact, asked = facts[0], attempt.hand_up or {}
    age = now - fact["captured_at"]
    margin = "M-age-relation" if fact["relation"] else "M-age-box"
    fresh = not asked.get("irreversible_next") and age <= margins.number(margin, attempt.robot_id)
    if fact["state"] != "observed" or fact["confidence"] < RELATION_CONFIDENCE or not fact["observation_ids"]:
        return None
    if not (fresh or fact["captured_at"] > attempt.state_at):
        return None
    newest = fact["observation_ids"][0]
    who = fact["seen_by"][0].split("-")[0] if fact["seen_by"] else "robot"
    answer = {"schema": "hive.answer/v1", "answer_id": _answer_id(attempt),
              "attempt_id": attempt.attempt_id, "kind": "clarify", "answered_by": "code",
              "words": f"{_claim(fact, asked.get('question'))} The {who} saw it {max(age, 0):.0f} s ago."[:WORDS_MAX],
              "observation_ids": [newest]}
    return pages.check(answer)


async def by_model(models: ModelsPort, facts: str, hand_up: dict, *, attempt_id: str | None = None,
                   calls_file: Path | None = None) -> tuple[str, dict | None]:
    """One question to the planner's model, with sentences only. Returns answered, passed or quiet, and the kind and words.

    `attempt_id` and `calls_file`: the attempt that asks, and where the record of the call is kept (hive.model_call/v1).
    """
    asked = {key: hand_up[key] for key in ("question", "words", "about", "tried", "known", "missing", "suggestion") if key in hand_up}
    messages = [{"role": "system", "content": _SYSTEM},
                {"role": "user", "content": f"Facts:\n{facts}\n\nThe question, written by the robot's agent:\n{json.dumps(asked, ensure_ascii=False)}"}]
    answer = await planner.ask(models, ModelAsk(
        job="planner", messages=messages, schema=_SCHEMA, max_output=MODEL_OUTPUT_TOKENS, prompt_version=PROMPT_VERSION,
        attempt_id=attempt_id, calls_file=calls_file))
    if answer.result == "quiet":
        return "quiet", None
    said = answer.data if answer.result == "answered" else None
    words = said.get("words") if isinstance(said, dict) else None
    if not isinstance(words, str) or not words.strip() or said.get("kind") not in ("clarify", "give_up"):
        return "passed", None
    return "answered", {"kind": said["kind"], "words": words.strip()[:WORDS_MAX]}


def check_lead_answer(state: MissionView, attempt_id: str, answer: dict) -> None:
    attempt = state.attempts.get(attempt_id)
    if attempt is None or not _asks(attempt):
        raise Refused("wrong_state", "This robot asks nothing now.")
    if answer["kind"] not in ("retry", "clarify", "give_up") or answer["answered_by"] != "lead":
        raise Refused("wrong_state", "The lead can allow more tries, name the missing fact, or let the robot give up.")
    if answer["kind"] == "retry" and not 1 <= answer.get("extra_tries", 0) <= 3:
        raise Refused("wrong_state", "Say how many more tries the robot gets: 1, 2 or 3.")
    if answer["kind"] == "clarify" and not answer.get("words", "").strip():
        raise Refused("wrong_state", "Write the fact that the robot asked for.")


def _asks(attempt: AttemptRec) -> bool:
    """awaiting_grant is answered with the right itself, `failed` is no question, and a cancel ends the question."""
    asked = attempt.state == "input_required" and bool(attempt.hand_up) and attempt.hand_up["kind"] in ("retriable", "unsure")
    return asked and not attempt.cancel_asked


def _answer_id(attempt: AttemptRec) -> str:
    """One id for one question. A number that starts again with the Executive could name an answer the agent already has."""
    return f"ans-{attempt.attempt_id.replace('.', '-')}-{attempt.state_at * 1000:.0f}"


def _look_on_its_way(ctx: Ctx, attempt_id: str) -> bool:
    flight = ctx.state.tasks.get(ctx.mem.hand_looks.get(attempt_id, ""))
    return flight is not None and flight.state in ("waiting", "running", "interrupted")


async def _facts(ctx: Ctx, attempt: AttemptRec) -> list[dict]:
    """What shared perception believes about the things in the question, as far as it can settle this question."""
    question, found = attempt.hand_up["question"], []
    color = _goal_color(ctx.state)
    for name in attempt.hand_up.get("about", []):
        thing = await worldq.find_named(ctx.world, name, 0.0)
        for belief in thing["beliefs"] if thing else []:
            if (belief["property"] or belief["relation"]) not in _SETTLES[question]:
                continue
            if question != "which_object" or belief["value"] == color:  # a box that is not red does not say which one is
                found.append(belief)
    return found


def _goal_color(state: MissionView) -> str | None:
    checks = state.goal_pins or (state.plan or {}).get("goal_checks", [])
    return next((check["args"][1] for check in checks if check["pred"] == "color" and not check.get("negate")), None)


def _claim(fact: dict, question: str | None) -> str:
    subject, value = fact["subject"], fact["value"]
    if question == "which_object":
        return f"{subject} is the {value} one."
    if fact["relation"]:
        return f"{subject} is {fact['relation'].replace('_', ' ')} {value}."
    return f"{subject} is {value.replace('_', ' ')}."  # not_red


async def _send_look(ctx: Ctx, attempt: AttemptRec) -> bool:
    """Another robot looks, when the operator allowed a look and its budget is not spent. False: no look can be made."""
    from . import dispatch, intake, leases  # step functions of other packages

    state, live = ctx.state, intake.live_cards(ctx.fleet)
    plan = repair.look_plan(state, attempt, _frame(ctx), live) if state.state == "executing" else None
    if plan is None:
        return False
    change = envelope.classify_change(state.plan, plan, envelope.ran_before(state))
    if change != "extra_look" or not envelope.fits(change, state.allow, state.budgets):
        return False
    _, known = await intake.known_now(ctx)
    if changed := dispatch.changed_inputs(ctx):  # code never approves the change of a person; the next goal that is due asks the lead
        log.warning("No robot looks for %s. %s", attempt.attempt_id, dispatch.no_longer_holds(changed))
        return False
    if why_not := intake.wrong_now(plan, live, known):
        log.warning("No robot looks for %s, because the plan with the look does not pass its check: %s", attempt.attempt_id, why_not)
        return False
    words = f"Another robot looks first, so {attempt.robot_id} gives the right to move back."
    for grant in [g for g in state.grants.values() if g.holder == attempt.attempt_id and g.resource == "motion" and g.state == "held"]:
        await leases.revoke(ctx, grant.grant_id, words)
    flight = [task["task_id"] for task in plan["tasks"] if task["task_id"] not in state.tasks]
    await intake.propose(ctx, plan, by_envelope=True, words=plan["change"]["words"])
    # The answer waits for the landing, the last task of the flight: after the answer the robot that asked moves again.
    ctx.mem.hand_looks[attempt.attempt_id] = flight[-1]
    return True


def _frame(ctx: Ctx) -> PlanFrame:
    """The frame of the approved plan. When an input changed since, the send of the next goal voids the approval."""
    state, versions = ctx.state, ctx.state.plan["versions"]
    shown = ctx.mem.replies.get("newest_plan") or {}
    newest = max(p["plan_version"] for p in (state.plan, state.proposed, shown) if p and p.get("mission_id") == state.mission_id)
    return PlanFrame(state.mission_id, newest + 1, ctx.clock.now(), state.words, versions["margins_version"], versions["zones_hash"],
                     versions["planner"], versions["agent_models"])


async def _world_in_words(ctx: Ctx) -> str:
    """What the model may know: the goal, the zones, the boxes and the finished tasks, one sentence a line."""
    _, boxes = await worldq.find_boxes(ctx.world, 0.0)
    done = [f"{task_id} is done: {rec.task['words']}" for task_id, rec in ctx.state.tasks.items() if rec.state == "done"]
    return "\n".join([f"The goal of the operator: {ctx.state.words}", *map(zone_line, ctx.mem.zones), *map(box_line, boxes), *done])


async def _model_job(ctx: Ctx, attempt: AttemptRec, facts: str) -> HandUpModelDone:
    calls = ctx.settings.missions_dir / ctx.state.mission_id / "calls" / "executive.jsonl"
    result, said = await by_model(ctx.models, facts, attempt.hand_up, attempt_id=attempt.attempt_id, calls_file=calls)
    if said is None:
        return HandUpModelDone(attempt.attempt_id, result)
    answer = {"schema": "hive.answer/v1", "answer_id": _answer_id(attempt), "attempt_id": attempt.attempt_id, "answered_by": "model", **said}
    return HandUpModelDone(attempt.attempt_id, result, pages.check(answer))
