"""The order of the steps, on states made by hand from the tasks of the recorded plan."""

import copy
import json
from types import SimpleNamespace

import pytest
from hive_common import pages

from hive_exec import flow, prompt
from hive_exec.margins import Margins
from hive_exec.testing import build
from hive_exec.types import THE_GOAL, AttemptRec, Fleet, GrantRec, Memory, MissionView, RobotNow, TaskRec

LINES = [json.loads(line) for line in (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines() if line.strip()]
BODIES = [line["body"] for line in LINES if isinstance(line.get("body"), dict)]
PLAN = next(body["plan"] for body in BODIES if body.get("schema") == "hive.mission_state/v1" and "plan" in body)
TASKS = {task["task_id"]: task for task in PLAN["tasks"]}
GOALS = {body["attempt_id"].split(".")[2]: body for body in BODIES if body.get("schema") == "hive.goal/v1"}
MARGINS = Margins(build.margins())
ROBOTS = ("rover-01", "mule-01", "drone-01")
NOW, MONO = 1798113700.0, 18100.0
LOOKS = ("t4", "t5", "t6", "t7")  # they run only when the task before them stays unproven
SESSION = ("m12", 1, False)


def view(state="executing", plan=PLAN, **task_states) -> MissionView:
    """Mission m12 with the approved plan. Every task waits, except the ones named: view(t1="done", t2="running")."""
    tasks = {task["task_id"]: TaskRec(task=task, state=task_states.get(task["task_id"], "waiting")) for task in plan["tasks"]}
    return MissionView(last_event=3, mission_id="m12", state=state, mission_epoch=1, plan=plan, tasks=tasks, allow=("next_stage",))


def done_up_to(task_id: str, **task_states) -> MissionView:
    """The good mission just before `task_id`: every task before it is done, the looks were not needed."""
    before = list(TASKS)[:list(TASKS).index(task_id)]
    made = view(**{name: "skipped" if name in LOOKS else "done" for name in before} | task_states)
    made.attempts["m12.r1.t1.a1"] = AttemptRec("m12.r1.t1.a1", "t1", "rover-01", 1, "task", GOALS["t1"], NOW - 90, receipt=True,
                                               state="completed", state_at=NOW - 60)
    made.tasks["t1"].attempt_id = "m12.r1.t1.a1"
    made.arena = {"made_at": NOW - 30}  # the floor was checked after the map
    return made


def attempt(state: MissionView, task_id: str, status="submitted", **over) -> AttemptRec:
    """The first attempt of a task with the goal of the script; the task runs."""
    goal = GOALS[task_id]
    made = AttemptRec(goal["attempt_id"], task_id, goal["robot_id"], 1, goal["kind"], goal, NOW - 10, receipt=True, state=status,
                      state_at=NOW - 5)
    for name, value in over.items():
        setattr(made, name, value)
    state.attempts[made.attempt_id] = made
    state.tasks[task_id].attempt_id, state.tasks[task_id].state = made.attempt_id, "running"
    return made


def grant(state: MissionView, holder: AttemptRec, resource="motion", status="held") -> GrantRec:
    made = GrantRec(f"{resource}-{len(state.grants) + 1}", resource, holder.robot_id, holder.attempt_id, NOW - 4, state=status)
    state.grants[made.grant_id] = made
    return made


def fleet(**gateways) -> Fleet:
    """Three ready robots that hold the session of the mission, and one open app. fleet(rover_01={"latched": True}) changes a gateway."""
    made = Fleet(app_streams=1, composer_ok=True)
    for robot_id in ROBOTS:
        package = build.package(robot_id)
        package["skills"] = [skill | {"state": "tested"} for skill in package["skills"]]
        made.robots[robot_id] = RobotNow(
            robot_id, record=build.record(robot_id), package=package, heartbeat=build.heartbeat(robot_id), heartbeat_mono=MONO,
            gateway=build.gateway(robot_id, **gateways.get(robot_id.replace("-", "_"), {})), gateway_mono=MONO, still_mono=MONO - 5,
            runtime_epoch="run-1", stream_open=True, session_sent=SESSION)
    return made


def flying(made: Fleet) -> Fleet:
    drone = made.robots["drone-01"].gateway
    drone["drone"] = drone["drone"] | {"landed_state": "in_air", "armed": True}
    return made


def step(state: MissionView, robots: Fleet | None = None, mem: Memory | None = None, mono: float = MONO):
    return flow.next_step(state, robots or fleet(), mem or Memory(), MARGINS, NOW, mono)


def every_step(state: MissionView, robots: Fleet | None = None, mem: Memory | None = None) -> list:
    """All steps that fit, in their order: each one is noted as tried so that the next one shows."""
    robots, mem, found = robots or fleet(), mem or Memory(), []
    while (made := flow.next_step(state, robots, mem, MARGINS, NOW, MONO)) is not None:
        found.append(made)
        flow.note_try(mem, made, MONO)
    return found


# Row 1


def test_row_1_an_agent_that_said_hello_gets_the_wanted_session():
    robots = fleet()
    robots.robots["mule-01"].session_sent = None
    assert step(view(), robots) == flow.SendSession("mule-01")
    robots.robots["mule-01"].session_sent = SESSION
    assert step(view(), robots) != flow.SendSession("mule-01")


def test_row_1_another_epoch_or_a_suspension_is_another_session():
    state = view("suspended")
    state.mission_epoch, state.agents_suspended = 2, True
    assert every_step(state) == [flow.SendSession(robot_id) for robot_id in ROBOTS]  # and nothing else while suspended


def test_row_1_no_session_without_a_hello_or_without_a_stream():
    robots = fleet()
    for robot in robots.robots.values():
        robot.session_sent = None
    robots.robots["rover-01"].runtime_epoch = None
    robots.robots["mule-01"].stream_open = False
    assert every_step(view("suspended"), robots) == [flow.SendSession("drone-01")]


def test_row_1_without_a_mission_the_session_names_none():
    robots = fleet()
    assert flow.wanted_session(MissionView(), Memory()) == (None, 0, False)
    assert step(MissionView(), robots) == flow.SendSession("rover-01")
    ended = view("ended")
    assert flow.wanted_session(ended, Memory()) == (None, 0, False)
    assert flow.wanted_session(view("ending"), Memory(end_points={"agents_told": {}})) == (None, 0, False)
    assert flow.wanted_session(view("ending"), Memory()) == SESSION


# Rows 2 to 4


def test_row_2_an_ending_mission_goes_on_with_its_checklist():
    assert every_step(view("ending")) == [flow.CloseMission()]


def test_row_2_the_drone_comes_down_before_the_checklist():
    """Only the landing that the row `ending` names goes out, and no question of it gets an answer."""
    state = view("ending", t3="interrupted", t8="waiting", t12="waiting")
    assert every_step(state, flying(fleet())) == [flow.CloseMission()]
    state.landing = "t8"
    for name, rec in state.tasks.items():
        rec.state = "skipped" if rec.state == "waiting" and name != "t8" else rec.state
    assert every_step(state, flying(fleet())) == [flow.SendTask("t8"), flow.CloseMission()]
    assert every_step(state) == [flow.CloseMission()], "it is on the ground"
    assert every_step(state, flying(fleet()), Memory(waits={flow.CHECKLIST: MONO})) == [flow.CloseMission()], "the checklist began"
    landing = attempt(state, "t8")
    assert every_step(state, flying(fleet())) == [flow.GiveGrants(landing.attempt_id), flow.CloseMission()]
    landing.state, landing.hand_up = "input_required", {"kind": "unsure"}
    assert every_step(state, flying(fleet())) == [flow.CloseMission()]


def test_only_the_last_landing_goes_out_without_an_open_app():
    state, closed = view("ending", t3="interrupted", t8="waiting"), flying(fleet())
    closed.app_streams, state.landing = 0, "t8"
    assert flow.SendTask("t8") in every_step(state, closed)
    state = view("recovering", t3="interrupted", t8="waiting")
    assert flow.SendTask("t8") in every_step(state, flying(fleet()))
    assert flow.SendTask("t8") not in every_step(state, closed)


def test_the_last_landing_waits_until_the_work_before_it_has_ended():
    state = view("ending", t8="waiting")
    search = attempt(state, "t3", "working", cancel_asked=True)
    state.tasks["t3"].state, state.landing = "interrupted", "t8"
    right = grant(state, search)
    assert flow.SendTask("t8") not in every_step(state, flying(fleet()))
    search.state = "canceled"
    assert flow.SendTask("t8") not in every_step(state, flying(fleet()))
    right.state = "back"
    assert flow.SendTask("t8") in every_step(state, flying(fleet()))


def test_row_3_after_resume_the_fresh_looks_come_first():
    assert every_step(view("fresh_look")) == [flow.FreshLooks()]


def test_row_4_the_planner_is_asked_when_planning_and_after_the_fresh_looks():
    assert every_step(view("planning")) == [flow.AskPlanner()]
    looked = view("fresh_look")
    looked.looked = True
    assert every_step(looked) == [flow.AskPlanner()]


def test_row_4_no_second_planning_job_and_none_while_the_lead_is_asked():
    assert step(view("planning"), mem=Memory(planner_busy=True)) is None
    asked = view("planning")
    asked.ask = {"words": "Which box?"}
    assert step(asked) is None


# Rows 5, 6 and 6a


def test_row_5_a_received_goal_gets_its_before_check():
    state = view()
    made = attempt(state, "t1")
    assert step(state) == flow.CheckBefore(made.attempt_id)


def test_row_5_not_without_a_receipt_not_twice_and_not_after_a_cancel():
    state = view()
    made = attempt(state, "t1", receipt=False)
    assert step(state) is None
    made.receipt, made.pre = True, "unproven"
    assert step(state) is None  # the check has its verdict; the cancel follows from dispatch
    made.pre, made.cancel_asked = None, True
    assert step(state) is None


def test_row_5_a_goal_whose_before_checks_are_the_agent_s_own_gets_none():
    state = done_up_to("t14")
    made = attempt(state, "t14")
    assert step(state) == flow.GiveGrants(made.attempt_id)


def test_row_6_the_right_to_move_follows_the_proved_before_check():
    state = view()
    made = attempt(state, "t1", pre="proved")
    assert step(state) == flow.GiveGrants(made.attempt_id)
    grant(state, made)
    assert step(state) is None


def test_row_6_an_agent_that_waits_for_the_deck_gets_it():
    state = done_up_to("t15")
    made = attempt(state, "t15", "input_required", pre="proved", hand_up={"kind": "awaiting_grant", "words": "I wait for the deck."})
    grant(state, made)
    assert every_step(state) == [flow.GiveGrants(made.attempt_id)]


def test_row_6_a_working_agent_gets_the_right_back_only_after_a_look_took_it():
    state = done_up_to("t12")
    made = attempt(state, "t12", "working", pre="proved")
    assert step(state) is None  # it never had one in the log: nothing to give back
    taken = grant(state, made, status="back")
    assert step(state) is None  # it gave the right back itself: its "completed" is on the way
    mem = Memory(waits={f"taken:{made.attempt_id}": 1.0})  # noted with the answer, when one grant was gone for the look
    assert step(state, mem=mem) == flow.GiveGrants(made.attempt_id)
    taken.state = "held"
    assert step(state, mem=mem) is None
    taken.state = "back"
    grant(state, made, status="back")
    assert step(state, mem=mem) is None  # the right it got after the answer is not given a second time


def test_row_6a_a_question_of_an_agent_is_settled():
    for kind in ("retriable", "unsure"):
        state = done_up_to("t14")
        made = attempt(state, "t14", "input_required", pre="proved", hand_up={"kind": kind, "words": "The grip failed."})
        grant(state, made)
        assert every_step(state) == [flow.AnswerHandUp(made.attempt_id)]


def test_row_6a_not_while_a_look_or_a_model_is_on_the_way():
    state = done_up_to("t14")
    made = attempt(state, "t14", "input_required", pre="proved", hand_up={"kind": "unsure", "words": "Two boxes."})
    grant(state, made)
    assert step(state, mem=Memory(waits={f"handup:{made.attempt_id}": MONO})) is None
    mem = Memory(hand_looks={made.attempt_id: "t14a"})
    state.tasks["t14a"] = TaskRec(TASKS["t7"] | {"task_id": "t14a", "after": ["t14"]})
    for on_the_way in ("waiting", "running"):
        state.tasks["t14a"].state = on_the_way
        assert flow.AnswerHandUp(made.attempt_id) not in every_step(state, mem=mem), on_the_way
    for over in ("done", "failed", "skipped"):  # the answer waits for this step
        state.tasks["t14a"].state, state.tasks["t14a"].recovered = over, True
        assert step(state, mem=mem) == flow.AnswerHandUp(made.attempt_id), over


# Rows 7 to 9


def test_row_7_a_finished_attempt_gets_the_executive_s_check():
    state = done_up_to("t13")
    made = attempt(state, "t13", "completed", pre="proved")
    held = grant(state, made)
    assert step(state) is None  # the right to move is not back yet
    held.state = "back"
    assert every_step(state) == [flow.CheckAfter("t13")]
    state.tasks["t13"].proof = {"verdict": "unproven", "checks": []}
    assert step(state) is None  # one proof row is written; the fold decides what the task is now


def test_row_7_a_task_that_only_the_agent_proves_gets_no_check():
    state = view()
    attempt(state, "t1", "completed", pre="proved")
    assert step(state) is None


# A stage that the approval only previews


def shown_first(state: MissionView) -> MissionView:
    """The same mission, but the lead wants to see every stage before it starts."""
    state.allow = ("extra_look", "repeat_after_look", "reorder")
    return state


def test_a_stage_that_was_only_previewed_does_not_start_by_itself():
    assert step(done_up_to("t2")) == flow.ShowPerson("t2")  # with the allowance it starts
    assert every_step(shown_first(done_up_to("t2"))) == [flow.NextStage()]
    assert every_step(shown_first(done_up_to("t9"))) == [flow.NextStage()]


def test_inside_an_approved_stage_nothing_is_asked():
    state = shown_first(view())
    assert step(state) == flow.SendTask("t1")
    state = shown_first(done_up_to("t4"))
    state.plan = state.plan | {"stages": [stage | {"preview": stage["stage"] > 2} for stage in state.plan["stages"]]}
    assert flow.NextStage() not in every_step(state)


def test_the_floor_check_still_belongs_to_the_first_stage():
    state = shown_first(done_up_to("t2"))
    state.arena = None
    assert step(state) == flow.CheckArena()


def test_the_next_stage_waits_until_the_one_before_is_quiet():
    state = shown_first(done_up_to("t2"))
    first = state.attempts["m12.r1.t1.a1"]
    held = grant(state, first, status="revoking")
    assert step(state) is None
    held.state = "back"
    assert step(state, mem=Memory(planner_busy=True)) is None
    assert step(state) == flow.NextStage()


def test_a_drone_in_the_air_lands_also_in_a_stage_that_was_only_previewed():
    state = shown_first(done_up_to("t8"))
    offered = every_step(state, flying(fleet()))
    assert flow.SendTask("t8") in offered and flow.NextStage() not in offered


def test_row_8_the_deck_is_taken_back_when_its_task_is_done():
    state = done_up_to("t15")
    made = attempt(state, "t15", "completed", pre="proved")
    deck = grant(state, made, "mule_deck")
    assert flow.TakeDeck(deck.grant_id) not in every_step(state)
    state.tasks["t15"].state = "done"
    assert step(state) == flow.TakeDeck(deck.grant_id)
    deck.state = "revoking"
    assert flow.TakeDeck(deck.grant_id) not in every_step(state)


def test_row_8_the_deck_stays_with_the_rover_until_the_box_is_proved_on_it():
    state = done_up_to("t16")
    deck = grant(state, attempt(state, "t15", "completed", pre="proved"), "mule_deck")
    state.tasks["t15"].state, state.tasks["t15"].open_checks = "done", [TASKS["t15"]["success"][0]]
    assert flow.TakeDeck(deck.grant_id) not in every_step(state)  # the planned look has not settled it yet
    state.tasks["t15"].open_checks = []
    assert step(state) == flow.TakeDeck(deck.grant_id)


def test_row_8_a_later_look_that_proves_the_box_on_the_deck_frees_the_deck_too():
    state = done_up_to("t16")
    deck = grant(state, attempt(state, "t15", "completed", pre="proved"), "mule_deck")
    failed(state, "t15", "PROOF_FAILED")
    state.tasks["t15"].recovered = True
    on = {"pred": "on", "args": ["target", "mule-01/deck"], "fresh": {"after_task": "t15"}, "prover": "executive"}
    state.tasks["t21"] = TaskRec(TASKS["t7"] | {"task_id": "t21", "after": [], "success": [on]}, state="failed", recovered=True)
    assert flow.TakeDeck(deck.grant_id) not in every_step(state)
    state.tasks["t21"].state = "done"
    assert step(state) == flow.TakeDeck(deck.grant_id)


def test_row_9_a_claimed_place_is_closed_when_its_task_is_over():
    state = done_up_to("t12")
    attempt(state, "t12", "working", pre="proved")
    grant(state, state.attempts["m12.r1.t12.a1"])
    mem = Memory(claims={"t12": {"plan_id": "m12.t12"}})
    assert step(state, mem=mem) is None
    for closed in ("done", "failed", "skipped", "interrupted"):
        state.tasks["t12"].state, state.tasks["t12"].recovered = closed, True
        state.attempts["m12.r1.t12.a1"].state = "completed"
        state.grants["motion-1"].state = "back"
        assert step(state, mem=mem) == flow.CloseClaim("t12"), closed


# Row 10


def failed(state: MissionView, task_id: str, reason: str, status="failed") -> AttemptRec:
    made = attempt(state, task_id, status, pre="proved", reason=reason)
    state.tasks[task_id].state, state.tasks[task_id].reason = "failed", reason
    return made


def test_row_10_a_failed_task_is_recovered_once():
    state = done_up_to("t12")
    failed(state, "t12", "PATH_BLOCKED")
    assert every_step(state) == [flow.Recover("t12")]
    state.tasks["t12"].recovered = True
    assert step(state) is None


def test_row_10_not_while_a_planning_job_runs_or_a_right_to_move_is_open():
    state = done_up_to("t12")
    made = failed(state, "t12", "PATH_BLOCKED")
    assert step(state, mem=Memory(planner_busy=True)) is None
    grant(state, made, status="revoking")
    assert step(state) is None


def test_row_10_an_unproven_task_with_a_planned_look_is_left_to_the_look():
    state = done_up_to("t3")
    failed(state, "t3", "PROOF_FAILED", "completed")
    assert flow.look_follows(state, "t3")
    assert every_step(state) == [flow.SendTask("t4")]


def test_row_10_a_check_that_failed_is_recovered_although_a_look_is_planned():
    state = done_up_to("t3")
    failed(state, "t3", "PROOF_FAILED", "completed")
    state.tasks["t3"].proof = {"verdict": "failed", "checks": [{"verdict": "failed"}]}
    assert step(state) == flow.Recover("t3")


def test_row_10_another_reason_than_an_open_proof_is_recovered_at_once():
    state = done_up_to("t3")
    failed(state, "t3", "BATTERY_LOW")
    assert step(state) == flow.Recover("t3")


# Rows 11 to 13


def test_row_11_the_floor_is_checked_after_the_map_and_before_the_search():
    state = done_up_to("t3")
    state.arena = None
    assert step(state) == flow.CheckArena()
    state.arena = {"made_at": NOW - 70}  # older than the end of t1
    assert step(state) == flow.CheckArena()
    state.arena = {"made_at": NOW - 30}
    assert step(state) == flow.SendTask("t3")


@pytest.mark.parametrize("sort", ["take_off", "fly"])
def test_row_11_no_flight_of_its_own_starts_before_the_floor_is_checked(sort):
    """A person may have to move boxes after the check, and not under a drone in the air."""
    flight = {**TASKS["t3"], **prompt.FORMS[sort].task, "task_id": "t50", "after": ["t2"]}
    plan = PLAN | {"tasks": [flight if task["task_id"] == "t3" else {**task, "after": ["t50"]} if task["task_id"] == "t8" else task
                             for task in PLAN["tasks"] if task["task_id"] in ("t1", "t2", "t3", "t8")]}
    state = done_up_to("t3")
    state.plan, state.tasks = plan, {k: rec for k, rec in state.tasks.items() if k in ("t1", "t2", "t8")} | {"t50": TaskRec(flight, "waiting")}
    state.arena = None
    assert every_step(state) == [flow.CheckArena()]
    state.arena = {"made_at": NOW - 30}
    assert step(state) == flow.SendTask("t50")


def test_row_11_not_while_a_right_to_move_is_still_open():
    state = done_up_to("t3")
    state.arena = None
    moves = grant(state, state.attempts["m12.r1.t1.a1"], status="revoking")
    assert step(state) is None
    moves.state = "back"
    assert step(state) == flow.CheckArena()


def test_row_11_not_before_the_task_it_follows_is_done():
    state = view()
    attempt(state, "t1", "working", pre="proved")
    grant(state, state.attempts["m12.r1.t1.a1"])
    assert step(state) is None


def test_row_12_a_person_step_is_checked_after_the_click():
    state = done_up_to("t2", t2="running")
    state.tasks["t2"].shown_at = NOW - 20
    assert step(state) is None  # shown, and nobody has pressed Done
    state.tasks["t2"].done_at = NOW - 2
    assert every_step(state) == [flow.CheckPerson("t2")]


def test_row_11_the_floor_check_does_not_wait_for_the_pilot():
    state = done_up_to("t2")
    state.arena = None
    assert every_step(state) == [flow.CheckArena(), flow.ShowPerson("t2")]


def test_row_13_a_person_step_is_shown_when_its_turn_comes():
    assert every_step(done_up_to("t2")) == [flow.ShowPerson("t2")]
    assert step(view()) == flow.SendTask("t1")  # t2 waits for t1


def test_row_13_nobody_is_sent_to_the_floor_while_a_right_to_move_is_open():
    state = done_up_to("t9")
    moves = grant(state, attempt(state, "t8", "completed"), status="revoking")
    state.tasks["t8"].state = "done"
    assert step(state) is None
    moves.state = "back"
    assert step(state) == flow.ShowPerson("t9")


def test_rule_p_person_steps_are_shown_one_at_a_time_in_plan_order():
    state = done_up_to("t9")
    assert every_step(state) == [flow.ShowPerson("t9")]  # t10 may run too, but waits for its turn
    state.tasks["t9"].state, state.tasks["t9"].shown_at = "running", NOW - 3
    assert step(state) is None
    state.tasks["t9"].state = "done"
    assert every_step(state) == [flow.ShowPerson("t10")]


# Row 14 and the rules R and S


def test_rule_r_a_person_step_that_names_no_robot_brings_none():
    plan = copy.deepcopy(PLAN)
    for task in plan["tasks"]:
        task.get("person", {}).pop("about", None)  # the field is optional on the page
    assert step(view(plan=plan)) == flow.SendTask("t1")
    assert step(view(plan=plan), fleet(mule_01={"latched": True})) is None


def test_row_14_the_first_task_of_an_approved_plan_goes_out():
    assert every_step(view()) == [flow.SendTask("t1")]


def test_row_14_nothing_new_starts_before_a_changed_record_is_checked():
    waits = Memory(waits={"record:mule-01": MONO})
    assert every_step(view(), mem=waits) == []
    assert every_step(done_up_to("t2"), mem=waits) == []  # t2 is a person step
    assert every_step(done_up_to("t2")) == [flow.ShowPerson("t2")]


def test_rule_r_the_first_step_waits_until_every_robot_of_the_plan_is_ready():
    assert step(view(), fleet(rover_01={"latched": True})) is None
    silent = fleet()
    silent.robots["rover-01"].heartbeat_mono = MONO - MARGINS.number("M-agent-silent", "rover-01")
    assert step(view(), silent) is None


def test_rule_r_a_robot_that_a_person_step_brings_need_not_be_ready():
    robots = fleet(mule_01={"latched": True}, drone_01={"link": {"state": "lost", "age_s": 9.0}})
    assert step(view(), robots) == flow.SendTask("t1")  # t9 swaps the drone's battery, t10 places the mule


def test_rule_r_holds_only_before_the_first_step_of_a_plan():
    robots = fleet(mule_01={"latched": True})
    uncovered = copy.deepcopy(PLAN)
    uncovered["tasks"] = [task for task in uncovered["tasks"] if task["task_id"] != "t10"]
    for task in uncovered["tasks"]:
        task["after"] = [name for name in task.get("after", []) if name != "t10"]
    assert step(view(plan=uncovered), robots) is None  # nobody brings the mule, so it has to be ready
    state = view(plan=uncovered, t1="done")
    state.tasks["t1"].attempt_id = "m12.r1.t1.a1"
    state.attempts["m12.r1.t1.a1"] = AttemptRec("m12.r1.t1.a1", "t1", "rover-01", 1, "task", GOALS["t1"], NOW - 90, receipt=True,
                                               state="completed", state_at=NOW - 60)
    state.arena = {"made_at": NOW - 30}
    assert step(state, robots) == flow.ShowPerson("t2")  # the plan has begun


def test_rule_s_one_goal_at_a_time():
    state = done_up_to("t12")
    attempt(state, "t11", "working", pre="proved")
    state.tasks["t9"].state = "done"
    state.tasks["t12"].task = state.tasks["t12"].task | {"after": ["t9"]}  # made free by hand: only the live attempt holds it
    assert step(state) is None
    state.attempts["m12.r1.t11.a1"].state = "completed"
    state.tasks["t11"].state = "done"
    assert step(state) == flow.SendTask("t12")


def test_rule_s_no_goal_for_the_task_that_the_planner_replaces():
    state = done_up_to("t12")
    assert step(state, mem=Memory(planner_busy=True, planning_for="t12")) is None
    assert step(state) == flow.SendTask("t12")


def test_rule_s_no_goal_while_a_right_to_move_is_open():
    state = done_up_to("t12")
    before = attempt(state, "t11", "completed", pre="proved")
    state.tasks["t11"].state = "done"
    held = grant(state, before, status="revoking")
    assert step(state) is None
    held.state = "back"
    assert step(state) == flow.SendTask("t12")


def test_rule_s_no_goal_while_the_deck_is_on_its_way_back():
    state = done_up_to("t16")
    deck = grant(state, attempt(state, "t15", "completed", pre="proved"), "mule_deck", "revoking")
    state.tasks["t15"].state = "done"
    assert step(state) is None  # the mule drives off only after the row "released"
    deck.state = "back"
    assert step(state) == flow.SendTask("t16")


def test_rule_s_no_goal_without_an_app_and_none_for_a_robot_that_is_not_ready():
    state = done_up_to("t12")
    closed = fleet()
    closed.app_streams = 0
    assert step(state, closed) is None
    assert step(state, fleet(rover_01={"mode": "manual"})) is None
    assert step(state, fleet(mule_01={"latched": True})) == flow.SendTask("t12")  # the mule has no part in this task


def test_rule_s_no_goal_for_a_skill_that_is_not_tested_or_paused():
    state = done_up_to("t12")
    untested = fleet()
    untested.robots["rover-01"].package = build.package("rover-01")
    assert step(state, untested) is None
    paused = fleet()
    skill = flow.shapes.shape_of(TASKS["t12"]).robot_skill
    paused.robots["rover-01"].record = build.record("rover-01", paused=[{"skill": skill, "words": "Paused by the lead."}])
    assert step(state, paused) is None


def test_rule_s_an_attempt_that_waits_for_its_look_does_not_hold_the_look():
    state = done_up_to("t14")
    asking = attempt(state, "t14", "input_required", pre="proved", hand_up={"kind": "unsure", "words": "Two boxes."})
    look = TASKS["t4"] | {"task_id": "t14a", "after": [], "only_if_unproven": None}
    state.tasks["t14a"] = TaskRec(task={key: value for key, value in look.items() if value is not None})
    mem = Memory(waits={f"handup:{asking.attempt_id}": MONO})
    assert step(state, mem=mem) is None  # the question is with the model: the attempt is live
    assert step(state, mem=Memory(hand_looks={asking.attempt_id: "t14a"})) == flow.SendTask("t14a")


def test_rule_s_an_unknown_attempt_that_its_agent_forgot_does_not_count():
    state = done_up_to("t12")
    lost = attempt(state, "t11", "unknown")
    state.tasks["t11"].state = "done"  # by hand: only the attempt itself is in the way
    robots = fleet()
    rover = robots.robots["rover-01"]
    rover.heartbeat = None  # no heartbeat since: it may still run
    assert flow.counts_live(robots, Memory(), lost) and step(state, robots) is None
    rover.heartbeat = build.heartbeat("rover-01", attempt_id=lost.attempt_id)
    assert flow.counts_live(robots, Memory(), lost) and step(state, robots) is None
    rover.heartbeat = build.heartbeat("rover-01")
    rover.stream_open = False
    assert flow.counts_live(robots, Memory(), lost)
    rover.stream_open, rover.runtime_epoch = True, None
    assert flow.counts_live(robots, Memory(), lost)
    rover.runtime_epoch = "run-2"
    assert not flow.counts_live(robots, Memory(), lost) and step(state, robots) == flow.SendTask("t12")


# Rule L


def test_rule_l_a_flying_drone_lands_before_the_lead_is_asked(monkeypatch):
    recovery = pytest.importorskip("hive_exec.recovery")
    monkeypatch.setattr(recovery, "decide", lambda state, task, attempt, other_robot: SimpleNamespace(action="ask", klass="world_changed"))
    state = done_up_to("t4")
    failed(state, "t4", "CAMERA_BLOCKED")
    assert every_step(state, flying(fleet())) == [flow.SendTask("t8")]  # t8 lands, although t5 to t7 before it never ran
    assert step(state) == flow.Recover("t4")  # on the ground the question comes at once
    monkeypatch.setattr(recovery, "decide",
                        lambda state, task, attempt, other_robot: SimpleNamespace(action="replan", klass="unknown_outcome"))
    assert step(state, flying(fleet())) == flow.SendTask("t8")  # after the last look the planner works while the drone stands
    monkeypatch.setattr(recovery, "decide", lambda state, task, attempt, other_robot: SimpleNamespace(action="replan", klass="world_changed"))
    assert step(state, flying(fleet())) == flow.Recover("t4")  # a repair that asks nobody does not wait for the landing


def test_rule_l_an_empty_search_is_written_at_once_and_the_drone_lands_after_it():
    state = done_up_to("t3")
    state.arena = {"made_at": NOW - 30}
    failed(state, "t3", "OBJECT_NOT_FOUND")
    assert step(state, flying(fleet())) == flow.Recover("t3")
    search_was_empty(state)
    assert every_step(state, flying(fleet())) == [flow.SendTask("t8")]


def test_rule_l_while_the_lead_is_asked_only_the_landing_runs():
    state = done_up_to("t4")
    failed(state, "t4", "CAMERA_BLOCKED")
    state.tasks["t4"].recovered, state.state = True, "recovering"
    assert every_step(state, flying(fleet())) == [flow.SendTask("t8")]
    assert step(state) is None  # on the ground nothing moves until the lead has answered
    landing = attempt(state, "t8")
    assert every_step(state, flying(fleet())) == [flow.GiveGrants(landing.attempt_id)]
    other = attempt(state, "t12")
    state.tasks["t8"].attempt_id = landing.attempt_id
    assert flow.GiveGrants(other.attempt_id) not in every_step(state, flying(fleet()))


# Row 15


def search_was_empty(state: MissionView) -> None:
    """What the fold makes of the recovery row of an empty search: only the landing still waits."""
    state.tasks["t3"].recovered, state.ending_reason = True, "object_not_found"
    for name, rec in state.tasks.items():
        rec.state = "skipped" if rec.state == "waiting" and name != "t8" else rec.state


def all_done(**task_states) -> MissionView:
    return view(**{name: "skipped" if name in LOOKS else "done" for name in TASKS} | task_states)


def test_row_15_the_mission_ends_when_every_task_is_settled():
    assert every_step(all_done()) == [flow.BeginEnding("done")]
    assert step(all_done(t19="waiting")) != flow.BeginEnding("done")


def test_row_15_not_while_the_planner_looks_for_the_missing_proof_of_the_goal():
    assert step(all_done(), mem=Memory(planner_busy=True, planning_for=THE_GOAL)) is None


def test_row_15_a_task_that_its_look_settled_counts_as_settled():
    state = all_done(t3="failed", t4="done")
    state.tasks["t3"].reason = "PROOF_FAILED"
    assert step(state) == flow.BeginEnding("done")


def test_row_15_not_while_a_right_is_out_or_an_attempt_is_live():
    state = all_done()
    last = attempt(state, "t19", "completed")
    state.tasks["t19"].state = "done"
    held = grant(state, last, status="revoking")
    assert step(state) is None
    held.state = "back"
    assert step(state) == flow.BeginEnding("done")
    last.state = "unknown"
    robots = fleet()
    robots.robots["drone-01"].heartbeat["attempt_id"] = last.attempt_id
    assert step(state, robots) is None  # its agent still names it
    del robots.robots["drone-01"].heartbeat["attempt_id"]
    assert step(state, robots) == flow.BeginEnding("done")  # the agent started again and knows nothing of it


def test_row_15_a_mission_that_cannot_go_on_ends_with_its_reason():
    state = done_up_to("t3")
    failed(state, "t3", "OBJECT_NOT_FOUND")
    search_was_empty(state)
    assert every_step(state) == [flow.SendTask("t8")]  # the landing is still to do
    state.tasks["t8"].state = "done"
    assert every_step(state) == [flow.BeginEnding("object_not_found")]


def test_row_15_a_landing_that_can_never_run_does_not_hold_the_end():
    state = done_up_to("t3")
    failed(state, "t3", "OBJECT_NOT_FOUND")
    search_was_empty(state)
    state.tasks["t8"].task = TASKS["t8"] | {"after": ["t3"]}
    assert step(state, flying(fleet())) == flow.SendTask("t8")  # a flying drone lands first, whatever it waits for
    not_ready = flying(fleet(drone_01={"latched": True}))
    assert step(state, not_ready) is None
    assert step(state) == flow.BeginEnding("object_not_found")  # it is on the ground already


def test_row_15_a_failure_nobody_has_judged_is_recovered_first_and_ends_the_mission_only_with_a_reason():
    state = all_done(t19="failed")
    state.tasks["t19"].reason = "BATTERY_LOW"
    assert every_step(state) == [flow.Recover("t19")]
    state.ending_reason = "ended_by_lead"
    assert flow.BeginEnding("ended_by_lead") in every_step(state)


# When every step waits


def test_none_when_every_step_waits_and_again_after_the_wait():
    state = view()
    made = attempt(state, "t1")
    mem = Memory()
    assert step(state, mem=mem) == flow.CheckBefore(made.attempt_id)
    flow.note_try(mem, flow.CheckBefore(made.attempt_id), MONO)
    assert mem.tried == {flow.name_of(flow.CheckBefore(made.attempt_id)): MONO}
    assert step(state, mem=mem, mono=MONO + flow.RETRY_S - 0.1) is None
    assert step(state, mem=mem, mono=MONO + flow.RETRY_S) == flow.CheckBefore(made.attempt_id)
    mem.tried.clear()  # a change in shared perception
    assert step(state, mem=mem) == flow.CheckBefore(made.attempt_id)


def test_a_step_that_waits_lets_the_next_one_through():
    state = done_up_to("t3")
    mem = Memory()
    flow.note_try(mem, flow.CheckArena(), MONO)
    assert step(state, mem=mem) == flow.SendTask("t3")


def test_nothing_runs_outside_a_running_mission():
    for name in ("clarifying", "awaiting_approval", "suspended", "ended", None):
        state = done_up_to("t12")
        state.state = name
        robots = fleet()
        for robot in robots.robots.values():
            robot.session_sent = flow.wanted_session(state, Memory())
        assert step(state, robots) is None, name


# When a task may run


def test_a_task_waits_for_the_tasks_before_it():
    state = view(t1="done")
    assert flow.may_run(state, "t2") and not flow.may_run(state, "t3") and not flow.may_run(state, "nope")
    state.tasks["t9"].state, state.tasks["t11"].state = "done", "skipped"
    assert flow.may_run(state, "t12")
    state.tasks["t9"].state = "failed"
    assert not flow.may_run(state, "t12")


def test_a_look_runs_only_while_its_task_is_unproven():
    state = view(t1="done", t2="done", t3="done")
    assert not flow.may_run(state, "t4") and not flow.look_follows(view(t4="skipped"), "t3")
    state.tasks["t3"].open_checks = [{"pred": "bound"}]
    assert flow.may_run(state, "t4")
    state.tasks["t3"].state, state.tasks["t3"].reason, state.tasks["t3"].open_checks = "failed", "PROOF_FAILED", []
    assert flow.may_run(state, "t4")
    state.tasks["t3"].reason = "BATTERY_LOW"
    assert not flow.may_run(state, "t4")
    served = view(t5="failed", t6="done")
    served.tasks["t5"].reason = "PROOF_FAILED"
    assert flow.may_run(served, "t7")  # t7 serves t5 and follows t6
    served.tasks["t6"].state = "running"
    assert not flow.may_run(served, "t7")


def test_a_drone_is_in_the_air_until_its_gateway_says_on_ground():
    assert not flow.in_air(fleet(), "drone-01") and not flow.in_air(fleet(), "rover-01") and not flow.in_air(Fleet(), "drone-01")
    assert flow.in_air(flying(fleet()), "drone-01")


def test_whether_a_drone_may_still_fly():
    """Its gateway says it. Without one the log does: only a landing that is done brings it down."""
    state = view()
    assert flow.may_fly(state, flying(fleet()), "drone-01") and not flow.may_fly(state, fleet(), "drone-01")
    by_hand = flying(fleet())
    by_hand.robots["drone-01"].gateway["mode"] = "pilot"
    assert not flow.may_fly(state, by_hand, "drone-01")
    assert not flow.may_fly(state, Fleet(), "drone-01"), "it got no goal"
    drive = attempt(state, "t1", "working")
    assert not flow.may_fly(state, Fleet(), drive.robot_id)
    search = attempt(state, "t3", "rejected")
    assert not flow.may_fly(state, Fleet(), "drone-01")
    for status in ("submitted", "working", "completed", "failed", "canceled", "unknown"):
        search.state = status
        assert flow.may_fly(state, Fleet(), "drone-01")
    landing = attempt(state, "t8", "failed")
    assert flow.may_fly(state, Fleet(), "drone-01")
    landing.state = "completed"
    assert not flow.may_fly(state, Fleet(), "drone-01")


def test_the_landing_that_can_still_bring_the_drone_down():
    state = done_up_to("t8")
    assert (flow.landing_of(state, "drone-01"), flow.landing_of(state, "rover-01")) == ("t8", None)
    landing = attempt(state, "t8", "working")
    assert flow.landing_of(state, "drone-01") == "t8"
    landing.cancel_asked = True
    assert flow.landing_of(state, "drone-01") == "t19"
    state.tasks["t19"].state = "skipped"
    assert flow.landing_of(state, "drone-01") is None


def test_a_right_to_move_is_open_until_it_is_back():
    state = view()
    made = attempt(state, "t1")
    held = grant(state, made)
    assert flow.motion_open(state)
    held.state = "revoking"
    assert flow.motion_open(state)
    held.state = "back"
    assert not flow.motion_open(state)
    grant(state, made, "mule_deck")
    assert not flow.motion_open(state)
