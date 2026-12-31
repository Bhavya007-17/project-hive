"""Every check of the table against the same questions: does it prove, fail, stay open, and does it take old looks?

`SCENES` puts one check into a world where a sensor said yes, or no, so many seconds ago. The tests turn one thing at a time.
"""

import copy
import json
from dataclasses import replace

import pytest
from hive_common import pages

from hive_exec import predicates
from hive_exec.predicates import Job
from hive_exec.testing import build
from hive_exec.types import AttemptRec, GrantRec, MissionView, RobotNow

LINES = {line["n"]: line for line in map(json.loads, (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines())}
ATTEMPT = "m12.r3.t8.a1"
JOB = Job(ATTEMPT, "rover-01")


def check_(pred, *args, after="move_end", max_age="M-age-relation", prover="executive", **more):
    return {"pred": pred, "args": list(args), "fresh": {"after": after, "max_age": max_age}, "prover": prover, **more}


def new_ctx(kind="task", robot_id="rover-01", **goal):
    ctx = build.make_ctx(MissionView(mission_id="m12", state="executing"))
    for name in ("rover-01", "mule-01", "drone-01"):
        ctx.fleet.robots[name] = RobotNow(name, package=build.package(name))
    ctx.state.attempts[ATTEMPT] = AttemptRec(ATTEMPT, "t8", robot_id, 3, kind, build.goal(attempt_id=ATTEMPT, robot_id=robot_id, **goal),
                                             ctx.clock.now() - 30, state="completed", state_at=ctx.clock.now() - 5)
    return ctx


def place(x=1.0, y=2.0, yaw=0.0, z=0.0, sigma=0.03, sigma_yaw=0.02):
    return {"map_session": "m12.s1", "x_m": x, "y_m": y, "z_m": z, "yaw_rad": yaw, "sigma_x_m": sigma, "sigma_y_m": sigma,
            "sigma_yaw_rad": sigma_yaw}


def hear(ctx, number, kind, observer, stream, age, **more):
    """Shared perception has published this observation."""
    ctx.mem.observations[f"o{number}"] = {
        "observation_id": f"o{number}", "kind": kind, "observer": observer, "stream": stream, "captured_at": ctx.clock.now() - age,
        "evidence": {}} | more


def stand(ctx, robot_id, pose, age, state="good", number=1):
    """Shared perception knows the place of a robot."""
    stream = {"rover-01": "lidar", "mule-01": "scan", "drone-01": "depth"}[robot_id]
    hear(ctx, number, "pose", robot_id, stream, age, subject=robot_id, pose=pose)
    ctx.fleet.robots[robot_id].pose = {"robot_id": robot_id, "pose": pose, "state": state, "captured_at": ctx.clock.now() - age,
                                       "observation_id": f"o{number}"}


def belief(ctx, age, prop="", value="", relation="", observer="drone-01", number=5, state="observed", confidence=0.95):
    return {"subject": "box_17", "property": prop, "relation": relation, "value": value, "state": state, "confidence": confidence,
            "captured_at": ctx.clock.now() - age, "age_s": age, "seen_by": [observer], "observation_ids": [f"o{number}"], "derived_by": ""}


def know(ctx, *beliefs):
    """What the store holds about box_17. Like the real one, it returns only the relations that a question names."""
    ctx.world.objects = [{"name": "box_17", "pose": place(sigma=0.02), "lidar_points": 50, "beliefs": list(beliefs)}]

    def answer(request):
        return {"objects": [thing | {"beliefs": [b for b in thing["beliefs"] if request["relation"] in ("", b["relation"])
                                                 and request["other"] in ("", b["value"])]} for thing in ctx.world.objects]}

    ctx.world.answers["query"] = answer


# ---- one scene for each check: (ctx, age of the look, does it hold) -> check

def pose_known(ctx, age, holds):
    stand(ctx, "rover-01", place(sigma=0.03 if holds else 0.2), age)
    return check_("pose_known", "rover-01", "M-sigma-pose", "M-sigma-yaw", max_age="M-age-telemetry")


def second_witness(ctx, age, holds):
    stand(ctx, "mule-01", place(1.0, 2.0), age)
    hear(ctx, 2, "pose", "rover-01", "lidar", age, subject="mule-01", pose=place(1.0 if holds else 1.5, 2.1))
    return check_("pose_known", "mule-01", "M-mule-place", "M-mule-place-yaw")


def at_place(ctx, age, holds):
    stand(ctx, "rover-01", place(1.0 if holds else 1.4), age)
    ctx.state.attempts[ATTEMPT].goal["pose_goal"] = {"pose": place(1.1)}
    return check_("at", "rover-01", "{pose}", "M-at-tol", max_age="M-age-telemetry")


def at_slot(ctx, age, holds):
    stand(ctx, "mule-01", place(0.1, -1.0, yaw=3.1 if holds else 1.5), age)
    corners = [{"x": x, "y": y, "z": 0.0} for x, y in ((-0.4, -1.3), (0.4, -1.3), (0.4, -0.7), (-0.4, -0.7))]
    ctx.mem.zones = [{"name": "home_base.slot_mule", "corners": corners}]
    return check_("at", "mule-01", "home_base.slot_mule", "M-at-tol", max_age="M-age-telemetry")


def drone_at(ctx, age, holds):
    stand(ctx, "drone-01", place(z=1.8 if holds else 1.4), age)
    ctx.state.attempts[ATTEMPT].goal["pose_goal"] = {"pose": place(z=1.7)}
    return check_("at", "drone-01", "{pose}", "M-at-tol", max_age="M-age-telemetry")


def refound(ctx, age, holds):
    hear(ctx, 5, "detection", "rover-01", "lidar", age, subject="box_17")
    if not holds:
        hear(ctx, 6, "absence", "rover-01", "lidar", age - 0.1, subject="box_17")
    know(ctx, belief(ctx, age, "pose", observer="rover-01"))
    return check_("refound", "box_17", "rover-01")


def on_deck(ctx, age, holds):
    hear(ctx, 5, "relation", "drone-01", "depth", age, subject="box_17")
    know(ctx, belief(ctx, age, relation="on", value="mule-01/deck" if holds else "floor"))
    return check_("on", "box_17", "mule-01/deck")


def in_zone(ctx, age, holds):
    hear(ctx, 5, "relation", "drone-01", "color", age, subject="box_17")
    know(ctx, belief(ctx, age, relation="in", value="home_base" if holds else "landing_pad"))
    ctx.mem.zones = [{"name": name, "corners": [{"x": x + dx, "y": dy, "z": 0.0} for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1))]}
                     for name, x in (("home_base", 0), ("landing_pad", 3))]
    return check_("in_zone", "box_17", "home_base")


def color(ctx, age, holds):
    hear(ctx, 5, "attribute", "drone-01", "color", age, subject="box_17", evidence={"picture_id": "p5", "pixel_box": [600, 300, 40, 38]})
    know(ctx, belief(ctx, age, "color", "red" if holds else "gray"))
    return check_("color", "box_17", "red")


def empty_deck(ctx, age, holds):
    if holds:
        hear(ctx, 5, "absence", "rover-01", "wrist_camera", age, subject="mule-01/deck")
    else:
        hear(ctx, 5, "relation", "rover-01", "wrist_camera", age, subject="box_12", relation="on", other="mule-01/deck")
    return check_("empty", "mule-01/deck")


def looked_at(ctx, age, inside):
    """Coverage as shared perception counts it: only looks after `seen_after` count, and one thing may stand in the area."""
    taken = ctx.clock.now() - age

    def answer(request):
        seen = request["seen_after"] <= taken
        return {"seen_share": float(seen), "inside": inside if seen else [], "is_clear": seen and not inside, "oldest_look_at": taken}

    ctx.world.answers["coverage"] = answer


def last_spot(ctx, age, holds):
    hear(ctx, 3, "detection", "rover-01", "lidar", 3000, subject="box_17", pose=place(2.4, -0.6), size={"length_m": 0.13, "width_m": 0.12})
    looked_at(ctx, age, [] if holds else ["box_17"])
    return check_("empty", "box_17.last_spot", after="grasp_end")


def clear(ctx, age, holds):
    looked_at(ctx, age, [] if holds else ["box_12"])
    return check_("clear", "landing_pad", "drone-01")


def facing(ctx, age, holds):
    stand(ctx, "rover-01", place(), age)
    ctx.world.answers["can_see"] = [{"answer": {"store_version": 7}, "expected": [40 if holds else 8], "unit": "points"}]
    return check_("facing", "rover-01", "lidar", "box_17", "M-pts-min", max_age="M-age-telemetry")


def still(ctx, age, holds):
    robot = ctx.fleet.robots["rover-01"]
    robot.gateway = build.gateway("rover-01", sent_at=ctx.clock.now() - age, measured={"v_mps": 0.0 if holds else 0.2, "w_radps": 0.0})
    robot.heartbeat, robot.still_mono = build.heartbeat("rover-01", holding_still=True), ctx.clock.mono() - 5 if holds else None
    return check_("still", "rover-01", max_age="M-age-telemetry")


SCENES = {f.__name__: f for f in (pose_known, second_witness, at_place, at_slot, drone_at, refound, on_deck, in_zone, color, empty_deck,
                                  last_spot, clear, facing, still)}
every_scene = pytest.mark.parametrize("scene", list(SCENES))


async def run(ctx, check, anchor_age=20.0, job=JOB):
    """One entry, checked as a part of a proof page."""
    entry = await predicates.TABLE[check["pred"]](ctx.check(), check, ctx.clock.now() - anchor_age, job)
    pages.check(build.proof(verdict=entry["verdict"], checks=[entry]), "hive.proof/v1")
    return entry


# ---- the common rules, for every scene

@every_scene
@pytest.mark.parametrize(("holds", "negate", "verdict"), [
    (True, False, "proved"), (False, False, "failed"), (True, True, "failed"), (False, True, "proved")])
async def test_a_fresh_look_proves_or_fails_and_negate_swaps_the_two(scene, holds, negate, verdict):
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, holds) | ({"negate": True} if negate else {})
    # Together the question names no surface, so a box on another thing is seen as well.
    together = replace(JOB, checks=(check, check_("color", check["args"][0], "red")), answers={})
    entry = await run(ctx, check, job=together)
    assert entry["verdict"] == verdict, entry
    assert entry["evidence"]
    assert ("words" in entry) == (verdict == "failed")


async def test_answers_are_shared_inside_one_proof_only():
    ctx = new_ctx()
    first, second = on_deck(ctx, 2, True), check_("color", "box_17", "red")
    together = replace(JOB, checks=(first, second), answers={})
    await run(ctx, first, job=together)
    await run(ctx, second, job=together)
    assert len(ctx.world.calls) == 1
    know(ctx)
    assert (await predicates.related(ctx.check(), first, 0.0))["verdict"] == "unproven"
    assert (await run(ctx, first, job=replace(together, answers={})))["verdict"] == "unproven"


@pytest.mark.parametrize("scene", ["on_deck", "in_zone"])
async def test_a_question_about_one_place_leaves_the_check_open_when_the_box_is_elsewhere(scene):
    ctx = new_ctx()
    assert (await run(ctx, SCENES[scene](ctx, 2, False)))["verdict"] == "unproven"


@every_scene
async def test_a_look_from_before_the_event_proves_nothing(scene):
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    assert (await run(ctx, check, anchor_age=3.0))["verdict"] == "proved"  # M-delay-stream is 1 s
    assert (await run(ctx, check, anchor_age=2.9))["verdict"] == "unproven"


@every_scene
async def test_a_look_that_is_too_old_proves_nothing(scene):
    ctx = new_ctx()
    limit = ctx.margins.number(SCENES[scene](ctx, 1, True)["fresh"]["max_age"])
    for age, verdict in ((limit, "proved"), (limit + 0.1, "unproven")):
        ctx = new_ctx()
        assert (await run(ctx, SCENES[scene](ctx, age, True), anchor_age=2000))["verdict"] == verdict


@every_scene
async def test_a_look_from_before_the_resume_proves_nothing(scene):
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    ctx.state.resumed_at = ctx.clock.now() - 1
    assert (await run(ctx, check))["verdict"] == "unproven"


@every_scene
async def test_a_completed_goal_and_an_expected_result_prove_nothing(scene):
    """The world of this test is empty: only the Executive's own notes say that the work is done."""
    ctx = new_ctx()
    check = SCENES[scene](new_ctx(), 2, True)
    ctx.state.target = "box_17"
    ctx.state.attempts[ATTEMPT].goal["success"] = [check]
    ctx.state.attempts[ATTEMPT].agent_proof = build.proof(ATTEMPT)
    ctx.mem.claims["t8"] = {"plan_id": "m12-pl1", "robot_id": "rover-01", "poses": [place()]}
    entry = await run(ctx, check)
    assert entry["verdict"] == "unproven"
    assert entry["words"]


@pytest.mark.parametrize(("pred", "args"), [
    ("docked", ["mule-01/deck", "rover-01", "M-deck-gap"]), ("held_by", ["box_17", "rover-01/gripper"]),
    ("located", ["box_17", "M-sigma-object"]), ("class", ["box_17", "box"]), ("airborne", ["drone-01"]),
    ("landed", ["drone-01", "landing_pad"])])
async def test_what_only_the_agent_can_prove_stays_open_here(pred, args):
    ctx = new_ctx()
    assert (await run(ctx, check_(pred, *args)))["verdict"] == "unproven"
    assert ctx.world.calls == []


def test_the_table_has_every_check_of_the_list():
    assert set(predicates.TABLE) == set(pages.values("executive:check"))


async def test_a_before_check_takes_the_newest_value_from_just_before_the_goal():
    ctx = new_ctx()
    check = pose_known(ctx, 2, True) | {"fresh": {"after": "goal_sent", "max_age": "M-age-telemetry"}}
    assert (await run(ctx, check, anchor_age=0))["verdict"] == "unproven"
    ctx.state.attempts[ATTEMPT].goal["pre"] = [check]
    assert (await run(ctx, check, anchor_age=0))["verdict"] == "proved"


# ---- filters on facts

@pytest.mark.parametrize("state", ["contested", "stale", "predicted", "unknown"])
@pytest.mark.parametrize("scene", ["on_deck", "in_zone", "color"])
async def test_only_an_observed_fact_counts(scene, state):
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    ctx.world.objects[0]["beliefs"][0]["state"] = state
    assert (await run(ctx, check))["verdict"] == "unproven"


def grant_after(ctx, age, robot_id="rover-01", **goal):
    later = build.goal(attempt_id="m12.r3.t9.a1", robot_id=robot_id, **goal)
    ctx.state.attempts["m12.r3.t9.a1"] = AttemptRec("m12.r3.t9.a1", "t9", robot_id, 3, "task", later, 0.0)
    ctx.state.grants["motion-9"] = GrantRec("motion-9", "motion", robot_id, "m12.r3.t9.a1", ctx.clock.now() - age)


@pytest.mark.parametrize("scene", ["refound", "on_deck", "in_zone", "color"])
@pytest.mark.parametrize(("age", "objects", "skills", "verdict"), [
    (3, ["box_17"], ["pick"], "unproven"), (3, ["box_17"], ["place"], "unproven"),
    (9, ["box_17"], ["pick"], "proved"),  # the look is newer than the pick
    (3, ["box_12"], ["pick"], "proved"), (3, ["box_17"], ["navigate_to"], "proved")])
async def test_a_later_pick_or_place_of_the_same_object_makes_the_look_void(scene, age, objects, skills, verdict):
    ctx = new_ctx()
    check = SCENES[scene](ctx, 6, True)
    grant_after(ctx, age, targets={"objects": objects}, skills_allowed=skills, pre=[], hold=[])
    assert (await run(ctx, check))["verdict"] == verdict


async def test_a_later_carry_of_the_object_makes_the_look_void():
    ctx = new_ctx()
    check = on_deck(ctx, 6, True)
    carried = check_("on", "box_17", "mule-01/deck", after="release_end")
    grant_after(ctx, 3, "mule-01", targets={"objects": ["box_17"]}, skills_allowed=["navigate_to"], pre=[carried], hold=[])
    entry = await run(ctx, check)
    assert (entry["verdict"], entry["words"]) == ("unproven", "mule-01 was sent to move box_17 after that look.")


@pytest.mark.parametrize("stream", ["depth", "position", "a_stream_without_a_card"])
async def test_a_color_from_a_stream_that_sees_no_color_proves_nothing(stream):
    ctx = new_ctx()
    check = color(ctx, 2, True)
    ctx.mem.observations["o5"]["stream"] = stream
    entry = await run(ctx, check)
    assert (entry["verdict"], entry["words"]) == ("unproven", f"The sensor {stream} of drone-01 cannot prove color.")


async def test_a_color_that_the_rover_claims_proves_nothing():
    ctx = new_ctx()
    know(ctx, belief(ctx, 2, "color", "red", observer="rover-01"))  # its observation was not heard
    assert (await run(ctx, check_("color", "box_17", "red")))["verdict"] == "unproven"


@pytest.mark.parametrize("scene", ["on_deck", "in_zone", "color"])
async def test_a_fact_that_no_robot_stands_behind_proves_nothing(scene):
    """The look was not heard and the fact names nobody who saw it: there is no sensor to cite."""
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    ctx.mem.observations.clear()
    ctx.world.objects[0]["beliefs"][0]["seen_by"] = []
    entry = await run(ctx, check)
    assert (entry["verdict"], entry["evidence"]) == ("unproven", [])


async def test_a_stream_with_receive_time_only_proves_nothing_after_an_event():
    ctx = new_ctx()
    stand(ctx, "drone-01", place(), 2)
    ctx.mem.observations["o1"]["stream"] = "position"
    check = check_("pose_known", "drone-01", "M-sigma-pose", "M-sigma-yaw", max_age="M-age-telemetry")
    entry = await run(ctx, check)
    assert entry["verdict"] == "unproven"
    assert "only the time it arrived" in entry["words"]


async def test_prover_observer_needs_another_robot_than_the_one_that_worked():
    for robot_id, verdict in (("drone-01", "unproven"), ("mule-01", "proved")):
        ctx = new_ctx(robot_id=robot_id)
        assert (await run(ctx, on_deck(ctx, 2, True) | {"prover": "observer"}))["verdict"] == verdict


async def test_a_time_in_the_future_proves_nothing():
    ctx = new_ctx()
    assert (await run(ctx, on_deck(ctx, -2, True)))["verdict"] == "proved"  # two clocks may differ by 2 s
    assert (await run(ctx, on_deck(ctx, -2.1, True)))["verdict"] == "unproven"


# ---- single checks

@pytest.mark.parametrize("state", ["lost", "weak"])
async def test_a_place_that_is_not_good_fails_and_nobody_is_at_a_place_then(state):
    ctx = new_ctx()
    check = at_place(ctx, 2, True)
    ctx.fleet.robots["rover-01"].pose["state"] = state
    assert (await run(ctx, check))["verdict"] == "unproven"
    known = check_("pose_known", "rover-01", "M-sigma-pose", "M-sigma-yaw", max_age="M-age-telemetry")
    assert (await run(ctx, known))["verdict"] == "failed"


@pytest.mark.parametrize("missing", ["sigma_x_m", "sigma_y_m", "sigma_yaw_rad"])
async def test_a_place_without_its_error_is_not_known_well_enough(missing):
    ctx = new_ctx()
    check = pose_known(ctx, 2, True)
    del ctx.fleet.robots["rover-01"].pose["pose"][missing]
    entry = await run(ctx, check)
    assert entry["verdict"] == "unproven"
    assert entry["words"] == "Shared perception does not say how well it knows where rover-01 is."


@pytest.mark.parametrize(("scene", "robot_id", "missing"), [
    ("at_slot", "mule-01", "yaw_rad"), ("at_place", "rover-01", "yaw_rad"), ("drone_at", "drone-01", "z_m"),
    ("second_witness", "mule-01", "yaw_rad")])
async def test_a_place_without_its_heading_or_height_leaves_the_check_open(scene, robot_id, missing):
    """hive.pose/v1 may leave both out. That is no reason to stop the mission with an error."""
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    del ctx.fleet.robots[robot_id].pose["pose"][missing]
    entry = await run(ctx, check)
    assert entry["verdict"] == "unproven"
    assert robot_id in entry["words"]


@pytest.mark.parametrize("scene", ["at_slot", "at_place"])
async def test_a_ground_robot_is_at_its_place_without_a_height(scene):
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    robot_id = check["args"][0]
    del ctx.fleet.robots[robot_id].pose["pose"]["z_m"]
    ctx.state.attempts[ATTEMPT].goal.get("pose_goal", {"pose": {}})["pose"].pop("z_m", None)
    assert (await run(ctx, check))["verdict"] == "proved"


@pytest.mark.parametrize("scene", ["at_place", "second_witness"])
async def test_a_place_without_a_map_name_lies_on_the_map_of_the_mission(scene):
    """PoseInHive.msg: an empty map_session means the map of the open mission."""
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    ctx.mem.map_session = "m12.s1"
    robot = ctx.fleet.robots[check["args"][0]]
    robot.pose = robot.pose | {"pose": robot.pose["pose"] | {"map_session": ""}}
    assert (await run(ctx, check))["verdict"] == "proved"
    ctx.mem.map_session = "m12.s2"
    assert (await run(ctx, check))["verdict"] == "unproven"


@pytest.mark.parametrize("state", ["lost", "degraded"])
async def test_a_robot_whose_place_is_not_good_faces_nothing_for_sure(state):
    ctx = new_ctx()
    check = facing(ctx, 2, True)
    ctx.fleet.robots["rover-01"].pose["state"] = state
    assert (await run(ctx, check))["verdict"] == "unproven"


async def test_a_pose_without_an_observation_is_asked_from_the_store():
    ctx = new_ctx()
    check = pose_known(ctx, 2, True)
    ctx.fleet.robots["rover-01"].pose = stored = ctx.fleet.robots["rover-01"].pose | {"observation_id": ""}
    ctx.world.answers["query"] = [{"robots": [stored | {"observation_id": "o1"}]}]
    assert (await run(ctx, check))["verdict"] == "proved"
    assert [request["question"] for _, _, request in ctx.world.calls] == ["get_robot_pose"]


async def test_the_mule_needs_a_second_witness():
    ctx = new_ctx()
    check = second_witness(ctx, 2, True)
    del ctx.mem.observations["o2"]
    entry = await run(ctx, check)
    assert (entry["verdict"], entry["words"]) == ("unproven", "No other robot has seen where mule-01 stands.")


@pytest.mark.parametrize(("speed", "turn", "rested", "holding", "verdict"), [
    (0.005, 0.017, 1.0, True, "proved"), (0.0051, 0.0, 5, True, "failed"), (0.0, 0.018, 5, True, "failed"), (-0.2, 0.0, 5, True, "failed"),
    (0.0, 0.0, 0.9, True, "unproven"),  # a feed inside the last M-still-time was above M-still
    (0.0, 0.0, None, True, "unproven"), (0.0, 0.0, 5, False, "unproven")])
async def test_still(speed, turn, rested, holding, verdict):
    ctx = new_ctx()
    check = still(ctx, 0.2, True)
    robot = ctx.fleet.robots["rover-01"]
    robot.gateway["measured"] = {"v_mps": speed, "w_radps": turn}
    robot.still_mono = None if rested is None else ctx.clock.mono() - rested
    robot.heartbeat["holding_still"] = holding
    assert (await run(ctx, check))["verdict"] == verdict
    assert predicates.still(robot, ctx.margins, ctx.clock.mono()) == (verdict == "proved")


async def test_two_boxes_inside_the_gate_are_not_one_box_found_again():
    ctx = new_ctx()
    check = refound(ctx, 2, True)
    objects = ctx.world.objects
    objects.append(copy.deepcopy(objects[0]) | {"name": "box_14", "pose": place(1.08, sigma=0.02)})  # 0.08 m apart: chi-square 8
    hear(ctx, 6, "detection", "rover-01", "lidar", 2, subject="box_14")
    objects[1]["beliefs"][0] |= {"subject": "box_14", "observation_ids": ["o6"]}
    entry = await run(ctx, check)
    assert entry["verdict"] == "unproven"
    assert "box_14" in entry["words"]
    objects[1]["pose"] = place(1.09, sigma=0.02)  # chi-square 10, and M-gate-refind is 9.21
    assert (await run(ctx, check))["verdict"] == "proved"
    del objects[1]["pose"]["sigma_x_m"]  # nobody says how exact that place is, so it may be the same box
    assert (await run(ctx, check))["verdict"] == "unproven"


@pytest.mark.parametrize(("points", "verdict"), [(29, "unproven"), (30, "proved")])
async def test_a_box_found_with_few_points_is_not_sure(points, verdict):
    ctx = new_ctx()
    check = refound(ctx, 2, True)
    ctx.world.objects[0]["lidar_points"] = points
    assert (await run(ctx, check))["verdict"] == verdict


@pytest.mark.parametrize(("width", "confidence", "verdict"), [(12, 0.9, "proved"), (11, 0.9, "unproven"), (12, 0.89, "unproven")])
async def test_a_color_needs_enough_pixels_and_enough_confidence(width, confidence, verdict):
    ctx = new_ctx()
    check = color(ctx, 2, True)
    ctx.mem.observations["o5"]["evidence"]["pixel_box"][2] = width
    ctx.world.objects[0]["beliefs"][0]["confidence"] = confidence
    assert (await run(ctx, check))["verdict"] == verdict


async def test_an_empty_deck_after_the_place_names_both_looks():
    ctx = new_ctx()
    hear(ctx, 761, "absence", "drone-01", "color", 2, subject="mule-01/deck", evidence={"picture_id": "p9"})
    hear(ctx, 762, "absence", "drone-01", "depth", 2, subject="mule-01/deck")
    entry = await run(ctx, check_("on", "box_17", "mule-01/deck"))
    assert entry["verdict"] == "unproven"
    assert [p["observation_id"] for p in entry["evidence"]] == ["o761", "o762"]
    assert entry["words"] == "mule-01/deck is empty in the newest look of drone-01 (color and depth)."


async def test_a_zone_that_touches_another_zone_does_not_rule_it_out():
    ctx = new_ctx()
    check = in_zone(ctx, 2, False)
    for corner in ctx.mem.zones[1]["corners"]:
        corner["x"] -= 2.5
    together = replace(JOB, checks=(check, check_("color", "box_17", "red")), answers={})
    assert (await run(ctx, check, job=together))["verdict"] == "unproven"


async def test_clear_asks_for_the_pad_with_its_margin_and_leaves_out_the_drone():
    ctx = new_ctx()
    await run(ctx, clear(ctx, 2, True))
    (_, service, request), = ctx.world.calls
    assert (service, request["zone"], request["grow_m"], request["except_names"]) == ("coverage", "landing_pad", 0.1, ["drone-01"])
    assert request["seen_after"] == ctx.clock.now() - 20 + 1


@pytest.mark.parametrize(("share", "verdict"), [(0.95, "proved"), (0.949, "unproven")])
async def test_a_place_counts_as_empty_only_when_nearly_all_of_it_was_seen(share, verdict):
    ctx = new_ctx()
    ctx.world.answers["coverage"] = [{"seen_share": share, "is_clear": True, "oldest_look_at": ctx.clock.now() - 2}]
    assert (await run(ctx, check_("clear", "landing_pad")))["verdict"] == verdict


@pytest.mark.parametrize(("share", "code", "verdict"), [
    (0.95, "ok", "proved"), (0.94, "ok", "failed"), (1.0, "unknown_name", "unproven")])
async def test_mapped(share, code, verdict):
    ctx = new_ctx()
    ctx.world.answers["coverage"] = [{"seen_share": share, "answer": {"code": code, "store_version": 4}}]
    check = check_("mapped", "search_area", "M-coverage", max_age="M-age-box")
    entry = await run(ctx, check)
    assert entry["verdict"] == verdict
    if code == "ok":
        assert entry["evidence"][0]["world_answer"] == "coverage@4"


@pytest.mark.parametrize(("code", "file", "verdict"), [
    ("ok", "contents.json", "proved"), ("ok", "", "unproven"), ("save_failed", "", "failed"), ("map_lost", "", "unproven")])
async def test_saved(code, file, verdict):
    ctx = new_ctx()
    check = check_("saved", "mission", after="ending")
    assert (await run(ctx, check))["verdict"] == "unproven"
    ctx.mem.close_answer = {"answer": {"code": code, "sentence": "", "store_version": 9, "answered_at": ctx.clock.now()}, "contents_file": file}
    assert (await run(ctx, check))["verdict"] == verdict


@pytest.mark.parametrize(("age", "verdict"), [(600, "proved"), (601, "unproven")])
async def test_the_floor_check_rests_on_the_newest_report(age, verdict):
    ctx = new_ctx()
    report = LINES[68]["body"]["message"]
    check = check_("arena_ok", report["rules_id"], max_age="M-age-box")
    assert (await run(ctx, check))["verdict"] == "unproven"
    ctx.state.arena = report | {"made_at": ctx.clock.now() - age}
    assert (await run(ctx, check, anchor_age=700))["verdict"] == verdict


async def test_a_report_about_other_rules_is_no_check_of_the_floor():
    ctx = new_ctx()
    ctx.state.arena = LINES[68]["body"]["message"] | {"made_at": ctx.clock.now() - 1}
    entry = await run(ctx, check_("arena_ok", "arena-rules@1", max_age="M-age-box"), anchor_age=700)
    assert (entry["verdict"], entry["words"]) == ("unproven", "The floor has not been checked yet.")


# ---- the tie between red and one box

def match_ctx(line=131, kind="observe", objects=(), age=3.0, **over):
    """A look whose match is that of a line of the good mission: 118 is ambiguous, 131 is bound."""
    ctx = new_ctx(kind, "drone-01", targets={"objects": list(objects)})
    ctx.state.arena = LINES[68]["body"]["message"]
    given = copy.deepcopy(LINES[line]["body"]["answer"])
    given["match"] |= {"captured_at": ctx.clock.now() - age} | over
    asked = ctx.world.asked = []

    def answer(request):
        asked.append((request["action"], request["match_id"], request["object_name"]))
        if request["action"] == "confirm":
            given["match"] |= {"match_id": "o586", "method": "point_and_confirm", "result": "bound", "object": request["object_name"]}
        return given | {"looks": given["looks"] if request["action"] == "read" else []}

    ctx.world.answers["match"] = answer
    return ctx


BOUND = check_("bound", "target", after="hover_start")
LOOK = replace(JOB, robot_id="drone-01")


async def test_a_match_that_fits_is_accepted_once():
    ctx = match_ctx()
    for _ in range(2):
        entry = await run(ctx, BOUND, job=LOOK)
        assert (entry["verdict"], entry["check"]["args"]) == ("proved", ["target", "box_17"])
        assert (entry["value"], entry["limit"], entry["unit"]) == (0.04, 0.2, "m")
    assert ctx.world.asked == [("read", "", ""), ("accept", "o510", "")]


def red_seen(ctx, number, x, y, age=3.0):
    """The drone's color filter sees red at this place."""
    seen = {**LINES[126]["body"], "observation_id": f"o{number}", "captured_at": ctx.clock.now() - age}
    ctx.mem.observations[seen["observation_id"]] = seen | {"pose": seen["pose"] | {"x_m": x, "y_m": y}}


@pytest.mark.parametrize("apart, verdict", [(0.03, "proved"), (0.42, "proved"), (0.44, "failed")])
async def test_red_at_two_places_is_one_box_only_within_the_gate_for_a_known_object(apart, verdict):
    ctx = match_ctx()
    red_seen(ctx, 509, 2.41 + apart, -0.62)
    red_seen(ctx, 508, 2.41, -0.62)
    entry = await run(ctx, BOUND, job=LOOK)
    assert entry["verdict"] == verdict
    if verdict == "failed":
        assert {e["observation_id"] for e in entry["evidence"]} == {"o508", "o509"}
        assert ctx.world.asked == [("read", "", "")]  # nothing is accepted


async def test_red_that_was_seen_before_this_attempt_makes_no_second_box():
    ctx = match_ctx()
    red_seen(ctx, 400, 0.5, 0.5, age=ctx.clock.now() - ctx.state.attempts[ATTEMPT].sent_at + 1)
    red_seen(ctx, 508, 2.41, -0.62)
    assert (await run(ctx, BOUND, job=LOOK))["verdict"] == "proved"


@pytest.mark.parametrize("name, verdict", [("box_17", "proved"), ("box_14", "unproven")])
async def test_a_check_that_names_the_box_takes_only_the_match_of_that_box(name, verdict):
    ctx = match_ctx()
    red_seen(ctx, 509, 0.5, 0.5)
    red_seen(ctx, 508, 2.41, -0.62)
    entry = await run(ctx, check_("bound", name, after="hover_start"), job=LOOK)
    assert entry["verdict"] == verdict
    assert len(ctx.world.asked) == (2 if verdict == "proved" else 1)


async def test_red_that_a_camera_without_color_saw_ties_nothing():
    entry = await run(match_ctx(color_seen_by="rover-01"), BOUND, job=LOOK)
    assert entry["verdict"] == "unproven"
    assert "rover-01 cannot prove color" in entry["words"]


async def test_a_look_whose_goal_names_no_targets_reads_the_match():
    ctx = match_ctx()
    del ctx.state.attempts[ATTEMPT].goal["targets"]  # hive.goal/v1 does not require them
    assert (await run(ctx, BOUND, job=LOOK))["verdict"] == "proved"
    assert ctx.world.asked[0] == ("read", "", "")


async def test_a_match_on_a_floor_that_breaks_a_rule_is_refused():
    ctx = match_ctx(layout="waiting", smallest_gap_m=0.4)
    entry = await run(ctx, BOUND, job=LOOK)
    assert entry["verdict"] == "unproven"
    assert "spacing" in entry["words"]
    assert ctx.world.asked == [("read", "", ""), ("refuse", "o510", "")]
    assert "match_of:" + ATTEMPT not in ctx.mem.replies


async def test_a_gap_that_is_not_sure_refuses_the_match_too():
    ctx = match_ctx(layout="waiting", smallest_gap_m=0.63, sigma_gap_m=0.02)
    assert (await run(ctx, BOUND, job=LOOK))["verdict"] == "unproven"
    assert ctx.world.asked[-1][0] == "refuse"


async def test_an_ambiguous_match_after_a_search_keeps_the_hint_for_the_next_look():
    ctx = match_ctx(118, kind="task")
    entry = await run(ctx, BOUND, job=LOOK)
    assert (entry["verdict"], entry["evidence"]) == ("unproven", [])
    assert entry["words"] == "The nearest box is box_17, but the pattern of all boxes names box_14."
    assert ctx.mem.last_match["match_id"] == "o483"
    assert ctx.mem.last_looks[0]["store_version"] == 483
    assert ctx.world.asked == [("read", "", "")]


def one_box_ctx(**over):
    """The match of the example `match--bound-one-box`: the picture shows the red box and nothing else."""
    ctx = match_ctx()
    given = build.example("perception", "match--bound-one-box") | {"captured_at": ctx.clock.now() - 3} | over
    given = {key: value for key, value in given.items() if value is not None}
    ctx.world.answers["match"] = lambda request: ctx.world.asked.append((request["action"], request["match_id"], request["object_name"])) or {"match": given}
    return ctx


async def test_a_red_spot_on_the_map_binds_a_box_that_stands_alone_in_the_picture():
    ctx = one_box_ctx()
    entry = await run(ctx, BOUND, job=LOOK)
    assert (entry["verdict"], entry["check"]["args"], entry["value"]) == ("proved", ["target", "box_17"], 0.07)
    assert ctx.world.asked == [("read", "", ""), ("accept", "o8851", "")]


async def test_a_red_spot_on_a_floor_whose_gaps_nobody_knows_binds_nothing():
    ctx = one_box_ctx()
    ctx.state.arena = None
    entry = await run(ctx, BOUND, job=LOOK)
    assert entry["verdict"] == "unproven"
    assert ctx.world.asked == [("read", "", ""), ("refuse", "o8851", "")]


async def test_a_pattern_that_names_another_box_stops_a_bound_match():
    ctx = one_box_ctx(pattern={"object": "box_14", "shared_boxes": 4, "left_over_m": 0.02, "passed": True})
    entry = await run(ctx, BOUND, job=LOOK)
    assert (entry["verdict"], entry["words"]) == ("unproven", "The nearest box is box_17, but the pattern of all boxes names box_14.")
    assert ctx.world.asked == [("read", "", "")]  # nothing is accepted


@pytest.mark.parametrize(("nearest", "words"), [
    ({"object": "box_17", "distance_m": 0.1, "second_distance_m": 0.2, "passed": False}, "Two boxes fit the red patch."),
    (None, "The red patch has no place on the map yet.")])
async def test_an_open_match_without_a_pattern_says_what_is_missing(nearest, words):
    ctx = one_box_ctx(result="ambiguous", layout="waiting", nearest=nearest)
    assert (await run(ctx, BOUND, job=LOOK))["words"] == words


async def test_an_ambiguous_match_after_a_look_names_the_red_patch():
    entry = await run(match_ctx(118), BOUND, job=LOOK)
    assert (entry["verdict"], entry["evidence"][0]["observation_id"]) == ("unproven", "o481")


async def test_a_match_that_an_earlier_look_has_read_is_no_new_match():
    ctx = match_ctx(118)
    ctx.mem.replies["match:o483"] = "m12.r3.t3.a1"
    entry = await run(ctx, BOUND, job=LOOK)
    assert (entry["verdict"], entry["words"]) == ("unproven", "There is no new match since the one of t3.")


@pytest.mark.parametrize("anchor_age", [4.0, 3.9])
async def test_a_match_from_before_the_hover_is_not_accepted(anchor_age):
    ctx = match_ctx()
    entry = await run(ctx, BOUND, anchor_age=anchor_age, job=LOOK)
    assert entry["verdict"] == ("proved" if anchor_age == 4.0 else "unproven")
    assert len(ctx.world.asked) == (2 if anchor_age == 4.0 else 1)


async def test_the_look_at_the_box_that_the_rover_points_at_confirms_the_open_match():
    ctx = match_ctx(118, objects=["box_17"], nearest={"object": "box_17"}, layout="passed")
    ctx.mem.last_match = copy.deepcopy(LINES[118]["body"]["answer"]["match"])
    entry = await run(ctx, BOUND, job=LOOK)
    assert ctx.world.asked == [("confirm", "o483", "box_17")]
    assert (entry["verdict"], entry["check"]["args"]) == ("proved", ["target", "box_17"])
    assert "value" not in entry


async def test_a_confirm_without_an_open_match_asks_for_none():
    ctx = match_ctx(131, objects=["box_17"])
    ctx.mem.last_match = LINES[131]["body"]["answer"]["match"]  # bound, so nothing is open
    assert (await run(ctx, BOUND, job=LOOK))["verdict"] == "unproven"
    assert ctx.world.asked == []


async def test_an_accept_that_the_world_does_not_take_binds_nothing():
    ctx = match_ctx()
    read = ctx.world.answers["match"]
    ctx.world.answers["match"] = lambda request: read(request) if request["action"] == "read" else {"answer": {"code": "too_late"}}
    assert (await run(ctx, BOUND, job=LOOK))["verdict"] == "unproven"
    assert "match_of:" + ATTEMPT not in ctx.mem.replies


# ---- numbers that are no numbers, wrong units and wrong clocks

NAN, INF = float("nan"), float("inf")


def _unsure_color(ctx, number):
    know(ctx, belief(ctx, 2, "color", "red", confidence=number))


def _odd_share(ctx, number):
    ctx.world.answers["coverage"] = [{"seen_share": number, "is_clear": True, "oldest_look_at": ctx.clock.now() - 2}]


def _odd_speed(ctx, number):
    ctx.fleet.robots["rover-01"].gateway["measured"]["w_radps"] = number


@pytest.mark.parametrize("number", [NAN, INF])
@pytest.mark.parametrize(("scene", "spoil"), [("color", _unsure_color), ("clear", _odd_share), ("last_spot", _odd_share), ("still", _odd_speed)])
async def test_a_number_that_is_no_number_proves_nothing(scene, spoil, number):
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    spoil(ctx, number)
    entry = await run(ctx, check)
    assert entry["verdict"] == "unproven", entry
    json.dumps(entry, allow_nan=False)  # the proof goes into the log, and NaN is no JSON


@pytest.mark.parametrize("number", [NAN, INF])
async def test_a_map_share_that_is_no_number_is_unproven_and_not_failed(number):
    ctx = new_ctx()
    ctx.world.answers["coverage"] = [{"seen_share": number, "answer": {"code": "ok", "store_version": 4}}]
    entry = await run(ctx, check_("mapped", "search_area", "M-coverage", max_age="M-age-box"))
    assert entry["verdict"] == "unproven", entry
    json.dumps(entry, allow_nan=False)


@pytest.mark.parametrize("field", ["v_mps", "w_radps"])
async def test_a_speed_that_is_no_number_is_unproven_and_not_failed(field):
    ctx = new_ctx()
    check = still(ctx, 2, True)
    ctx.fleet.robots["rover-01"].gateway["measured"][field] = NAN
    assert (await run(ctx, check))["verdict"] == "unproven"


@pytest.mark.parametrize(("ahead", "verdict"), [(2.0, "proved"), (2.1, "unproven")])
async def test_a_second_witness_from_the_future_proves_nothing(ahead, verdict):
    ctx = new_ctx()
    check = second_witness(ctx, 2, True)
    ctx.mem.observations["o2"]["captured_at"] = ctx.clock.now() + ahead  # the older look of the two must not hide it
    assert (await run(ctx, check))["verdict"] == verdict


@pytest.mark.parametrize(("ahead", "verdict"), [(2.0, "proved"), (2.1, "unproven")])
async def test_a_place_that_was_looked_at_in_the_future_is_not_clear(ahead, verdict):
    ctx = new_ctx()
    ctx.world.answers["coverage"] = [{"seen_share": 1.0, "is_clear": True, "oldest_look_at": ctx.clock.now() + ahead}]
    assert (await run(ctx, check_("clear", "landing_pad")))["verdict"] == verdict


@pytest.mark.parametrize(("unit", "margin", "verdict"), [
    ("points", "M-pts-min", "proved"), ("pixels", "M-px-min", "proved"), ("pixels", "M-pts-min", "unproven"),
    ("points", "M-px-min", "unproven"), ("", "M-pts-min", "unproven")])
async def test_facing_counts_only_in_the_unit_of_its_margin(unit, margin, verdict):
    ctx = new_ctx()
    check = facing(ctx, 2, True) | {"args": ["rover-01", "lidar", "box_17", margin]}
    ctx.world.answers["can_see"][0]["unit"] = unit
    assert (await run(ctx, check))["verdict"] == verdict


@pytest.mark.parametrize("field", ["sigma_x_m", "sigma_y_m", "sigma_yaw_rad"])
@pytest.mark.parametrize("error", [NAN, INF, -INF, -0.01])
async def test_an_error_of_a_place_that_is_no_size_does_not_make_the_place_known(field, error):
    ctx = new_ctx()
    check = pose_known(ctx, 2, True)
    robot = ctx.fleet.robots["rover-01"]
    robot.pose = robot.pose | {"pose": robot.pose["pose"] | {field: error}}
    assert (await run(ctx, check))["verdict"] == "unproven"


@pytest.mark.parametrize("scene", ["pose_known", "second_witness"])
async def test_a_place_on_the_map_of_another_mission_is_not_known(scene):
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    ctx.mem.map_session = "m12.s1"
    assert (await run(ctx, check))["verdict"] == "proved"
    ctx.mem.map_session = "m12.s2"
    assert (await run(ctx, check))["verdict"] == "unproven"


@pytest.mark.parametrize("scene", ["on_deck", "in_zone", "color"])
@pytest.mark.parametrize("age", [5000.0, -100.0])
async def test_a_belief_is_as_old_as_the_look_it_rests_on(scene, age):
    """The store says two seconds ago, but the look itself was heard with another time: before the event, or ahead of the clock."""
    ctx = new_ctx()
    check = SCENES[scene](ctx, 2, True)
    assert (await run(ctx, check))["verdict"] == "proved"
    ctx.mem.observations["o5"]["captured_at"] = ctx.clock.now() - age
    assert (await run(ctx, check))["verdict"] == "unproven"


@pytest.mark.parametrize("looked_at", [-5000.0, NAN])
async def test_a_place_is_not_clear_on_looks_from_before_the_time_that_was_asked_for(looked_at):
    """The question names the time since which looks count. An answer that rests on an older look, or on no time, proves nothing."""
    ctx = new_ctx()
    ctx.world.answers["coverage"] = [{"seen_share": 1.0, "is_clear": True, "oldest_look_at": ctx.clock.now() - 2}]
    assert (await run(ctx, check_("clear", "landing_pad")))["verdict"] == "proved"
    ctx.world.answers["coverage"] = [{"seen_share": 1.0, "is_clear": True, "oldest_look_at": ctx.clock.now() + looked_at}]
    assert (await run(ctx, check_("clear", "landing_pad")))["verdict"] == "unproven"
