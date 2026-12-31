import asyncio
import json
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest
from hive_common import pages, plans
from hive_common.model_types import ModelAnswer

from hive_exec import cards, dispatch, draft, fold, intake, prompt
from hive_exec.engine import Engine
from hive_exec.settings import Settings
from hive_exec.errors import Refused
from hive_exec.margins import Margins
from hive_exec.testing import build
from hive_exec.testing.fakes import FakeAgents, FakeComposer, FakeGateways, FakeModels, FakeSlots, FakeWorld
from hive_exec.types import AttemptRec, Fleet, GrantRec, PlannerResult, RobotNow, TaskRec

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import ROBOTS, ZONES, case_plan, cases, first, package_of, plan_1, script

BUDGETS = {"M-budget-look-again": 1, "M-budget-look-repeat": 1, "M-budget-reorder": 2}
REQUEST = next(r["body"]["message"] for r in script() if isinstance(r.get("body"), dict) and r["body"].get("event") == "mission_created")
FOUND_AGAIN = build.derive_draft(case_plan("grip-fails"))  # what the planner of the script writes after two empty grips
HASHES = {entry["robot_id"]: entry["package_hash"] for entry in plan_1()["versions"]["packages"]}


@pytest.fixture(autouse=True)
def suspend_module(monkeypatch):
    """Only the row that suspend.py writes; the stopping of robots is tested with that module."""

    async def suspend(ctx, cause, *, robot_id=None, attempt_id=None, act=None, words=None):
        names = {"robot_id": robot_id, "attempt_id": attempt_id}
        ctx.write("suspended", words or cause, cause=cause, **{k: v for k, v in names.items() if v})

    module = ModuleType("hive_exec.suspend")
    module.suspend = suspend
    monkeypatch.setitem(sys.modules, "hive_exec.suspend", module)


def robot(robot_id: str, landed: str = "on_ground") -> RobotNow:
    gateway = build.gateway(robot_id, latched=True, cause="gateway_start")  # nobody has re-armed yet when a plan is approved
    if "drone" in gateway:
        gateway["drone"]["landed_state"] = landed
    return RobotNow(robot_id, build.record(robot_id), package_of(robot_id) | {"package_hash": HASHES[robot_id]}, build.heartbeat(robot_id),
                    gateway=gateway)


def zone(name: str) -> dict:
    return {"name": name, "zone_type": "parking", "source": "declared", "margin_id": "", "robot_id": "", "z_min_m": 0.0, "z_max_m": 0.0,
            "corners": [{"x": 0.0, "y": 0.0, "z": 0.0}, {"x": 1.0, "y": 0.0, "z": 0.0}, {"x": 1.0, "y": 1.0, "z": 0.0}]}


def belief(relation: str, value: str, **over) -> dict:
    return {"subject": "box_17", "property": "", "relation": relation, "value": value, "state": "observed", "confidence": 0.9,
            "captured_at": 0.0, "age_s": 1.0, "seen_by": ["rover-01"], "observation_ids": [], "derived_by": ""} | over


def box(name: str = "box_17", beliefs: tuple = ()) -> dict:
    return {"name": name, "object_class": "box", "pose": {}, "length_m": 0.127, "width_m": 0.127, "height_m": 0.127, "lidar_points": 40,
            "beliefs": list(beliefs), "unmet": [], "picture_id": ""}


def world(boxes: tuple = (), zones=ZONES - {"search_area"}, relations: tuple = ()) -> FakeWorld:
    made = FakeWorld()

    def query(request: dict) -> dict:
        match request["question"]:
            case "get_zone":
                return {"zones": [zone(name) for name in zones]}
            case "find_object":
                return {"find_status": "found", "objects": list(boxes)}
            case "get_relations":
                return {"objects": [box(request["name"], relations)]}
        raise AssertionError(request)

    made.answers = {"query": query, "open_mission": [{"folder": "C:/missions/m12"}]}
    return made


@pytest.fixture
def ctx():
    """No mission yet; three live robots that nobody has re-armed."""
    made = build.make_ctx(state=fold.start(dict(BUDGETS)), world=world(), fleet=Fleet({r: robot(r) for r in ROBOTS}, composer_ok=True))
    made.opened = []
    made.open_log = lambda mission_id, folder: made.opened.append((mission_id, folder))
    yield made
    for job in made.jobs.values():
        job.close()


def do(coroutine):
    return asyncio.run(coroutine)


def refused(coroutine) -> Refused:
    with pytest.raises(Refused) as found:
        do(coroutine)
    return found.value


def events(ctx) -> list[str]:
    return [row["event"] for row in ctx.rows]


def plan_answer(page: dict) -> ModelAnswer:
    return ModelAnswer("answered", text=json.dumps(page))


def let_planner_answer(ctx, *pages_: dict) -> None:
    """Runs the waiting job against these answers and hands its event to the handler, as the engine does."""
    ctx.models = FakeModels([plan_answer(page) for page in pages_])
    event = do(ctx.jobs.pop("planner"))
    do(intake.on_planner_done(ctx, event.gen, event.result))


def question_to_planner(ctx) -> str:
    """The facts that the waiting job sends."""
    ctx.models = FakeModels([ModelAnswer("refused")])
    do(ctx.jobs.pop("planner"))
    return ctx.models.calls[0][1].messages[1]["content"]


def proposed(ctx) -> dict:
    """A mission whose first plan waits for the approval."""
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    return ctx.state.proposed


ALL = ("next_stage", "extra_look", "repeat_after_look", "other_robot_looks")


def decision(plan: dict, what: str = "approve", **over) -> dict:
    page = {"schema": "hive.approval/v1", "plan_version": plan["plan_version"], "digest": plan["digest"], "decision": what, "operator_name": "Sam"}
    if what == "approve":
        page |= {"allow": list(ALL), "watcher_name": "Alex"}
    return pages.check(page | over, "hive.approval/v1")


def running(ctx, allow=ALL) -> dict:
    """A mission whose first plan is approved."""
    plan = proposed(ctx)
    do(intake.on_approval(ctx, decision(plan, allow=list(allow))))
    return plan


def fail(ctx, task_id: str, reason: str, words: str | None = None) -> None:
    """Everything before the task is done, and the task has failed."""
    ctx.state.target = "box_17"
    for name, rec in ctx.state.tasks.items():
        task, attempt = rec.task, f"m12.r1.{name}.a1"
        rec.state = "failed" if name == task_id else "skipped" if "only_if_unproven" in task else "done"
        if rec.state == "skipped" or task["kind"] == "person":
            continue
        over = {"state": "failed", "reason": reason} if name == task_id else {"state": "completed"}
        robot_ = ctx.fleet.robots[task["robot_id"]]
        goal = dispatch.build_goal(ctx.state, task, attempt, None, cards.card(robot_.record, robot_.package, robot_.heartbeat), ctx.margins, False)
        ctx.state.attempts[attempt] = AttemptRec(attempt, name, task["robot_id"], 1, task["kind"], goal, 1.0, state_at=2.0, **over)
        rec.attempt_id = attempt
        if name == task_id:
            rec.reason = reason
            ctx.state.attempts[attempt].hand_up = {"kind": "failed", "words": words, "tried": []} if words else None
            return


def no_proof(attempt_id: str, *seen: str) -> dict:
    """A proof whose first check is not proved, after the looks that are named. Its second check is proved with another one."""
    return {"attempt_id": attempt_id, "verdict": "unproven", "checks": [
        {"check": {"pred": "on"}, "verdict": "unproven", "words": "The deck is empty.", "evidence": [{"observation_id": o} for o in seen]},
        {"check": {"pred": "still"}, "verdict": "proved", "evidence": [{"observation_id": "o9"}, {"state_read": "measured.v_mps"}]}]}


def case_rows(case_id: str) -> list[tuple]:
    """The rows of one moment of a case: event, words and who decided."""
    rows = [line["body"] for line in cases()[case_id]["lines"] if isinstance(line.get("body"), dict) and line["body"].get("event") in
            ("recovery", "plan_proposed", "plan_approved")]
    return [(r["event"], r["words"], r.get("decided_by")) for r in rows[:3]]


def said(ctx, number: int) -> list[tuple]:
    return [(r["event"], r["words"], r.get("decided_by")) for r in ctx.rows[-number:]]


# The start


def test_a_goal_opens_a_mission(ctx):
    do(intake.on_start(ctx, REQUEST))
    assert (ctx.state.state, ctx.state.words) == ("planning", "Bring the red box to home base.")
    assert ctx.rows[0]["words"] == "Mission m12: bring the red box to home base."
    assert ctx.opened == [("m12", "C:/missions/m12")]
    assert ctx.mem.map_session == "m12.s1"
    assert [c[2] for c in ctx.world.calls if c[:2] == ("call", "open_mission")] == [{"mission_id": "m12", "robot_ids": list(ROBOTS)}]


def test_the_same_request_twice_makes_one_mission(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.on_start(ctx, REQUEST))
    assert events(ctx) == ["mission_created"] and len(ctx.opened) == 1


def test_one_mission_at_a_time(ctx):
    do(intake.on_start(ctx, REQUEST))
    assert refused(intake.on_start(ctx, REQUEST | {"request_id": "req-0002"})).refusal == "mission_running"
    assert len(ctx.opened) == 1


def _calibration(ctx):
    ctx.mem.composer_grant = {"grant_id": "motion-1"}


def _composer_down(ctx):
    ctx.fleet.composer_ok = False


def _nobody_live(ctx):
    for robot_ in ctx.fleet.robots.values():
        robot_.record["state"] = "approved"


def _read_only(ctx):
    for robot_ in ctx.fleet.robots.values():
        robot_.record["no_commands"] = True


def _no_planner(ctx):
    ctx.planner_ok = lambda: "The slot of the planner is empty."


def _robot_without_a_model(ctx):
    ctx.robot_ok = lambda robot_id: f"No model is chosen that drives {robot_id}." if robot_id == "mule-01" else None


def _robot_with_a_failed_check(ctx):
    ctx.fleet.robots["drone-01"].heartbeat["model_checks"] = [
        {"job": "decide", "model_id": "m", "at": 1798111801.2, "passed": False, "words": "The service no longer lists this name."}]


def _world_down(ctx):
    ctx.world.down = True


def _world_refuses(ctx):
    ctx.world.answers["open_mission"] = [{"answer": {"code": "busy", "sentence": "The old mission is still being closed."}}]


@pytest.mark.parametrize("change, refusal, words", [
    (_calibration, "calibration_running", "The Composer tests a robot now"),
    (_composer_down, "robot_not_ready", "The Composer does not answer"),
    (_nobody_live, "robot_not_ready", "No robot is live"),
    (_read_only, "robot_not_ready", "No robot is live"),
    (_no_planner, "planner_down", "The slot of the planner is empty."),
    (_robot_without_a_model, "robot_not_ready", "No model is chosen that drives mule-01."),
    (_robot_with_a_failed_check, "robot_not_ready", "model check of drone-01 failed: The service no longer lists this name."),
    (_world_down, "robot_not_ready", "Shared perception did not answer"),
    (_world_refuses, "robot_not_ready", "The old mission is still being closed."),
])
def test_a_start_that_cannot_work_is_refused_and_leaves_nothing(ctx, change, refusal, words):
    change(ctx)
    error = refused(intake.on_start(ctx, REQUEST))
    assert error.refusal == refusal and words in error.words
    assert ctx.rows == [] and ctx.opened == [] and ctx.state.state is None


# Asking the planner


def test_the_first_plan_waits_for_the_lead(ctx):
    plan = proposed(ctx)
    assert (ctx.state.state, plan["plan_version"], plan["words"]) == ("awaiting_approval", 1, "Bring the red box to home base.")
    assert plan["tasks"] == plan_1()["tasks"]
    versions = plan_1()["versions"]
    assert {k: plan["versions"][k] for k in ("packages", "agent_models", "planner")} == {
        "packages": versions["packages"], "planner": f"{build.slot('planner')['model_id']}, {prompt.PROMPT_VERSION}",
        "agent_models": [f"{r} decide {build.slot('decide')['model_id']}" for r in ROBOTS]}
    assert plan["digest"] == plans.digest(plan)
    assert ctx.mem.draft == build.derive_draft(plan_1()) and not ctx.mem.planner_busy


def test_the_first_plan_of_a_mission_is_version_1_whatever_an_older_mission_showed(ctx):
    """The engine keeps its notes of the replies from one mission to the next."""
    ctx.mem.replies["newest_plan"] = plan_1() | {"mission_id": "m11", "plan_version": 4}
    assert proposed(ctx)["plan_version"] == 1


def test_a_plan_carries_the_time_at_which_the_planner_answered(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    ctx.clock.set(60.0)
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    assert ctx.state.proposed["made_at"] == ctx.clock.now()


def test_the_cards_come_in_the_order_of_the_mission_script(ctx):
    fleet = Fleet({r: robot(r) for r in sorted(ROBOTS)}, composer_ok=True)
    assert [card.robot_id for card in intake.live_cards(fleet)] == list(ROBOTS)


def test_the_calls_of_the_planner_go_into_the_folder_of_the_mission(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    question_to_planner(ctx)
    assert ctx.models.calls[0][1].calls_file == ctx.settings.missions_dir / ctx.state.mission_id / "calls" / "executive.jsonl"


def test_the_planner_reads_what_the_world_knows(ctx):
    ctx.world = world((box("box_12", (belief("", "gray", property="color", age_s=8.0, seen_by=["drone-01"]),)),))
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    asked = question_to_planner(ctx)
    assert "box_12: gray, on the floor, seen by drone-01 8 s ago" in asked
    for name in ZONES:
        assert f'"{name}: ' in asked
    assert "Bring the red box to home base." in asked


@pytest.mark.parametrize(("look", "heard"), [("waiting", True), ("done", False)])
def test_a_failure_that_a_later_look_settled_is_no_news_for_the_planner(ctx, look, heard):
    running(ctx)
    fail(ctx, "t3", "PROOF_FAILED")
    ctx.state.tasks["t4"].state = look  # the look for the case that t3 ends unproven
    ctx.models = FakeModels([])
    do(intake.ask_planner(ctx))
    assert ("PROOF_FAILED" in question_to_planner(ctx).split("WHAT WENT WRONG")[1]) == heard


def test_an_answer_that_comes_too_late_is_dropped(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    old = ctx.mem.planner_gen
    do(intake.ask_planner(ctx))
    do(intake.on_planner_done(ctx, old, PlannerResult("findings", findings=("Old.",))))
    assert events(ctx) == ["mission_created"] and ctx.mem.planner_busy and ctx.mem.findings == []


def test_an_answer_for_a_mission_that_is_ending_is_dropped(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    ctx.write("ending", "Sam ended the mission.", end_reason="ended_by_lead")
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    assert events(ctx) == ["mission_created", "ending"] and ctx.state.proposed is None


def test_a_silent_planner_suspends_the_mission(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    do(intake.on_planner_done(ctx, ctx.mem.planner_gen, PlannerResult("quiet", findings=("No answer within 180 s.",))))
    assert ctx.state.state == "suspended" and ctx.rows[-1]["cause"] == "model_outage"
    assert ctx.rows[-1]["words"] == "The planner model does not answer. The mission is suspended. No answer within 180 s."


def test_a_first_plan_that_fails_its_check_ends_the_mission(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    bad = build.derive_draft(plan_1())
    bad["tasks"].pop()
    let_planner_answer(ctx, bad, bad)
    assert (ctx.state.state, ctx.state.ending_reason) == ("ending", "no_valid_plan")
    assert "The plan ends with the drone in the air" in ctx.mem.findings[0] and ctx.mem.findings[0] in ctx.rows[-1]["words"]


def test_too_many_facts_ask_the_lead(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    do(intake.on_planner_done(ctx, ctx.mem.planner_gen, PlannerResult("too_big", findings=("The question is too long.",))))
    assert (ctx.state.state, ctx.state.ask["reason"]) == ("recovering", "CONTEXT_TOO_BIG")
    assert ctx.state.ask["words"] == "The question is too long. Write a message, or press End."


# Questions


def clarify(words: str) -> dict:
    return {"schema": draft.PAGE, "disposition": "clarify", "words": words, "choices": ["The red one", "Any box"]}


def test_three_questions_then_the_mission_ends(ctx):
    do(intake.on_start(ctx, REQUEST))
    for number in (1, 2, 3):
        do(intake.ask_planner(ctx))
        let_planner_answer(ctx, clarify(f"Which box, try {number}?"))
        question = ctx.state.question
        assert (ctx.state.state, question["round"], question["words"]) == ("clarifying", number, f"Which box, try {number}?")
        do(intake.on_question_answer(ctx, {"schema": "hive.question_answer/v1", "question_id": question["question_id"], "words": f"The red one, {number}.",
                                           "operator_name": "Sam"}))
        assert ctx.state.state == "planning"
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, clarify("Which box, try 4?"))
    assert (ctx.state.state, ctx.state.ending_reason) == ("ending", "not_clear")
    assert events(ctx).count("question_asked") == 3


SEEN, FREE = f"There are {'very ' * 28}many zones.", f"All of them are {'really ' * 18}free."


@pytest.mark.parametrize(("said", "shown"), [
    (f"{SEEN} {FREE} Which one do you mean?", f"{FREE} Which one do you mean?"),
    (f"{SEEN} Which one do you mean? {FREE}", f"{SEEN} Which one do you mean?"),
    (f"{FREE} Do you mean {'this one or ' * 20}that one?", f"Do you mean {'this one or ' * 20}that one?"),
    (f"{SEEN} {FREE} Do you mean the left one? Or the right one?", f"{FREE} Do you mean the left one? Or the right one?"),
    (f"{SEEN} Do you mean {'this one or ' * 10}that one? Or a third one?", f"Do you mean {'this one or ' * 10}that one? Or a third one?"),
])
def test_a_long_text_of_the_planner_keeps_its_question(ctx, said, shown):
    """A draft may hold 500 characters, a question 300."""
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    assert 300 < len(said) <= 500
    let_planner_answer(ctx, clarify(said))
    assert (ctx.state.question["words"], ctx.rows[-1]["words"]) == (shown, shown)


@pytest.mark.parametrize("approved", [False, True])
@pytest.mark.parametrize("fact", [f"There are {'very ' * 31}many zones.", f"There are {'very ' * 24}many zones.", f"{SEEN} {FREE}"])
def test_the_question_after_the_last_round_is_shown_whole(ctx, approved, fact):
    asks = "Do you mean the red box at the wall, or the one behind the two gray boxes?"
    if approved:
        running(ctx)
        fail(ctx, "t18", "OBJECT_NOT_FOUND")
        do(intake.recover(ctx, "t18"))
    else:
        do(intake.on_start(ctx, REQUEST))
        do(intake.ask_planner(ctx))
    ctx.state.rounds = intake.ROUNDS
    let_planner_answer(ctx, clarify(f"{fact} {asks}"))
    said, closing = ctx.rows[-1]["words"], " Write a message, or press End." if approved else ""
    before = "The goal is still unclear after 3 questions. The next one was: "
    assert said.startswith(before) and said.endswith(asks + closing) and len(said) <= 300
    assert (fact in said) == (len(f"{before}{fact} {asks}{closing}") <= 300)  # nothing is left out that fits
    assert ctx.state.state == ("recovering" if approved else "ending")


def test_the_planner_reads_its_question_with_the_answer(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, clarify("Do you mean the red one?"))
    answer = {"schema": "hive.question_answer/v1", "question_id": ctx.state.question["question_id"], "words": "Yes.", "operator_name": "Sam"}
    do(intake.on_question_answer(ctx, answer))
    do(intake.ask_planner(ctx))
    asked = question_to_planner(ctx)
    assert "Do you mean the red one?" in asked and "Yes." in asked


def test_an_answer_to_an_old_question_is_refused(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, clarify("Which box?"))
    old = {"schema": "hive.question_answer/v1", "question_id": "m12-q9", "words": "Yes.", "operator_name": "Sam"}
    assert refused(intake.on_question_answer(ctx, old)).refusal == "wrong_state"
    assert ctx.state.state == "clarifying"


@pytest.mark.parametrize(("disposition", "words", "reason"), [
    ("reject", "No robot can open a door.", "goal_refused"),
    ("answer", "Three robots: a drone, a rover and a mule.", "answered"),
])
def test_a_refusal_and_an_answer_end_the_mission_in_the_words_of_the_planner(ctx, disposition, words, reason):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, {"schema": draft.PAGE, "disposition": disposition, "words": words})
    assert (ctx.state.state, ctx.state.ending_reason, ctx.rows[-1]["words"]) == ("ending", reason, words)


def test_a_long_answer_of_the_planner_does_not_break_off_in_a_sentence(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, {"schema": draft.PAGE, "disposition": "answer", "words": "The rover can pick a box. " * 15})
    assert ctx.rows[-1]["words"] == " ".join(["The rover can pick a box."] * 11)


# The approval


def test_the_lead_approves(ctx):
    plan = running(ctx)
    assert (ctx.state.state, ctx.state.plan, ctx.state.allow) == ("executing", plan, ALL)
    assert (ctx.rows[-1]["event"], ctx.rows[-1]["words"], ctx.rows[-1]["operator_name"]) == ("plan_approved", "Sam approved plan version 1.", "Sam")


def test_every_approval_of_the_script_and_the_cases_names_a_watcher(ctx):
    """on_approval refuses one without, so the pages must carry it."""
    lines = [*script(), *(line for case in cases().values() for line in case["lines"])]
    found = [line["body"] for line in lines if line.get("schema") == "hive.approval/v1" and "decision" in line["body"]]
    assert found and all(page.get("watcher_name") for page in found if page["decision"] == "approve")


@pytest.mark.parametrize("over", [{"plan_version": 7}, {"digest": "0" * 64}])
def test_an_approval_of_another_plan_is_refused(ctx, over):
    plan = proposed(ctx)
    error = refused(intake.on_approval(ctx, decision(plan, **over)))
    assert (error.refusal, error.plan_version) == ("plan_changed", 1)
    assert ctx.state.proposed == plan and "planner" not in ctx.jobs


def test_an_approval_needs_a_plan_that_waits(ctx):
    plan = running(ctx)
    assert refused(intake.on_approval(ctx, decision(plan))).refusal == "wrong_state"


def test_an_approval_needs_a_watcher(ctx):
    page = decision(proposed(ctx))
    del page["watcher_name"]
    error = refused(intake.on_approval(ctx, page))
    assert "physical stop" in error.words and ctx.state.state == "awaiting_approval"


def test_nobody_approves_under_the_name_of_the_approvals_by_code(ctx):
    plan = proposed(ctx)
    before = len(ctx.rows)
    error = refused(intake.on_approval(ctx, decision(plan, operator_name="envelope")))
    assert error.refusal == "wrong_state" and len(ctx.rows) == before


def test_a_blank_name_is_no_watcher(ctx):
    error = refused(intake.on_approval(ctx, decision(proposed(ctx), watcher_name="  ")))
    assert "physical stop" in error.words and ctx.state.state == "awaiting_approval"


def _new_margins(ctx):
    ctx.margins = Margins(build.margins(version="margins@2"))


def _new_package(ctx):
    ctx.fleet.robots["mule-01"].package["package_hash"] = "sha256:" + "1" * 64


def _new_zone(ctx):
    ctx.world = world(zones=(ZONES - {"search_area"}) | {"wet_floor"})


def _new_model(ctx):
    ctx.slots = FakeSlots([build.slot("planner"), build.slot("decide", model_id="other-model")])


def _paused_skill(ctx):
    ctx.fleet.robots["rover-01"].record["paused"] = [{"skill": "pick", "by": "Test", "at": 1798111000, "why": "It slips."}]


@pytest.mark.parametrize("change, words", [
    (_new_margins, "The margins file changed"), (_new_package, "The package of a robot changed"), (_new_zone, "A zone changed"),
    (_new_model, "The model of an agent changed"), (_paused_skill, "Its skill pick is paused."),
])
def test_a_plan_whose_inputs_changed_is_not_approved_and_a_new_one_is_made(ctx, change, words):
    plan = proposed(ctx)
    change(ctx)
    error = refused(intake.on_approval(ctx, decision(plan)))
    assert (error.refusal, error.plan_version) == ("plan_changed", 1)
    assert words in error.words and error.words.endswith("A new plan is being made.")
    assert ctx.state.state == "awaiting_approval" and ctx.state.plan is None
    if change is _paused_skill:
        return  # no plan is possible until the skill is back
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    assert ctx.state.proposed["plan_version"] == 2 and ctx.state.proposed["digest"] != plan["digest"]
    do(intake.on_approval(ctx, decision(ctx.state.proposed)))
    assert ctx.state.state == "executing"


def test_a_second_click_does_not_ask_the_planner_again(ctx):
    plan = proposed(ctx)
    _new_margins(ctx)
    refused(intake.on_approval(ctx, decision(plan)))
    gen = ctx.mem.planner_gen
    refused(intake.on_approval(ctx, decision(plan)))
    assert ctx.mem.planner_gen == gen and ctx.mem.planner_busy


def test_a_plan_that_a_question_replaced_is_not_approved(ctx):
    """The planner asks about the changed inputs, so the app must not show the old plan any more."""
    plan = proposed(ctx)
    _new_margins(ctx)
    refused(intake.on_approval(ctx, decision(plan)))
    let_planner_answer(ctx, {"schema": draft.PAGE, "disposition": "clarify", "words": "Which box?"})
    assert ctx.state.state == "clarifying" and ctx.state.proposed is None
    assert refused(intake.on_approval(ctx, decision(plan))).refusal == "wrong_state"
    assert not ctx.mem.planner_busy


def test_an_edit_stops_the_plan_that_is_being_made(ctx):
    """Else the plan for the old question would come, and nobody would read the words of the edit."""
    plan = proposed(ctx)
    _new_margins(ctx)
    refused(intake.on_approval(ctx, decision(plan)))
    gen = ctx.mem.planner_gen
    do(intake.on_approval(ctx, decision(plan, "edit", words="Search the left side first.")))
    assert ctx.state.state == "planning" and not ctx.mem.planner_busy and "planner" not in ctx.jobs
    assert ctx.mem.planner_gen > gen


@pytest.mark.parametrize("name", ["CHECKS_VERSION", "ARENA_RULES", "ENVELOPE_RULES"])
def test_a_plan_made_under_other_rules_is_not_approved(ctx, monkeypatch, name):
    plan = proposed(ctx)
    monkeypatch.setattr(intake, name, "other@2")
    error = refused(intake.on_approval(ctx, decision(plan)))
    assert error.refusal == "plan_changed"
    assert error.words == "The rules of the plan check changed after this plan was shown. A new plan is being made."


def _robot_gone(ctx):
    ctx.fleet.robots["mule-01"].record["state"] = "approved"


@pytest.mark.parametrize("change", [_robot_gone, _world_down])
def test_an_approval_without_a_robot_or_without_the_world_is_refused(ctx, change):
    plan = proposed(ctx)
    change(ctx)
    assert refused(intake.on_approval(ctx, decision(plan))).refusal == "robot_not_ready"
    assert ctx.state.proposed == plan and "planner" not in ctx.jobs


def test_a_rejected_first_plan_ends_the_mission(ctx):
    do(intake.on_approval(ctx, decision(proposed(ctx), "reject")))
    assert (ctx.state.state, ctx.state.ending_reason) == ("ending", "plan_rejected")
    assert [r["words"] for r in ctx.rows[-2:]] == ["Sam rejected plan version 1.", "Sam rejected the first plan."]


def test_the_next_stage_is_shown_and_waits_for_the_lead(ctx):
    """The lead did not allow the stages to start by themselves. No model is asked."""
    running(ctx, allow=("extra_look",))
    ctx.state.tasks["t1"].state = "done"
    jobs, before = dict(ctx.jobs), len(ctx.rows)
    do(intake.next_stage(ctx))
    assert events(ctx)[before:] == ["plan_proposed"] and ctx.jobs == jobs
    plan = ctx.state.proposed
    assert ctx.state.state == "awaiting_approval" and plan["change"]["class"] == "next_stage" and plan["plan_version"] == 2
    assert "t1" not in [task["task_id"] for task in plan["tasks"]] and not plan["stages"][0]["preview"]
    do(intake.on_approval(ctx, decision(plan, allow=["extra_look"])))
    assert ctx.state.state == "executing" and ctx.state.tasks["t1"].state == "done"
    assert ctx.state.tasks["t2"].state == "waiting"


def test_a_next_stage_that_the_lead_rejects_leaves_the_robots_holding(ctx):
    running(ctx, allow=())
    ctx.state.tasks["t1"].state = "done"
    do(intake.next_stage(ctx))
    do(intake.on_approval(ctx, decision(ctx.state.proposed, "reject", words="Not today.")))
    assert ctx.state.state == "recovering"
    assert ctx.state.ask == {"words": "Plan version 2 is dropped, and the work waits. Write a message, or press End."}


def test_a_changed_plan_that_the_lead_rejects_blames_nobody_and_does_not_bring_back_the_old_plan(ctx):
    """The message asked for a change, so the old plan is not what the lead wants."""
    running(ctx)
    do(intake.on_message(ctx, message("now", "Do not use the mule.")))
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    do(intake.on_approval(ctx, decision(ctx.state.proposed, "reject")))
    row = ctx.rows[-1]
    assert (row["event"], row["decided_by"]) == ("recovery", "code") and not {"reason", "class"} & row.keys()
    assert ctx.state.state == "recovering" and ctx.state.ask == {"words": row["words"]}
    do(intake.on_message(ctx, message("now", "Carry the box with the rover.")))
    assert (ctx.state.state, ctx.state.ask) == ("planning", None)


def test_when_no_robot_can_do_the_repair_the_lead_reads_why(ctx):
    running(ctx)
    fail(ctx, "t15", "PROOF_FAILED")
    ctx.fleet.robots["drone-01"].record["paused"] = [
        {"skill": skill, "by": "Test", "at": 1798111000, "why": "The camera is dark."} for skill in ("fly_to", "hover")]
    do(intake.recover(ctx, "t15"))
    row = ctx.rows[-1]
    assert (row["event"], row["decided_by"], row["reason"], row["task_id"]) == ("recovery", "code", "PROOF_FAILED", "t15")
    assert ctx.state.state == "recovering" and "suspended" not in events(ctx) and "planner" not in ctx.jobs
    assert row["words"].startswith("No robot can do this: ") and row["words"].endswith("Write a message, or press End.")


def test_a_message_while_a_plan_waits_drops_it_and_asks_the_planner(ctx):
    """The planner has to read the words, also when it was busy with another question."""
    proposed(ctx)
    do(intake.on_message(ctx, message("now", "Look behind the desk.")))
    assert ctx.state.state == "planning" and ctx.state.proposed is None
    do(intake.ask_planner(ctx))
    assert "Look behind the desk." in question_to_planner(ctx)


def test_the_plan_names_the_model_that_made_it(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    record = build.example("executive", "model_call--rover-picks") | {"model_id": "another-model"}  # the slot changed after the question
    ctx.models = FakeModels([ModelAnswer("answered", text=json.dumps(build.derive_draft(plan_1())), record=record)])
    event = do(ctx.jobs.pop("planner"))
    do(intake.on_planner_done(ctx, event.gen, event.result))
    plan = ctx.state.proposed
    assert plan["versions"]["planner"].startswith("another-model, ")
    assert plan["digest"] == plans.digest(plan)


def test_a_rejected_repair_asks_the_lead_how_to_go_on(ctx):
    running(ctx, allow=())
    fail(ctx, "t14", "OBJECT_LOST", "The jaws closed empty.")
    do(intake.recover(ctx, "t14"))
    let_planner_answer(ctx, FOUND_AGAIN)
    do(intake.on_approval(ctx, decision(ctx.state.proposed, "reject")))
    assert ctx.state.state == "recovering" and ctx.state.plan["plan_version"] == 1
    assert ctx.state.ask | {"words": ""} == {"reason": "OBJECT_LOST", "class": "world_changed", "words": "", "task_id": "t14", "robot_id": "rover-01"}
    assert ctx.state.ask["words"] == "Sam rejected plan version 2. t14 failed. The jaws closed empty. Write a message, or press End."


def test_an_edit_starts_a_new_round_with_the_words(ctx):
    do(intake.on_approval(ctx, decision(proposed(ctx), "edit", words="Search the left side first.")))
    assert ctx.state.state == "planning" and ctx.rows[-1]["words"] == "Sam wants plan version 1 changed. Search the left side first."
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    assert ctx.state.proposed["plan_version"] == 2


def test_the_planner_reads_the_edited_plan_and_the_words(ctx):
    do(intake.on_approval(ctx, decision(proposed(ctx), "edit", words="Search the left side first.")))
    do(intake.ask_planner(ctx))
    asked = question_to_planner(ctx)
    assert "Search the left side first." in asked
    assert all(json.dumps(task["words"]) in asked for task in plan_1()["tasks"])


# Messages


def message(when: str, words: str = "Leave the gray boxes alone.") -> dict:
    return pages.check({"schema": "hive.operator_message/v1", "message_id": "msg-0001", "words": words, "when": when, "operator_name": "Sam"})


def test_the_planner_reads_only_the_tasks_that_are_still_open(ctx):
    """In the form in which it writes them: a person step is its name."""
    running(ctx)
    fail(ctx, "t14", "OBJECT_LOST")
    do(intake.ask_planner(ctx))
    block = question_to_planner(ctx).split("OPEN TASKS OF THE NEWEST PLAN")[1].split("ANSWERS OF THE OPERATOR")[0]
    assert [json.loads(line) for line in block.splitlines() if line.startswith("{")] == rest_of_the_plan("t14")["tasks"]


def test_a_message_for_now_makes_a_new_plan(ctx):
    proposed(ctx)
    do(intake.on_message(ctx, message("now")))
    assert ctx.state.state == "planning" and ctx.rows[-1]["words"] == "Sam: Leave the gray boxes alone."
    do(intake.ask_planner(ctx))
    assert "Leave the gray boxes alone." in question_to_planner(ctx)


def test_a_message_never_touches_a_running_attempt(ctx):
    running(ctx)
    fail(ctx, "t14", "OBJECT_LOST")
    ctx.state.tasks["t14"].state = "running"
    attempt = ctx.state.attempts["m12.r1.t14.a1"]
    attempt.state = "working"
    do(intake.on_message(ctx, message("now")))
    assert ctx.state.state == "executing" and attempt.state == "working" and not attempt.cancel_asked
    assert ctx.agents.calls == []


def test_a_message_for_the_next_stage_waits(ctx):
    running(ctx)
    do(intake.on_message(ctx, message("next_stage")))
    assert ctx.state.state == "executing" and len(ctx.state.messages) == 1


def test_a_message_during_planning_is_read_by_a_new_question(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    gen = ctx.mem.planner_gen
    do(intake.on_message(ctx, message("now")))
    assert not ctx.mem.planner_busy and "planner" not in ctx.jobs
    do(intake.on_planner_done(ctx, gen, PlannerResult("findings")))
    assert ctx.state.state == "planning"


def test_a_message_answers_the_question_to_the_lead(ctx):
    running(ctx)
    fail(ctx, "t14", "OBJECT_LOST", "The jaws closed empty.")
    ctx.state.budgets["M-budget-look-repeat"] = 0
    do(intake.recover(ctx, "t14"))
    do(intake.on_message(ctx, message("now", "I put the box back.")))
    assert ctx.state.state == "planning"
    do(intake.ask_planner(ctx))
    asked = question_to_planner(ctx)
    assert "I put the box back." in asked and "class world_changed, reason OBJECT_LOST" in asked and "The jaws closed empty." in asked
    assert '"The box of this mission is box_17. It is no longer where it was, and no sensor has seen it since."' in asked


def test_without_a_mission_nobody_reads_a_message(ctx):
    assert refused(intake.on_message(ctx, message("now"))).refusal == "wrong_state"


# After a failure


@pytest.mark.parametrize("case_id, task_id, reason", [
    ("box-not-on-deck", "t15", "PROOF_FAILED"), ("battery-low", "t3", "BATTERY_LOW")])
def test_a_repair_that_the_lead_allowed_runs_at_once(ctx, case_id, task_id, reason):
    running(ctx)
    fail(ctx, task_id, reason)
    before, ctx.models = dict(ctx.state.budgets), FakeModels()
    do(intake.recover(ctx, task_id))
    assert said(ctx, 3) == case_rows(case_id)
    plan = ctx.state.plan
    assert (ctx.state.state, plan["plan_version"], ctx.state.approval["operator_name"]) == ("executing", 2, "envelope")
    assert (plan["tasks"], plan["change"], plan["stages"]) == tuple(case_plan(case_id)[k] for k in ("tasks", "change", "stages"))
    assert sum(before.values()) - sum(ctx.state.budgets.values()) == 1
    assert ctx.models.calls == [] and "planner" not in ctx.jobs


def test_after_a_lost_box_the_planner_writes_the_plan_and_it_runs_at_once_when_the_lead_allowed_that(ctx):
    running(ctx)
    fail(ctx, "t14", "OBJECT_LOST")
    before, rows = dict(ctx.state.budgets), len(ctx.rows)
    do(intake.recover(ctx, "t14"))
    assert (len(ctx.rows), ctx.mem.planning_for, ctx.state.plan["plan_version"]) == (rows, "t14", 1)  # code decides nothing about it
    let_planner_answer(ctx, FOUND_AGAIN)
    assert said(ctx, 3) == case_rows("grip-fails")
    plan = ctx.state.plan
    assert (ctx.state.state, plan["plan_version"], ctx.state.approval["operator_name"]) == ("executing", 2, "envelope")
    assert (plan["tasks"], plan["change"], plan["stages"]) == tuple(case_plan("grip-fails")[k] for k in ("tasks", "change", "stages"))
    assert ctx.state.budgets == before | {"M-budget-look-repeat": before["M-budget-look-repeat"] - 1}


def test_a_repair_that_the_lead_did_not_allow_waits_for_the_lead(ctx):
    running(ctx, allow=("next_stage",))
    fail(ctx, "t14", "OBJECT_LOST")
    do(intake.recover(ctx, "t14"))
    let_planner_answer(ctx, FOUND_AGAIN)
    assert [(r["event"], r.get("decided_by")) for r in ctx.rows[-2:]] == [("recovery", "code"), ("plan_proposed", None)]
    assert ctx.state.state == "awaiting_approval" and ctx.state.plan["plan_version"] == 1
    assert ctx.state.budgets == BUDGETS
    do(intake.on_approval(ctx, decision(ctx.state.proposed)))
    assert ctx.state.state == "executing" and ctx.state.plan["change"]["class"] == "repeat_after_look"


def test_with_the_budget_spent_the_lead_is_asked(ctx):
    running(ctx)
    fail(ctx, "t14", "OBJECT_LOST")
    ctx.state.budgets["M-budget-look-repeat"] = 0
    do(intake.recover(ctx, "t14"))
    assert ctx.rows[-1]["event"] == "recovery" and ctx.rows[-1]["decided_by"] == "code"
    assert ctx.state.state == "recovering" and ctx.state.ask["words"].endswith("Write a message, or press End.")
    assert ctx.state.proposed is None


def test_the_lead_can_approve_a_look_whose_check_counts_from_the_failed_task(ctx):
    running(ctx, allow=("next_stage",))
    fail(ctx, "t15", "PROOF_FAILED")
    do(intake.recover(ctx, "t15"))
    look = next(task for task in ctx.state.proposed["tasks"] if task["success"][0]["fresh"].get("after_task") == "t15")
    assert look["kind"] == "observe" and "t15" not in [task["task_id"] for task in ctx.state.proposed["tasks"]]
    do(intake.on_approval(ctx, decision(ctx.state.proposed)))
    assert ctx.state.state == "executing" and ctx.state.plan["change"]["class"] == "extra_look"


def test_a_repair_that_does_not_pass_the_check_of_a_plan_asks_the_lead(ctx):
    running(ctx)
    fail(ctx, "t12", "PATH_BLOCKED")
    ctx.world = world((box(),), relations=(belief("held_by", "rover-01/gripper", captured_at=3.0),))  # seen after the task had failed
    do(intake.recover(ctx, "t12"))
    assert ctx.state.state == "recovering" and ctx.state.proposed is None and ctx.state.plan["plan_version"] == 1
    assert ctx.state.ask["words"].startswith("t12 drives to the box, but the box is in the gripper.")


LOST = pytest.mark.parametrize("reason", ["OBJECT_LOST", "OBJECT_NOT_FOUND"])


@LOST
def test_where_the_box_was_before_it_got_lost_does_not_stop_the_repair(ctx, reason):
    """The world keeps the old relation, because nobody saw the box fall."""
    running(ctx)
    fail(ctx, "t14", reason)
    ctx.world = world((box(),), relations=(belief("held_by", "rover-01/gripper", state="predicted", captured_at=1.5),))
    assert do(intake.known_now(ctx))[1].box_place == "floor"
    do(intake.recover(ctx, "t14"))
    let_planner_answer(ctx, FOUND_AGAIN)
    assert (ctx.state.state, ctx.state.plan["plan_version"], ctx.rows[-1]["event"]) == ("executing", 2, "plan_approved")


@LOST
@pytest.mark.parametrize(("task_id", "relation", "value"), [("t15", "held_by", "rover-01/gripper"), ("t16", "on", "mule-01/deck")])
def test_a_box_that_a_robot_had_and_lost_is_a_question_for_the_planner(ctx, task_id, relation, value, reason):
    """Code does not know what to do instead, and the same tasks again would lose the box the same way."""
    running(ctx)
    fail(ctx, task_id, reason)
    ctx.world = world((box(),), relations=(belief(relation, value, state="stale", captured_at=1.5),))
    assert do(intake.known_now(ctx))[1].box_place == "floor"
    do(intake.recover(ctx, task_id))
    assert (ctx.state.plan["plan_version"], ctx.state.proposed, ctx.mem.planning_for) == (1, None, task_id)
    assert f"reason {reason}" in question_to_planner(ctx)


@pytest.mark.parametrize(("words", "place"), [
    ("mule-01/deck is empty in the newest look of drone-01 (color).", "floor"), ("The look is too old.", "deck")])
def test_an_empty_deck_in_the_look_at_home_takes_away_what_was_seen_on_it_before(ctx, words, place):
    """The world keeps the old relation, because nobody saw the box fall."""
    running(ctx)
    fail(ctx, "t18", "PROOF_FAILED")
    ctx.state.budgets["M-budget-look-again"] = 0
    ctx.world = world((seen(captured_at=3.0),), relations=(belief("on", "mule-01/deck", state="stale", captured_at=2.1),))
    proof = no_proof("m12.r1.t18.a1", "o761")
    proof["checks"][0] |= {"words": words, "anchor_at": 2.5}
    ctx.state.tasks["t18"].proof = proof
    assert do(intake.known_now(ctx))[1].box_place == place
    do(intake.recover(ctx, "t18"))
    assert ctx.state.state == ("executing" if place == "floor" else "recovering")
    assert ctx.mem.planning_for == ("t18" if place == "floor" else None)
    if place == "floor":
        asked = question_to_planner(ctx)
        assert f"The check says: {words}" in asked and "The box was on" not in asked


def seen(name: str = "box_17", **over) -> dict:
    return box(name, (belief("", "box", property="class") | over,))


@pytest.mark.parametrize(("found", "known"), [
    ((), False), ((seen(captured_at=1.5),), False), ((seen("box_23", captured_at=3.0),), False),
    ((seen(captured_at=3.0),), True), ((seen(captured_at=3.0, state="predicted"),), False)])
def test_after_a_loss_nobody_drives_to_the_box_before_a_sensor_saw_it_again(ctx, found, known):
    running(ctx)
    fail(ctx, "t16", "OBJECT_LOST")  # at 2.0
    ctx.world = world(found)
    facts = do(intake.known_now(ctx))[1]
    assert facts.target_known is known
    again = json.loads(re.sub(r'"t(1[2-9])"', lambda task: f'"t{int(task[1]) + 20}"', json.dumps(rest_of_the_plan("t12"))))
    del again["tasks"][0]["after"]
    plan, findings = intake.compile_plan(again, intake._frame(ctx, intake.live_cards(ctx.fleet)), intake.live_cards(ctx.fleet), facts)
    assert first(findings) == ([] if known else ["t32 drives to the box before the box is tied to one LiDAR box."])


def _bring_home(ctx, **over) -> None:
    """The rover drove off with the box, but that attempt has not ended well."""
    page = {"task_id": "t40", "kind": "task", "robot_id": "rover-01", "words": "Drive home with the box.", "success": [
        {"pred": pred, "args": args, "fresh": {"after": "move_end", "max_age": "M-age-relation"}, "prover": "self"}
        for pred, args in (("at", ["rover-01", "home_base", "M-at-tol"]), ("held_by", ["target", "rover-01/gripper"]))]}
    ctx.state.tasks["t40"] = TaskRec(page, "failed", "m12.r1.t40.a1")
    ctx.state.attempts["m12.r1.t40.a1"] = AttemptRec("m12.r1.t40.a1", "t40", "rover-01", 1, "task", {}, 3.0, state="failed", state_at=5.0, **over)
    ctx.state.grants["motion-9"] = GrantRec("motion-9", "motion", "rover-01", "m12.r1.t40.a1", 4.0)


def _way_is_blocked(ctx):
    _bring_home(ctx, reason="PATH_BLOCKED")


def _box_falls(ctx):
    _bring_home(ctx, reason="OBJECT_LOST")


def _steps_aside(ctx):
    ctx.state.grants["motion-9"] = GrantRec("motion-9", "motion", "mule-01", "yield:mule-01", 4.0)


def _arm_stops(ctx):
    ctx.state.tasks["t15"].state = "failed"
    ctx.state.grants["motion-9"] = GrantRec("motion-9", "motion", "rover-01", "m12.r1.t15.a1", 4.0)


@pytest.mark.parametrize(("change", "still_there"), [
    (None, {"t12", "t13"}), (_arm_stops, {"t12", "t13"}), (_steps_aside, {"t12"}), (_way_is_blocked, set()), (_box_falls, set())])
def test_a_robot_that_drove_off_does_not_stand_where_a_finished_task_says(ctx, change, still_there):
    running(ctx)
    fail(ctx, "t15", "TIMEOUT")
    if change:
        change(ctx)
    assert {"t12", "t13"} - do(intake.known_now(ctx))[1].outdated == still_there


@pytest.mark.parametrize(("task_id", "seen", "place"), [
    ("t13", [("held_by", "rover-01/gripper")], "gripper"), ("t18", [("on", "mule-01/deck"), ("in", "home_base")], "home")])
def test_a_robot_that_moves_no_box_and_does_not_find_a_thing_says_nothing_about_the_place_of_the_box(ctx, task_id, seen, place):
    """The mule does not find the rover, or the last look misses the box: the box is still where a sensor saw it."""
    running(ctx)
    fail(ctx, task_id, "OBJECT_NOT_FOUND")
    ctx.world = world((box(),), relations=tuple(belief(*relation, captured_at=1.5) for relation in seen))
    assert do(intake.known_now(ctx))[1].box_place == place
    do(intake.recover(ctx, task_id))
    assert (ctx.state.plan["plan_version"], ctx.mem.planning_for) == (1, task_id)


def test_a_box_that_was_delivered_is_not_gripped_again_after_a_look_that_missed_it(ctx):
    running(ctx)
    fail(ctx, "t18", "OBJECT_NOT_FOUND")
    ctx.fleet.robots["drone-01"] = robot("drone-01", landed="in_air")
    ctx.world = world((box(),), relations=(belief("on", "mule-01/deck", captured_at=1.5), belief("in", "home_base", captured_at=1.5)))
    do(intake.recover(ctx, "t18"))
    page = build.derive_draft(plan_1())
    *_, drive, dock, pick, place, carry, ready, look, land = page["tasks"]
    again = json.dumps([drive | {"after": ["t0"]}, dock, pick, place, carry, ready, look, land])
    again = json.loads(re.sub(r'"t(\d+)"', lambda found: f'"t{int(found[1]) + 20}"', again))  # the same work under new ids
    page["tasks"] = [{key: value for key, value in land.items() if key != "after"} | {"task_id": "t20"}, *again]
    let_planner_answer(ctx, page, page)
    assert ctx.state.plan["plan_version"] == 1 and ctx.state.proposed is None


def _add_rover(ctx):
    robot_ = robot("rover-01")
    text = json.dumps({"record": robot_.record, "package": robot_.package, "heartbeat": robot_.heartbeat}).replace("rover-01", "rover-02")
    made = json.loads(text)
    ctx.fleet.robots["rover-02"] = RobotNow("rover-02", made["record"], made["package"], made["heartbeat"], gateway=build.gateway("rover-02"))


def rest_of_the_plan(first: str) -> dict:
    """What the planner writes when the work goes on at one task of the plan."""
    page = build.derive_draft(plan_1())
    ids = [task["task_id"] for task in page["tasks"]]
    page["tasks"] = page["tasks"][ids.index(first):]
    return page


def _second_witness_is_out(ctx) -> None:
    """The rover that should look at the parked mule may not turn towards it any more; the other one still may."""
    _add_rover(ctx)
    running(ctx)
    fail(ctx, "t11", "SKILL_PAUSED", "My base is paused.")
    assert ctx.state.tasks["t11"].task["robot_id"] == "rover-02"
    ctx.fleet.robots["rover-02"].record["paused"] = [{"skill": "drive_step", "by": "Test", "at": 1798111000, "why": "It drifts."}]


def test_a_failure_without_a_template_goes_to_the_planner_and_then_through_the_envelope(ctx):
    _second_witness_is_out(ctx)
    do(intake.recover(ctx, "t11"))
    assert ctx.mem.planning_for == "t11" and ctx.mem.planner_busy and ctx.state.state == "executing"
    let_planner_answer(ctx, rest_of_the_plan("t11"))
    rows = [(r["event"], r.get("decided_by"), r.get("class"), r.get("task_id")) for r in ctx.rows[-3:]]
    assert rows[0] == ("recovery", "envelope", "cannot_here", "t11")
    assert ctx.state.plan["plan_version"] == 2 and ctx.state.plan["change"]["class"] == "other_robot_looks"
    assert next(t for t in ctx.state.plan["tasks"] if t["task_id"] == "t11")["robot_id"] == "rover-01"
    assert ctx.state.budgets["M-budget-look-again"] == BUDGETS["M-budget-look-again"] - 1
    assert ctx.state.plan["digest"] == plans.digest(ctx.state.plan) and ctx.mem.planning_for is None


def test_a_repair_of_the_planner_whose_budget_is_spent_asks_the_lead(ctx):
    _second_witness_is_out(ctx)
    do(intake.recover(ctx, "t11"))
    ctx.state.budgets["M-budget-look-again"] = 0
    let_planner_answer(ctx, rest_of_the_plan("t11"))
    assert ctx.state.state == "recovering" and ctx.state.proposed is None and ctx.state.plan["plan_version"] == 1
    assert "The budget for this kind of repair is used up." in ctx.state.ask["words"]


@pytest.mark.parametrize("change, name", [(_new_zone, "the zones"), (_new_package, "a robot package"), (_new_margins, "the margins")])
def test_a_repair_after_a_change_by_a_person_waits_for_the_lead(ctx, change, name):
    running(ctx)
    fail(ctx, "t14", "OBJECT_LOST")
    change(ctx)
    do(intake.recover(ctx, "t14"))
    let_planner_answer(ctx, FOUND_AGAIN)
    plan = ctx.state.proposed
    assert (ctx.state.state, ctx.state.plan["plan_version"], plan["plan_version"]) == ("awaiting_approval", 1, 2)
    assert plan["change"]["words"].startswith(f"The approval no longer holds: {name} changed since it was given. The rover could not grip")
    assert (ctx.rows[-2]["decided_by"], ctx.state.budgets) == ("code", BUDGETS)
    do(intake.on_approval(ctx, decision(plan)))
    assert ctx.state.state == "executing" and dispatch.changed_inputs(ctx) == []  # the lead has approved the inputs of now


def test_a_waiting_task_that_lost_its_skill_is_repaired_with_that_reason(ctx):
    """track.py asks for this plan before the task is due."""
    _add_rover(ctx)
    running(ctx)
    fail(ctx, "t13", "ROBOT_BUSY")
    ctx.state.tasks["t13"].state = "done"
    ctx.fleet.robots["rover-01"].record["paused"] = [{"skill": "pick", "by": "Test", "at": 1798111000, "why": "It slips."}]
    do(intake.ask_planner(ctx, recovery=("cannot_here", "SKILL_PAUSED", "The rover may not grip any more.")))
    ctx.mem.planning_for = "t14"
    # The other rover has to come to the box itself, and the mule to it. Nobody has approved that yet.
    again = json.dumps(rest_of_the_plan("t12")).replace("rover-01", "rover-02").replace('"t12"', '"t32"').replace('"t13"', '"t33"')
    let_planner_answer(ctx, json.loads(again))
    row = next(r for r in ctx.rows if r["event"] == "recovery")
    assert (row["reason"], row["class"], row["task_id"], row["decided_by"]) == ("SKILL_PAUSED", "cannot_here", "t14", "code")
    assert "attempt_id" not in row and ctx.state.proposed["plan_version"] == 2


def test_the_planner_gets_the_class_the_reason_and_the_words_of_the_agent(ctx):
    _add_rover(ctx)
    running(ctx)
    fail(ctx, "t14", "SKILL_PAUSED", "My gripper is paused.")
    do(intake.recover(ctx, "t14"))
    asked = question_to_planner(ctx)
    assert "class cannot_here, reason SKILL_PAUSED" in asked and "The robot says: My gripper is paused." in asked
    assert f"t14 of rover-01 failed: {ctx.state.tasks['t14'].task['words']}" in asked


def test_the_planner_gets_all_facts_of_a_box_that_fell_on_the_way(ctx):
    """What the agent tried and is sure of, where the box was right before, and where it was seen since. No word on what to do."""
    running(ctx)
    fail(ctx, "t15", "TIMEOUT")
    ctx.state.tasks["t15"].state = "waiting"
    ctx.state.attempts.pop("m12.r1.t15.a1")
    ctx.state.tasks["t15"].attempt_id = None
    _bring_home(ctx, reason="OBJECT_LOST", hand_up={
        "kind": "failed", "words": "The box is gone.", "tried": [{"approach": "I drove slower.", "reason": "OBJECT_LOST"}],
        "known": ["The jaws are empty since the second turn."]})
    red = belief("", "red", property="color", captured_at=1.0)
    ctx.world = world((box("box_17", (red, belief("held_by", "rover-01/gripper", state="stale", captured_at=4.0), belief("", "box", property="class", captured_at=6.0))),))
    do(intake.recover(ctx, "t40"))
    asked = question_to_planner(ctx)
    failed = next(line for line in asked.splitlines() if line.startswith("class world_changed, reason OBJECT_LOST"))
    for fact in ("t40 of rover-01 failed: Drive home with the box.", "The robot says: The box is gone.", "It tried: I drove slower. (OBJECT_LOST).",
                 "It is sure of: The jaws are empty since the second turn.", "The box was in the jaws of rover-01 when t40 began. rover-01 lost it while it drove."):
        assert fact in failed
    assert '"box_17: red, on the floor, ' in asked and "held by" not in asked
    assert '"The box of this mission is box_17. It is on the floor."' in asked


def test_the_planner_reads_which_robots_have_no_place(ctx):
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    assert '"Nobody knows where the robots stand."' in question_to_planner(ctx)
    good = {"state": "good", "captured_at": ctx.clock.now()}
    ctx.fleet.robots["rover-01"].pose = good
    ctx.fleet.robots["drone-01"].pose = good | {"captured_at": ctx.clock.now() - 60.0}
    do(intake.ask_planner(ctx))
    asked = question_to_planner(ctx)
    assert "where mule-01 stands" in asked and "where drone-01 stands" in asked and "where rover-01 stands" not in asked


def test_when_the_planner_finds_no_repair_the_lead_is_asked(ctx):
    _add_rover(ctx)
    running(ctx)
    fail(ctx, "t14", "SKILL_PAUSED")
    do(intake.recover(ctx, "t14"))
    do(intake.on_planner_done(ctx, ctx.mem.planner_gen, PlannerResult("findings", findings=("t14 waits for t99.",))))
    assert (ctx.state.state, ctx.state.ask["reason"], ctx.state.ask["task_id"]) == ("recovering", "PLANNER_FAILED", "t14")
    assert "t14 waits for t99." in ctx.state.ask["words"]


def test_a_refusal_after_the_first_approval_asks_the_lead_and_does_not_end(ctx):
    running(ctx)
    do(intake.on_message(ctx, message("now", "Paint the box green.")))
    assert ctx.state.state == "planning"
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, {"schema": draft.PAGE, "disposition": "reject", "words": "No robot can paint."})
    assert (ctx.state.state, ctx.state.ask) == ("recovering", {"words": "No robot can paint. Write a message, or press End."})


def test_a_repair_that_the_planner_refuses_names_the_failure_and_not_the_planner(ctx):
    _add_rover(ctx)
    running(ctx)
    fail(ctx, "t14", "SKILL_PAUSED")
    do(intake.recover(ctx, "t14"))
    let_planner_answer(ctx, {"schema": draft.PAGE, "disposition": "reject", "words": "No other gripper is near."})
    ask = ctx.state.ask
    assert (ask["reason"], ask["class"], ask["task_id"]) == ("SKILL_PAUSED", "cannot_here", "t14")
    assert ask["words"].startswith("No other gripper is near.")


def test_a_new_plan_may_not_change_the_goal(ctx):
    running(ctx)
    do(intake.on_message(ctx, message("now", "The deck of the mule is far enough.")))
    do(intake.ask_planner(ctx))
    easier = build.derive_draft(plan_1())
    del easier["goal_checks"][0]
    let_planner_answer(ctx, easier, easier)
    assert ctx.state.state == "recovering" and ctx.state.proposed is None
    assert "The goal checks differ from those the lead approved." in ctx.state.ask["words"]


def test_without_another_robot_the_lead_is_asked(ctx):
    running(ctx)
    fail(ctx, "t13", "SKILL_PAUSED")
    ctx.fleet.robots["mule-01"].record["paused"] = [{"skill": "dock_to", "by": "Test", "at": 1798111000, "why": "Test."}]
    do(intake.recover(ctx, "t13"))
    row = ctx.rows[-1]
    assert (row["event"], row["decided_by"], row["class"], row["robot_id"]) == ("recovery", "code", "cannot_here", "mule-01")
    assert row["words"].startswith("The mule may not dock any more. No other robot can take its place.")


def test_an_empty_search_names_its_looks(ctx):
    running(ctx)
    fail(ctx, "t3", "OBJECT_NOT_FOUND")
    ctx.state.attempts["m12.r1.t3.a1"].hand_up = {"kind": "failed", "words": "Nothing red.", "tried": [
        {"approach": "Round 1", "reason": "OBJECT_NOT_FOUND", "observation_ids": ["o1", "o2"]},
        {"approach": "Round 2", "reason": "OBJECT_NOT_FOUND", "observation_ids": ["o2", "o3"]}, {"approach": "Waited", "reason": "TIMEOUT"}]}
    do(intake.recover(ctx, "t3"))
    assert ctx.rows[-1]["observation_ids"] == ["o1", "o2", "o3"]


def test_a_question_after_an_extra_look_names_the_looks_of_both(ctx):
    running(ctx)
    fail(ctx, "t15", "PROOF_FAILED")
    ctx.state.tasks["t15"].proof = no_proof("m12.r1.t15.a1", "o744")
    do(intake.recover(ctx, "t15"))
    assert next(r for r in ctx.rows if r["event"] == "recovery")["observation_ids"] == ["o744"]
    look = next(rec for rec in ctx.state.tasks.values() if rec.task["kind"] == "observe" and rec.state == "waiting")
    name = look.task["task_id"]
    look.state, look.reason, look.attempt_id = "failed", "PROOF_FAILED", f"m12.r2.{name}.a1"
    ctx.state.attempts[look.attempt_id] = AttemptRec(look.attempt_id, name, "drone-01", 2, "observe", {}, 1.0, state="completed", state_at=2.0)
    look.proof = no_proof(look.attempt_id, "o761", "o762")
    do(intake.recover(ctx, name))
    assert ctx.rows[-1]["observation_ids"] == ctx.state.ask["observation_ids"] == ["o744", "o761", "o762"]


def test_the_proof_of_an_older_attempt_is_not_named(ctx):
    running(ctx)
    fail(ctx, "t15", "PROOF_FAILED")
    ctx.state.tasks["t15"].proof = no_proof("m12.r1.t15.a0", "o700")
    assert intake.looks(ctx.state, ctx.state.tasks["t15"]) == {}


def test_nothing_red_lands_the_drone_and_ends(ctx):
    running(ctx)
    fail(ctx, "t3", "OBJECT_NOT_FOUND")
    ctx.state.target = None
    do(intake.recover(ctx, "t3"))
    assert said(ctx, 1) == case_rows("nothing-red")[:1]
    assert ctx.state.ending_reason == "object_not_found" and ctx.state.state == "executing"
    assert [r.task["success"][0]["pred"] for r in ctx.state.tasks.values() if r.state == "waiting"] == ["landed"]


@pytest.mark.parametrize("reason, cause, rows", [
    ("MOTOR_FAULT", "failure", ["recovery", "suspended"]), ("RECORD_FAILED", "failure", ["recovery", "suspended"]),
    ("MODEL_OUTAGE", "model_outage", ["suspended"]), ("LINK_LOST", "link_lost", ["suspended"]),
    ("MANUAL_OVERRIDE", "manual", ["suspended"]), ("ATTEMPT_UNKNOWN", "agent_down", ["suspended"])])
def test_a_fault_or_a_person_suspends_the_mission(ctx, reason, cause, rows):
    running(ctx)
    fail(ctx, "t14", reason)
    before = len(ctx.rows)
    do(intake.recover(ctx, "t14"))
    assert events(ctx)[before:] == rows
    assert (ctx.state.state, ctx.state.suspend_cause, ctx.state.suspend_robot_id) == ("suspended", cause, "rover-01")


def test_after_a_resume_every_plan_goes_to_the_lead(ctx):
    running(ctx)
    fail(ctx, "t13", "ROBOT_BUSY")
    ctx.state.tasks["t13"].state = "done"
    ctx.write("suspended", "STOP ALL by Sam.", cause="stop_all")
    ctx.write("resume_requested", "Sam resumes.", operator_name="Sam")
    ctx.write("fresh_look", "The world is seen again.")
    ctx.mem.replies["not_seen"] = ["box_13"]
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, rest_of_the_plan("t14"))
    assert ctx.state.state == "awaiting_approval" and "change" not in ctx.state.proposed
    assert ctx.rows[-1]["words"] == "Plan version 2: Load it on the mule and bring it home. Prove from the air that it is there."
    do(intake.on_approval(ctx, decision(ctx.state.proposed)))
    assert (ctx.rows[-1]["event"], ctx.state.state, ctx.state.agents_suspended) == ("replan_approved", "executing", False)


def checking(ctx, *results):
    """Makes the test steps of the planner give these results, one per run; keeps a mark for each run."""
    ran, left = [], list(results)

    async def check() -> str | None:
        ran.append(True)
        return left.pop(0)

    ctx.planner_check = check
    return ran


def test_the_planner_gets_its_test_steps_before_the_first_question_of_a_mission(ctx):
    ran = checking(ctx, None)
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    assert not ran and not ctx.models.calls
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    assert ran and ctx.state.state == "awaiting_approval"
    do(intake.ask_planner(ctx))  # a later question of the same mission needs no new test
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    assert len(ran) == 1


def test_a_planner_that_fails_its_test_suspends_the_mission_without_a_question(ctx):
    checking(ctx, "Test step 2 of 3: a wrong answer")
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    event = do(ctx.jobs.pop("planner"))
    do(intake.on_planner_done(ctx, event.gen, event.result))
    assert not ctx.models.calls
    assert (ctx.state.state, ctx.state.suspend_cause) == ("suspended", "model_outage")
    assert "did not pass its test" in ctx.rows[-1]["words"] and "step 2 of 3" in ctx.rows[-1]["words"]
    assert ctx.mem.planner_test_due


async def test_the_models_of_the_live_robots_are_tested_together_with_the_planner(ctx):
    """Each of the two tests waits here for the other one, so one after the other would never end."""
    planner_runs, robots_run, asked = asyncio.Event(), asyncio.Event(), []

    async def planner_check() -> None:
        planner_runs.set()
        await robots_run.wait()

    async def robots_check(robot_ids: list[str]) -> str:
        asked.extend(robot_ids)
        robots_run.set()
        await planner_runs.wait()
        return "The model of mule-01 failed its test: Test step 2 of 3: a wrong answer"

    ctx.planner_check, ctx.robots_check = planner_check, robots_check
    await intake.on_start(ctx, REQUEST)
    await intake.ask_planner(ctx)
    event = await asyncio.wait_for(ctx.jobs.pop("planner"), 5)
    await intake.on_planner_done(ctx, event.gen, event.result)
    assert asked == list(ROBOTS) and not ctx.models.calls
    assert (ctx.state.state, ctx.state.suspend_cause) == ("suspended", "model_outage")
    assert ctx.rows[-1]["words"].startswith("The model of a robot did not pass its test.") and "mule-01" in ctx.rows[-1]["words"]
    assert ctx.mem.planner_test_due


async def test_a_mission_start_on_the_real_engine_runs_the_test_of_the_planner(tmp_path):
    """The engine starts new notes when it makes the log of a mission, so a mark set before that is lost."""
    ran = []

    async def check() -> str | None:
        ran.append(True)
        return "Test step 2 of 3: a wrong answer"

    made = world()
    (tmp_path / "m12").mkdir()
    made.answers["open_mission"] = [{"folder": str(tmp_path / "m12")}]
    models = FakeModels()
    engine = Engine(Settings(missions_dir=tmp_path), Margins(build.margins()), made.clock, build.FakeIds(), agents=FakeAgents(),
                    gateways=FakeGateways(), composer=FakeComposer(), world=made, models=models, slots=FakeSlots(),
                    planner_check=check)
    engine.ctx.fleet = Fleet({r: robot(r) for r in ROBOTS}, composer_ok=True)
    await intake.on_start(engine.ctx, REQUEST)
    await engine._settle()
    await engine.drain()
    assert ran and not models.calls


def test_a_question_that_is_dropped_does_not_bring_the_test_again(ctx):
    ran = checking(ctx, None, None)
    do(intake.on_start(ctx, REQUEST))
    do(intake.ask_planner(ctx))
    ctx.models = FakeModels([ModelAnswer("refused")])
    do(ctx.jobs.pop("planner"))  # the test passed; a message then drops the question before its answer counts
    do(intake.ask_planner(ctx))
    let_planner_answer(ctx, build.derive_draft(plan_1()))
    assert len(ran) == 1


@pytest.mark.parametrize("relations, place", [
    ((), "floor"),
    ((belief("held_by", "rover-01/gripper"),), "gripper"),
    ((belief("on", "mule-01/deck"), belief("held_by", "rover-01/gripper", age_s=40.0)), "deck"),
    ((belief("on", "mule-01/deck", state="predicted"), belief("in", "home_base")), "home"),
    ((belief("in", "home_base"),), "floor"),
    ((belief("on", "table_1"),), "floor"),
    ((belief("on", "mule-01/deck", state="contested"),), "floor"),
])
def test_where_the_box_is_comes_from_the_newest_relation(ctx, relations, place):
    ctx.state.target = "box_17"
    ctx.world = world((box(),), relations=relations)
    _, known = do(intake.known_now(ctx))
    assert known.box_place == place and known.target_known and "box_17" in known.objects


@pytest.mark.parametrize(("gripper", "place", "line"), [
    ({"gap_m": 0.126, "stalled": True}, "It is in the gripper.", "box_17: color not known, held by rover-01/gripper"),
    ({"gap_m": 0.14, "stalled": False}, "It is on the floor.", "box_17: color not known, on the floor"),
    (None, "It is not known whether it is in the gripper or on the floor.", "box_17: color not known, its place is not known any more"),
])
def test_after_a_grip_that_was_stopped_the_question_says_what_the_jaws_report(ctx, gripper, place, line):
    running(ctx)
    fail(ctx, "t14", "PREEMPTED")
    ctx.state.tasks["t14"].state, ctx.state.tasks["t14"].reason = "interrupted", None
    ctx.world = world((box(),))
    gateway = ctx.fleet.robots["rover-01"].gateway
    gateway.pop("gripper", None)
    if gripper:
        gateway["gripper"] = gripper | {"seen_at": ctx.clock.now()}
    ctx.state.state = "planning"
    do(intake.ask_planner(ctx))
    asked = question_to_planner(ctx)
    assert f'"The box of this mission is box_17. {place}"' in asked and f'"{line}' in asked


def test_a_drone_in_the_air_is_a_fact(ctx):
    ctx.fleet.robots["drone-01"] = robot("drone-01", landed="in_air")
    assert do(intake.known_now(ctx))[1].drone_flying


def test_the_pilot_said_ready_for_the_flight_that_followed_and_for_no_other(ctx):
    def used() -> bool:
        return do(intake.known_now(ctx))[1].pilot_used

    running(ctx)
    ctx.state.attempts["m12.r1.t3.a1"] = AttemptRec("m12.r1.t3.a1", "t3", "drone-01", 1, "observe", {}, 50.0, state="completed")
    assert not used()  # nobody has pressed Done yet
    ctx.state.tasks["t17"].state, ctx.state.tasks["t17"].done_at = "done", 100.0
    assert not used()
    flight = ctx.state.attempts["m12.r1.t18.a1"] = AttemptRec("m12.r1.t18.a1", "t18", "drone-01", 1, "observe", {}, 120.0, state="rejected")
    assert not used()  # the drone refused the goal and stayed on its pad
    flight.state, flight.reason = "failed", "MANUAL_OVERRIDE"
    assert used()


def test_long_words_are_cut_to_their_field(ctx):
    do(intake.on_start(ctx, REQUEST | {"words": "Bring the red box. " * 25}))
    assert len(ctx.rows[0]["words"]) == 300 and ctx.rows[0]["words"].endswith("...")
