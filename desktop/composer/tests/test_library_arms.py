"""An arm is told by the joints that its model has one after another, and not by their names."""

import pytest
from hive_composer import library
from hive_composer.library import recognize
from hive_composer.match import find

BRICKS = [one for one in library.load(drafts=True).bricks.values() if one["id"].startswith("arm.")]
X, Y, Z = [1, 0, 0], [0, 1, 0], [0, 0, 1]
SAWYER = [f"right_j{at}" for at in range(7)]
AXES = [Z, Y, Y, X, Y, X, Z]
GROUPS = {"velocity_controllers/JointGroupVelocityController": "arm.velocity_command",
          "effort_controllers/JointGroupEffortController": "arm.effort_command",
          "position_controllers/JointGroupPositionController": "arm.position_command"}
TRAJECTORY = "joint_trajectory_controller/JointTrajectoryController"


def source(file, line):
    return {"kind": "param_file", "input": "code", "file": file, "lines": [line, line], "quote": "x"}


def row(names, axes=AXES, under="base", kind="revolute", file="arm.urdf"):
    """Joints one after another. `kind` is the type of all of them, or a list."""
    kinds = [kind] * len(names) if isinstance(kind, str) else kind
    links = [under, *(f"{one}_link" for one in names)]
    return [{"id": f"{file}.{name}.joint", "kind": "joint", "value": name, "status": "confirmed", "joint_type": moves, "axis": axis,
             "parent": above, "child": below, "sources": [source(file, at)]}
            for at, (name, moves, axis, above, below) in enumerate(zip(names, kinds, axes, links, links[1:]), 1)]


def made(model, named, kind=TRAJECTORY, **more):
    settings = {"arm_controller.type": (kind, "controller_manager"), "joints": (named, "arm_controller")} | more
    return {"facts": [*model, *({"id": f"{name}.{node}.parameter", "kind": "parameter", "name": name, "value": value, "node": node,
                                 "status": "confirmed", "sources": [source("controllers.yaml", 5)]}
                                for name, (value, node) in settings.items())],
            "packages": [], "launch_nodes": [], "unclear": [], "inputs": []}


def roles(facts):
    return {one["role"] for one in BRICKS if recognize.run_brick(one, facts)}


ARMS = {
    "sawyer": SAWYER, "fanuc": [f"J{at}" for at in range(1, 7)], "small letters": [f"j{at}" for at in range(1, 7)],
    "axes": [f"axis{at}" for at in range(1, 7)], "so_arm": ["Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll", "Jaw"],
    "ur": ["shoulder_pan_joint", "shoulder_lift_joint", "elbow_joint", "wrist_1_joint", "wrist_2_joint", "wrist_3_joint"],
    "three joints": ["base_yaw", "upper", "lower"], "other words": ["hombro", "codo", "antebrazo", "mano"],
}


@pytest.mark.parametrize("name", ARMS)
def test_an_arm_is_found_whatever_its_joints_are_called(name):
    assert roles(made(row(ARMS[name]), ARMS[name])) == {"arm.trajectory_action", "arm.trajectory_topic"}


@pytest.mark.parametrize("kind", GROUPS)
def test_the_group_controllers_ask_for_the_same(kind):
    assert roles(made(row(SAWYER), SAWYER, kind)) == {GROUPS[kind]}
    lift = [f"lift_joint_{at}" for at in range(1, 4)]
    assert roles(made(row(lift, [Z] * 3, kind="prismatic"), lift, kind)) == set()


FINGERS = [f"finger_{one}_joint{at}" for one in range(1, 6) for at in range(1, 5)]
HAND = [joint for at in range(5) for joint in row(FINGERS[4 * at:4 * at + 4], [Z, Y, Y, Y], "palm")]
LEGS = [f"{one}_{at}" for one in ("fl", "fr", "rl", "rr") for at in ("j1", "j2", "j3")]
NO_ARMS = {
    "a lift": (row(["lift_joint_1", "lift_joint_2", "lift_joint_3"], [Z] * 3, kind="prismatic"), ["lift_joint_1", "lift_joint_2", "lift_joint_3"]),
    "a camera mount": (row(["elbow_yaw", "elbow_pitch", "elbow_roll"], [Z, Y, X]), ["elbow_yaw", "elbow_pitch", "elbow_roll"]),
    "a head": (row(["joint_1", "joint_2"], [Z, Y]), ["joint_1", "joint_2"]),
    "a hand": (HAND, FINGERS),
    "legs": ([joint for at in range(4) for joint in row(LEGS[3 * at:3 * at + 3], [X, Y, Y], "trunk")], LEGS),
    "a waist that carries arms": (row(["waist_1", "waist_2", "waist_3", *SAWYER], [Z, Y, Y, *AXES]), ["waist_1", "waist_2", "waist_3"]),
    "a gripper": (row(["joint_left", "joint_right"], [Y, Y], kind="prismatic"), ["joint_left", "joint_right"]),
    "joints beside each other": ([*row(["joint_1"], [Z]), *row(["joint_2"], [Z]), *row(["joint_3"], [Z])], ["joint_1", "joint_2", "joint_3"]),
    "fixed joints": (row(SAWYER, kind="fixed"), SAWYER),
    "no model": ([], SAWYER),
    "the model of something else": (row(["J1", "J2", "J3", "J4"]), SAWYER),
    "two robots, half an arm in each": ([*row(["j1", "j2"], [Z, Y]), *row(["j3", "j4"], [Y, Y], "j2_link", file="other.urdf")], ["j1", "j2", "j3", "j4"]),
}


@pytest.mark.parametrize("name", NO_ARMS)
def test_what_is_no_arm_stays_silent(name):
    assert roles(made(*NO_ARMS[name])) == set()


def test_an_arm_may_carry_a_gripper_and_stand_on_a_lift():
    """The fingers hang behind the arm, and the lift moves before it. The controller of the arm names neither."""
    fingers = [*row(["finger_a", "finger_a2"], [Y, Y], "right_j6_link"), *row(["finger_b"], [Y], "right_j6_link")]
    model = [*row(["lift"], [Z], kind="prismatic"), *row(SAWYER, under="lift_link"), *fingers]
    assert roles(made(model, SAWYER)) == {"arm.trajectory_action", "arm.trajectory_topic"}


def test_one_controller_may_move_two_arms():
    left = [f"left_j{at}" for at in range(7)]
    assert roles(made([*row(SAWYER, under="chest"), *row(left, under="chest")], [*left, *SAWYER])) == {"arm.trajectory_action", "arm.trajectory_topic"}


def test_an_axis_that_nobody_could_read_shows_nothing():
    model = [{key: value for key, value in one.items() if key != "axis"} for one in row(SAWYER)]
    assert roles(made(model, SAWYER)) == set()


def test_the_broadcaster_tells_of_an_arm_only_where_a_controller_moves_one():
    kind, lift = "joint_state_broadcaster/JointStateBroadcaster", ["lift_joint_1", "lift_joint_2", "lift_joint_3"]
    assert roles(made(row(SAWYER), SAWYER, kind)) == {"arm.joint_state"}
    assert roles(made(row(lift, [Z] * 3, kind="prismatic"), lift, kind)) == set()


@pytest.mark.parametrize("wheel", ["left_wheel_names", "front_left_wheel_command_joint_name"])
def test_each_broadcaster_tells_of_what_its_own_controller_manager_moves(wheel):
    """A mule may have two controller managers, each with its own file: one for the wheels and one for the arm."""
    kind, wheels = "joint_state_broadcaster/JointStateBroadcaster", "diff_drive_controller/DiffDriveController"
    settings = [("base.yaml", "controller_manager", "base_states.type", kind), ("base.yaml", "controller_manager", "drive.type", wheels),
                ("base.yaml", "drive", wheel, ["left"]),
                ("arm.yaml", "controller_manager", "arm_states.type", kind), ("arm.yaml", "controller_manager", "arm_controller.type", TRAJECTORY),
                ("arm.yaml", "arm_controller", "joints", SAWYER)]
    facts = made(row(SAWYER), SAWYER)
    facts["facts"] = [*row(SAWYER), *({"id": f"{name}.{node}.parameter", "kind": "parameter", "name": name, "value": value, "node": node,
                                       "status": "confirmed", "sources": [source(file, 5)]} for file, node, name, value in settings)]
    bricks = library.load(drafts=True).bricks
    for brick, own in (("arm.joint_state_broadcaster", "arm_states"), ("base.wheel_state_broadcaster", "base_states")):
        assert {one.bindings["$controller"] for one in recognize.run_brick(bricks[brick], facts)} == {own}


def reason(model, named):
    """What the match says of the trajectory controller of this robot: the level and the last line of its brick."""
    start = {"id": "manager.node", "what": "node", "package": "controller_manager", "program": "ros2_control_node", "renames": [],
             "settings": [{"file": "controllers.yaml", "source": source("arm.launch.py", 3)}], "source": source("arm.launch.py", 2)}
    spawn = start | {"id": "spawner.node", "program": "spawner", "settings": [], "arguments": ["arm_controller"]}
    facts = made(model, named) | {"robot": "Toy", "gaps": [], "launch_nodes": [start, spawn], "packages": [
        {"name": "toy", "version": "0.1.0", "programs": [], "source": source("package.xml", 1),
         "depends": [{"name": "ros2_controllers", "tag": "exec_depend", "source": source("package.xml", 2)}]}],
        "inputs": [{"id": "code", "kind": "code", "path": ".", "content_hash": "sha256:" + "4" * 64}]}
    found = find.match(facts, library.load(drafts=True), "fixed_arm", ros_distro="jazzy")["matches"]
    [match] = [one for one in found if one["role"] == "arm.trajectory_action"]
    return match["level"], next(one["why"] for one in match["tried"] if one["brick"] == "arm.trajectory_action")


def test_the_reason_says_what_is_missing_for_an_arm():
    """A model that nobody could expand says nothing about the robot, so the reason never says that it has no arm."""
    begins, lift = "A controller names right_j0 and 6 more. ", ["lift_joint_1", "lift_joint_2", "lift_joint_3"]
    assert reason([], SAWYER) == ("L0", begins + "No model with moving joints was read, so nothing shows that they are those of an arm.")
    assert reason(row(["a_1", "a_2", "a_3"]), SAWYER) == (
        "L0", begins + "The model that was read has no moving joint right_j0, so nothing shows that they are those of an arm.")
    assert reason(row(lift, [Z] * 3, kind="prismatic"), lift) == (
        "L0", "A controller names lift_joint_1 and 2 more. The model does not show them as an arm: 3 or more one after another, and "
        "two that turn the same way.")
    assert reason(row(SAWYER), SAWYER)[0] in ("L3", "L4")


def test_no_controller_at_all_is_not_an_arm_that_is_missing():
    assert recognize.no_arm(next(one for one in BRICKS if one["id"] == "arm.trajectory_action"), {"facts": row(SAWYER)}) is None
