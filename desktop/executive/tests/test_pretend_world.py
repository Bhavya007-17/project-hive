"""The pretend world itself: its physics, its agents, and that it names no cure. It shows nothing about real robots."""

import json
import time

import pytest

from hive_common import pages
from hive_exec import log
from hive_exec.shapes import check
from hive_exec.testing import build
from hive_exec.testing.pretend_plans import MULE_FIRST, draft
from hive_exec.testing.pretend_run import RED, Run
from hive_exec.testing.pretend_world import DECK, DRONE, GRIPPER, MULE, ROVER, STAND_M, limit

BROWN = "box_1"


@pytest.fixture
def run(tmp_path):
    """A world without an Executive: the test sends the goals itself."""
    run = Run(tmp_path, [])
    run.world.put = lambda event: None  # nobody listens
    second(run, 3)
    return run


def second(run, count=1):
    for _ in range(count):
        run.clock.set(run.clock.t + 1)
        for robot in run.robots.values():
            robot.second()
        run.world.second()
        for robot in run.robots.values():
            robot.report()


def goal(run, robot_id, skills, success, *, attempt="m12.r1.t1.a1", **over):
    package = run.packages[robot_id]
    page = {key: value for key, value in build.goal().items() if key not in ("handoff_id", "pre", "hold", "targets")}
    page |= {"robot_id": robot_id, "attempt_id": attempt, "skills_allowed": skills.split(), "success": success, "needs": ["motion"]} | over
    page["versions"] |= {"package_hash": package["package_hash"]}
    return pages.check(page)


def work(run, page, limit_s=600):
    """Sends the goal with the right to move and lets the world run until the robot is done with it."""
    robot = run.robots[page["robot_id"]]
    first = robot.take(page)
    robot.grant({"grant_id": f"motion-{len(robot.goals)}"})
    while robot.live and limit_s:
        second(run)
        limit_s -= 1
    return first if first["state"] == "rejected" else robot.statuses[page["attempt_id"]]


def held(name=RED):
    return check("held_by", name, GRIPPER, after="grasp_end", max_age="M-age-relation", prover="self")


def on(name=RED):
    return check("on", name, DECK, after="release_end", max_age="M-age-relation")


def at(robot_id, place):
    return check("at", robot_id, place, "M-at-tol", after="move_end", max_age="M-age-telemetry", prover="self")


def stand_at(run, name=RED):
    """Puts the rover where it can reach the box, without a goal."""
    box = run.world.boxes[name]
    run.world.move(ROVER, box.x_m - STAND_M, box.y_m, 0.0)
    second(run, 4)


def grip(run, name=RED, attempt="m12.r1.t90.a1"):
    stand_at(run, name)
    return work(run, goal(run, ROVER, "pick move_arm arm_step hold", [held(name)], attempt=attempt, targets={"objects": [name]}))


def park_mule(run, ahead, left, yaw):
    rover, mule = run.world.bodies[ROVER], run.world.bodies[MULE]
    assert rover.yaw_rad == 0.0
    mule.placed = True
    run.world.move(MULE, rover.x_m + ahead, rover.y_m + left, yaw)
    second(run, 4)


# ---- boxes

def test_a_box_in_the_jaws_falls_when_the_rover_drives_and_not_before(run):
    assert grip(run)["state"] == "completed"
    second(run, 30)
    assert run.world.held().name == RED
    rover = run.world.bodies[ROVER]
    run.world.move(ROVER, rover.x_m + 0.01, rover.y_m, rover.yaw_rad)
    assert run.world.held() is None
    assert run.world.boxes[RED].where == "floor"


def test_a_turn_on_the_spot_drops_the_box_too(run):
    grip(run)
    rover = run.world.bodies[ROVER]
    run.world.move(ROVER, rover.x_m, rover.y_m, 0.1)
    assert run.world.held() is None


def test_a_box_on_the_deck_rides_along(run):
    run.world.boxes[RED].where = DECK
    run.world.bodies[MULE].placed = True
    run.world.move(MULE, 0.0, -1.0, 0.0)
    assert run.world.at_home(RED)
    run.world.move(MULE, 3.0, 0.0, 0.0)
    assert not run.world.at_home(RED)
    assert run.world.spot(run.world.boxes[RED])[:2] == (3.0, 0.0)


def test_a_box_on_the_floor_of_home_base_is_not_brought_home(run):
    box = run.world.boxes[RED]
    box.x_m = box.y_m = 0.0
    assert not run.world.at_home(RED)


def test_the_arm_reaches_no_farther_than_its_package_says(run):
    box, reach = run.world.boxes[RED], limit(run.packages[ROVER], "arm.reach")
    for off, reached in ((reach - 0.01, True), (reach + 0.01, False)):
        run.world.move(ROVER, box.x_m - 0.12 - off, box.y_m, 0.0)
        assert run.world.box_in_reach(box) is reached


def test_a_deck_out_of_reach_gets_no_box(run):
    grip(run)
    park_mule(run, 2.0, 0.0, 3.141)
    said = work(run, goal(run, ROVER, "place move_arm arm_step hold", [on()], attempt="m12.r1.t2.a1", targets={"objects": [RED]}))
    assert (said["state"], said["reason"]) == ("failed", "LIMIT_WOULD_BE_EXCEEDED")
    assert run.world.held().name == RED


@pytest.mark.parametrize(("ahead", "left", "yaw", "by_reach", "in_front_only"), [
    (0.0, 0.425, -1.571, True, False), (0.50, 0.0, 3.141, True, True), (0.0, 1.2, -1.571, False, False)], ids=["beside", "in front", "far"])
def test_which_deck_the_arm_reaches(run, ahead, left, yaw, by_reach, in_front_only):
    """By the one number of the package a deck beside the rover is in reach; with `side_reach` off only one in front of it is."""
    park_mule(run, ahead, left, yaw)
    assert run.world.deck_in_reach() is by_reach
    run.world.side_reach = False
    assert run.world.deck_in_reach() is in_front_only


# ---- what the sensors say

def test_the_drone_sees_the_color_and_the_rover_does_not(run):
    stand_at(run)
    rovers = [o for o in run.world.observations.values() if o["observer"] == ROVER and o.get("subject") == RED]
    assert rovers
    assert not [o for o in rovers if o.get("property") == "color"]
    drone = run.world.bodies[DRONE]
    drone.flying = True
    box = run.world.boxes[RED]
    run.world.move(DRONE, box.x_m - 2.0, box.y_m, 0.0, 2.0)
    second(run, 4)
    seen = [o for o in run.world.observations.values() if o.get("property") == "color"]
    assert {(o["observer"], o["value"]) for o in seen} == {(DRONE, "red")}


def test_the_drone_ties_red_to_a_box_that_stands_alone_in_its_picture(run):
    for box in run.world.boxes.values():
        if box.name != RED:
            box.x_m += 4.0
    stand_at(run)
    drone, box = run.world.bodies[DRONE], run.world.boxes[RED]
    drone.flying = True
    run.world.move(DRONE, box.x_m - 1.0, box.y_m, 0.0, 1.6)
    second(run, 4)
    match = run.world.matches[-1]
    assert (match["result"], match["object"], match["boxes_in_picture"]) == ("bound", RED, 1)
    assert not {"pattern", "smallest_gap_m", "sigma_gap_m"} & set(match)


def test_only_what_a_sensor_has_seen_is_known(run):
    far = run.world.boxes[BROWN]
    far.x_m = 6.0
    run.world.known.clear()
    second(run, 6)
    assert BROWN not in run.world.known
    assert not run.world._query({"question": "find_object", "name": BROWN, "color": "", "max_age_s": 0.0})["objects"]


def test_the_map_is_there_after_a_lap_and_not_before(run):
    assert "search_area" not in run.world.zones
    said = work(run, goal(run, ROVER, "map_area navigate_to drive_step hold", [
        check("mapped", "search_area", "M-coverage", after="move_end", max_age="M-age-box", prover="self")]))
    assert said["state"] == "completed"
    assert "search_area" in run.world.zones


# ---- the agents

def test_a_grip_that_fails_is_tried_by_the_numbers_of_the_list_and_then_handed_up(run):
    run.robots[ROVER].slips = 99
    said = grip(run)
    same, most = (pages.entry("executive:margin", name)["start"] for name in ("M-retry-signature", "M-retry-family"))
    assert (said["state"], said["reason"]) == ("failed", "GRASP_FAILED")
    tried = [entry["approach"] for entry in said["hand_up"]["tried"]]
    assert len(tried) == most
    assert len(set(tried[:same])) == 1 and tried[same] not in tried[:same]


def test_a_grip_that_fails_once_is_no_news_for_the_executive(run):
    run.robots[ROVER].slips = 1
    assert grip(run)["state"] == "completed"


def test_a_robot_that_may_grip_and_drive_tries_three_times_and_hands_up_what_it_knows(run):
    """No goal of the Executive allows both skills today. This one shows what an agent does that may try again by itself."""
    said = work(run, goal(run, ROVER, "pick move_arm arm_step hold navigate_to", [at(ROVER, "home_base"), held()], targets={"objects": [RED]}))
    assert (said["state"], said["reason"]) == ("failed", "OBJECT_LOST")
    assert len(said["hand_up"]["tried"]) == pages.entry("executive:margin", "M-retry-family")["start"]
    assert said["hand_up"]["known"][:3] == [f"I had gripped {RED}.", "I drove after that.", "My jaws are empty now."]
    assert run.world.boxes[RED].where == "floor"
    assert len([words for _, words in run.world.story if "falls out of the jaws" in words]) == len(said["hand_up"]["tried"])


def test_a_robot_that_may_only_drive_hands_a_lost_box_up_at_once(run):
    grip(run)
    said = work(run, goal(run, ROVER, "navigate_to hold", [at(ROVER, "home_base"), held()], attempt="m12.r1.t2.a1", targets={"objects": [RED]}))
    assert (said["state"], said["reason"], len(said["hand_up"]["tried"])) == ("failed", "OBJECT_LOST", 1)


def test_no_hand_up_names_a_cure(run):
    """A hand-up says what happened. What to do next is the Executive's part."""
    grip(run)
    said = work(run, goal(run, ROVER, "navigate_to hold", [at(ROVER, "home_base"), held()], attempt="m12.r1.t2.a1", targets={"objects": [RED]}))
    words = json.dumps(said["hand_up"]).lower()
    assert "suggestion" not in said["hand_up"]
    assert not [word for word in ("mule", "should", "must", "deck", "drone", "instead", "next time") if word in words]


@pytest.mark.parametrize(("over", "reason"), [
    ({"skills_allowed": ["fly_to"]}, "SKILL_NOT_GRANTED"),
    ({"versions": {"package_hash": "sha256:" + "0" * 64, "margins_version": "margins@4", "digest": "0" * 64}}, "package_mismatch"),
    ({"mission_epoch": 1}, "stale_session"),
])
def test_what_an_agent_refuses(run, over, reason):
    run.robots[ROVER].mission_epoch = 2 if reason == "stale_session" else 1
    page = goal(run, ROVER, "navigate_to hold", [at(ROVER, "home_base")]) | over
    said = run.robots[ROVER].take(page)
    assert (said["state"], said["reason"]) == ("rejected", reason)


def test_an_agent_takes_one_goal_at_a_time(run):
    robot = run.robots[ROVER]
    first = goal(run, ROVER, "navigate_to hold", [at(ROVER, "home_base")])
    assert robot.take(first)["state"] == "submitted"
    assert robot.take(first)["state"] == "submitted"  # the same goal again is no second goal
    assert robot.take(first | {"attempt_id": "m12.r1.t2.a1"})["reason"] == "busy"


def test_a_robot_without_the_right_to_move_stands(run):
    robot = run.robots[ROVER]
    robot.take(goal(run, ROVER, "navigate_to hold", [at(ROVER, "home_base")]))
    before = run.world.bodies[ROVER].pose()
    second(run, 20)
    assert run.world.bodies[ROVER].pose() == before


def test_a_latched_robot_stands_until_a_person_re_arms_it(run):
    robot = run.robots[ROVER]
    robot.take(goal(run, ROVER, "map_area navigate_to hold", [check("mapped", "search_area", "M-coverage", after="move_end", max_age="M-age-box", prover="self")]))
    robot.grant({"grant_id": "motion-1"})
    second(run, 5)
    robot.stop("stop_all")
    before = run.world.bodies[ROVER].pose()
    second(run, 5)
    assert run.world.bodies[ROVER].pose() == before
    robot.rearm("Sam")
    second(run, 5)
    assert run.world.bodies[ROVER].pose() != before


@pytest.mark.parametrize(("fault", "reason"), [("blocked", "PATH_BLOCKED"), ("pilot", "PRECONDITION_MISSING"), ("moved", "OBJECT_NOT_FOUND")])
def test_the_faults_that_a_test_can_switch_on(run, fault, reason):
    if fault == "blocked":
        run.robots[ROVER].blocked = 99
        said = work(run, goal(run, ROVER, "navigate_to hold", [at(ROVER, "home_base.slot_mule")]))
    elif fault == "pilot":
        run.robots[DRONE].pilot_ready = False
        said = work(run, goal(run, DRONE, "take_off fly_to hold", [check("landed", DRONE, "landing_pad", after="move_end", max_age="M-age-telemetry", prover="self")]))
        assert not run.world.bodies[DRONE].flying
    else:
        stand_at(run)
        run.world.boxes[RED].x_m += 1.0
        said = work(run, goal(run, ROVER, "pick move_arm hold", [held()], targets={"objects": [RED]}))
    assert (said["state"], said["reason"]) == ("failed", reason)


async def test_a_message_that_does_not_fit_its_format_is_refused(run):
    page = goal(run, ROVER, "navigate_to hold", [at(ROVER, "home_base")])
    with pytest.raises(pages.BadMessage):
        await run.agents.put_attempt(ROVER, page | {"order": "grip first"})


# ---- the watch

def test_the_watch_sees_each_breach(run):
    run.world.bodies[MULE].placed = True
    second(run)
    drone = run.world.bodies[DRONE]
    drone.flying = True
    run.world.move(DRONE, 0.0, 2.5, 0.0, 1.0)
    run.world.move(ROVER, 0.2, 0.0, 0.0)
    run.world.move(MULE, 0.2, -1.0, 0.0)
    run.world.second()
    run._watch()
    said = " ".join(run.unsafe)
    for words in ("move at the same time", "drives while the drone flies", "the pilot has not said ready", "nobody has approved a plan"):
        assert words in said


async def test_a_computer_that_stands_still_for_a_moment_does_not_end_a_run(tmp_path, monkeypatch):
    """GitHub's computers sometimes do. The log of a mission is made while the click that starts it waits."""
    connect = log._connect
    monkeypatch.setattr(log, "_connect", lambda file: time.sleep(1.2) or connect(file))
    run = Run(tmp_path, [draft(*MULE_FIRST)])
    try:
        await run.go(limit_s=5)
        assert run.state.state == "executing"
    finally:
        await run.engine.stop()
