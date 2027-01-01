"""Who gets the parameter file in which a controller stands. A controller may say its type in its own section, as the files of
ros2_control_demos do: the manager never looks there, only the spawner that is given the file hands it on (spawner.py:491-495
of controller_manager, jazzy)."""

import pytest

from hive_composer.describe import startup
from hive_composer.match import find

from .test_match import ARM, CONTROL, entry, heron, library, role

FILE = "heron/config/controllers.yaml"


def own_type(*arguments, manager=False):
    """The arm of test_match, with the type in the section of the controller."""
    facts = heron()
    entry(facts, "arm_controller_type.parameter").update(name="type", node="arm_controller")
    entry(facts, "spawner")["arguments"] = list(arguments)
    if not manager:
        entry(facts, "ros2_control_node")["settings"] = []
    return facts


def matched(facts):
    return role(find.match(facts, library(ARM), "fixed_arm", ros_distro="jazzy"), CONTROL)


@pytest.mark.parametrize("manager", [False, True], ids=["only the spawner gets the file", "the manager gets it too"])
@pytest.mark.parametrize("flag", ["--param-file", "-p"])
def test_the_spawner_of_the_controller_hands_its_type_on(flag, manager):
    facts = own_type("arm_controller", flag, FILE, manager=manager)
    usual = matched(heron())
    match = matched(facts)
    assert (match["level"], match.get("endpoint")) == (usual["level"], usual.get("endpoint"))
    assert startup.joints_of(facts, match) == ["shoulder", "elbow"]


@pytest.mark.parametrize("arguments, manager", [
    (("arm_controller",), True), (("arm_controller", "--param-file", "heron/config/other.yaml"), True),
    (("gripper", "--param-file", FILE), True), (("gripper", "--param-file", FILE), False),
], ids=["only the manager gets the file", "the spawner gets another file", "the spawner of another controller",
        "the spawner of another controller alone"])
def test_a_type_that_nobody_hands_on_is_not_known(arguments, manager):
    match = matched(own_type(*arguments, manager=manager))
    assert match["level"] not in ("L3", "L4")
    assert f"No spawner of arm_controller that surely starts finds its type in {FILE}." in match["why"] or not manager


@pytest.mark.parametrize("arguments, loads", [
    (["arm_controller", "--param-file", FILE], True), (["arm_controller", f"--param-file={FILE}"], True), (["arm_controller", "-p", FILE], True),
    (["arm_controller", "--compare", FILE], False), ([FILE], False),
])
@pytest.mark.parametrize("program", ["spawner", "plot_limits"])
def test_only_the_option_of_a_spawner_loads_settings(arguments, loads, program):
    """A tool that plots or writes such a file loads nothing."""
    facts = own_type(*arguments)
    spawner = entry(facts, "spawner")
    spawner.update(program=program, package="controller_manager" if program == "spawner" else "heron")
    source = entry(facts, "joints.parameter")["sources"][0]
    assert startup.loading(facts, source) == ([spawner] if loads and program == "spawner" else [])


def test_the_name_of_the_controller_comes_from_the_manager_and_not_from_its_spawner():
    facts = own_type("arm_controller", "-p", FILE, "-c", "/left/controller_manager", manager=True)
    entry(facts, "ros2_control_node")["namespace"] = "/left"
    entry(facts, "arm_controller_type.parameter")["node_path"] = "/**/arm_controller"
    assert matched(facts)["endpoint"]["name"] == "/left/arm_controller/follow_joint_trajectory"


@pytest.mark.parametrize("words, name", [
    (["-c", "/controller_manager"], "/arm_controller/follow_joint_trajectory"), ([], "/arm_controller/follow_joint_trajectory"),
    (["-c", "/left/controller_manager"], None), (["--controller-manager", "left/controller_manager"], None),
    (["--controller-manager=/left/controller_manager"], None), (["-c", "{manager}"], None),
])
def test_without_a_manager_the_spawner_says_where_the_controller_runs(words, name):
    """A simulator can start the manager. The spawner runs in its own namespace, and the controller in that of the manager."""
    facts = own_type("arm_controller", "-p", FILE, *words)
    entry(facts, "arm_controller_type.parameter")["node_path"] = "/**/arm_controller"
    facts["launch_nodes"].remove(entry(facts, "ros2_control_node"))
    match = matched(facts)
    assert name == match.get("endpoint", {}).get("name") if name else match["level"] not in ("L3", "L4")
    assert name or "Its name at run time is not settled." in match["why"]


def placed(space, key, *words, manager=None):
    """The same arm with its spawner in a namespace, this key above the type, and a manager in a namespace, or none."""
    facts = own_type("arm_controller", "-p", FILE, *words)
    entry(facts, "spawner")["namespace"] = space or "/"
    entry(facts, "arm_controller_type.parameter").update({"node_path": key} if "/" in key else {})
    if manager is None:
        facts["launch_nodes"].remove(entry(facts, "ros2_control_node"))
    else:
        entry(facts, "ros2_control_node")["namespace"] = manager or "/"
    return matched(facts)


ANY, LEFT = "/**/arm_controller", "/left/arm_controller"


@pytest.mark.parametrize("space, key, words, manager, name", [
    ("", "arm_controller", [], "", "/arm_controller"),
    ("", ANY, [], "", "/arm_controller"),
    ("left", LEFT, [], "left", LEFT),
    ("/left", ANY, [], "/left", LEFT),
    ("left", "/**/left/arm_controller", ["-c", "controller_manager"], "left", LEFT),
    ("left", LEFT, ["-c", "/left/controller_manager"], "left", LEFT),
    ("", LEFT, ["-n", "left"], "left", LEFT),
    ("", LEFT, ["--namespace=left"], None, LEFT),
    ("left", LEFT, [], None, LEFT),
])
def test_a_spawner_asks_the_manager_of_its_namespace(space, key, words, manager, name):
    match = placed(space, key, *words, manager=manager)
    assert match["level"] == matched(heron())["level"]
    assert match["endpoint"]["name"] == f"{name}/follow_joint_trajectory"


@pytest.mark.parametrize("space, key, words, manager", [
    ("left", ANY, ["-c", "/controller_manager"], None),
    ("left", ANY, [], ""), ("", ANY, ["-n", "left"], ""), ("", "arm_controller", ["-c", "/right/controller_manager"], ""),
    ("left", "arm_controller", [], "left"), ("", LEFT, [], ""), ("left", "left/arm_controller", [], "left"),
    ("{side}", LEFT, [], "left"), ("", LEFT, ["-c", "/left/controller_manager"], "left"),
], ids=["the manager is at the root and nobody shows it", "the spawner asks in its own namespace", "the same by -n", "it asks another manager",
        "a section without the namespace", "a section of another namespace", "a section inside of another one",
        "a namespace that nobody can read", "a section that fits the controller and not the spawner"])
def test_a_spawner_that_asks_elsewhere_or_finds_no_section_makes_no_controller(space, key, words, manager):
    assert placed(space, key, *words, manager=manager)["level"] not in ("L3", "L4")


def second(facts, value, file=FILE):
    """One more type in a section of the arm's controller."""
    one = entry(facts, "arm_controller_type.parameter")
    facts["facts"].append(one | {"id": "second.parameter", "name": "type", "node": "arm_controller", "value": value,
                                 "sources": [one["sources"][0] | {"file": file}]})
    return facts


def test_a_spawner_writes_its_type_over_the_one_of_the_manager():
    facts = heron()
    entry(facts, "spawner")["arguments"] += ["-p", FILE]
    usual = matched(facts)
    assert usual["level"] == matched(heron())["level"]
    match = matched(second(facts, "own/Other"))
    assert match["level"] not in ("L3", "L4")
    assert "own/Other" in match["why"]


def test_two_files_with_two_types_leave_the_type_open():
    other = "heron/config/other.yaml"
    facts = second(own_type("arm_controller", "-p", other, "-p", FILE), "own/Other", other)
    assert matched(facts)["level"] not in ("L3", "L4")
    same = second(own_type("arm_controller", "-p", other, "-p", FILE), "joint_trajectory_controller/JointTrajectoryController", other)
    assert matched(same)["level"] == matched(heron())["level"]
    assert matched(second(own_type("arm_controller", "-p", FILE), "own/Other", other))["level"] == matched(heron())["level"]


def test_a_spawner_without_arguments_ends_nothing():
    facts = own_type("arm_controller", "-p", FILE)
    spawner = entry(facts, "spawner")
    del spawner["arguments"]
    spawner["settings"] = [{"file": "config/controllers.yaml", "source": spawner["source"]}]
    assert matched(facts)["level"] not in ("L3", "L4")
    facts["launch_nodes"].remove(entry(facts, "ros2_control_node"))
    assert matched(facts)["level"] not in ("L3", "L4")


@pytest.mark.parametrize("space, words, manager", [
    ("", ["-c", "/right/controller_manager"], ""), ("right", [], ""), ("", ["-n", "right"], ""), ("", [], "left"),
    ("", ["-c", "{manager}"], ""), ("{side}", [], ""),
], ids=["it asks another manager", "it stands in another namespace", "the same by -n", "the manager stands in a namespace",
        "a manager that nobody can read", "a namespace that nobody can read"])
def test_a_spawner_that_asks_another_manager_activates_nothing_in_this_one(space, words, manager):
    """Here the manager has the type in its own file, so only the spawner can say whether the controller runs there."""
    facts = heron()
    entry(facts, "spawner").update(arguments=["arm_controller", *words], namespace=space or "/")
    entry(facts, "ros2_control_node")["namespace"] = manager or "/"
    assert matched(facts)["level"] not in ("L3", "L4")
    entry(facts, "spawner").update(arguments=["arm_controller"], namespace=manager or "/")
    assert matched(facts)["level"] == matched(heron())["level"]


@pytest.mark.parametrize("file", ["{LaunchConfiguration('f')}", "other_package/config/arm.yaml"])
@pytest.mark.parametrize("own", [True, False], ids=["its own section has the type", "the manager has the type"])
def test_a_file_that_nobody_read_may_hold_another_type(file, own):
    facts = own_type("arm_controller", "-p", file, "-p", FILE) if own else heron()
    if not own:
        entry(facts, "spawner")["arguments"] += ["-p", file]
    match = matched(facts)
    assert match["level"] not in ("L3", "L4") and file in match["why"]


@pytest.mark.parametrize("words, same", [(["-p", FILE], False), ([], True)], ids=["the spawner gets the file", "only the manager gets it"])
def test_a_type_for_all_nodes_wins_over_the_one_of_the_manager(words, same):
    """The spawner looks there too (controller_manager_services.py, jazzy). The manager itself never does."""
    facts = heron()
    entry(facts, "spawner")["arguments"] = ["arm_controller", *words]
    usual = entry(facts, "arm_controller_type.parameter")
    facts["facts"].append(usual | {"id": "type.parameter", "name": "type", "node": "**", "value": "own/Other"})
    match = matched(facts)
    assert (match["level"] == matched(heron())["level"]) is same
    assert same or "own/Other" in match["why"]
