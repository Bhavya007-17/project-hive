import pytest

from hive_exec import rules, worldq
from hive_exec.testing import build
from hive_exec.testing.fakes import SERVICES, FakeWorld, srv_fields

HEAD = {"code": "ok", "sentence": "", "mission_id": "m12", "map_session": "m12.s1", "store_version": 1, "answered_at": 1.0}


def sent(world: FakeWorld) -> dict:
    """The request of the last call."""
    return world.calls[-1][2]


def fields_of(service: str) -> set[str]:
    return {name for _, name in srv_fields(service)[0]}


def test_the_table_of_services_matches_the_srv_files():
    from hive_exec.testing.fakes import SRV

    assert sorted(f"{name}.srv" for name in SERVICES.values()) == sorted(p.name for p in SRV.glob("*.srv"))


async def test_every_request_has_every_field_of_its_srv_file():
    world = FakeWorld()
    calls = {
        "query": [worldq.robot_pose(world, "rover-01", 3), worldq.find_boxes(world, 600), worldq.find_named(world, "box_17", 300),
                  worldq.relations(world, "box_17", 300, "on", "mule-01/deck"), worldq.zone(world, "home_base")],
        "coverage": [worldq.coverage(world, "search_area")],
        "can_see": [worldq.can_see(world, "drone-01", "color", [{"name": "box_17", "elsewhere": False}])],
        "propose_pose": [worldq.propose(world, "rover-01", "reach", ["box_17"])],
        "write_plan": [worldq.write_plans(world)],
        "match": [worldq.match(world, "read")],
        "run_filter": [worldq.run_filter(world, "scan_outlines", "mule-01", "scan", 1)],
    }
    for service, coroutines in calls.items():
        for coroutine in coroutines:
            world.calls.clear()
            await coroutine
            assert set(sent(world)) == fields_of(service), service
            assert world.calls[-1][1] == service


async def test_robot_pose_returns_the_pose_of_that_robot_or_none():
    world = FakeWorld()
    world.answers["query"] = [{"robots": [{"robot_id": "rover-01", "state": "good"}]}]
    assert (await worldq.robot_pose(world, "rover-01", 3))["state"] == "good"
    assert sent(world) == {"question": "get_robot_pose", "name": "rover-01", "object_class": "", "color": "", "size": "",
                               "relation": "", "other": "", "max_age_s": 3, "min_confidence": 0}
    assert await worldq.robot_pose(world, "mule-01", 3) is None


async def test_find_boxes_gives_the_head_with_the_status_and_the_objects():
    world = FakeWorld()
    world.answers["query"] = [{"answer": HEAD, "find_status": "ambiguous", "objects": [{"name": "box_12"}, {"name": "box_13"}]}]
    head, objects = await worldq.find_boxes(world, 600)
    assert head["find_status"] == "ambiguous" and head["map_session"] == "m12.s1"
    assert [o["name"] for o in objects] == ["box_12", "box_13"]
    assert sent(world)["object_class"] == "box" and sent(world)["max_age_s"] == 600 and sent(world)["name"] == ""


async def test_find_named_returns_the_object_with_that_name():
    world = FakeWorld()
    world.answers["query"] = [{"objects": [{"name": "box_16"}, {"name": "box_17"}]}]
    assert (await worldq.find_named(world, "box_17", 300))["name"] == "box_17"
    assert await worldq.find_named(world, "box_99", 300) is None


async def test_relations_flatten_the_beliefs_and_ask_for_the_confidence_of_the_rules():
    world = FakeWorld()
    beliefs = [{"subject": "box_17", "relation": "on", "value": "mule-01/deck", "confidence": 0.9},
               {"subject": "box_17", "relation": "held_by", "confidence": 1.0}]
    world.answers["query"] = [{"objects": [{"name": "box_17", "beliefs": beliefs}]}]
    assert await worldq.relations(world, "box_17", 300, "on", "mule-01/deck") == beliefs
    assert sent(world)["min_confidence"] == rules.RELATION_CONFIDENCE == 0.9
    assert (sent(world)["question"], sent(world)["relation"], sent(world)["other"]) == ("get_relations", "on", "mule-01/deck")
    world.answers["query"] = [{}]
    assert await worldq.relations(world, "box_17", 300) == []


async def test_relations_of_another_thing_are_left_out():
    world = FakeWorld()
    other = {"name": "box_12", "beliefs": [{"subject": "box_12", "relation": "on", "value": "mule-01/deck", "confidence": 0.95}]}
    mine = {"subject": "box_17", "relation": "held_by", "confidence": 0.95}
    world.answers["query"] = [{"objects": [other, {"name": "box_17", "beliefs": [mine]}]}]
    assert await worldq.relations(world, "box_17", 300) == [mine]


async def test_a_belief_that_names_another_thing_is_left_out_of_the_answer_about_this_one():
    world = FakeWorld()
    mine = {"subject": "box_17", "relation": "held_by", "confidence": 0.95}
    mixed = [{"subject": "box_12", "relation": "on", "value": "mule-01/deck", "confidence": 0.95}, mine]
    world.answers["query"] = [{"objects": [{"name": "box_17", "beliefs": mixed}]}]
    assert await worldq.relations(world, "box_17", 300) == [mine]


@pytest.mark.parametrize("confidence", [0.89, 1.01, float("nan")])
async def test_a_belief_that_is_less_sure_than_asked_for_is_left_out(confidence):
    world = FakeWorld()
    weak = {"subject": "box_17", "relation": "held_by", "confidence": confidence}
    world.answers["query"] = [{"objects": [{"name": "box_17", "beliefs": [weak]}]}]
    assert await worldq.relations(world, "box_17", 300) == []


async def test_zone_returns_the_zone_before_its_slots():
    world = FakeWorld()
    world.answers["query"] = [{"zones": [{"name": "home_base"}, {"name": "home_base/slot_1"}]}]
    assert (await worldq.zone(world, "home_base"))["name"] == "home_base"
    assert await worldq.zone(world, "nowhere") is None


async def test_zones_asks_once_and_keeps_the_order_of_the_names():
    ctx = build.make_ctx()
    ctx.mem.zones = [{"name": "home_base", "corners": "of before"}]  # the notes do not count: the caller wants the zones of now
    ctx.world.answers["query"] = [{"zones": [{"name": "home_base"}, {"name": "home_base.slot_mule"}, {"name": "search_area"}]}]
    found = await worldq.zones(ctx, ["search_area", "nowhere", "home_base", "search_area"])
    assert found == [{"name": "search_area"}, {"name": "home_base"}]
    assert len(ctx.world.calls) == 1 and (sent(ctx.world)["question"], sent(ctx.world)["name"]) == ("get_zone", "")
    assert set(sent(ctx.world)) == fields_of("query")
    assert await worldq.zones(ctx, ["home_base"]) == [{"name": "home_base"}]
    assert sent(ctx.world)["name"] == "home_base"
    ctx.world.calls.clear()
    assert await worldq.zones(ctx, []) == [] and ctx.world.calls == []


def test_the_map_session_of_an_answer_and_of_its_head():
    assert worldq.map_session({"answer": HEAD, "zones": []}) == worldq.map_session(HEAD) == "m12.s1"
    assert worldq.map_session({"answer": HEAD | {"map_session": ""}}) is None


async def test_coverage_fills_in_what_is_left_out():
    world = FakeWorld()
    world.answers["coverage"] = [{"seen_share": 0.97, "is_clear": False}]
    reply = await worldq.coverage(world, "search_area")
    assert reply["seen_share"] == 0.97
    assert sent(world) == {"zone": "search_area", "corners": [], "grow_m": 0.0, "except_names": [], "seen_after": 0.0}
    await worldq.coverage(world, corners=[{"x": 0, "y": 0, "z": 0}], grow_m=0.5, except_names=("rover-01",), seen_after=12.5)
    assert sent(world)["except_names"] == ["rover-01"] and sent(world)["grow_m"] == 0.5 and sent(world)["seen_after"] == 12.5


async def test_propose_names_its_targets_and_keeps_its_limits():
    world = FakeWorld()
    await worldq.propose(world, "drone-01", "hover_view", ["box_17", "rover-01"], stream="color", min_expected=12, max_count=2)
    assert sent(world) == {"robot_id": "drone-01", "purpose": "hover_view", "stream": "color", "arm_pose": "", "min_expected": 12,
                           "min_clearance_m": 0.0, "keep_clear_of": [], "max_count": 2,
                           "targets": [{"name": "box_17", "elsewhere": False}, {"name": "rover-01", "elsewhere": False}]}


async def test_can_see_passes_poses_and_targets_through():
    world = FakeWorld()
    pose = {"map_session": "m12.s1", "x_m": 1, "y_m": 2, "z_m": 1.8, "yaw_rad": 0, "sigma_x_m": 0, "sigma_y_m": 0, "sigma_yaw_rad": 0}
    await worldq.can_see(world, "drone-01", "color", [{"name": "box_17", "elsewhere": False}], [pose], "look_down")
    assert sent(world)["robot_poses"] == [pose] and sent(world)["arm_pose"] == "look_down"


async def test_write_plans_sends_plans_and_expected_results():
    world = FakeWorld()
    plan = {"plan_id": "m12-pl1", "kind": "path", "state": "active"}
    expected = {"attempt_id": "m12.r1.t15.a1", "subject": "box_17"}
    world.answers["write_plan"] = [{"taken_by": "m12-pl9", "answer": {"code": "spot_taken"}}]
    reply = await worldq.write_plans(world, [plan], [expected])
    assert (sent(world)["plans"], sent(world)["expected"]) == ([plan], [expected])
    assert reply["taken_by"] == "m12-pl9" and reply["answer"]["code"] == "spot_taken"
    await worldq.write_plans(world)
    assert (sent(world)["plans"], sent(world)["expected"]) == ([], [])


async def test_match_returns_the_answer_with_the_match_as_a_dict():
    world = FakeWorld()
    assert (await worldq.match(world, "read"))["match"] == {}
    world.answers["match"] = [{"match": {"schema": "hive.match/v1", "result": "bound"}}]
    reply = await worldq.match(world, "accept", "o510")
    assert reply["match"]["result"] == "bound"
    assert sent(world) == {"action": "accept", "match_id": "o510", "object_name": ""}


async def test_run_filter_returns_the_observations_as_dicts():
    world = FakeWorld()
    world.answers["run_filter"] = [{"observations": [{"schema": "hive.observation/v1"}]}]
    assert await worldq.run_filter(world, "deck_view", "rover-01", "wrist_camera", 1) == [{"schema": "hive.observation/v1"}]
    assert sent(world) == {"filter_id": "deck_view", "robot_id": "rover-01", "stream": "wrist_camera", "picture_id": "",
                           "words": "", "max_age_s": 1, "attempt_id": ""}


@pytest.mark.parametrize("ask", [lambda w: worldq.zone(w, "z"), lambda w: worldq.coverage(w, "z"), lambda w: worldq.write_plans(w)])
async def test_a_world_that_is_down_raises_world_down(ask):
    from hive_exec.errors import WorldDown

    world = FakeWorld()
    world.down = True
    with pytest.raises(WorldDown):
        await ask(world)
