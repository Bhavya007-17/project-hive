"""Places and claims against the questions of the recorded mission, and the views that a person asks for."""

import copy
import json

import pytest
from hive_common import pages

from hive_exec import poses
from hive_exec.errors import NotFound, Refused
from hive_exec.settings import Settings
from hive_exec.testing import build
from hive_exec.types import AttemptRec, MissionView, RobotNow, TaskRec

SHAPES = pytest.importorskip("hive_exec.shapes").SHAPES
LINES = {line["n"]: line for line in map(json.loads, (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines())}
CASES = json.loads((pages.FOLDER / "mission" / "cases.json").read_text("utf-8"))
PLAN = {task["task_id"]: task for task in LINES[31]["body"]["plan"]["tasks"]}
START = 1798113600.0  # script time 0
MULE_SLOT = {"name": "home_base.slot_mule", "corners": [{"x": x, "y": y, "z": 0.0} for x, y in ((-0.4, -1.3), (0.4, -1.3), (0.4, -0.7), (-0.4, -0.7))]}


def recorded(line, part="request"):
    return copy.deepcopy(LINES[line]["body"][part])


def case_line(service_key, value):
    """The first call in the recorded cases whose request has this value."""
    return next(line["body"] for case in CASES for line in case["lines"]
                if isinstance(line.get("body"), dict) and line["body"].get("request", {}).get(service_key) == value)


def new_ctx(t=863.3, **ports):
    ctx = build.make_ctx(MissionView(mission_id="m12", state="executing", target="box_17"), **ports)
    ctx.clock.set(t)
    for robot_id in ("rover-01", "mule-01", "drone-01"):
        ctx.fleet.robots[robot_id] = RobotNow(robot_id, package=build.package(robot_id))
    ctx.state.tasks = {task_id: TaskRec(task) for task_id, task in PLAN.items()}
    return ctx


def stand(ctx, robot_id, pose):
    ctx.fleet.robots[robot_id].pose = {"robot_id": robot_id, "pose": pose, "state": "good", "captured_at": ctx.clock.now(), "observation_id": ""}


def asked(ctx, service):
    return [request for _, name, request in ctx.world.calls if name == service]


def ends_only(request):
    """A recorded way has a point between its ends; the Executive claims the straight way."""
    for plan in request["plans"]:
        plan["poses"] = plan["poses"][:1] + plan["poses"][1:][-1:]
    return request


CLAIMS = {"m12-pl1": "m12.r1.t12.a1-path", "m12-pl2": "m12.r1.t13.a1-path", "m12-pl3": "m12.r1.t13.a1-handoff_spot",
          "m12-pl4": "m12.r1.t16.a1-path", "m12-pl5": "m12.r1.t18.a1-look_spot"}


def own_ids(request):
    """The script counts its claims; the Executive names each after its attempt."""
    for plan in request["plans"]:
        plan["plan_id"], plan["replaces"] = CLAIMS[plan["plan_id"]], CLAIMS.get(plan["replaces"], "")
    return request


def two_places():
    first = recorded(188, "answer")["places"][0]
    second = copy.deepcopy(first)
    second["pose"] |= {"x_m": 2.41, "y_m": -1.1, "yaw_rad": 1.571}
    return [first, second]


# ---- picking

@pytest.mark.parametrize(("task_id", "shape", "line"), [("t12", "drive", 188), ("t13", "dock", 204), ("t18", "look_home", 289)])
async def test_every_place_is_asked_as_in_the_good_mission(task_id, shape, line):
    ctx = new_ctx()
    ctx.world.answers["propose_pose"] = [recorded(line, "answer")]
    place = await poses.pick(ctx, PLAN[task_id], SHAPES[shape])
    assert asked(ctx, "propose_pose") == [recorded(line)]
    goal = next(entry["body"] for entry in LINES.values() if entry.get("schema") == "hive.goal/v1" and entry["body"]["attempt_id"] == f"m12.r1.{task_id}.a1")
    made = poses.pose_goal(place, place["store_version"])
    assert made == goal["pose_goal"]
    pages.check(build.goal(pose_goal=made), "hive.goal/v1")
    assert ctx.mem.poses[task_id] == place


async def test_the_place_to_point_at_a_box_is_asked_as_in_the_case():
    ctx = new_ctx()
    ctx.state.target = None
    ctx.mem.last_match = {"nearest": {"object": "box_17"}}
    given = case_line("min_clearance_m", 0.3)
    ctx.world.answers["propose_pose"] = [given["answer"]]
    place = await poses.pick(ctx, PLAN["t6"], SHAPES["look_point"])
    assert asked(ctx, "propose_pose") == [given["request"]]
    assert place["store_version"] == 543


async def test_the_second_look_takes_the_place_that_came_with_the_match():
    ctx = new_ctx()
    answer = recorded(118, "answer")
    ctx.mem.last_looks = [answer["looks"][0] | {"store_version": answer["answer"]["store_version"]}]
    place = await poses.pick(ctx, PLAN["t4"], SHAPES["look_bound"])
    assert poses.pose_goal(place, place["store_version"]) == LINES[120]["body"]["pose_goal"]
    assert ctx.world.calls == []


def floor_ctx(*places, red=True):
    """The boxes of the recorded map and the red thing that the drone saw beside box_17, before red is tied to a box."""
    ctx = new_ctx()
    ctx.state.target = None
    seen = recorded(108, "answer")["objects"][0]

    def query(request):
        if request["color"] == "red":
            return {"objects": [copy.deepcopy(seen)] if red else [], "find_status": "found" if red else "not_seen"}
        return {"objects": [*recorded(66, "answer")["objects"], copy.deepcopy(seen)], "find_status": "ambiguous"}

    ctx.world.answers = {"query": query, "propose_pose": [{"answer": {"code": "ok" if found else "no_pose", "store_version": 460},
                                                           "places": found} for found in places]}
    return ctx


def targets(request):
    return [target["name"] for target in request["targets"]]


async def test_a_look_without_a_hint_asks_for_the_target_and_the_boxes_around_it():
    ctx = floor_ctx(recorded(109, "answer")["places"])
    assert await poses.pick(ctx, PLAN["t5"], SHAPES["look_bound"])
    [request] = asked(ctx, "propose_pose")
    assert (request["purpose"], request["min_expected"], request["max_count"]) == ("hover_view", 12, 1)
    assert targets(request) == ["rover-01", "box_18", "box_17", "box_14", "box_13"]


async def test_boxes_too_far_apart_for_one_picture_leave_a_look_at_the_target_alone():
    """That look cannot tie red to a box by the pattern. It is taken all the same, so that the robot on the floor can point."""
    ctx = floor_ctx([], recorded(109, "answer")["places"])
    assert await poses.pick(ctx, PLAN["t5"], SHAPES["look_bound"])
    assert [targets(request) for request in asked(ctx, "propose_pose")][1] == ["rover-01", "box_18"]


async def test_no_look_at_a_target_that_nobody_has_seen():
    ctx = floor_ctx(red=False)
    assert await poses.pick(ctx, PLAN["t5"], SHAPES["look_bound"]) is None
    assert asked(ctx, "propose_pose") == []


async def test_no_question_before_the_box_is_known():
    ctx = new_ctx()
    ctx.state.target = None
    assert await poses.pick(ctx, PLAN["t12"], SHAPES["drive"]) is None
    assert ctx.world.calls == []


async def test_a_task_that_finds_its_own_way_needs_no_place():
    ctx = new_ctx()
    assert await poses.pick(ctx, PLAN["t14"], SHAPES["pick"]) is None
    assert ctx.world.calls == []


async def test_the_world_may_have_no_place():
    ctx = new_ctx()
    ctx.world.answers["propose_pose"] = [{"answer": {"code": "no_pose"}}]
    assert await poses.pick(ctx, PLAN["t12"], SHAPES["drive"]) is None
    assert ctx.mem.poses == {}


# ---- claiming

async def pick_and_claim(ctx, task_id, shape, number=1):
    place = await poses.pick(ctx, PLAN[task_id], SHAPES[shape])
    return place, await poses.claim(ctx, f"m12.r1.{task_id}.a{number}", place, SHAPES[shape])


async def test_the_claims_of_the_good_mission_come_out_again():
    """One mission from the drive to the last look: each way, its end, and the spot beside the rover."""
    ctx = new_ctx()
    ctx.mem.zones = [MULE_SLOT]
    steps = [(863.3, "t12", "drive", "rover-01", 188, 189), (917.8, "t13", "dock", "mule-01", 204, 205),
             (1039.7, "t16", "carry", "mule-01", None, 271), (1133.3, "t18", "look_home", "drone-01", 289, 290)]
    for t, task_id, shape, robot_id, propose, claim in steps:
        ctx.clock.set(t)
        wanted = own_ids(ends_only(recorded(claim)))
        stand(ctx, robot_id, wanted["plans"][0]["poses"][0])
        ctx.world.calls.clear()
        ctx.world.answers["propose_pose"] = [recorded(propose, "answer") if propose else {}]
        _, ours = await pick_and_claim(ctx, task_id, shape)
        assert ours
        (made,) = asked(ctx, "write_plan")
        if task_id == "t16":  # the script drives in at 3.1 rad; the slot of this test lies along the map
            assert abs(made["plans"][0]["poses"][1]["yaw_rad"]) == 3.142
            made["plans"][0]["poses"][1]["yaw_rad"] = 3.1
        assert made == wanted
        if task_id == "t12":
            ctx.clock.set(915.8)
        attempt_id = f"m12.r1.{task_id}.a1"
        ctx.state.tasks[task_id].attempt_id = attempt_id
        ctx.state.attempts[attempt_id] = AttemptRec(attempt_id, task_id, robot_id, 1, "task", {}, 0.0, state="completed")
        await poses.close_claim(ctx, task_id)
        if task_id == "t12":  # the only end of a way that is in the script
            assert ends_only(asked(ctx, "write_plan")[-1]) == own_ids(ends_only(recorded(203)))
        assert ctx.mem.claims == {}


def one_way(ctx, answers):
    stand(ctx, "rover-01", recorded(189)["plans"][0]["poses"][0])
    ctx.world.answers = {"propose_pose": [recorded(188, "answer") | {"places": two_places()}], "write_plan": answers}


async def test_a_taken_spot_leads_to_the_next_place_and_then_to_the_first_again():
    ctx = new_ctx()
    taken = {"answer": {"code": "spot_taken"}, "taken_by": "m12-pl9"}
    one_way(ctx, [taken, taken, {}])
    first, ours = await pick_and_claim(ctx, "t12", "drive")
    assert (first["pose"]["x_m"], ours) == (1.92, False)
    second, ours = await pick_and_claim(ctx, "t12", "drive")
    assert (second["pose"]["x_m"], ours) == (2.41, False)
    assert ctx.mem.claims == {}
    assert await poses.pick(ctx, PLAN["t12"], SHAPES["drive"]) is None  # both are taken: wait
    again, ours = await pick_and_claim(ctx, "t12", "drive")
    assert (again["pose"]["x_m"], ours) == (1.92, True)
    assert ctx.mem.claims["t12"]["state"] == "active"


async def test_a_claim_that_is_still_open_is_replaced_by_the_next_one_of_the_robot():
    ctx = new_ctx()
    one_way(ctx, [{}])
    await pick_and_claim(ctx, "t12", "drive")
    ctx.clock.set(900)
    await pick_and_claim(ctx, "t12", "drive", number=2)
    first, second = (request["plans"][0] for request in asked(ctx, "write_plan"))
    assert (first["replaces"], second["replaces"]) == ("", first["plan_id"])
    assert second["plan_id"] != first["plan_id"]
    assert second["valid_until_mono_s"] == ctx.clock.mono() + 180
    assert ctx.mem.claims == {"t12": second}


@pytest.mark.parametrize("missing", ["z_m", "yaw_rad"])
async def test_a_robot_whose_place_names_no_height_or_heading_still_claims_its_way(missing):
    """hive.pose/v1 may leave both out. The way then starts at a pose that leaves them out too."""
    ctx = new_ctx()
    one_way(ctx, [{}])
    del ctx.fleet.robots["rover-01"].pose["pose"][missing]
    _, ours = await pick_and_claim(ctx, "t12", "drive")
    assert ours
    start, end = asked(ctx, "write_plan")[0]["plans"][0]["poses"]
    assert missing not in start and missing in end


async def test_a_place_without_a_height_is_taken_and_left_out_like_any_other():
    ctx = new_ctx()
    taken = {"answer": {"code": "spot_taken"}, "taken_by": "m12-pl9"}
    one_way(ctx, [taken, {}])
    for place in ctx.world.answers["propose_pose"][0]["places"]:
        del place["pose"]["z_m"]
    first, ours = await pick_and_claim(ctx, "t12", "drive")
    assert (first["pose"]["x_m"], ours) == (1.92, False)
    second, ours = await pick_and_claim(ctx, "t12", "drive")
    assert (second["pose"]["x_m"], ours) == (2.41, True)


async def test_a_place_beside_the_rover_without_a_heading_is_not_claimed():
    """The handoff spot lies ahead of the place, so it needs the heading."""
    ctx = new_ctx()
    stand(ctx, "mule-01", recorded(205)["plans"][0]["poses"][0])
    place = recorded(204, "answer")["places"][0]
    del place["pose"]["yaw_rad"]
    assert not await poses.claim(ctx, "m12.r1.t13.a1", place, SHAPES["dock"])
    assert asked(ctx, "write_plan") == []


async def test_a_task_without_a_place_claims_nothing():
    ctx = new_ctx()
    assert await poses.claim(ctx, "m12.r1.t14.a1", None, SHAPES["pick"])
    assert ctx.world.calls == []


async def test_a_robot_that_nobody_can_place_gets_no_way():
    ctx = new_ctx()
    assert not await poses.claim(ctx, "m12.r1.t12.a1", two_places()[0], SHAPES["drive"])
    assert asked(ctx, "write_plan") == []


@pytest.mark.parametrize(("state", "ended"), [("completed", "done"), ("aborted", "cancelled"), ("canceled", "cancelled")])
async def test_a_claim_ends_with_its_attempt(state, ended):
    ctx = new_ctx()
    one_way(ctx, [{}])
    await pick_and_claim(ctx, "t12", "drive")
    ctx.state.tasks["t12"].attempt_id = "m12.r1.t12.a1"
    ctx.state.attempts["m12.r1.t12.a1"] = AttemptRec("m12.r1.t12.a1", "t12", "rover-01", 1, "task", {}, 0.0, state=state)
    await poses.close_claim(ctx, "t12")
    assert asked(ctx, "write_plan")[-1]["plans"][0]["state"] == ended
    assert ctx.mem.claims == {}
    ctx.world.calls.clear()
    await poses.close_claim(ctx, "t12")
    assert ctx.world.calls == []


# ---- views

VIEW = {"target": "box_17", "live": False, "seconds": 0}


async def test_kept_pictures_come_back_as_observations():
    ctx = new_ctx()
    ctx.mem.observations["o508"] = {"observation_id": "o508", "evidence": {"picture_id": "p5"}}
    ctx.world.answers["get_view"] = [{"views": [{"picture_id": "p5", "file": "pictures/p5.jpg"}, {"picture_id": "p6", "file": "pictures/p6.jpg"}]}]
    assert await poses.view(ctx, VIEW) == {"pictures": ["o508"]}
    assert [name for _, name, _ in ctx.world.calls] == ["get_view"]


async def test_a_feed_has_an_end():
    ctx = new_ctx()
    ctx.world.answers["watch"] = [{"watch_id": "w3"}]
    assert await poses.view(ctx, VIEW | {"live": True, "seconds": 30, "robot_id": "drone-01"}) == {"feed": "w3"}
    (request,) = asked(ctx, "watch")
    assert request["until_mono_s"] == ctx.clock.mono() + 30


@pytest.mark.parametrize("live", [True, False])
async def test_a_view_that_no_robot_has_is_refused_and_never_starts_a_robot(live):
    ctx = new_ctx()
    ctx.world.answers = dict.fromkeys(("watch", "get_view"), [{"answer": {"code": "robot_offline", "sentence": "drone-01 is not there."}}])
    with pytest.raises(Refused, match="drone-01 is not there"):
        await poses.view(ctx, VIEW | {"live": live, "seconds": 5})
    assert len(ctx.world.calls) == 1
    assert ctx.agents.calls == ctx.gateways.calls == []


async def test_no_fresh_picture_is_an_empty_list():
    ctx = new_ctx()
    ctx.world.answers["get_view"] = [{"answer": {"code": "no_fresh_view"}}]
    assert await poses.view(ctx, VIEW) == {"pictures": []}


# ---- frames

def frame_ctx(tmp_path, file="pictures/p5.jpg"):
    ctx = new_ctx(settings=Settings(missions_dir=tmp_path))
    (tmp_path / "m12" / "pictures").mkdir(parents=True)
    (tmp_path / "m12" / "pictures" / "p5.jpg").write_bytes(b"jpg")
    (tmp_path / "secret.jpg").write_bytes(b"no")
    ctx.mem.observations["o508"] = {"observation_id": "o508", "evidence": {"picture_id": "p5"}}
    ctx.mem.pictures["p5"] = file
    return ctx


async def test_the_frame_of_an_observation_is_its_picture(tmp_path):
    assert (await poses.frame(frame_ctx(tmp_path), "m12", "o508")).read_bytes() == b"jpg"


@pytest.mark.parametrize(("mission_id", "observation_id"), [("m12", "o999"), ("m13", "o508")])
async def test_the_frame_of_an_unknown_observation_is_not_found(tmp_path, mission_id, observation_id):
    with pytest.raises(NotFound):
        await poses.frame(frame_ctx(tmp_path), mission_id, observation_id)


@pytest.mark.parametrize("file", ["../secret.jpg", "pictures/gone.jpg"])
async def test_a_file_outside_the_mission_or_gone_is_not_found(tmp_path, file):
    with pytest.raises(NotFound):
        await poses.frame(frame_ctx(tmp_path, file), "m12", "o508")
