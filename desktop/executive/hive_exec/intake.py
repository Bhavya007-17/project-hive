"""The talk with the operator and the way of a plan: goal, questions, messages, approval, proposal and repair.

A handler looks first and writes last, so a refused request leaves no row in the log.
"""

import asyncio
import re
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import replace

from hive_common import plans

from . import cards, choose, draft, ending, envelope, flow, planner, predicates, prompt, recovery, repair, resume, worldq
from .compile import compile_plan, zones_hash
from .ctx import Ctx
from .errors import Refused, WorldDown
from .events import PlannerDone
from .fold import BUDGET_OF, failed_task_of_look
from .project import step_of
from .rules import ARENA_RULES, CHECKS_VERSION, ENVELOPE_NAME, ENVELOPE_RULES
from .shapes import DRIVING, FLYING, HOME_ZONE, PAD_ZONE, SEARCH_ZONE, arg, shape_of
from .types import THE_GOAL, AttemptRec, Card, Fleet, GrantRec, MissionView, Outcome, PlanFrame, PlannerResult, TaskRec, ValidateFacts
from .validate import check_plan

ORDER = ("rover", "mule", "drone")  # of the robots in contracts/mission/mission.jsonl; the digest of a plan depends on it
ROUNDS = 3  # hive.question/v1: round is at most 3
ROW_WORDS, CHOICE_WORDS = 300, 80  # hive.log_event/v1 and hive.question/v1
APPROVER, NEWEST_PLAN = "approver", "newest_plan"  # notes in mem.replies: who approved last, and the newest plan that was shown

# Goals


async def on_start(ctx: Ctx, request: dict) -> None:
    """Opens a mission. The planner is asked by the flow after this row."""
    state = ctx.state
    if state.request and state.request["request_id"] == request["request_id"]:
        return  # the same click again; it has its mission
    if state.state not in (None, "ended"):
        raise Refused("mission_running", f"Mission {state.mission_id} is still open. End it first.")
    if ctx.mem.composer_grant:
        raise Refused("calibration_running", "The Composer tests a robot now. Wait until the test is over.")
    if not ctx.fleet.composer_ok:
        raise Refused("robot_not_ready", "The Composer does not answer, so Hive does not know which robots may work.")
    robots = [card.robot_id for card in live_cards(ctx.fleet)]
    if not robots:
        raise Refused("robot_not_ready", "No robot is live. Approve a robot in the Composer first.")
    if why_not := ctx.planner_ok():
        raise Refused("planner_down", why_not)
    for robot_id in robots:
        if why_not := ctx.robot_ok(robot_id) or ctx.fleet.failed_check(robot_id):
            raise Refused("robot_not_ready", why_not)
    mission_id = ctx.ids.mission()
    try:
        opened = await ctx.world.call("open_mission", {"mission_id": mission_id, "robot_ids": robots})
    except WorldDown as error:
        raise Refused("robot_not_ready", str(error)) from error
    if opened["answer"]["code"] != "ok":
        raise Refused("robot_not_ready", opened["answer"]["sentence"] or "Shared perception could not open the mission.")
    _drop_planner(ctx)
    ctx.mem.map_session = opened["answer"]["map_session"]
    ctx.open_log(mission_id, opened["folder"])
    ctx.mem.planner_test_due = True  # after open_log: it starts new notes for the mission
    words = request["words"]
    said = words[0].lower() + words[1:] if words[1:2].islower() else words
    ctx.write("mission_created", _short(f"Mission {mission_id}: {said}"),
              operator_name=request["operator_name"], message=request)


async def on_question_answer(ctx: Ctx, answer: dict) -> None:
    question = ctx.state.question
    if ctx.state.state != "clarifying" or not question or question["question_id"] != answer["question_id"]:
        raise Refused("wrong_state", "This question is not open any more.")
    ctx.mem.replies[asked_note(answer["question_id"])] = question["words"]  # the answer alone may be only "yes"
    ctx.write("question_answered", _short(f"{answer['operator_name']} answered: {answer['words']}"),
              operator_name=answer["operator_name"], message=answer)


async def on_message(ctx: Ctx, message: dict) -> None:
    """Keeps the message. The fold decides when a planning round begins; a running attempt goes on to its end."""
    if ctx.state.state in (None, "ending", "ended"):
        raise Refused("wrong_state", "No mission is open that could use this message.")
    ctx.write("operator_message", _short(f"{message['operator_name']}: {message['words']}"),
              operator_name=message["operator_name"], message=message)
    if ctx.state.state in ("planning", "fresh_look"):
        _drop_planner(ctx)  # the running question does not hold this message, and its plan would close it unread
    elif ctx.state.state == "awaiting_approval" and ctx.mem.planner_busy:
        _drop_planner(ctx)
        with suppress(WorldDown):  # the old plan still waits, and the next click on it asks the planner again
            await ask_planner(ctx)


def asked_note(question_id: str) -> str:
    """Name of the note in mem.replies: the words of this question."""
    return f"question:{question_id}"


def _drop_planner(ctx: Ctx) -> None:
    if ctx.mem.planner_busy:
        ctx.drop_job("planner")
        ctx.mem.planner_gen += 1
        ctx.mem.planner_busy, ctx.mem.planning_for = False, None


# The approval


async def on_approval(ctx: Ctx, approval: dict) -> None:
    state, plan = ctx.state, ctx.state.proposed
    if state.state != "awaiting_approval" or plan is None:
        raise Refused("wrong_state", "No plan waits for an approval.")
    version, name, decision = plan["plan_version"], approval["operator_name"], approval["decision"]
    if (approval["plan_version"], approval["digest"]) != (version, plan["digest"]):
        raise Refused("plan_changed", f"This is not the newest plan. Look at plan version {version}.", version)
    if name == ENVELOPE_NAME:  # the fold would take it for an approval by code and leave out what the lead allows
        raise Refused("wrong_state", f"The name {ENVELOPE_NAME} stands for the approvals by code. Enter your own name.", version)
    if decision == "approve":
        if not approval.get("watcher_name", "").strip():
            raise Refused("wrong_state", "Name the person who stands at the physical stop.", version)
        if changed := await _changed_since(ctx, plan):
            if not ctx.mem.planner_busy:
                await ask_planner(ctx)
            raise Refused("plan_changed", _short(f"{changed} A new plan is being made."), version)
        ctx.mem.replies[APPROVER] = name
    _drop_planner(ctx)
    said = {"approve": "approved plan version {}.", "reject": "rejected plan version {}.", "edit": "wants plan version {} changed."}
    words = f"{name} {said[decision].format(version)} {approval.get('words', '')}"
    first = state.plan is None
    ctx.write("replan_approved" if state.agents_suspended else "plan_approved", _short(words), operator_name=name, message=approval)
    if decision != "reject":
        return  # after an edit the flow asks the planner; the words are a message by then
    if first:
        _end(ctx, "plan_rejected", f"{name} rejected the first plan.")
    elif failed := _failed(ctx.state):
        _, reason, happened = _what_failed(ctx.state, failed)
        _ask_lead(ctx, reason, f"{name} rejected plan version {version}.", happened, rec=failed)
    else:
        _ask_lead(ctx, None, f"Plan version {version} is dropped, and the work waits.")


async def _changed_since(ctx: Ctx, plan: dict) -> str | None:
    """What differs now from what the plan was made for, as a sentence. None when the plan still fits."""
    version, versions = plan["plan_version"], plan["versions"]
    live = live_cards(ctx.fleet)
    hashes = {card.robot_id: card.package_hash for card in live}
    needed = {t["robot_id"] for t in plan["tasks"] if "robot_id" in t} | {r for t in plan["tasks"] for r in t.get("person", {}).get("about", [])}
    if gone := sorted(needed - hashes.keys()):
        raise Refused("robot_not_ready", f"{gone[0]} is not live any more.", version)
    try:
        _, known = await known_now(ctx)
    except WorldDown as error:
        raise Refused("robot_not_ready", str(error), version) from error
    listed = [entry["robot_id"] for entry in versions["packages"]]
    now = {"packages": [{"robot_id": robot_id, "package_hash": hashes.get(robot_id, "")} for robot_id in listed],
           "margins_version": ctx.margins.version, "zones_hash": zones_hash(ctx.mem.zones), "agent_models": _agent_models(ctx, listed),
           "checks_version": CHECKS_VERSION, "arena_rules": ARENA_RULES, "envelope_rules": ENVELOPE_RULES}
    if other := next((key for key, value in now.items() if versions[key] != value), None):
        return f"{_CHANGED.get(other, 'The rules of the plan check')} changed after this plan was shown."
    return wrong_now(plan, live, known)


def wrong_now(plan: dict, live: list[Card], known: ValidateFacts) -> str | None:
    """The first thing that the check of a plan finds with what is known now, or None."""
    again = {task["task_id"] for task in plan["tasks"]}  # a repair may do finished tasks once more
    found = check_plan(plan, live, replace(known, done={t: task for t, task in known.done.items() if t not in again}))
    return found[0] if found else None


_CHANGED = {"packages": "The package of a robot", "margins_version": "The margins file", "zones_hash": "A zone",
            "agent_models": "The model of an agent"}


# Asking the planner


def live_cards(fleet: Fleet) -> list[Card]:
    """A card for each robot that is live and takes commands. A stopped robot counts: people re-arm after the approval."""
    found = [cards.card(r.record, r.package, r.heartbeat) for r in fleet.robots.values()
             if r.record and r.package and r.record["state"] == "live" and not r.record.get("no_commands")]
    place = {kind: number for number, kind in enumerate(ORDER)}
    return sorted(found, key=lambda card: (place.get(card.robot_id.split("-")[0], len(ORDER)), card.robot_id))


async def ask_planner(ctx: Ctx, recovery: tuple[str, str, str] | None = None) -> None:
    """Collects the facts and starts the planning job. Its answer comes back as PlannerDone."""
    state, live = ctx.state, live_cards(ctx.fleet)
    boxes, known = await known_now(ctx)
    if recovery is None:
        recovery = _failure(state, failed) if (failed := _failed(state)) else _goal_open(state)
    facts = prompt.Facts(
        goal_words=state.words, goal_pins=state.goal_pins, robots=live,
        zones=[*map(prompt.zone_line, ctx.mem.zones), *(f"{z}: {why}" for z, why in _ALWAYS.items() if z not in _names(ctx.mem.zones))],
        objects=_seen_now(state, boxes, known), done=[*prompt.true_now(state, known), *_nowhere(ctx, live)], open_tasks=_open_tasks(ctx),
        answers=[{"question": ctx.mem.replies.get(asked_note(a["question_id"]), "(not kept)"), "words": a["words"]} for a in state.answers],
        messages=state.messages, recovery=recovery, missing=ctx.mem.replies.get("not_seen", []) if state.agents_suspended else [])
    frame = _frame(ctx, live)

    def compile_(made: dict) -> tuple[dict | None, list[str]]:
        return compile_plan(made, replace(frame, made_at=ctx.clock.now()), live, known)

    test_due = ctx.mem.planner_test_due

    async def job(gen: int) -> PlannerDone:
        if test_due:
            planner_says, robots_say = await asyncio.gather(ctx.planner_check(), ctx.robots_check([card.robot_id for card in live]))
            if planner_says:
                return PlannerDone(gen, PlannerResult("check_failed", findings=(planner_says,)))
            if robots_say:
                return PlannerDone(gen, PlannerResult("robot_check_failed", findings=(robots_say,)))
            ctx.mem.planner_test_due = False  # here, not with the answer: a dropped question must not bring the test again
        calls = ctx.settings.missions_dir / frame.mission_id / "calls" / "executive.jsonl"
        return PlannerDone(gen, await planner.plan(ctx.models, ctx.slots, facts, compile_, calls_file=calls))

    _drop_planner(ctx)
    ctx.mem.planner_gen += 1
    ctx.mem.planner_busy = True
    ctx.start_job("planner", job(ctx.mem.planner_gen))


async def known_now(ctx: Ctx) -> tuple[list[dict], ValidateFacts]:
    """Every known box, and what a plan may count on now. Keeps the zones in the engine's notes."""
    asked = {"question": "get_zone", "name": "", "object_class": "", "color": "", "size": "", "relation": "", "other": "",
             "max_age_s": 0.0, "min_confidence": 0.0}
    ctx.mem.zones = sorted((await ctx.world.call("query", asked))["zones"], key=lambda zone: zone["name"])
    _, boxes = await worldq.find_boxes(ctx.world, 0.0)
    state = ctx.state
    beliefs = _since_the_loss(state, await worldq.relations(ctx.world, state.target, 0.0)) if state.target else []
    place, closed_on = _box_place(beliefs), None
    if state.target and place == "floor":
        place, closed_on = resume.box_by_the_jaws(ctx)
    flying = any(r.gateway and r.gateway.get("drone", {}).get("landed_state") == "in_air" for r in ctx.fleet.robots.values())
    return boxes, ValidateFacts(
        zones=frozenset(_ALWAYS) | _names(ctx.mem.zones), objects=_names(boxes),
        done={task_id: rec.task for task_id, rec in state.tasks.items() if rec.state == "done"}, goal_pins=state.goal_pins,
        margins=ctx.margins, target_known=_target_known(state, boxes), drone_flying=flying, box_place=place, closed_on=closed_on,
        pilot_used=_pilot_used(state), begun=frozenset(task_id for task_id, rec in state.tasks.items() if rec.attempt_id),
        running=frozenset(task_id for task_id, rec in state.tasks.items() if rec.state == "running"),
        outdated=frozenset(task_id for task_id, rec in state.tasks.items() if rec.state == "done" and _outdated(state, rec)))


# The first plan names these two before the world has them: the search area comes from the mapping lap (list perception:zone_type),
# and nothing says when the pad is entered.
_ALWAYS = {SEARCH_ZONE: "the floor inside the walls; the mapping finds it", PAD_ZONE: "where the drone stands and lands"}


def _names(things: Iterable[dict]) -> frozenset[str]:
    return frozenset(thing["name"] for thing in things)


def _pilot_used(state: MissionView) -> bool:
    """The safety pilot says ready for one flight. A goal that the drone refused was no flight."""
    ready = [rec.done_at for rec in state.tasks.values() if rec.done_at is not None and step_of(rec.task) == "pilot_ready"]
    flights = [attempt.sent_at for attempt in state.attempts.values() if attempt.state != "rejected" and attempt.task_id in state.tasks
               and (shape := shape_of(state.tasks[attempt.task_id].task)) and shape.name in FLYING]
    return bool(ready and flights) and max(flights) > max(ready)


def _target_known(state: MissionView, boxes: list[dict]) -> bool:
    """Whether somebody may drive to the box. After a robot lost it, only when a sensor has seen this very box again."""
    lost = predicates.lost_at(state, state.target) if state.target else 0.0
    seen = [belief for box in boxes if box["name"] == state.target for belief in box["beliefs"] if belief["property"]]
    return state.target is not None and (not lost or any(b["captured_at"] > lost and b["state"] in _SEEN for b in seen))


_SEEN = ("observed", "stale")  # list perception:belief_state; the others are worked out, declared or in doubt


def _outdated(state: MissionView, rec: TaskRec) -> bool:
    """Whether the finished task says no more where its robots stand: the box was lost since, or one of them had the right to
    drive since and did not end where a finished task says."""
    attempt = state.attempts.get(rec.attempt_id or "")
    if attempt is None:
        return False
    lost = predicates.lost_at(state, state.target) if state.target else 0.0
    if lost and attempt.state_at <= lost:
        return True
    stood = {attempt.robot_id, arg(rec.task, "docked", 1)}
    return any(grant.resource == "motion" and grant.given_at > attempt.state_at and grant.robot_id in stood and _drove_off(state, grant)
               for grant in state.grants.values())


def _drove_off(state: MissionView, grant: GrantRec) -> bool:
    attempt = state.attempts.get(grant.holder)
    rec = state.tasks.get(attempt.task_id) if attempt else None
    shape = shape_of(rec.task) if rec else None
    return shape is None or shape.name in DRIVING and rec.state != "done"  # without a task the robot stepped aside


def _since_the_loss(state: MissionView, beliefs: list[dict]) -> list[dict]:
    """The relations that were seen after a robot last lost the box. The world keeps an older one, marked as stale."""
    lost = predicates.lost_at(state, state.target)
    return [b for b in beliefs if not lost or b["captured_at"] > lost]


def _seen_now(state: MissionView, boxes: list[dict], known: ValidateFacts) -> list[str]:
    """A line for each box. Where the box of the mission was before a robot lost it is no fact any more."""
    lines, lost = [], known.box_place == "unknown" or known.box_place == "floor" and not known.target_known
    for box in boxes:
        ours = box["name"] == state.target
        places = _since_the_loss(state, box["beliefs"]) if ours else box["beliefs"]
        beliefs = [belief for belief in box["beliefs"] if not belief["relation"] or belief in places]
        lines.append(prompt.box_line(box | {"beliefs": beliefs}, lost=ours and lost, closed_on=known.closed_on if ours else None))
    return lines


def _nowhere(ctx: Ctx, live: list[Card]) -> list[str]:
    """The robots that cannot drive yet, because nobody knows where they stand."""
    now, lost = ctx.clock.now(), []
    for robot_id in (card.robot_id for card in live):
        pose = ctx.fleet.robots[robot_id].pose
        if not (pose and pose["state"] == "good" and now - pose["captured_at"] <= ctx.margins.number("M-age-telemetry", robot_id)):
            lost.append(robot_id)
    if len(lost) == len(live) > 0:  # so it is before the first lap
        return ["Nobody knows where the robots stand."]
    return [f"Nobody knows where {robot_id} stands." for robot_id in lost]


def _box_place(beliefs: list[dict]) -> str:
    """Where the box of the mission is, from the newest relations that nobody contests."""
    held = [b for b in beliefs if b["relation"] in ("held_by", "on") and b["state"] != "contested"]
    newest = min(held, key=lambda b: b["age_s"], default=None)
    if newest is None or (newest["relation"] == "on" and not newest["value"].endswith("/deck")):
        return "floor"
    if newest["relation"] == "held_by":
        return "gripper"
    return "home" if any(b["relation"] == "in" and b["value"].startswith(HOME_ZONE) and b["state"] != "contested" for b in beliefs) else "deck"


def _newest_plan(ctx: Ctx) -> dict | None:
    """The newest plan that was shown, also when nobody approved it. The fold forgets that one after an edit."""
    shown = ctx.mem.replies.get(NEWEST_PLAN)
    if shown and shown["mission_id"] == ctx.state.mission_id:
        return shown
    return ctx.state.proposed or ctx.state.plan


def _open_tasks(ctx: Ctx) -> list[dict]:
    """What is still to do of the newest plan, in the form in which the planner writes tasks."""
    plan, tasks = _newest_plan(ctx), ctx.state.tasks
    over = {task_id for task_id, rec in tasks.items() if rec.state in ("done", "skipped")}
    kept = draft.schema()["properties"]["tasks"]["items"]["properties"]
    found = [{key: task[key] for key in kept if key in task} for task in (plan or {"tasks": []})["tasks"] if task["task_id"] not in over]
    return [task | {"person": task["person"]["step"]} if "person" in task else task for task in found]


def _frame(ctx: Ctx, live: list[Card]) -> PlanFrame:
    newest, slot = _newest_plan(ctx), ctx.slots.slot("planner")
    return PlanFrame(
        mission_id=ctx.state.mission_id, plan_version=newest["plan_version"] + 1 if newest else 1, made_at=ctx.clock.now(),
        words=ctx.state.words, margins_version=ctx.margins.version, zones_hash=zones_hash(ctx.mem.zones),
        planner=_planner_words(slot["model_id"] if slot else "no model"),
        agent_models=_agent_models(ctx, [card.robot_id for card in live]))


def _planner_words(model_id: str) -> str:
    return f"{model_id}, {prompt.PROMPT_VERSION}"


def _agent_models(ctx: Ctx, robot_ids: Iterable[str]) -> list[str]:
    slots = {robot_id: ctx.slots.slot("decide", robot_id) for robot_id in robot_ids}
    return [f"{robot_id} decide {slot['model_id']}" for robot_id, slot in slots.items() if slot]


# The planner's answer


async def on_planner_done(ctx: Ctx, gen: int, result: PlannerResult) -> None:
    if gen != ctx.mem.planner_gen:
        return  # the answer to a question that was dropped
    task_id, ctx.mem.planning_for = ctx.mem.planning_for, None
    ctx.mem.planner_busy = False
    state = ctx.state
    repairs = state.state == "executing" and task_id is not None
    if state.state not in ("planning", "fresh_look", "awaiting_approval") and not repairs:
        return
    for_goal = repairs and task_id == THE_GOAL
    rec = state.tasks[task_id] if repairs and not for_goal else None
    known = ending.still_open(state) if for_goal else []
    ctx.mem.findings = list(result.findings)
    if result.kind == "check_failed":
        await _suspend(ctx, "model_outage", words=" ".join(["The planner's model did not pass its test. The mission is suspended.", *result.findings]))
        return
    if result.kind == "robot_check_failed":
        await _suspend(ctx, "model_outage", words=" ".join(["The model of a robot did not pass its test. The mission is suspended.", *result.findings]))
        return
    if result.kind == "quiet":
        await _suspend(ctx, "model_outage", words=" ".join(["The planner model does not answer. The mission is suspended.", *result.findings]))
    elif result.kind == "too_big":
        _ask_lead(ctx, "CONTEXT_TOO_BIG", *known, *result.findings, rec=rec)
    elif result.kind == "findings":
        _no_plan(ctx, "no_valid_plan", "PLANNER_FAILED", *known, "The planner found no plan that passes the check.", *result.findings, rec=rec)
    elif result.plan is None:
        _no_draft(ctx, result.draft, rec, known)
    else:
        ctx.mem.draft = result.draft
        plan = _made_by(result)
        if repairs:
            await _offer(ctx, rec, _outcome(ctx, rec) if rec else recovery.goal_open(state, known), plan)
        else:
            await propose(ctx, plan, by_envelope=False, words=" ".join(stage["words"] for stage in plan["stages"]))


def _made_by(result: PlannerResult) -> dict:
    """The plan with the model that wrote it. The frame names the slot's model at the question, and the slot may change since."""
    if not result.model_id:
        return result.plan
    versions = result.plan["versions"] | {"planner": _planner_words(result.model_id)}
    plan = result.plan | {"versions": versions}
    return plan | {"digest": plans.digest(plan)}


def _no_draft(ctx: Ctx, made: dict, rec: TaskRec | None, known: list[str]) -> None:
    """The planner asks something, or says that the goal is not for this fleet. `known`: what keeps the goal open after the plan."""
    number = ctx.state.rounds + 1
    reason = _what_failed(ctx.state, rec)[1] if rec else "PROOF_FAILED" if known else None  # the planner did its part, so it is not to blame
    if made["disposition"] != "clarify":
        _no_plan(ctx, "answered" if made["disposition"] == "answer" else "goal_refused", reason, *known, recovery.whole_sentences(made["words"]), rec=rec)
    elif number > ROUNDS:
        before = f"The goal is still unclear after {ROUNDS} questions. The next one was:"
        room = ROW_WORDS - len(before) - 1 - (len(recovery.ENDS) + 1 if ctx.state.plan else 0)  # a question to the lead has a closing sentence
        _no_plan(ctx, "not_clear", reason, before, _with_its_question(made["words"], room), rec=rec)
    else:
        words = _with_its_question(made["words"])
        page = {"schema": "hive.question/v1", "question_id": f"{ctx.state.mission_id}-q{number}", "round": number, "words": words,
                "choices": [_short(choice, CHOICE_WORDS) for choice in made.get("choices", [])]}
        ctx.write("question_asked", words, message=page)


def _with_its_question(words: str, most: int = ROW_WORDS) -> str:
    """What fits into `most` characters: the question, which comes last, and as many of the sentences right before it as fit."""
    line = " ".join(words.split())
    if len(line) <= most or "?" not in line:
        return recovery.whole_sentences(line, most)
    *before, kept = re.split(r"(?<=[.!?]) ", line[:line.rindex("?") + 1])
    while before and len(before[-1]) + 1 + len(kept) <= most:
        kept = f"{before.pop()} {kept}"
    return recovery.whole_sentences(kept, most)


def _no_plan(ctx: Ctx, end_reason: str, reason: str | None, *known: str, rec: TaskRec | None) -> None:
    """Before the first approval the mission ends. After it something may be half done, so the lead decides."""
    if ctx.state.plan is None:
        _end(ctx, end_reason, " ".join(known))
    else:
        _ask_lead(ctx, reason, *known, rec=rec)


async def propose(ctx: Ctx, plan: dict, *, by_envelope: bool, words: str) -> None:
    version, change = plan["plan_version"], plan.get("change")
    ctx.mem.replies[NEWEST_PLAN] = plan
    ctx.write("plan_proposed", _short(f"Plan version {version}: {words}"), message=plan)
    if by_envelope:
        approval = {"schema": "hive.approval/v1", "plan_version": version, "digest": plan["digest"], "decision": "approve",
                    "operator_name": ENVELOPE_NAME, "allow": list(ctx.state.allow)}
        who = ctx.mem.replies.get(APPROVER, "the operator")
        ctx.write("plan_approved", f"The change fits what {who} allowed at the approval ({change['class']}).", message=approval)


# After a failure


async def recover(ctx: Ctx, task_id: str) -> None:
    """Decides about one failed task: a new plan, a question to the lead, the end, or a suspended mission."""
    state, rec, live = ctx.state, ctx.state.tasks[task_id], live_cards(ctx.fleet)
    outcome, about = _outcome(ctx, rec), _about(state, rec)
    if outcome.action == "suspend":
        if outcome.klass != "person_or_stop" and outcome.reason not in _CAUSES:
            _recovery(ctx, outcome, "code", about)
        await _suspend(ctx, _CAUSES.get(outcome.reason, "failure"), robot_id=about.get("robot_id"), attempt_id=about.get("attempt_id"),
                       words=outcome.words)
    elif outcome.action in ("ask", "end"):
        _recovery(ctx, outcome, "code", about)
    else:
        _, known = await known_now(ctx)  # the frame of the new plan names the zones as they are now
        try:
            plan = repair.plan_for(state, task_id, outcome, _frame(ctx, live), live)
            why_not = wrong_now(plan, live, known) if plan else None
        except repair.NoRobot as error:
            plan, why_not = None, str(error)
        if why_not:
            _ask_lead(ctx, outcome.reason, why_not, _what_failed(state, rec)[2], rec=rec)  # why comes first: a long text is cut
        elif plan:
            await _offer(ctx, rec, outcome, plan)
        elif outcome.action == "replan":
            await ask_planner(ctx, _failure(state, rec))
            ctx.mem.planning_for = task_id
        else:
            _ask_lead(ctx, outcome.reason, _what_failed(state, rec)[2], rec=rec)


async def no_place(ctx: Ctx, task_id: str) -> None:
    """A robot found nowhere to stand for a task that has not begun. The planner hears it: another order may free the place."""
    rec = replace(ctx.state.tasks[task_id], reason="PATH_BLOCKED")
    outcome, about = _outcome(ctx, rec), _about(ctx.state, rec)
    if outcome.action == "ask":
        _recovery(ctx, outcome, "code", about)
        return
    await ask_planner(ctx, _failure(ctx.state, rec))
    ctx.mem.planning_for = task_id
    _recovery(ctx, outcome, "model", about)


async def not_proved(ctx: Ctx) -> None:
    """The plan is over and the goal is not proved. The planner hears what is open; the lead when no extra look is left."""
    outcome = recovery.goal_open(ctx.state, ending.still_open(ctx.state))
    if outcome.action == "ask":
        _recovery(ctx, outcome, "code", {})
        return
    await ask_planner(ctx, _goal_open(ctx.state))
    ctx.mem.planning_for = THE_GOAL
    _recovery(ctx, outcome, "model", {})


async def next_stage(ctx: Ctx) -> None:
    """The lead wants to say yes to every stage: the open tasks become the next version of the plan, without a model."""
    await known_now(ctx)  # the frame of the new plan names the zones as they are now
    live = live_cards(ctx.fleet)
    try:
        plan = repair.stage_plan(ctx.state, _frame(ctx, live), live)
    except repair.NoRobot as error:
        _ask_lead(ctx, None, str(error))
        return
    if plan:
        await propose(ctx, plan, by_envelope=False, words=f"The next stage. {plan['stages'][0]['words']}")
    else:
        _ask_lead(ctx, "PLANNER_FAILED", "The next stage could not be made into a plan.")


# ATTEMPT_UNKNOWN: nobody knows how the attempt ended, so its agent has to say hello again first.
_CAUSES = {"LINK_LOST": "link_lost", "MODEL_OUTAGE": "model_outage", "MANUAL_OVERRIDE": "manual", "SAFETY_STOP": "safety_stop",
           "NO_SAFE_STATE": "safety_stop", "ATTEMPT_UNKNOWN": "agent_down"}


async def _offer(ctx: Ctx, rec: TaskRec | None, outcome: Outcome, plan: dict) -> None:
    """A plan that repairs a failure, or that looks for the missing proof of the goal (`rec` None), runs at once when the operator
    allowed its class and the approval still holds. Else the lead sees it: the new plan is made with the inputs of now, and code
    never approves the change of a person."""
    from . import dispatch

    state, about = ctx.state, _about(ctx.state, rec)
    found = envelope.classify_change(state.plan, plan, envelope.ran_before(state))
    if found in BUDGET_OF and state.budgets.get(BUDGET_OF[found], 0) <= 0:
        known = [_what_failed(state, rec)[2]] if rec else ending.still_open(state)
        _ask_lead(ctx, outcome.reason, *known, "The budget for this kind of repair is used up.", rec=rec)
        return
    said = plan.get("change", {}).get("words", outcome.words)
    if changed := dispatch.changed_inputs(ctx):
        said = recovery.whole_sentences(f"{dispatch.no_longer_holds(changed)} {said}")
    plan = {key: value for key, value in plan.items() if key not in ("change", "digest")}
    if found != "none":
        plan["change"] = {"class": found, "words": said}
    plan["digest"] = plans.digest(plan)
    fits = not changed and envelope.fits(found, state.allow, state.budgets)
    _recovery(ctx, outcome, "envelope" if fits else "code", about)
    await propose(ctx, plan, by_envelope=fits, words=said)


def _outcome(ctx: Ctx, rec: TaskRec) -> Outcome:
    shape, own = shape_of(rec.task), rec.task.get("robot_id")
    others = [card for card in live_cards(ctx.fleet) if card.robot_id != own]
    other = shape is not None and any(choose.cannot(shape, card) is None for card in others)
    attempt = ctx.state.attempts.get(rec.attempt_id or "")
    return recovery.decide(ctx.state, replace(rec, reason=_reason(rec, attempt)), attempt, other)


def _reason(rec: TaskRec, attempt: AttemptRec | None) -> str:
    """A task that still waits is planned again because its robot found no place for it, or lost the skill (track.py)."""
    if rec.state == "waiting":
        return rec.reason or "SKILL_PAUSED"
    return rec.reason or (attempt.reason if attempt else None) or "PROOF_FAILED"


def _no_place(rec: TaskRec) -> bool:
    return rec.state == "waiting" and rec.reason == "PATH_BLOCKED"


def _failed(state: MissionView) -> TaskRec | None:
    """The newest failure that the approved plan has not repaired yet. A task that could not even begin counts too."""
    mine = {task["task_id"] for task in (state.plan or {"tasks": []})["tasks"]}
    return next((rec for task_id, rec in reversed(state.tasks.items()) if task_id in mine
                 and (rec.state == "failed" and not _settled(state, rec) or rec.state == "waiting" and rec.reason)), None)


def _settled(state: MissionView, failed: TaskRec) -> bool:
    """A later look proved what the task left open."""
    return any(rec.state == "done" and rec.task.get("only_if_unproven") == failed.task["task_id"] for rec in state.tasks.values())


def _goal_open(state: MissionView) -> tuple[str, str, str] | None:
    """What is wrong when no task failed: the plan is over, and the goal is not proved. For the planner."""
    said = ending.still_open(state) if flow.over(state) else []
    return (recovery.classify("PROOF_FAILED")["class"], "PROOF_FAILED", " ".join(["The plan is over.", *said])) if said else None


def _what_failed(state: MissionView, rec: TaskRec) -> tuple[str, str, str]:
    """Class, reason and what happened: the agent's own words when it sent some."""
    attempt = state.attempts.get(rec.attempt_id or "")
    reason = _reason(rec, attempt)
    entry = recovery.classify(reason)
    said = attempt.hand_up["words"] if attempt and attempt.hand_up else recovery.no_place(rec.task) if _no_place(rec) else entry["means"]
    return entry["class"], reason, f"{rec.task['task_id']} {'cannot start' if rec.state == 'waiting' else 'failed'}. {said}"


def _failure(state: MissionView, rec: TaskRec) -> tuple[str, str, str]:
    """The same for the planner, with all that is known: the task, what the checks say, what the agent says, tried and is sure of,
    and where the box was right before. What to do next is not said: the planner works it out."""
    klass, reason, _ = _what_failed(state, rec)
    task, attempt = rec.task, state.attempts.get(rec.attempt_id or "")
    said = [f"{task['task_id']} of {task.get('robot_id', 'a person')} {'cannot start' if rec.state == 'waiting' else 'failed'}: {task['words']}"]
    proof = rec.proof if rec.proof and rec.proof["attempt_id"] == rec.attempt_id else {"checks": []}
    if _no_place(rec):
        said.append(recovery.no_place(task))
    unmet = [entry["words"] for entry in proof["checks"] if entry["verdict"] != "proved"]
    said += [f"The check says: {words}" for words in dict.fromkeys(unmet)]
    asked = attempt.hand_up if attempt else None
    if asked:
        said.append(f"The robot says: {asked['words']}")
        said += [f"It tried: {one['approach']} ({one['reason']})." for one in asked.get("tried", [])]
        said += [f"It is sure of: {fact}" for fact in asked.get("known", [])]
    holder, deck = predicates.box_at(state, but=rec.attempt_id)
    if holder or deck:
        said.append(f"The box was {f'in the jaws of {holder}' if holder else f'on {deck}'} when {task['task_id']} began.")
        shape = shape_of(task)
        if reason == "OBJECT_LOST" and shape and shape.name in ("bring", "carry"):
            said.append(f"{task['robot_id']} lost it while it drove.")
    return klass, reason, " ".join(said)


def _about(state: MissionView, rec: TaskRec | None) -> dict:
    """The fields of a log row that name the failed work."""
    if rec is None:
        return {}
    names = {"task_id": rec.task["task_id"], "robot_id": rec.task.get("robot_id")}
    if rec.attempt_id in state.attempts:
        names["attempt_id"] = rec.attempt_id
    return {key: value for key, value in names.items() if value} | looks(state, rec)


def looks(state: MissionView, rec: TaskRec) -> dict:
    """The looks that a failure rests on, for the pictures on the card: of the hand-up, and of the checks that are not proved.

    When a look should have settled an older failure, the looks of that failure come first.
    """
    ids: list[str] = []
    for failed in (failed_task_of_look(state, rec), rec):
        attempt = state.attempts.get(failed.attempt_id or "") if failed else None
        if attempt is None:
            continue
        for tried in (attempt.hand_up or {"tried": []})["tried"]:
            ids += tried.get("observation_ids", [])
        if failed.proof and failed.proof["attempt_id"] == attempt.attempt_id:
            ids += [e["observation_id"] for check in failed.proof["checks"] if check["verdict"] != "proved"
                    for e in check["evidence"] if "observation_id" in e]
    return {"observation_ids": list(dict.fromkeys(ids))} if ids else {}


# Rows


def _recovery(ctx: Ctx, outcome: Outcome, decided_by: str, about: dict) -> None:
    ctx.write("recovery", _short(outcome.words), reason=outcome.reason, decided_by=decided_by, **{"class": outcome.klass}, **about)


def _ask_lead(ctx: Ctx, reason: str | None, *known: str, rec: TaskRec | None = None) -> None:
    """`reason` None: nothing failed, and the lead only has to say how to go on."""
    why = {"reason": reason, "class": recovery.classify(reason)["class"]} if reason else {}
    ctx.write("recovery", recovery.question(*known), decided_by="code", **why, **_about(ctx.state, rec))


def _end(ctx: Ctx, end_reason: str, words: str) -> None:
    ctx.write("ending", recovery.whole_sentences(words), end_reason=end_reason)


async def _suspend(ctx: Ctx, cause: str, **about: str | None) -> None:
    from .suspend import suspend  # at use, so that suspend.py may import this module

    await suspend(ctx, cause, **about)


def _short(words: str, most: int = ROW_WORDS) -> str:
    """One line that fits its page."""
    line = " ".join(words.split())
    return line if len(line) <= most else f"{line[:most - 3].rstrip()}..."
