"""The match step on two small made-up robots: one with its own driver, one with a released controller."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from hive_composer import shapes
from hive_composer.describe import manifest
from hive_composer.match import checks, find, released

HERE = Path(__file__).parent / "shapes"
TWIST, CONTROL = "base.velocity_command", "arm.trajectory_action"
UNCLEAR = json.loads((HERE / "facts.json").read_text("utf-8"))["unclear"][0]


def example(shape):
    return json.loads((HERE / f"{shape}.json").read_text("utf-8"))


def entry(facts, ident):
    return next(one for where in ("facts", "launch_nodes") for one in facts[where] if one["id"] == ident)


def library(*bricks, needs=()):
    parts = {TWIST: "base", "base.odometry": "base", CONTROL: "arm", "sensor.color_image": "sensor"}
    roles = {name: example("role") | {"id": name, "part": part} for name, part in parts.items()}
    module = {"id": "m", "bodies": ["wheeled_base", "fixed_arm", "multirotor"], "roles": [{"role": one, "min_level": "L3"} for one in needs]}
    return SimpleNamespace(roles=roles, bricks={one["id"]: one for one in bricks}, modules={"m": module}, drafts=True,
                           hash="sha256:" + "3" * 64)


def own_driver(change=None, *more, needs=(), **intake):
    facts = example("facts")
    if change:
        change(facts)
    return find.match(facts, library(example("brick"), *more, needs=needs), "wheeled_base", intake, "jazzy"), facts


def role(found, name):
    return next(one for one in found["matches"] if one["role"] == name)


def source(line, quote, file="heron/config/controllers.yaml", kind="param_file"):
    return {"kind": kind, "input": "code1", "file": file, "lines": [line, line], "quote": quote}


ARM = example("brick") | {
    "id": "arm.trajectory_action_brick", "role": CONTROL, "bodies": ["fixed_arm"],
    "recognizer": {"interface": {"in": "facts", "kind": "parameter", "name": "$controller.type",
                                 "value": "joint_trajectory_controller/JointTrajectoryController"},
                   "context": [{"in": "facts", "kind": "parameter", "name": "joints", "node": "$controller"}], "never": []},
    "reads": [], "release": {"package": "joint_trajectory_controller", "versions": "4"},
    "endpoint": {"kind": "action", "name": "/$controller/follow_joint_trajectory", "direction": "serves",
                 "message_type": "control_msgs/action/FollowJointTrajectory", "source": example("brick")["seen_in"][0]}}


def heron():
    """An arm whose controller comes from ros2_controllers."""
    launch = "heron/launch/heron.launch.py"

    def parameter(ident, name, value, line, **more):
        return {"id": f"{ident}.parameter", "kind": "parameter", "name": name, "value": value, "status": "confirmed",
                "sources": [source(line, f"{name}: {value}")]} | more

    def node(program, **more):
        return {"id": program, "what": "node", "package": "controller_manager", "program": program, "settings": [],
                "renames": [], "source": source(5, program, launch, "code_line")} | more

    def joint(name, line):
        return {"id": f"{name}.joint", "kind": "joint", "value": name, "joint_type": "revolute", "status": "confirmed",
                "sources": [source(line, f'<joint name="{name}">', "heron/urdf/heron.urdf", "code_line")]}

    return {"robot": "Heron", "gaps": [], "unclear": [],
            "inputs": [{"id": "code1", "kind": "code", "path": ".", "content_hash": "sha256:" + "4" * 64}],
            "packages": [{"name": "heron", "version": "0.1.0", "programs": [],
                          "source": source(2, "<name>heron</name>", "heron/package.xml", "code_line"),
                          "depends": [{"name": "ros2_controllers", "tag": "exec_depend",
                                       "source": source(8, "ros2_controllers", "heron/package.xml", "code_line")}]}],
            "facts": [parameter("arm_controller_type", "arm_controller.type",
                                "joint_trajectory_controller/JointTrajectoryController", 4, node="controller_manager"),
                      parameter("joints", "joints", ["shoulder", "elbow"], 8, node="arm_controller"),
                      joint("shoulder", 10), joint("elbow", 20)],
            "launch_nodes": [node("ros2_control_node", settings=[{"file": "config/controllers.yaml", "source":
                                                                  source(6, "parameters=[config]", launch, "code_line")}]),
                             node("spawner", arguments=["arm_controller", "-c", "/controller_manager"])]}


def arm(change=None):
    facts = heron()
    if change:
        change(facts)
    return role(find.match(facts, library(ARM), "fixed_arm", ros_distro="jazzy"), CONTROL), facts


def last(match):
    return match["tried"][-1]["why"]


# The robot's own driver: by structure.

def test_the_own_driver_binds_by_structure():
    found, facts = own_driver()
    match = role(found, TWIST)
    assert (match["level"], match["brick"], match["interface"]) == ("L3", "base.twist_from_own_driver", ["cmd_vel.topic"])
    assert "/tiny/cmd_vel" in match["why"] and match["evidence"] and "gap" not in match
    assert match["reads"] == {"speed_limit": ["max_speed.parameter", "max_speed_2.parameter"]} | {
        key: ids for key, ids in match["reads"].items() if key == "command_timeout"}


def no_launch(facts):
    facts["launch_nodes"] = []


def on_a_condition(facts):
    entry(facts, "tiny_base.tiny_base_node")["hangs_on"] = ["publish_body.parameter"]


def not_asked_for(facts):
    facts["packages"][0]["depends"] = [one for one in facts["packages"][0]["depends"] if one["name"] != "geometry_msgs"]


def unread_name(facts):
    entry(facts, "cmd_vel.topic")["value"] = "cmd_vel"
    entry(facts, "tiny_base.tiny_base_node").update(namespace="{ns}", renames=[])


def unread_renames(facts):
    renames = entry(facts, "tiny_base.tiny_base_node")["renames"]
    renames[0].update({"from": "{remappings}", "to": "{remappings}"})


@pytest.mark.parametrize("change, word", [(not_asked_for, "geometry_msgs"), (unread_name, "not settled"),
                                          (unread_renames, "not settled")])
def test_a_failed_check_leaves_a_weak_match_with_its_gap(change, word):
    match = role(own_driver(change)[0], TWIST)
    assert (match["level"], match["reads"], match["gap"]) == ("L1", {}, f"match.{TWIST}")
    assert word in match["why"]


@pytest.mark.parametrize("change", [no_launch, on_a_condition])
def test_a_program_that_nothing_surely_starts_binds_nothing(change):
    match = role(own_driver(change, needs=[TWIST])[0], TWIST)
    assert not shapes.binds(match) and match["gap"] == f"match.{TWIST}"


@pytest.mark.parametrize("name", ["PushRosNamespace('left')", "UnlessCondition(use_sim)"])
def test_the_reason_names_what_the_start_hangs_on(name):
    """A pushed namespace is no condition, so the reason does not call it one."""
    facts = example("facts")
    facts["unclear"].append({"id": "open_start.parameter", "name": name})
    entry(facts, "tiny_base.tiny_base_node")["hangs_on"] = ["open_start.parameter"]
    why = checks.program(facts, entry(facts, "cmd_vel.topic"))
    assert why == f"How the program that holds /cmd_vel starts is not settled: {name}."


def test_a_role_that_a_module_needs_and_no_code_fills_is_told():
    match = role(own_driver(needs=["base.odometry"])[0], "base.odometry")
    assert (match["level"], match["brick"], match["gap"]) == ("L0", None, "match.base.odometry")


def test_an_interface_that_no_brick_fits_is_noted():
    def change(facts):
        facts["facts"].append(entry(facts, "cmd_vel.topic") | {"id": "light.topic", "value": "/light", "message_type":
                                                               "std_msgs/msg/Bool"})
    found, facts = own_driver(change)
    assert found["unmatched"] == [{"fact": "light.topic", "why": "No brick fits it."}]


def second_entry(facts):
    facts["facts"].append(entry(facts, "cmd_vel.topic") | {"id": "slow.topic", "value": "/slow_cmd_vel"})


def test_two_places_for_one_role_bind_nothing_until_a_person_names_one():
    match = role(own_driver(second_entry)[0], TWIST)
    assert match["level"] == "L1" and "/slow_cmd_vel, /tiny/cmd_vel" in match["why"]
    match = role(own_driver(second_entry, command_entry="/slow_cmd_vel")[0], TWIST)
    assert (match["level"], match["interface"]) == ("L3", ["slow.topic"]) and "intake" in match["why"]
    assert role(own_driver(second_entry, command_entry="/other")[0], TWIST)["level"] == "L1"


def test_the_place_that_leads_to_the_other_one_counts():
    """A filter takes /raw_cmd_vel and sends /tiny/cmd_vel to the driver. Its recognizer is a second brick."""
    def change(facts):
        topic, node = entry(facts, "cmd_vel.topic"), entry(facts, "tiny_base.tiny_base_node")
        place = topic["sources"][0] | {"file": "filter/filter.py"}
        for ident, name, way in (("raw.topic", "/raw_cmd_vel", "subscribes"), ("out.topic", "/tiny/cmd_vel", "publishes")):
            facts["facts"].append(topic | {"id": ident, "value": name, "direction": way, "package": "filter",
                                           "sources": [place]})
        facts["packages"].append(facts["packages"][0] | {"name": "filter", "programs": [
            {"name": "filter", "files": ["filter/filter.py"], "source": place}]})
        facts["launch_nodes"].append(node | {"id": "filter", "package": "filter", "program": "filter", "name": "filter",
                                             "renames": [], "settings": []})
    second = example("brick") | {"id": "base.twist_filter", "reads": []}
    second["recognizer"] = {"interface": second["recognizer"]["interface"], "never": [], "context": [
        {"in": "facts", "kind": "topic", "package": "$package", "direction": "publishes",
         "message_type": "geometry_msgs/msg/Twist"}]}
    match = role(own_driver(change, second)[0], TWIST)
    assert (match["level"], match["brick"], match["interface"]) == ("L3", "base.twist_filter", ["raw.topic"])
    assert "leads to /tiny/cmd_vel" in match["why"]


CAMERA = example("brick") | {
    "id": "sensor.camera", "role": "sensor.color_image", "reads": [],
    "recognizer": {"interface": {"in": "facts", "kind": "topic", "direction": "publishes", "package": "$package",
                                 "message_type": "sensor_msgs/msg/Image"},
                   "context": example("brick")["recognizer"]["context"], "never": []}}


def camera(frame, *formats, more=None, only_model=()):
    """The match and the gaps of the tiny robot with a camera of its own."""
    def change(facts):
        topic = entry(facts, "cmd_vel.topic")
        said = {"status": "confirmed", "sources": topic["sources"], "of": "image.topic"}
        of_model = said | {"status": "unconfirmed", "hint": "Only the tag for a simulator says it."}
        depend = facts["packages"][0]["depends"][0]
        facts["packages"][0]["depends"].append(depend | {"name": "sensor_msgs"})
        facts["facts"] += [topic | {"id": "image.topic", "value": "/image", "direction": "publishes",
                                    "message_type": "sensor_msgs/msg/Image"},
                           {"id": "image.frame", "kind": "frame", "value": frame} | said,
                           *({"id": f"image_{n}.encoding", "kind": "encoding", "value": one}
                             | (of_model if n in only_model else said) for n, one in enumerate(formats))]
        if more:
            more(facts)
    found, facts = own_driver(change, CAMERA)
    gaps = manifest.describe(facts, found, library(example("brick"), CAMERA), "rover-01", "wheeled_base")["gaps"]
    return role(found, "sensor.color_image"), {one["id"]: one for one in gaps}


def test_a_camera_whose_frame_is_on_the_robot_binds():
    match, gaps = camera("mast", "bgr8", "R8G8B8")
    assert match["level"] == "L3" and not [one for one in gaps if one.startswith("disagree")]


def test_a_frame_that_the_model_does_not_have_breaks_the_match_and_both_are_named():
    match, gaps = camera("mast_optical", "rgb8")
    gap = gaps["disagree.image.topic.frame"]
    assert match["level"] == "L1" and gap["kind"] == "conflict"
    assert all("mast_optical" in text and "there are mast" in text for text in (match["why"], gap["text"]))


def test_a_static_transform_puts_the_frame_on_the_robot():
    def transform(*words):
        def change(facts):
            node = entry(facts, "tiny_base.tiny_base_node")
            facts["launch_nodes"].append(node | {"id": "tf", "package": "tf2_ros", "program": "static_transform_publisher",
                                                 "name": "tf", "renames": [], "settings": [], "arguments": list(words)})
        return change
    assert camera("eye", "rgb8", more=transform("--frame-id", "mast", "--child-frame-id", "eye"))[0]["level"] == "L3"
    assert camera("eye", "rgb8", more=transform("0", "0", "0", "0", "0", "0", "mast", "eye"))[0]["level"] == "L3"
    assert camera("eye", "rgb8", more=transform("0", "0", "0", "0", "0", "0", "eye", "mast"))[0]["level"] == "L1"


@pytest.mark.parametrize("formats, why", [(["mono8"], "no color"), ([], "does not say"), (["8UC3"], "no color"),
                                          (["mono8", "R8G8B8"], "two formats")])
def test_pictures_without_color_are_no_color_camera(formats, why):
    match, gaps = camera("mast", *formats)
    assert match["level"] == "L1" and why in match["why"]
    assert ("disagree.image.topic.encoding" in gaps) is (len(formats) == 2)


def test_a_format_that_only_the_tag_for_a_simulator_gives_shows_no_color_but_still_contradicts_the_code():
    match, _ = camera("mast", "R8G8B8", only_model=[0])
    assert match["level"] == "L1" and "does not say" in match["why"]
    match, gaps = camera("mast", "mono8", "R8G8B8", only_model=[1])
    assert match["level"] == "L1" and "two formats" in match["why"] and "disagree.image.topic.encoding" in gaps
    assert camera("mast", "bgr8", "R8G8B8", only_model=[1])[0]["level"] == "L3"


# A released controller: exact.

def test_a_released_controller_that_is_loaded_and_spawned_is_exact():
    match, facts = arm()
    assert match["level"] == "L4" and match["endpoint"]["name"] == "/arm_controller/follow_joint_trajectory"
    assert match["release"] == {"package": "joint_trajectory_controller", "ros_distro": "jazzy",
                                "version": released.version_of("joint_trajectory_controller")}
    assert {one["file"] for one in match["evidence"]} == {"heron/config/controllers.yaml"}


def test_the_description_names_the_endpoint_and_the_lines_that_set_it_up():
    facts = heron()
    found = find.match(facts, library(ARM), "fixed_arm", ros_distro="jazzy")
    fact = manifest.describe(facts, found, library(ARM), "arm-01", "fixed_arm")["facts"][0]
    assert (fact["id"], fact["value"], fact["status"]) == (f"{CONTROL}.action", "/arm_controller/follow_joint_trajectory",
                                                           "set_by_rule")
    assert fact["sources"] and fact["derived_from"]["facts"] == ["arm_controller_type.parameter"]


@pytest.mark.parametrize("arguments, why", [
    (["arm_controller", "--inactive"], "as active"), (["--load-only", "arm_controller"], "as active"),
    (["other_controller"], "as active"), (["-c", "arm_controller"], "as active"), (["{controllers}"], "nobody can read"),
    (["arm_controller", "{flags}"], "nobody can read"), (["-c", "/controller_manager"], "as active")])
def test_a_controller_that_is_not_surely_active_binds_nothing(arguments, why):
    match, _ = arm(lambda facts: entry(facts, "spawner").update(arguments=arguments))
    assert match["level"] == "L1" and why in match["why"]


def test_an_unread_value_of_an_option_does_not_matter():
    assert arm(lambda facts: entry(facts, "spawner").update(
        arguments=["--controller-manager-timeout", "{timeout}", "arm_controller"]))[0]["level"] == "L4"


def not_loaded(facts):
    entry(facts, "ros2_control_node")["settings"] = []


def other_joints(facts):
    facts["facts"] = [one for one in facts["facts"] if one["value"] != "elbow"]


def no_model(facts):
    facts["facts"] = [one for one in facts["facts"] if one["kind"] != "joint"]


def nobody_asks(facts):
    facts["packages"][0]["depends"] = []


def spawned_on_a_condition(facts):
    facts["unclear"] = [UNCLEAR]
    entry(facts, "spawner")["hangs_on"] = [UNCLEAR["id"]]


@pytest.mark.parametrize("change, why", [
    (not_loaded, "loads heron/config/controllers.yaml"), (other_joints, "no joint elbow"), (no_model, "no robot model"),
    (nobody_asks, "asks for joint_trajectory_controller"), (spawned_on_a_condition, "surely spawns")])
def test_a_released_controller_with_a_failed_check_binds_nothing(change, why):
    match, _ = arm(change)
    assert match["level"] == "L1" and why in match["why"] and "release" not in match


def moved_by(*hardware):
    """ros2_control hands the shoulder to this hardware, as the robot model says."""
    def change(facts):
        facts["facts"].append({"id": "shoulder.actuator", "kind": "actuator", "value": "shoulder", "of": "shoulder.joint",
                               "status": "confirmed", "commands": ["position"], "states": [], "hardware": list(hardware),
                               "sources": [source(40, '<joint name="shoulder">', "heron/urdf/heron.urdf", "code_line")]})
    return change


@pytest.mark.parametrize("hardware", [["mock_components/GenericSystem"], ["gz_ros2_control/GazeboSimSystem"],
                                      ["heron_driver/HeronSystem", "fake_components/GenericSystem"]])
def test_a_controller_of_pretended_motors_binds_nothing(hardware):
    """Of a model that was not expanded all hardware is there, and nobody knows which one runs."""
    match, _ = arm(moved_by(*hardware))
    assert match["level"] == "L1" and "stand-in" in match["why"] and "shoulder" in match["why"]


def test_a_controller_of_real_motors_binds():
    assert arm(moved_by("heron_driver/HeronSystem"))[0]["level"] == arm()[0]["level"] != "L1"


def test_a_broadcaster_that_names_no_joints_tells_of_all_of_them():
    """So it also tells of motors that are a stand-in."""
    facts = heron()
    moved_by("gz_ros2_control/GazeboSimSystem")(facts)
    assert "shoulder" in checks.motors(facts, "joint_state_broadcaster")


def own_copy(facts, version="4.40.0"):
    facts["packages"].append(facts["packages"][0] | {"name": "joint_trajectory_controller", "version": version})


def test_the_robots_own_copy_of_a_released_package_is_never_exact():
    match, _ = arm(own_copy)
    assert match["level"] == "L3" and "own copy" in match["tried"][0]["why"]
    match, _ = arm(lambda facts: own_copy(facts, "2.30.0"))
    assert match["level"] == "L1" and "2.30.0" in match["why"]


def test_the_name_follows_the_namespace_and_the_renames_of_the_manager():
    def change(facts):
        entry(facts, "ros2_control_node").update(namespace="left", renames=[
            {"from": "~/follow_joint_trajectory", "to": "/go", "source": source(7, "remap", "heron/launch/heron.launch.py")}])
    assert arm(change)[0]["endpoint"]["name"] == "/go"
    assert arm(lambda facts: entry(facts, "ros2_control_node").update(namespace="left"))[0]["endpoint"]["name"] == (
        "/left/arm_controller/follow_joint_trajectory")


@pytest.mark.parametrize("ros_distro, why", [("humble", "runs ROS 2 humble"), (None, "Nobody has said")])
def test_the_released_version_counts_only_for_the_ros_that_the_robot_runs(ros_distro, why):
    match = role(find.match(heron(), library(ARM), "fixed_arm", ros_distro=ros_distro), CONTROL)
    assert match["level"] == "L1" and why in match["why"] and "release" not in match


def test_of_several_controllers_with_the_same_first_problem_the_one_that_is_started_is_shown():
    """xarm_ros2 has one file of controllers for each of its arms. Without a ROS version none of them binds."""
    facts = heron()
    other = [one | {"id": f"a_{one['id']}", "node": one["node"].replace("arm_", "small_arm_"), "name": one["name"].replace("arm_", "small_arm_"),
                    "sources": [one["sources"][0] | {"file": "heron/config/a_small_arm.yaml"}]} for one in facts["facts"][:2]]
    facts["facts"] = other + facts["facts"]
    match = role(find.match(facts, library(ARM), "fixed_arm"), CONTROL)
    assert "Nobody has said" in match["why"] and match["interface"] == ["arm_controller_type.parameter"]


@pytest.mark.parametrize("spawner", [{}, {"hangs_on": [UNCLEAR["id"]]}], ids=["it starts", "it starts on a condition"])
@pytest.mark.parametrize("ros_distro, also_in", [("jazzy", []), (None, []), (None, ["heron/config/a_simulator.yaml"])])
def test_a_controller_that_may_start_is_shown_before_one_that_nothing_starts(ros_distro, also_in, spawner):
    """The demo passes more checks: the arm runs on mock hardware and in a namespace that nobody can read."""
    facts = heron()
    demo = [one | {"id": f"demo_{one['id']}", "node": one["node"].replace("arm_", "demo_"), "name": one["name"].replace("arm_", "demo_"),
                   "sources": [one["sources"][0] | {"file": "heron/config/demo.yaml"}]} for one in facts["facts"][:2]]
    demo[1]["value"] = ["wrist"]
    unloaded = [facts["facts"][0] | {"id": "a_simulator.parameter", "sources": [facts["facts"][0]["sources"][0] | {"file": one}]} for one in also_in]
    facts["facts"] = [*demo, *unloaded, *facts["facts"], entry(facts, "elbow.joint") | {"id": "wrist.joint", "value": "wrist"}]
    facts["unclear"] = [UNCLEAR]
    moved_by("mock_components/GenericSystem")(facts)
    manager = entry(facts, "ros2_control_node")
    facts["launch_nodes"].append(manager | {"id": "demo", "settings": [manager["settings"][0] | {"file": "config/demo.yaml"}]})
    manager["namespace"] = "{ns}"
    entry(facts, "spawner").update(spawner)
    match = role(find.match(facts, library(ARM), "fixed_arm", ros_distro=ros_distro), CONTROL)
    assert match["level"] == "L1" and match["interface"] == [one["id"] for one in unloaded] + ["arm_controller_type.parameter"]


def test_a_driver_that_may_start_is_shown_before_one_that_nothing_starts():
    """The one that starts on a condition fails one check more: its package does not ask for the message."""
    facts = example("facts")
    spare = json.loads(json.dumps([facts["packages"][0], entry(facts, "cmd_vel.topic"), entry(facts, "max_speed.parameter")]).replace(
        "tiny_base", "spare"))
    facts["packages"].append(spare[0])
    facts["facts"] += [one | {"id": f"a_{one['id']}"} for one in spare[1:]]
    on_a_condition(facts)
    not_asked_for(facts)
    brick = example("brick")
    del brick["recognizer"]["context"][0]  # the launch node
    match = role(find.match(facts, library(brick), "wheeled_base"), TWIST)
    assert match["level"] == "L1" and match["interface"] == ["cmd_vel.topic"]


def test_another_version_than_the_brick_knows_is_not_exact():
    old = ARM | {"release": {"package": "joint_trajectory_controller", "versions": "2"}}
    match = role(find.match(heron(), library(old), "fixed_arm", ros_distro="jazzy"), CONTROL)
    assert match["level"] == "L1" and "the brick knows 2" in match["why"]


@pytest.mark.parametrize("version, wanted, fits", [("4.43.1", "4", True), ("40.1", "4", False), ("1.18.0", "1.18", True),
                                                   ("1.1.8", "1.18", False), ("4", "4.43", False)])
def test_a_version_is_compared_part_by_part(version, wanted, fits):
    assert released.fits(version, wanted) is fits


# Values that are not the driver's own.

def follower(facts, launched=True):
    """A second program of the same package with a limit of its own."""
    code = [{"kind": "code_line", "input": "code1", "file": "tiny_base/src/follower.cpp", "lines": [7, 7], "quote": "max_speed"}]
    limit = entry(facts, "max_speed.parameter")
    facts["facts"].append(limit | {"id": "max_speed_3.parameter", "value": 0.1, "node": "follower", "sources": code})
    facts["packages"][0]["programs"].append({"name": "follower", "files": ["tiny_base/src/follower.cpp"], "source": code[0]})


def test_a_limit_of_another_program_is_not_the_drivers():
    match = role(own_driver(follower)[0], TWIST)
    assert match["reads"]["speed_limit"] == ["max_speed.parameter", "max_speed_2.parameter"]

    def only_the_follower_has_it(facts):
        follower(facts)
        facts["facts"] = [one for one in facts["facts"] if one["id"] not in ("max_speed.parameter", "max_speed_2.parameter")]
    match = role(own_driver(only_the_follower_has_it)[0], TWIST)
    assert match["level"] == "L3" and "speed_limit" not in match["reads"]


def test_a_parameter_file_that_no_launch_file_gives_to_the_driver_says_nothing_about_it():
    match = role(own_driver(lambda facts: entry(facts, "tiny_base.tiny_base_node").update(settings=[]))[0], TWIST)
    assert match["reads"]["speed_limit"] == ["max_speed.parameter"]


def test_a_program_that_calls_itself_a_stand_in_binds_nothing():
    def pretend(facts):
        entry(facts, "tiny_base.tiny_base_node")["program"] = "tiny_fake_node"
        for one in facts["packages"][0]["programs"]:
            one["name"] = "tiny_fake_node" if one["name"] == "tiny_base_node" else one["name"]
    match = role(own_driver(pretend)[0], TWIST)
    assert match["level"] == "L1" and "stand-in" in match["why"]


def beside(facts, name="lights", **settings):
    """A second program, in a package of its own, that takes the same speed command."""
    node, topic = entry(facts, "tiny_base.tiny_base_node"), entry(facts, "cmd_vel.topic")
    line = {"kind": "code_line", "input": "code1", "file": f"{name}/src/{name}.cpp", "lines": [5, 5], "quote": name}
    facts["packages"].append(facts["packages"][0] | {"name": name, "source": facts["packages"][0]["source"] | {
        "file": f"{name}/package.xml"}, "programs": [{"name": name, "files": [line["file"]], "source": line}]})
    facts["launch_nodes"].append(node | {"id": name, "package": name, "program": name, "name": name, "settings": []})
    facts["facts"].append(topic | {"id": f"{name}.topic", "package": name, "sources": [line]})
    for setting, value in settings.items():
        facts["facts"].append(entry(facts, "max_speed.parameter") | {
            "id": f"{name}_{setting}.parameter", "name": setting, "value": value, "node": name, "package": name, "sources": [line]})


def timed(facts, value=500):
    """The driver has a time-out under the name that its brick reads."""
    entry(facts, "command_timeout.parameter").update(name="command_timeout_ms", value=value)


def described(change, *bricks, **intake):
    facts = example("facts")
    change(facts)
    bricks = library(*(bricks or [example("brick")]))
    found = find.match(facts, bricks, "wheeled_base", intake)
    package = manifest.describe(facts, found, bricks, "rover-01", "wheeled_base")
    return role(found, TWIST), {one["id"]: one for one in package["facts"]}, {one["id"] for one in package["gaps"]}


def test_a_value_counts_only_when_every_program_that_takes_the_command_has_it():
    def change(facts):
        timed(facts)
        beside(facts, command_timeout_ms=900)
    match, facts, _ = described(change)
    assert match["reads"]["command_timeout"] == ["command_timeout.parameter", "lights_command_timeout_ms.parameter"]
    assert "speed_limit" not in match["reads"] and facts["base.command_timeout"]["status"] == "conflict"


def test_a_program_that_fits_no_brick_may_still_be_the_one_that_drives():
    picky = example("brick")
    picky["recognizer"]["context"].append({"in": "facts", "kind": "parameter", "name": "max_speed", "package": "$package"})
    facts = example("facts")
    beside(facts, command_timeout_ms=500)
    match = role(find.match(facts, library(picky), "wheeled_base"), TWIST)
    assert (match["level"], match["reads"]) == ("L3", {})


def test_the_same_time_out_twice_is_not_sure_when_a_launch_file_switches_one_off():
    def change(facts):
        timed(facts)
        beside(facts, command_timeout_ms=500)
        facts["launch_nodes"][-1]["settings"] = [{"name": "command_timeout_ms", "value": 0, "source": source(9, "timeout: 0")}]
    _, facts, gaps = described(change)
    assert facts["base.command_timeout"]["status"] == "conflict" and "conflict.base.command_timeout" in gaps


@pytest.mark.parametrize("last, sure", [({}, False), ({"file": "robots/burger.yaml"}, False),
                                        ({"name": "command_timeout_ms", "value": 250}, True)])
def test_after_a_parameter_file_that_nobody_can_read_a_value_is_open_until_a_later_line_sets_it(last, sure):
    def change(facts):
        timed(facts)
        settings = entry(facts, "tiny_base.tiny_base_node")["settings"]
        settings += [{"source": source(9, "parameters=[model_file]")}, last | {"source": source(10, "last")}]
    fact = described(change)[1]["base.command_timeout"]
    assert (fact["status"] != "conflict") is sure and (not sure or fact["value"] == 0.25)


def passing(facts, limit=2.0):
    """A filter in front of the driver: it takes /raw_cmd_vel and sends /tiny/cmd_vel."""
    timed(facts)
    beside(facts, "filter", max_speed=limit)
    topic = facts["facts"][-2]
    facts["facts"].append(topic | {"id": "out.topic", "value": "/tiny/cmd_vel", "direction": "publishes"})
    topic["value"] = "/raw_cmd_vel"
    facts["launch_nodes"][-1]["renames"] = []


NO_SENDER = example("brick")
NO_SENDER["recognizer"]["never"] = []  # the example refuses a package that sends commands on, as a filter does


@pytest.mark.parametrize("limit, lowest", [(2.0, 0.25), (0.1, 0.1)])
def test_the_lower_limit_counts_wherever_it_stands_on_the_way_of_a_command(limit, lowest):
    match, facts, gaps = described(lambda facts: passing(facts, limit), NO_SENDER, command_entry="/raw_cmd_vel")
    assert match["interface"] == ["filter.topic"] and match["behind"][0]["interface"] == ["cmd_vel.topic"]
    assert list(match["behind"][0]["reads"]) == ["speed_limit"]  # its time-out says nothing about the filter's
    assert facts["base.speed_limit"]["value"] == lowest and "command_timeout" not in match["reads"]
    assert facts["base.speed_limit"]["derived_from"]["rule"] == "min_of_sources" and "missing.base.command_timeout" in gaps


def test_the_place_that_a_person_names_behind_the_filter_has_only_its_own_limit():
    match, facts, _ = described(passing, NO_SENDER, command_entry="/tiny/cmd_vel")
    assert "behind" not in match and facts["base.speed_limit"]["value"] == 0.25


def test_a_parameter_file_is_found_under_the_name_of_its_package():
    """The package stands at the top of the repository, so its folder does not carry its name."""
    def change(facts, named="tiny_base/config/tiny_base.yaml"):
        facts["packages"][0]["source"] = facts["packages"][0]["source"] | {"file": "package.xml"}
        value = entry(facts, "max_speed_2.parameter")
        value["sources"] = [value["sources"][0] | {"file": "config/tiny_base.yaml"}]
        for setting in entry(facts, "tiny_base.tiny_base_node")["settings"]:
            if "file" in setting:
                setting["file"] = named
    assert "max_speed_2.parameter" in role(own_driver(change)[0], TWIST)["reads"]["speed_limit"]
    other = role(own_driver(lambda facts: change(facts, "other_base/config/tiny_base.yaml"))[0], TWIST)
    assert "max_speed_2.parameter" not in other["reads"]["speed_limit"]


def test_a_stand_in_is_known_by_its_source_file_too():
    def pretend(facts):
        for one in facts["packages"][0]["programs"]:
            one["files"] = [file.replace(one["name"], f"{one['name']}_sim") for file in one["files"]]
        for one in facts["facts"]:
            one["sources"] = [line | {"file": line["file"].replace("tiny_base_node.cpp", "tiny_base_node_sim.cpp")}
                              if "file" in line else line for line in one["sources"]]
    assert "stand-in" in role(own_driver(pretend)[0], TWIST)["why"]


@pytest.mark.parametrize("name", [
    "simple_driver", "stubborn", "contest_base", "signal_node", "fault_monitor", "sim7600_modem", "simultaneous_localization",
    "virtual_bumper_driver", "virtual_wall_filter", "virtualwall", "null_space_controller", "nullspace", "test_bench_arm", "test_stand"])
def test_other_words_are_no_stand_in(name):
    assert not checks.PRETENDS.search(name)


@pytest.mark.parametrize("name", [
    "fake_base", "mock_components/GenericSystem", "dummy_driver", "robot_simulator", "simulated_arm", "gazebo_ros2_control",
    "emulator", "virtual_robot", "virtual_tm12", "pretend_arm", "webots_driver", "mujoco_ros2_control", "base_sim", "robosim",
    "sim_base", "driver_stub", "stubs", "test_node", "tests", "gz_ros2_control", "ign_bridge", "ignition", "px4_sitl", "hitl",
    "hil_driver", "null_driver", "noop"])
def test_each_word_of_a_stand_in_counts(name):
    """One name for each word of the list, so that none can go without a red test."""
    assert checks.PRETENDS.search(name)


# Several setups in one repository.

def other_launch_file(facts):
    node = entry(facts, "tiny_base.tiny_base_node")
    facts["launch_nodes"].append({"id": "sim.viewer", "what": "node", "package": "viewer", "program": "viewer", "settings": [],
                                  "renames": [], "source": node["source"] | {"file": "tiny_base/launch/sim.launch.py"}})


def test_with_two_launch_files_nothing_starts_until_a_setup_is_picked():
    without_launch = example("brick")
    del without_launch["recognizer"]["context"][0]
    facts = example("facts")
    other_launch_file(facts)
    match = role(find.match(facts, library(without_launch), "wheeled_base"), TWIST)
    assert match["level"] == "L1" and "nobody has picked" in match["why"]


def test_a_launch_file_that_another_one_includes_is_no_second_setup():
    def change(facts):
        other_launch_file(facts)
        node = entry(facts, "tiny_base.tiny_base_node")
        facts["launch_nodes"].append({"id": "sim.include", "what": "include", "file": "launch/tiny_base.launch.py",
                                      "settings": [], "renames": [],
                                      "source": node["source"] | {"file": "tiny_base/launch/sim.launch.py"}})
    assert role(own_driver(change)[0], TWIST)["level"] == "L3"


def test_after_the_pick_every_launch_file_that_is_left_starts():
    def change(facts):
        other_launch_file(facts)
        facts["picked"] = True
        picked = entry(facts, "tiny_base.tiny_base_node")
        facts["inputs"].append({"id": "expanded1", "kind": "code", "path": "tiny_base/launch/tiny_base.launch.py",
                                "content_hash": "sha256:" + "5" * 64,
                                "recipe": {"made_from": ["code1"], "program": "launch", "version": "1", "arguments": {}}})
        facts["launch_nodes"].append(json.loads(json.dumps(picked)) | {"id": "walked.tiny_base", "source": picked["source"] | {
            "input": "expanded1", "file": "result.json"}})
    assert role(own_driver(change)[0], TWIST)["level"] == "L3"


# A released driver that a launch file starts, and firmware.

DRIVER = example("brick") | {
    "id": "sensor.driver_image", "role": "sensor.color_image", "bodies": ["fixed_arm"], "reads": [],
    "recognizer": {"interface": {"in": "launch_nodes", "package": "usb_cam", "program": "usb_cam_node_exe"},
                   "context": [], "never": []},
    "release": {"package": "usb_cam", "versions": "0"},
    "endpoint": {"kind": "topic", "name": "image_raw", "direction": "publishes", "message_type": "sensor_msgs/msg/Image",
                 "source": example("brick")["seen_in"][0]}}


def driver(depends=True, **node):
    facts = heron()
    facts["launch_nodes"].append(entry(facts, "spawner") | {"id": "cam", "package": "usb_cam", "program": "usb_cam_node_exe",
                                                            "name": "cam"} | node)
    if depends:
        depend = facts["packages"][0]["depends"]
        depend.append(depend[0] | {"name": "usb_cam"})
    return next((one for one in find.match(facts, library(DRIVER, needs=["sensor.color_image"]), "fixed_arm", ros_distro="jazzy")["matches"]))


def test_a_released_driver_is_exact_under_the_name_of_its_launch_entry():
    match = driver(namespace="wrist", renames=[{"from": "image_raw", "to": "picture", "source": source(9, "remap")}])
    assert (match["level"], match["endpoint"]["name"]) == ("L4", "/wrist/picture")
    assert [one["file"] for one in match["evidence"]] == ["heron/launch/heron.launch.py"]


def test_a_released_driver_that_nobody_asks_for_or_that_may_not_start_binds_nothing():
    match = driver(depends=False)
    assert match["level"] == "L1" and "asks for usb_cam" in match["why"]
    assert driver(namespace="{side}")["level"] == "L1"


FIRMWARE = example("brick") | {
    "id": "flight.setpoint", "role": "base.velocity_command", "bodies": ["multirotor"], "reads": [],
    "recognizer": {"interface": {"in": "facts", "kind": "parameter", "name": "MPC_XY_VEL_MAX"}, "context": [], "never": []},
    "release": {"package": "PX4", "versions": "1.18"},
    "endpoint": {"kind": "mavlink_message", "name": "SET_POSITION_TARGET_LOCAL_NED", "source": example("brick")["seen_in"][0]}}


@pytest.mark.parametrize("firmware, level, why", [
    ({"autopilot": "px4", "version": "1.18.0"}, "L3", "every check"), ({"autopilot": "px4", "version": "1.17.2"}, "L1", "1.17.2"),
    ({"autopilot": "ardupilot", "version": "1.18.0"}, "L1", "which version of PX4"), ({}, "L1", "which version of PX4")])
def test_firmware_counts_only_with_the_version_that_a_person_gave(firmware, level, why):
    facts = heron()
    facts["facts"].append(entry(facts, "joints.parameter") | {"id": "mpc.parameter", "name": "MPC_XY_VEL_MAX", "value": 1.0})
    match = role(find.match(facts, library(FIRMWARE), "multirotor", {"firmware": firmware}), TWIST)
    assert match["level"] == level and why in match["why"] and "release" not in match


@pytest.mark.parametrize("autopilot, why", [("px4", "export of its parameters"), ("ardupilot", "No code that surely starts"), (None, "No code that surely starts")])
def test_a_px4_drone_without_its_export_is_told_that_the_export_is_missing(autopilot, why):
    asks = json.loads(json.dumps(FIRMWARE)) | {"id": "z.setpoint"}
    asks["recognizer"]["interface"]["export"] = True
    intake = {"firmware": {"autopilot": autopilot, "version": "1.18.0"}} if autopilot else {}
    match = role(find.match(heron(), library(FIRMWARE, asks, needs=[TWIST]), "multirotor", intake), TWIST)
    assert match["level"] == "L0" and why in match["why"]
