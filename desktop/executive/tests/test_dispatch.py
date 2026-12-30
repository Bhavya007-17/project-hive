"""Sessions, goals, the Executive's own checks and cancels, on the plan of the recorded good mission."""

import asyncio
import dataclasses
import json

import pytest
from hive_common import pages

from hive_exec import compile, dispatch, flow, fold, prompt, resend, rules, shapes
from hive_exec.errors import AgentUnreachable, WorldDown
from hive_exec.margins import Margins
from hive_exec.restart import BUDGETS
from hive_exec.testing import build
from hive_exec.testing.fakes import FakeAgents
from hive_exec.types import Card, GrantRec, RobotNow

LINES = [json.loads(line) for line in (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines() if line.strip()]
CASES = json.loads((pages.FOLDER / "mission" / "cases.json").read_text("utf-8"))
BODIES = [(line["n"], line["body"]) for line in LINES if isinstance(line.get("body"), dict)]
PLAN = next(body["plan"] for _, body in BODIES if body.get("schema") == "hive.mission_state/v1" and "plan" in body)
REQUEST = next(body for _, body in BODIES if body.get("schema") == "hive.mission_request/v1")
APPROVAL = next(body for _, body in BODIES if body.get("schema") == "hive.approval/v1")
GOALS = [(n, body) for n, body in BODIES if body.get("schema") == "hive.goal/v1"]
ROBOTS = ("rover-01", "mule-01", "drone-01")
FIRST = "m12.r1.t1.a1"


def mission(**ports):
    """The good mission right after the approval: every robot ready, the app open, nothing sent yet."""
    margins = Margins(build.margins(version=PLAN["versions"]["margins_version"]))
    ctx = build.make_ctx(fold.start({name: int(margins.number(name)) for name in BUDGETS}), margins=margins, **ports)
    ctx.write("mission_created", "Mission m12.", message=REQUEST, operator_name=REQUEST["operator_name"])
    ctx.write("plan_proposed", "Plan version 1.", message=PLAN)
    ctx.write("plan_approved", "Approved.", message=APPROVAL, operator_name=APPROVAL["operator_name"])
    mono = ctx.clock.mono()
    for robot_id in ROBOTS:
        ctx.fleet.robots[robot_id] = RobotNow(
            robot_id, record=build.record(robot_id), package=build.package(robot_id), heartbeat=build.heartbeat(robot_id),
            heartbeat_mono=mono, gateway=build.gateway(robot_id), gateway_mono=mono, still_mono=mono - 5.0,
            runtime_epoch="run-1", stream_open=True)
    ctx.fleet.app_streams, ctx.fleet.composer_ok = 1, True
    ctx.mem.executive_epoch = ctx.ids.epoch()
    return ctx


def later(ctx, seconds):
    ctx.clock.set(ctx.clock.t + seconds)


def events(ctx, since=3):
    return [row["event"] for row in ctx.rows[since:]]


def calls(port, name):
    return [call for call in port.calls if call[0] == name]


def pose_answer(ctx, robot_id, sigma=0.01):
    pose = {"map_session": "m12.s1", "x_m": 0.0, "y_m": 0.0, "z_m": 0.0, "yaw_rad": 0.0, "sigma_x_m": sigma, "sigma_y_m": sigma,
            "sigma_yaw_rad": 0.01}
    return {"robots": [{"robot_id": robot_id, "pose": pose, "state": "good", "captured_at": ctx.clock.now(),
                        "corrected_at": ctx.clock.now(), "frame_version": 1, "observation_id": "o9"}]}


# Goals


def test_every_goal_of_the_good_mission_is_rebuilt_from_the_state():
    ctx = mission()
    in_air, seen = False, []
    for n, goal in GOALS:
        task_id = goal["attempt_id"].split(".")[2]
        task = ctx.state.tasks[task_id].task
        ctx.state.target = "box_17" if task_id not in ("t1", "t3", "t4", "t8") else None  # the box has its name after the search
        place = dict(goal["pose_goal"]) if "pose_goal" in goal else None
        card = Card(**{f.name: None for f in dataclasses.fields(Card)} | {"package_hash": build.package(goal["robot_id"])["package_hash"]})
        made = dispatch.build_goal(ctx.state, task, goal["attempt_id"], place, card, ctx.margins, drone_on_ground=not in_air)
        shape = shapes.shape_of(task).name
        in_air = shape in shapes.FLYING or (in_air and shape != "land")
        assert pages.check(made) == goal, f"line {n}"  # the place carries the script's store_version; a goal holds no time
        seen.append(task_id)
    assert seen == ["t1", "t3", "t4", "t8", "t11", "t12", "t13", "t14", "t15", "t16", "t18", "t19"]


@pytest.mark.parametrize(("sort", "zone", "kept_out"), [("take_off", "landing_pad", None), ("fly", "search_area", ["home_base"])])
def test_the_goal_of_a_flight_of_its_own_fits_its_format(sort, zone, kept_out):
    ctx = mission()
    search = ctx.state.tasks["t3"].task
    ctx.state.tasks["t3"].task = search | prompt.FORMS[sort].task | {"task_id": "t3"}  # what code adds to a flight stays that of the search
    card = Card(**{f.name: None for f in dataclasses.fields(Card)} | {"package_hash": "sha256:" + "0" * 64})
    made = pages.check(dispatch.build_goal(ctx.state, ctx.state.tasks["t3"].task, "m12.r1.t3.a1", None, card, ctx.margins, drone_on_ground=True))
    assert (made["robot_id"], made["targets"], made.get("keep_out")) == ("drone-01", {"zones": [zone]}, kept_out)
    assert "take_off" in made["skills_allowed"] and made["skills_allowed"].count("take_off") == 1


def test_a_goal_names_what_earlier_attempts_tried():
    ctx = mission()
    goal = dict(GOALS[0][1])
    ctx.write("dispatch_intent", "Sent.", message=goal, attempt_id=FIRST, task_id="t1", robot_id="rover-01")
    ctx.write("agent_event", "Failed.", message=build.status(FIRST, "failed", robot_id="rover-01", reason="PATH_BLOCKED"),
              attempt_id=FIRST, task_id="t1", robot_id="rover-01")
    card = Card(**{f.name: None for f in dataclasses.fields(Card)} | {"package_hash": "sha256:" + "0" * 64})
    made = dispatch.build_goal(ctx.state, ctx.state.tasks["t1"].task, "m12.r1.t1.a2", None, card, ctx.margins, False)
    assert made["tried"] == [{"approach": ctx.state.tasks["t1"].task["words"], "reason": "PATH_BLOCKED"}]
    pages.check(made)


# Sessions


async def test_session_without_a_mission_has_epoch_0():
    ctx = build.make_ctx(fold.start({}))
    ctx.fleet.robots["rover-01"] = RobotNow("rover-01", runtime_epoch="run-1", stream_open=True)
    ctx.mem.executive_epoch = "ex-88f0"
    await dispatch.send_session(ctx, "rover-01")
    assert calls(ctx.agents, "put_session")[0][2] == {"schema": "hive.session/v1", "robot_id": "rover-01",
                                                      "executive_epoch": "ex-88f0", "mission_epoch": 0, "suspended": False}
    assert ctx.fleet.robots["rover-01"].session_sent == (None, 0, False)


async def test_session_names_the_live_attempt_of_the_log_and_leaves_it_out_while_suspended():
    ctx = mission()
    await dispatch.send_task(ctx, "t1")
    await dispatch.send_session(ctx, "rover-01")
    await dispatch.send_session(ctx, "mule-01")
    running, idle = (call[2] for call in calls(ctx.agents, "put_session"))
    assert (running["mission_id"], running["mission_epoch"], running["expected_attempt_id"]) == ("m12", 1, FIRST)
    assert "expected_attempt_id" not in idle and idle["suspended"] is False
    ctx.write("suspended", "The lead holds the mission.", cause="lead_hold")
    await dispatch.send_session(ctx, "rover-01")
    held = calls(ctx.agents, "put_session")[-1][2]
    assert held["suspended"] is True and "expected_attempt_id" not in held
    assert ctx.fleet.robots["rover-01"].session_sent == flow.wanted_session(ctx.state, ctx.mem)


async def test_after_a_restart_of_its_agent_the_newest_attempt_counts_not_the_forgotten_one():
    ctx = mission()
    old = run_to(ctx, "t1")
    ctx.state.attempts[old].state = "unknown"  # the agent started again and knows nothing of it
    new = run_to(ctx, "t11")
    await dispatch.send_session(ctx, "rover-01")
    assert calls(ctx.agents, "put_session")[-1][2]["expected_attempt_id"] == new
    goal = ctx.state.attempts[new].goal
    goal["pose_goal"] = {"plan_id": "m12.t11", "store_version": 1, "pose": {"map_session": "m12.s1", "x_m": 1.0, "y_m": 1.0, "yaw_rad": 0.0},
                         "tolerance_m": 0.1}
    dispatch.on_pose(ctx, {"robot_id": "rover-01", "pose": {"x_m": 1.0, "y_m": 1.0, "yaw_rad": 0.0}, "captured_at": ctx.clock.now()})
    assert ctx.mem.waits == {f"at:{new}": ctx.clock.now()}


@pytest.mark.parametrize("own, wanted, arrived", [(0.05, 0.0, True), (1.0, 0.0, False), (None, 0.0, False), (1.0, None, True), (None, None, True)])
async def test_a_heading_that_nobody_knows_is_no_arrival_and_no_fault(own, wanted, arrived):
    ctx = mission()
    attempt_id = run_to(ctx, "t11")
    place = {"map_session": "m12.s1", "x_m": 1.0, "y_m": 1.0}
    turned = [place | ({} if yaw is None else {"yaw_rad": yaw}) for yaw in (own, wanted)]
    ctx.state.attempts[attempt_id].goal["pose_goal"] = {"store_version": 1, "pose": turned[1], "tolerance_m": 0.1, "tolerance_yaw_rad": 0.1}
    dispatch.on_pose(ctx, {"robot_id": "rover-01", "pose": turned[0], "captured_at": ctx.clock.now()})
    assert ctx.mem.waits == ({f"at:{attempt_id}": ctx.clock.now()} if arrived else {})


async def test_a_session_that_does_not_arrive_is_tried_again_later():
    ctx = mission()
    ctx.agents.break_("rover-01")
    await dispatch.send_session(ctx, "rover-01")
    assert ctx.fleet.robots["rover-01"].session_sent is None
    assert ctx.mem.tried[flow.name_of(flow.SendSession("rover-01"))] == ctx.clock.mono()


# Sending


class Watching(FakeAgents):
    """Notes how many rows the log held when a command went out."""

    def __init__(self, ctx_of):
        super().__init__()
        self.ctx_of, self.rows_at = ctx_of, {}

    async def put_attempt(self, robot_id, goal):
        self.rows_at["goal"] = [row["event"] for row in self.ctx_of().rows]
        return await super().put_attempt(robot_id, goal)

    async def cancel(self, robot_id, cancel):
        self.rows_at["cancel"] = [row["event"] for row in self.ctx_of().rows]
        return await super().cancel(robot_id, cancel)


async def test_the_row_is_written_before_the_goal_goes_out():
    box = {}
    ctx = box["ctx"] = mission(agents=Watching(lambda: box["ctx"]))
    await dispatch.send_task(ctx, "t1")
    assert ctx.agents.rows_at["goal"][-1] == "dispatch_intent"
    assert events(ctx) == ["dispatch_intent", "dispatch_receipt"]
    intent, receipt = ctx.rows[3:]
    assert intent["message"] == GOALS[0][1] and (intent["attempt_id"], intent["task_id"], intent["robot_id"]) == (FIRST, "t1", "rover-01")
    assert receipt["message"]["state"] == "submitted" and ctx.state.attempts[FIRST].receipt


class Deaf(FakeAgents):
    """Takes the goal, but its answer is lost on the way back."""

    async def put_attempt(self, robot_id, goal):
        await super().put_attempt(robot_id, goal)
        self.attempts[(robot_id, goal["attempt_id"])] = (build.status(goal["attempt_id"], "working", robot_id=robot_id), None)
        raise AgentUnreachable(f"{robot_id} does not answer.")


async def test_a_lost_answer_to_a_goal_is_asked_for_once_and_no_second_goal_goes_out():
    ctx = mission(agents=Deaf())
    await dispatch.send_task(ctx, "t1")
    assert [call[0] for call in ctx.agents.calls if call[0] in ("put_attempt", "get_attempt")] == ["put_attempt", "get_attempt"]
    assert events(ctx) == ["dispatch_intent", "dispatch_receipt"] and ctx.rows[-1]["message"]["state"] == "working"
    assert ctx.state.live_attempt("rover-01").attempt_id == FIRST


async def test_a_goal_that_nobody_answers_for_stays_one_goal():
    ctx = mission()
    ctx.agents.break_("rover-01")
    await dispatch.send_task(ctx, "t1")
    assert events(ctx) == ["dispatch_intent"]
    assert len(calls(ctx.agents, "put_attempt")) == 1 and len(calls(ctx.agents, "get_attempt")) == 1
    step = flow.next_step(ctx.state, ctx.fleet, ctx.mem, ctx.margins, ctx.clock.now(), ctx.clock.mono())
    assert not isinstance(step, flow.SendTask)  # the attempt is live in the log, so the task is not sent again


async def test_a_goal_of_another_session_sends_the_session_again():
    ctx = mission()
    await dispatch.send_session(ctx, "rover-01")
    ctx.agents.statuses[FIRST] = build.status(FIRST, "rejected", robot_id="rover-01", reason="stale_session", words="Another mission.")
    await dispatch.send_task(ctx, "t1")
    assert ctx.state.tasks["t1"].state == "waiting"
    offered = flow.next_step(ctx.state, ctx.fleet, ctx.mem, ctx.margins, ctx.clock.now(), ctx.clock.mono())
    assert offered == flow.SendSession("rover-01")  # before the second attempt


async def test_a_changed_package_voids_the_approval_before_a_goal():
    ctx = mission()
    ctx.fleet.robots["rover-01"].package = build.package("rover-01") | {"package_hash": "sha256:" + "9" * 64}
    await dispatch.send_task(ctx, "t1")
    assert events(ctx) == ["recovery"] and not calls(ctx.agents, "put_attempt")
    row = ctx.rows[-1]
    assert (row["reason"], row["class"], row["decided_by"]) == ("package_mismatch", "hive_fault", "code")
    assert "a robot package" in row["words"] and ctx.state.state == "recovering"


async def test_the_landing_of_a_voided_approval_asks_the_lead_only_once():
    ctx = mission()
    ctx.margins = Margins(build.margins(version="margins@5"))
    await dispatch.send_task(ctx, "t1")
    assert events(ctx) == ["recovery"]
    await dispatch.send_task(ctx, "t8")  # the flow offers the landing of a flying drone while the lead is asked
    assert events(ctx) == ["recovery"] and not calls(ctx.agents, "put_attempt")
    assert flow.name_of(flow.SendTask("t8")) in ctx.mem.tried


async def test_other_margins_or_another_agent_model_void_the_approval():
    ctx = mission()
    beat = build.heartbeat("drone-01", model_checks=[{"job": "decide", "model_id": "other-model", "at": ctx.clock.now(),
                                                     "passed": True, "version_seen": "v1"}])
    ctx.fleet.robots["drone-01"].heartbeat = pages.check(beat)
    assert dispatch.changed_inputs(ctx) == ["an agent's model"]
    ctx.margins = Margins(build.margins(version="margins@5"))
    assert dispatch.changed_inputs(ctx) == ["the margins", "an agent's model"]


async def test_a_passed_check_of_the_same_model_keeps_the_approval():
    ctx = mission()
    beat = build.heartbeat("rover-01", model_checks=[{"job": "decide", "model_id": "example-model", "at": ctx.clock.now(),
                                                     "passed": True, "version_seen": "2027-02-01"}])
    ctx.fleet.robots["rover-01"].heartbeat = pages.check(beat)
    assert dispatch.changed_inputs(ctx) == []
    await dispatch.send_task(ctx, "t1")
    assert events(ctx) == ["dispatch_intent", "dispatch_receipt"]


# The Executive's own checks


async def test_a_before_check_that_proves_writes_its_proof_and_cancels_nothing():
    ctx = mission()
    await dispatch.send_task(ctx, "t1")
    later(ctx, 2.0)
    ctx.world.answers["query"] = lambda request: pose_answer(ctx, "rover-01")
    await dispatch.check_before(ctx, FIRST)
    assert events(ctx)[-1] == "proof" and ctx.rows[-1]["message"]["verdict"] == "proved"
    assert ctx.state.attempts[FIRST].pre == "proved" and not calls(ctx.agents, "cancel")


async def test_a_deck_that_nobody_looked_at_is_looked_at_before_the_box_is_set_down():
    """When the rover grips before the mule comes, its arm has shown nobody the deck."""
    ctx = mission()
    attempt = run_to(ctx, "t15")
    ctx.mem.observations.clear()
    await dispatch.check_before(ctx, attempt)
    asked = [call[2] for call in calls(ctx.world, "call") if call[1] == "run_filter"]
    assert [(a["filter_id"], a["robot_id"], a["stream"]) for a in asked] == [("deck_view", "rover-01", "wrist_camera")]
    assert ctx.state.attempts[attempt].pre is None and not calls(ctx.agents, "cancel")  # the next try hears what was seen


async def test_an_unproven_before_check_waits_then_cancels_and_the_task_fails():
    box = {}
    ctx = box["ctx"] = mission(agents=Watching(lambda: box["ctx"]))
    await dispatch.send_task(ctx, "t1")
    await dispatch.check_before(ctx, FIRST)
    assert events(ctx) == ["dispatch_intent", "dispatch_receipt"]  # fresh data may still come
    assert flow.name_of(flow.CheckBefore(FIRST)) in ctx.mem.tried
    later(ctx, rules.PRE_WAIT_S)
    await dispatch.check_before(ctx, FIRST)
    assert events(ctx)[2:] == ["proof", "cancel_intent"]
    proof_row, cancel_row = ctx.rows[-2:]
    assert proof_row["message"]["verdict"] == "unproven" and cancel_row["reason"] == "PRECONDITION_MISSING"
    assert ctx.agents.rows_at["cancel"][-1] == "cancel_intent"
    assert calls(ctx.agents, "cancel")[0][2] == cancel_row["message"]
    ctx.write("agent_event", "Canceled.", message=build.status(FIRST, "canceled", robot_id="rover-01"), attempt_id=FIRST,
              task_id="t1", robot_id="rover-01")
    assert (ctx.state.tasks["t1"].state, ctx.state.tasks["t1"].reason) == ("failed", "PRECONDITION_MISSING")


def run_to(ctx, task_id, state="working"):
    """The goal of the script for one task, taken by its agent."""
    goal = next(goal for _, goal in GOALS if goal["attempt_id"].split(".")[2] == task_id)
    ids = {"attempt_id": goal["attempt_id"], "task_id": task_id, "robot_id": goal["robot_id"]}
    ctx.write("dispatch_intent", "Sent.", message=goal, **ids)
    ctx.write("agent_event", "Works.", message=build.status(goal["attempt_id"], state, robot_id=goal["robot_id"], at=ctx.clock.now()), **ids)
    return goal["attempt_id"]


async def test_a_robot_that_moves_while_it_must_hold_breaks_the_handoff():
    ctx = mission()
    attempt_id = run_to(ctx, "t14")  # the rover grips while the mule must stand still
    await dispatch.watch_holds(ctx)
    assert events(ctx)[-1] == "agent_event"
    ctx.fleet.robots["mule-01"].still_mono = None
    await dispatch.watch_holds(ctx)
    assert events(ctx)[-1] == "agent_event"  # a short move is not a broken hold yet
    later(ctx, ctx.margins.number("M-still-time", "mule-01"))
    await dispatch.watch_holds(ctx)
    assert ctx.rows[-1]["event"] == "cancel_intent" and ctx.rows[-1]["reason"] == "HANDOFF_BROKEN"
    assert calls(ctx.agents, "cancel")[0][1] == "rover-01"
    await dispatch.watch_holds(ctx)
    assert len(calls(ctx.agents, "cancel")) == 1
    ctx.write("agent_event", "Canceled.", message=build.status(attempt_id, "canceled", robot_id="rover-01"),
              attempt_id=attempt_id, task_id="t14", robot_id="rover-01")
    assert (ctx.state.tasks["t14"].state, ctx.state.tasks["t14"].reason) == ("failed", "HANDOFF_BROKEN")


async def test_a_robot_that_stands_again_keeps_the_handoff():
    ctx = mission()
    run_to(ctx, "t14")
    ctx.fleet.robots["mule-01"].still_mono = None
    await dispatch.watch_holds(ctx)
    later(ctx, 0.5)
    ctx.fleet.robots["mule-01"].still_mono = ctx.clock.mono()
    await dispatch.watch_holds(ctx)
    later(ctx, 5.0)
    await dispatch.watch_holds(ctx)
    assert not calls(ctx.agents, "cancel")


async def test_an_after_check_waits_for_late_pictures_and_then_writes_its_proof():
    ctx = mission()
    attempt_id = run_to(ctx, "t11", "completed")  # the rover looks at the mule: pose_known is the Executive's to prove
    later(ctx, 0.2)
    await dispatch.check_after(ctx, "t11")
    assert events(ctx)[-1] == "agent_event" and flow.name_of(flow.CheckAfter("t11")) in ctx.mem.tried
    later(ctx, ctx.margins.number("M-delay-stream") - 0.2)
    await dispatch.check_after(ctx, "t11")
    row = ctx.rows[-1]
    assert (row["event"], row["task_id"], row["attempt_id"]) == ("proof", "t11", attempt_id)
    assert row["message"]["verdict"] == "unproven" and ctx.state.tasks["t11"].state == "failed"


async def test_before_the_match_the_checks_name_the_box_of_the_goal():
    """The rover points at the likelier box, so its goal names a box while the mission does not know its box yet."""
    ctx = mission()
    goal = next(line["body"] for case in CASES for line in case["lines"]
                if line.get("schema") == "hive.goal/v1" and line["body"]["attempt_id"] == "m12.r1.t6.a1")
    ids = {"attempt_id": goal["attempt_id"], "task_id": "t6", "robot_id": "rover-01"}
    ctx.write("dispatch_intent", "Sent.", message=goal, **ids)
    ctx.write("agent_event", "Done.", message=build.status(goal["attempt_id"], "completed", robot_id="rover-01", at=ctx.clock.now()), **ids)
    assert ctx.state.target is None
    later(ctx, ctx.margins.number("M-delay-stream"))
    await dispatch.check_after(ctx, "t6")
    checks = [entry["check"] for entry in ctx.rows[-1]["message"]["checks"]]
    assert ["box_17", "rover-01"] in [check["args"] for check in checks if check["pred"] == "refound"]


async def test_checks_are_filled_with_the_box_but_bound_keeps_the_word():
    on = {"pred": "on", "args": ["target", "mule-01/deck"], "fresh": {"after": "move_end", "max_age": "M-age-box"}, "prover": "executive"}
    assert dispatch._fill(on, "box_17")["args"] == ["box_17", "mule-01/deck"]
    assert dispatch._fill(on | {"args": ["target.last_spot"]}, "box_17")["args"] == ["box_17.last_spot"]
    assert dispatch._fill(on | {"pred": "bound", "args": ["target"]}, "box_17")["args"] == ["target"]
    assert dispatch._fill(on, None) is on


# The floor


async def test_a_floor_that_breaks_the_rules_asks_the_lead(monkeypatch):
    ctx = mission()
    report = build.example("executive", "arena_report--fine-on-map")
    broken = [dict(rule) for rule in report["rules"]]
    broken[0] |= {"verdict": "failed", "words": "Two boxes stand 0.4 m apart."}
    report |= {"verdict": "failed", "rules": broken}

    async def on_map(check_ctx):
        return pages.check(report)

    monkeypatch.setattr(dispatch.arena, "check_on_map", on_map)
    await dispatch.check_arena(ctx)
    assert events(ctx) == ["arena_checked", "recovery"]
    row = ctx.rows[-1]
    assert (row["reason"], row["class"], row["decided_by"], row["task_id"]) == ("PRECONDITION_MISSING", "world_changed", "code", "t3")
    assert "0.4 m apart" in row["words"] and ctx.state.arena["verdict"] == "failed"


async def test_a_floor_that_is_not_proved_yet_is_looked_at_again_before_the_lead_is_asked(monkeypatch):
    ctx = mission()
    report = build.example("executive", "arena_report--fine-on-map")
    unproven = report | {"verdict": "unproven", "rules": [dict(rule) for rule in report["rules"]]}
    unproven["rules"][0] |= {"verdict": "unproven", "words": "No fresh view of the floor."}
    seen = [unproven]

    async def on_map(check_ctx):
        return pages.check(seen[-1])

    monkeypatch.setattr(dispatch.arena, "check_on_map", on_map)
    await dispatch.check_arena(ctx)
    later(ctx, rules.PRE_WAIT_S - 1)
    await dispatch.check_arena(ctx)
    assert events(ctx) == []
    later(ctx, 1)
    await dispatch.check_arena(ctx)
    assert events(ctx) == ["arena_checked", "recovery"] and ctx.state.ask

    ctx = mission()
    await dispatch.check_arena(ctx)
    seen.append(report)  # the view came in time
    later(ctx, 2)
    await dispatch.check_arena(ctx)
    assert events(ctx) == ["arena_checked"] and ctx.state.arena["verdict"] == "proved"


async def test_a_floor_that_fits_writes_only_its_report(monkeypatch):
    ctx = mission()

    async def on_map(check_ctx):
        return build.example("executive", "arena_report--fine-on-map")

    monkeypatch.setattr(dispatch.arena, "check_on_map", on_map)
    await dispatch.check_arena(ctx)
    assert events(ctx) == ["arena_checked"] and ctx.state.arena["verdict"] == "proved"


# Cancels and answers


async def test_an_answer_is_logged_and_then_sent():
    ctx = mission()
    attempt_id = run_to(ctx, "t14")
    answer = build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": attempt_id}
    pages.check(answer)
    await dispatch.send_answer(ctx, attempt_id, answer)
    assert ctx.rows[-1]["event"] == "answered" and ctx.rows[-1]["message"] == answer
    assert calls(ctx.agents, "answer") == [("answer", "rover-01", answer)]


async def test_after_an_answer_the_next_question_is_settled_anew():
    ctx = mission()
    attempt_id = run_to(ctx, "t14")
    ctx.mem.waits[f"handup:{attempt_id}"] = ctx.clock.mono()  # the first question was left to the model and the lead
    ctx.start_job(f"handup:{attempt_id}", asyncio.sleep(0))
    answer = build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": attempt_id}
    await dispatch.send_answer(ctx, attempt_id, answer)
    assert ctx.mem.waits == {} and ctx.jobs == {}  # and the model's answer to the first question is not needed any more


async def test_an_answer_after_a_look_gives_the_right_to_move_back_once():
    ctx = mission()
    attempt_id = run_to(ctx, "t14")
    page = build.example("executive", "answer--lead-allows-one-try") | {"attempt_id": attempt_id}
    ctx.state.grants["motion-1"] = GrantRec("motion-1", "motion", "rover-01", attempt_id, ctx.clock.now())
    await dispatch.send_answer(ctx, attempt_id, page)
    assert ctx.mem.waits == {}  # the robot has its right: nothing was taken
    ctx.state.grants["motion-1"].state = "back"
    await dispatch.send_answer(ctx, attempt_id, page)
    ctx.state.attempts[attempt_id].state, ctx.state.attempts[attempt_id].pre = "working", "proved"
    ctx.state.attempts[attempt_id].receipt = True
    ctx.state.arena = {"made_at": ctx.clock.now()}
    offered = flow.next_step(ctx.state, ctx.fleet, ctx.mem, ctx.margins, ctx.clock.now(), ctx.clock.mono())
    while isinstance(offered, flow.SendSession):
        await dispatch.send_session(ctx, offered.robot_id)
        offered = flow.next_step(ctx.state, ctx.fleet, ctx.mem, ctx.margins, ctx.clock.now(), ctx.clock.mono())
    assert offered == flow.GiveGrants(attempt_id)


async def test_a_change_of_a_zone_is_read_again_and_voids_the_approval():
    ctx = mission()
    zone = {"name": "home_base", "zone_type": "parking", "source": "declared", "margin_id": "", "robot_id": "", "corners": [], "z_min_m": 0.0,
            "z_max_m": 2.0}
    ctx.mem.zones = [zone]
    ctx.state.plan["versions"]["zones_hash"] = compile.zones_hash([zone])
    ctx.world.answers["query"] = [{"zones": [zone | {"z_max_m": 1.5}]}]
    change = {"seq": 1, "store_version": 1, "mission_id": "m12", "kind": "updated", "thing": "entity", "name": "box_17"}
    await dispatch.on_change(ctx, change)
    assert not calls(ctx.world, "call") and dispatch.changed_inputs(ctx) == []  # a box is no zone
    await dispatch.on_change(ctx, change | {"seq": 2, "name": "home_base"})
    assert ctx.mem.zones == [zone | {"z_max_m": 1.5}] and dispatch.changed_inputs(ctx) == ["the zones"]


def _change(seq, name="box_17"):
    return {"seq": seq, "store_version": 1, "mission_id": "m12", "kind": "updated", "thing": "entity", "name": name}


async def test_a_long_gap_in_the_changes_is_read_to_its_end():
    ctx = mission()
    zone = {"name": "search_area", "zone_type": "search", "source": "observed", "margin_id": "", "robot_id": "", "corners": [], "z_min_m": 0.0,
            "z_max_m": 2.0}
    ctx.mem.zones, ctx.mem.changes_seq = [zone], 1
    last = dispatch.SINCE_MAX * 2 + 10
    every = [_change(seq, "search_area" if seq == last - 1 else "box_17") for seq in range(2, last)]

    def since(request):
        rest = [change for change in every if change["seq"] > request["seq"]]
        return {"changes": rest[:request["max_count"]], "more": len(rest) > request["max_count"], "newest_seq": last}

    ctx.world.answers["since"] = since
    ctx.world.answers["query"] = [{"zones": [zone | {"z_max_m": 1.5}]}]
    await dispatch.on_change(ctx, _change(last))
    assert [call[2]["seq"] for call in calls(ctx.world, "call") if call[1] == "since"] == [1, 501, 1001]
    assert ctx.mem.zones[0]["z_max_m"] == 1.5  # the change of the zone was the last one of the gap


async def test_a_changed_zone_that_could_not_be_read_is_read_later():
    ctx = mission()
    zone = {"name": "search_area", "zone_type": "search", "source": "observed", "margin_id": "", "robot_id": "", "corners": [], "z_min_m": 0.0,
            "z_max_m": 2.0}
    ctx.mem.zones = [zone]
    ctx.world.down = True
    with pytest.raises(WorldDown):
        await dispatch.on_change(ctx, _change(1, "search_area"))
    await resend.on_tick(ctx)
    assert ctx.mem.zones == [zone]
    ctx.world.down = False
    ctx.world.answers["query"] = [{"zones": [zone | {"z_max_m": 1.5}]}]
    await resend.on_tick(ctx)
    assert ctx.mem.zones[0]["z_max_m"] == 1.5
    ctx.world.calls.clear()
    await resend.on_tick(ctx)
    assert ctx.world.calls == []


async def test_a_cancel_that_does_not_arrive_leaves_the_attempt_live():
    ctx = mission()
    attempt_id = run_to(ctx, "t14")
    ctx.agents.break_("rover-01")
    await dispatch.cancel_attempt(ctx, attempt_id, "The mission is held.")
    assert ctx.rows[-1]["event"] == "cancel_intent" and "reason" not in ctx.rows[-1]
    assert ctx.state.attempts[attempt_id].cancel_asked and ctx.state.live_attempt("rover-01").attempt_id == attempt_id


async def test_send_task_writes_the_expected_result_of_a_place():
    ctx = mission()
    ctx.state.target = "box_17"
    await dispatch.send_task(ctx, "t15")
    expected = [request["expected"] for _, service, request in calls(ctx.world, "call") if service == "write_plan" and request["expected"]]
    assert expected == [[{"attempt_id": "m12.r1.t15.a1", "subject": "box_17", "property": "", "relation": "on",
                          "value": "mule-01/deck", "valid_until_mono_s": ctx.clock.mono() + rules.EXPECTED_VALID_S}]]
    assert calls(ctx.agents, "put_attempt")[0][2]["attempt_id"] == "m12.r1.t15.a1"


@pytest.mark.parametrize("why", ["no place", "other margins"])
async def test_a_landing_that_cannot_go_out_at_the_end_is_tried_again_and_asks_nobody(why):
    ctx = mission()
    ctx.write("ending", "Sam ends the mission.", end_reason="ended_by_lead", robot_id="drone-01", task_id="t8")
    if why == "no place":
        at = {"pred": "at", "args": ["drone-01", "landing_pad"], "prover": "self", "fresh": {"after": "move_end"}}
        ctx.state.tasks["t8"].task["success"] = [*ctx.state.tasks["t8"].task["success"], at]  # and nobody knows where the drone is
    else:
        ctx.margins = Margins(build.margins(version="margins@5"))
    for _ in range(3):
        await dispatch.send_task(ctx, "t8")
        assert flow.name_of(flow.SendTask("t8")) in ctx.mem.tried
        later(ctx, rules.PRE_WAIT_S)
        ctx.mem.tried.clear()
    assert events(ctx) == ["ending"] and ctx.state.state == "ending" and not calls(ctx.agents, "put_attempt")


@pytest.mark.parametrize("left, decided_by, state", [(1, "model", "executing"), (0, "code", "recovering")])
async def test_a_task_without_a_free_place_waits_and_then_goes_to_the_planner_and_after_the_budget_to_the_lead(left, decided_by, state):
    ctx = mission()
    ctx.state.budgets["M-budget-look-repeat"] = left
    ctx.state.target = "box_17"
    await dispatch.send_task(ctx, "t12")  # the world offers no place to drive to
    assert events(ctx) == [] and flow.name_of(flow.SendTask("t12")) in ctx.mem.tried
    later(ctx, rules.PRE_WAIT_S)
    await dispatch.send_task(ctx, "t12")
    row = ctx.rows[-1]
    assert events(ctx) == ["recovery"] and not calls(ctx.agents, "put_attempt")
    assert (row["reason"], row["class"], row["decided_by"], row["task_id"]) == ("PATH_BLOCKED", "world_changed", decided_by, "t12")
    assert row["words"].startswith("rover-01 found no free place for t12 in 10 s.")
    assert (ctx.state.state, ctx.mem.planner_busy, ctx.mem.planning_for) == (state, left > 0, "t12" if left else None)


async def test_a_task_without_a_free_place_does_not_disturb_the_planner_at_work():
    ctx = mission()
    ctx.state.target, ctx.mem.planner_busy = "box_17", True
    await dispatch.send_task(ctx, "t12")
    later(ctx, rules.PRE_WAIT_S)
    await dispatch.send_task(ctx, "t12")
    assert events(ctx) == []
    ctx.mem.planner_busy = False
    await dispatch.send_task(ctx, "t12")
    assert events(ctx) == ["recovery"]


async def test_the_floor_in_the_picture_is_logged_before_the_proof_of_a_binding(monkeypatch):
    ctx = mission()
    attempt_id = run_to(ctx, "t3", "completed")
    later(ctx, ctx.margins.number("M-delay-stream"))
    report = build.example("executive", "arena_report--fine-on-map")
    monkeypatch.setattr(dispatch.arena, "in_picture", lambda check_ctx, asked: report if asked == attempt_id else None)
    await dispatch.check_after(ctx, "t3")
    assert events(ctx)[-2:] == ["arena_checked", "proof"]
    assert ctx.rows[-2]["observation_ids"] == report["observation_ids"] and ctx.rows[-1]["task_id"] == "t3"
