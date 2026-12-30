"""The plans that code makes after a failure. The other test files of this package import `at_plan`, `failed_state` and `cards` from here."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest
from hive_common import pages, plans

from hive_exec import envelope, fold, recovery, repair
from hive_exec.shapes import shape_of
from hive_exec.testing import build
from hive_exec.types import MissionView, Outcome, PlanFrame, TaskRec
from hive_exec.validate import check_plan

sys.path.append(str(Path(__file__).parent))  # pytest's import mode "importlib" does not add it
from test_cards import facts, fleet, frame_of, plan_1
from test_fold import BUDGETS, script_rows

LOOKS = {"look_bound", "look_deck", "look_home"}


def at_plan(name: str, version: int = 2) -> tuple[MissionView, dict]:
    """The mission of a case just before the plan of this version was proposed, and that plan."""
    rows, _ = script_rows(name)
    at = next(i for i, r in enumerate(rows) if r["event"] == "plan_proposed" and r["message"]["plan_version"] == version)
    return fold.rebuild(rows[:at], BUDGETS), rows[at]["message"]


def failed_state(task_id: str, reason: str, name: str = "good", **over) -> MissionView:
    """The mission at the moment when `task_id` had just been sent for the last time, with that task failed for `reason`."""
    rows, _ = script_rows(name)
    at = max(i for i, r in enumerate(rows) if r["event"] == "dispatch_intent" and f".{task_id}." in r["message"]["attempt_id"])
    state = fold.rebuild(rows[:at + 1], BUDGETS)
    rec = state.tasks[task_id]
    attempt = state.attempts[rec.attempt_id]
    attempt.state, attempt.reason = "failed", reason
    rec.state, rec.reason = "failed", reason
    for name_, value in over.items():
        setattr(state, name_, value)
    return state


def frame(state: MissionView) -> PlanFrame:
    return replace(frame_of(plan_1()), plan_version=state.plan["plan_version"] + 1)


def repaired(state: MissionView, task_id: str, robots=None) -> tuple[Outcome, dict | None]:
    rec = state.tasks[task_id]
    outcome = recovery.decide(state, rec, state.attempts.get(rec.attempt_id), other_robot=False)
    return outcome, repair.plan_for(state, task_id, outcome, frame(state), robots or fleet())


def good(plan: dict, state: MissionView, **known) -> None:
    """The plan is a valid page, its digest is right, and the check of a plan finds nothing."""
    pages.check(plan, "hive.plan/v1")
    assert plan["digest"] == plans.digest(plan)
    done = {t: r.task for t, r in state.tasks.items() if t not in {x["task_id"] for x in plan["tasks"]}}
    assert check_plan(plan, fleet(), facts(done=done, goal_pins=state.goal_pins, target_known=state.target is not None, **known)) == []


def shapes(plan: dict) -> list[tuple]:
    return [(t["task_id"], shape_of(t).name if shape_of(t) else t["person"]["step"], t.get("after")) for t in plan["tasks"]]


@pytest.mark.parametrize(("name", "task_id", "reason"), [
    ("grip-fails", "t14", "OBJECT_LOST"), ("battery-low", "t3", "BATTERY_LOW"), ("box-not-on-deck", "t15", "PROOF_FAILED")])
def test_the_plans_of_the_script(name, task_id, reason):
    state, wanted = at_plan(name)
    rec = state.tasks[task_id]
    outcome = recovery.decide(state, rec, state.attempts[rec.attempt_id], other_robot=False)
    assert outcome.reason == reason
    plan = repair.plan_for(state, task_id, outcome, frame_of(wanted), fleet())
    assert plan == wanted
    assert envelope.classify_change(state.plan, plan, envelope.ran_before(state)) == wanted["change"]["class"] == outcome.envelope_class


def test_a_lost_box_in_a_drive_repeats_only_the_drive():
    state = failed_state("t12", "OBJECT_LOST")
    outcome, plan = repaired(state, "t12")
    good(plan, state)
    assert outcome.envelope_class == "repeat_after_look"
    assert plan["change"] == {"class": "repeat_after_look", "words": "Find the red box again from the air, then drive to it again."}
    assert shapes(plan)[:5] == [("t20", "pilot_ready", None), ("t21", "look_bound", ["t20"]), ("t22", "land", ["t21"]),
                                ("t12", "drive", ["t22"]), ("t13", "dock", ["t12"])]


def grip_first(failed: str, reason: str) -> MissionView:
    """The rover grips the box before the mule comes. That task of the two is the one that has just failed."""
    state = failed_state("t14", reason)
    grip, dock = state.tasks.pop("t14"), state.tasks.pop("t13")
    late = {name: state.tasks.pop(name) for name in list(state.tasks) if int(name[1:]) > 14}
    state.tasks |= {"t14": grip, "t13": dock, **late}
    attempt = state.attempts.pop(dock.attempt_id)  # the mule goes after the grip
    if failed == "t13":
        grip.state, grip.reason = "done", None
        state.attempts[grip.attempt_id].state, state.attempts[grip.attempt_id].reason = "completed", None
        at = state.attempts[grip.attempt_id].state_at + 60
        state.attempts[attempt.attempt_id] = replace(attempt, state="failed", reason=reason, state_at=at)
        dock.state, dock.reason = "failed", reason
    else:
        dock.state, dock.attempt_id, dock.proof = "waiting", None, None
    return state


def test_only_the_work_that_came_to_nothing_is_done_again():
    """The mule has not moved yet, so its docking is no part of what the missing box made useless."""
    state = grip_first("t14", "OBJECT_LOST")
    outcome, plan = repaired(state, "t14")
    assert outcome.words == "The box moved. The drone looks for the red box, then the drive and the grip are done again."
    assert plan["change"]["words"] == "Find the red box again from the air, then drive to it and grip again."
    assert [t["task_id"] for t in plan["tasks"]] == ["t20", "t21", "t22", "t12", "t14", "t13", "t15", "t16", "t17", "t18", "t19"]
    good(plan, state)


@pytest.mark.parametrize("reason", ["OBJECT_LOST", "OBJECT_NOT_FOUND"])
@pytest.mark.parametrize("task_id", ["t13", "t15", "t16"])
def test_a_box_that_a_robot_had_already_is_a_question_for_the_planner(task_id, reason):
    """The same tasks again would only lose the box the same way."""
    state = grip_first("t13", reason) if task_id == "t13" else failed_state(task_id, reason)
    outcome, plan = repaired(state, task_id)
    assert (outcome.action, outcome.klass, plan) == ("replan", "world_changed", None)
    assert outcome.words.endswith("The rest of the mission is planned again.")


def test_a_blocked_way_gets_the_same_task_again_and_no_flight():
    state = failed_state("t12", "PATH_BLOCKED")
    outcome, plan = repaired(state, "t12")
    good(plan, state)
    assert outcome.action == "replan"
    assert [t["task_id"] for t in plan["tasks"]] == ["t12", "t13", "t14", "t15", "t16", "t17", "t18", "t19"]
    assert "after" not in plan["tasks"][0]
    assert envelope.classify_change(state.plan, plan, envelope.ran_before(state)) == "repeat_after_look"


@pytest.mark.parametrize(("name", "task_id", "look", "left"), [
    ("grip-fails", "t21", "look_bound", ["t12", "t13", "t14", "t15", "t16", "t17", "t18", "t19"]), ("good", "t18", "look_home", [])])
def test_an_unproven_look_is_repeated_once(name, task_id, look, left):
    state = failed_state(task_id, "PROOF_FAILED", name)
    outcome, plan = repaired(state, task_id)
    good(plan, state, box_place="floor" if left else "home")
    assert outcome.envelope_class == plan["change"]["class"] == "extra_look"
    first = int(plan["tasks"][0]["task_id"][1:])
    ids = [f"t{first + i}" for i in range(3)]
    assert first == (23 if name == "grip-fails" else 20)
    assert shapes(plan)[:3] == [(ids[0], "pilot_ready", None), (ids[1], look, [ids[0]]), (ids[2], "land", [ids[1]])]
    assert [t["task_id"] for t in plan["tasks"][3:]] == left  # the first landing is gone: the drone flies once more and lands once
    assert plan["tasks"][1]["success"] == state.tasks[task_id].task["success"]
    if left:
        assert plan["tasks"][3]["after"] == [ids[2]]
    assert envelope.classify_change(state.plan, plan, envelope.ran_before(state)) == "extra_look"


@pytest.mark.parametrize("reason", ["TIMEOUT", "UNRESOLVED_UNCERTAINTY", "PROOF_FAILED"])
def test_a_look_that_has_planned_looks_behind_it_gets_no_flight_in_front_of_them(reason):
    """The new flight would land, and the looks that still wait would fly after it without a pilot's step."""
    state = failed_state("t4", reason)
    outcome, plan = repaired(state, "t4")
    assert outcome.action == "look"
    assert plan is None


def test_after_the_extra_look_the_lead_is_asked():
    state = failed_state("t18", "PROOF_FAILED")
    state.budgets["M-budget-look-again"] = 0
    outcome, plan = repaired(state, "t18")
    assert (outcome.action, plan) == ("ask", None)
    assert outcome.words.endswith("Write a message, or press End.")


def test_a_floor_that_does_not_fit_brings_a_person_and_always_the_lead():
    state = failed_state("t3", "PRECONDITION_MISSING")
    state.tasks["t3"].state = "waiting"
    state.arena = build.example("executive", "arena_report--boxes-too-close")
    state.tasks["t3"].reason = "PRECONDITION_MISSING"
    outcome, plan = repaired(state, "t3")
    good(plan, state)
    assert outcome.envelope_class is None and "change" not in plan
    assert shapes(plan)[:2] == [("t20", "fix_layout", None), ("t3", "search", ["t20"])]
    assert plan["tasks"][0]["success"][0]["pred"] == "arena_ok"
    assert [t["task_id"] for t in plan["tasks"][1:]] == [f"t{n}" for n in range(3, 20)]
    assert envelope.classify_change(state.plan, plan, envelope.ran_before(state)) == "none"


def test_a_busy_robot_gets_the_same_tasks_again():
    state = failed_state("t12", "busy")
    state.attempts[state.tasks["t12"].attempt_id].state = "rejected"
    outcome, plan = repaired(state, "t12")
    good(plan, state)
    assert (outcome.klass, plan["change"]["class"]) == ("busy", "reorder")
    assert [t["task_id"] for t in plan["tasks"]] == [f"t{n}" for n in range(12, 20)]  # each one needs the one before
    assert envelope.classify_change(state.plan, plan, envelope.ran_before(state)) == "reorder"


def test_a_task_that_waits_for_nothing_goes_first_while_the_robot_is_busy():
    state = failed_state("t12", "busy")
    state.tasks["t17"].task = {k: v for k, v in state.tasks["t17"].task.items() if k != "after"}
    _, plan = repaired(state, "t12")
    assert [t["task_id"] for t in plan["tasks"]][:2] == ["t17", "t12"]


def test_a_question_of_an_agent_gets_a_look_beside_its_task():
    state = failed_state("t14", "")
    attempt = state.live_attempt() or state.attempts[state.tasks["t14"].attempt_id]
    state.tasks["t14"].state, attempt.state = "running", "input_required"
    plan = repair.look_plan(state, attempt, frame(state), fleet())
    good(plan, state)
    assert shapes(plan)[:4] == [("t20", "pilot_ready", None), ("t21", "look_bound", ["t20"]), ("t22", "land", ["t21"]), ("t14", "pick", ["t13"])]
    asking = next(t for t in plan["tasks"] if t["task_id"] == "t14")
    assert asking["success"] == state.tasks["t14"].task["success"]
    assert envelope.classify_change(state.plan, plan, envelope.ran_before(state)) == "extra_look"
    assert fold.merged(state, plan)["t14"].attempt_id == attempt.attempt_id  # the attempt that asked lives on


def test_a_question_about_the_deck_gets_a_look_at_the_deck():
    state = failed_state("t15", "")
    attempt = state.attempts[state.tasks["t15"].attempt_id]
    state.tasks["t15"].state, attempt.state = "running", "input_required"
    plan = repair.look_plan(state, attempt, frame(state), fleet())
    good(plan, state, box_place="gripper")
    assert [name for name, *_ in shapes(plan)][:5] == ["t15", "t20", "t21", "t22", "t16"]
    look = plan["tasks"][2]
    assert shape_of(look).name == "look_deck"
    assert look["success"][0]["fresh"]["after_task"] == "t15"


def test_nobody_looks_on_the_floor_for_a_box_in_the_jaws():
    state = grip_first("t13", "OBJECT_NOT_FOUND")
    attempt = state.attempts[state.tasks["t13"].attempt_id]
    state.tasks["t13"].state, attempt.state, attempt.reason = "running", "input_required", None
    assert repair.look_plan(state, attempt, frame(state), fleet()) is None


def test_the_drone_does_not_look_for_itself_and_a_fleet_without_a_drone_not_at_all():
    state = failed_state("t18", "")
    drone = state.attempts[state.tasks["t18"].attempt_id]
    assert repair.look_plan(state, drone, frame(state), fleet()) is None
    state = failed_state("t14", "OBJECT_LOST")
    rover = state.attempts[state.tasks["t14"].attempt_id]
    ground = fleet("rover-01", "mule-01")
    assert repair.look_plan(state, rover, frame(state), ground) is None
    assert repaired(state, "t14", ground)[1] is None


def blind_drone() -> list:
    """The drone is there, but it can no longer fly to a place, for example because its camera is broken."""
    return [replace(card, skills=card.skills - {"fly_to", "hover"}) if card.robot_id == "drone-01" else card for card in fleet()]


def test_when_nobody_can_do_the_new_task_the_lead_reads_why():
    state = failed_state("t14", "OBJECT_LOST")
    with pytest.raises(repair.NoRobot) as found:
        repaired(state, "t14", blind_drone())
    words = str(found.value)
    assert words.startswith("No robot can do this: ") and "drone-01: " in words
    assert "t20" not in words and "t21" not in words  # tasks that nobody has seen
    rover = state.attempts[state.tasks["t14"].attempt_id]
    assert repair.look_plan(state, rover, frame(state), blind_drone()) is None  # an agent's question goes on to the model and the lead


def test_the_next_stage_holds_the_open_tasks_unchanged():
    """The lead did not let the stages start by themselves, so each one is shown as a plan of its own."""
    rows, _ = script_rows("good")
    at = next(i for i, r in enumerate(rows) if r["event"] == "dispatch_intent" and ".t3." in r["message"]["attempt_id"])
    state = fold.rebuild(rows[:at], BUDGETS)
    plan = repair.stage_plan(state, frame(state), fleet())
    good(plan, state)
    assert plan["plan_version"] == 2 and plan["change"]["class"] == "next_stage"
    assert [(stage["stage"], stage["preview"]) for stage in plan["stages"]] == [(2, False), (3, True), (4, True)]
    assert [task["task_id"] for task in plan["tasks"]] == [f"t{n}" for n in range(3, 20)]
    for task in plan["tasks"]:
        before = state.tasks[task["task_id"]].task
        assert {k: v for k, v in task.items() if k != "after"} == {k: v for k, v in before.items() if k != "after"}
    assert envelope.classify_change(state.plan, plan) == "next_stage"


@pytest.mark.parametrize(("task_id", "reason"), [("t14", "GRASP_FAILED"), ("t12", "SKILL_PAUSED"), ("t3", "TIMEOUT")])
def test_no_template(task_id, reason):
    state = failed_state(task_id, reason)
    outcome = Outcome(reason, recovery.classify(reason)["class"], "replan", None, "")
    assert repair.plan_for(state, task_id, outcome, frame(state), fleet()) is None


def test_new_ids_are_above_every_id_of_the_mission():
    state = failed_state("t14", "OBJECT_LOST")
    assert repair.new_ids(state, 2) == ["t20", "t21"]
    state.tasks["t31"] = TaskRec({"task_id": "t31"}, state="done")
    assert repair.new_ids(state, 1) == ["t32"]
    assert repair.new_ids(MissionView(), 1) == ["t1"]


def test_remaining_leaves_out_what_is_over():
    state = failed_state("t14", "OBJECT_LOST")
    assert [t["task_id"] for t in repair.remaining(state, "t12")] == [f"t{n}" for n in range(12, 20)]
    assert [t["task_id"] for t in repair.remaining(state, "t14")] == [f"t{n}" for n in range(14, 20)]
    assert repair.remaining(state, "t99") == []
