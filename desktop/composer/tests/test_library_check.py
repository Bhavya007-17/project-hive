"""The library check: a brick has to fire on its repositories, and a robot has to keep the roles that it gives."""

import copy

import pytest

from hive_composer import library, shapes
from hive_composer.library import check, clones, recognize

LIBRARY = library.load(drafts=True)
BRICK = LIBRARY.bricks["base.own_driver_twist_on_a_port_with_odometry"]
SOURCE = {"kind": "code_line", "input": "code1", "file": "a.cpp", "lines": [1, 1], "quote": "x"}
COMMAND = {"id": "speed.topic", "kind": "topic", "status": "confirmed", "sources": [SOURCE], "package": "own", "direction": "subscribes",
           "message_type": "geometry_msgs/msg/Twist", "value": "cmd_vel"}
OPEN = {"id": "odom.topic", "why": "variable", "source": SOURCE, "package": "own", "direction": "publishes",
        "message_type": "nav_msgs/msg/Odometry"}
PORT = {"id": "port.parameter", "kind": "parameter", "status": "confirmed", "sources": [SOURCE], "package": "own", "name": "port_name", "value": "can0"}
GROUND = {"name": "own", "depends": [{"name": "ugv_sdk", "tag": "depend", "source": SOURCE}], "programs": []}
TRACKS = {"facts": [COMMAND, PORT], "unclear": [OPEN], "packages": [GROUND], "launch_nodes": []}
MINED = [{"repo": "https://github.com/made/up", "roles": ["base.velocity_command"]}]


BRICKS = list(LIBRARY.bricks.values())


def lost(facts, roles):
    given = {"made__up": check.given_roles(BRICKS, facts)}
    return list(check.lost_roles([MINED[0] | {"roles": roles}], BRICKS, given, {"made__up": facts}))


def test_a_robot_that_gives_a_role_no_more_is_named():
    """As the robot on tracks: its brick still fired on two others, and so nobody saw that this one was lost."""
    assert lost(TRACKS, MINED[0]["roles"]) == []
    assert lost(TRACKS | {"unclear": []}, MINED[0]["roles"]) == ["made__up: it gives base.velocity_command no more"]


def test_an_arm_that_only_lacks_a_readable_model_is_not_lost():
    def setting(name, value):
        source = {"kind": "param_file", "input": "code1", "file": "arm.yaml", "lines": [1, 1], "quote": "x"}
        return {"id": f"{name}.parameter", "kind": "parameter", "status": "confirmed", "sources": [source], "package": "own",
                "program": "controller_manager", "name": name, "value": value}

    arm = setting("mover.type", "joint_trajectory_controller/JointTrajectoryController")
    joints = setting("joints", ["one", "two", "three"]) | {"node": "mover"}
    unseen = TRACKS | {"facts": [arm, joints], "unclear": []}
    assert lost(unseen, ["arm.trajectory_action"]) == []
    row = [{"id": f"{name}.joint", "kind": "joint", "status": "confirmed", "sources": arm["sources"], "package": "own", "value": name,
            "joint_type": "prismatic", "axis": [0, 0, 1], "parent": f"l{at}", "child": f"l{at + 1}"}
           for at, name in enumerate(joints["value"])]
    refused = ["made__up: it gives arm.trajectory_action no more"]
    assert lost(unseen | {"facts": [arm, joints, *row]}, ["arm.trajectory_action"]) == refused, "its joints slide, so the model shows no arm"
    assert lost(unseen | {"facts": [arm]}, ["arm.trajectory_action"]) == ["made__up: it gives arm.trajectory_action no more"]


def test_a_robot_whose_facts_are_missing_is_named():
    assert list(check.lost_roles(MINED, BRICKS, {}, {})) == ["made__up: nobody has read it"]


def test_a_new_role_is_shown_for_a_person_to_judge():
    given = {"made__up": check.given_roles(BRICKS, TRACKS)}
    assert list(check.new_roles([MINED[0] | {"roles": []}], given)) == ["made__up: base.velocity_command by base.own_driver_twist_on_a_port_with_odometry"]
    assert list(check.new_roles(MINED, given)) == []


def test_every_mined_robot_says_which_roles_it_gives():
    for one in clones.sources():
        assert one["roles"] == sorted(set(one["roles"])) and set(one["roles"]) <= set(LIBRARY.roles), one["repo"]
    given = {clones.folder_name(one["repo"]): one["roles"] for one in clones.sources()}
    assert "base.velocity_command" in given["agilexrobotics__bunker_ros2"] and "base.velocity_command" in given["mgonzs13__ros2_rover"]


def test_without_its_context_takes_the_open_question_away_too():
    hits = recognize.run_brick(BRICK, TRACKS)
    assert hits and recognize.run_brick(BRICK, check.without_context(BRICK, TRACKS, hits)) == []


@pytest.mark.parametrize("change", [
    lambda found: found["interface"].update(unnamed=True),
    lambda found: found["never"][0].update(unnamed=True),
    lambda found: found["context"][0].pop("program"),
    lambda found: found["context"][0].pop("message_type"),
    lambda found: found["context"][0].pop("direction"),
    lambda found: found["context"][0].update(kind="parameter"),
    lambda found: found["context"][0].update(value="$name"),
], ids=["interface", "never", "no program", "no type", "no direction", "no topic", "a variable"])
def test_a_topic_without_a_name_counts_only_as_a_full_sign(change):
    shapes.check("brick", BRICK)
    brick = copy.deepcopy(BRICK)
    change(brick["recognizer"])
    with pytest.raises(shapes.BadShape, match="without a name"):
        shapes.check("brick", brick)


@pytest.mark.parametrize("change", [
    lambda brick: brick["recognizer"]["interface"].update(value={"lacks": "odom"}),
    lambda brick: brick["recognizer"]["context"].append({"in": "launch_nodes", "settings": {"name": "a", "value": {"lacks": "odom"}}}),
    lambda brick: brick["reads"].append({"fact": "speed_limit", "from": {"in": "facts", "value": {"lacks": "odom"}}, "unit": "m/s"}),
], ids=["interface", "context", "reads"])
def test_what_a_list_lacks_is_asked_only_of_what_is_never_there(change):
    brick = copy.deepcopy(BRICK)
    brick["recognizer"]["never"].append({"in": "facts", "value": {"lacks": "odom"}})
    shapes.check("brick", brick)
    change(brick)
    with pytest.raises(shapes.BadShape, match="only what is never there"):
        shapes.check("brick", brick)


def test_a_pattern_of_what_a_list_lacks_is_checked_like_any_other():
    brick = copy.deepcopy(BRICK)
    brick["recognizer"]["never"].append({"in": "facts", "value": {"lacks": "(odom"}})
    with pytest.raises(shapes.BadShape, match="is no pattern"):
        shapes.check("brick", brick)
