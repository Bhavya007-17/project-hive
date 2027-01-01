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
    assert f"No spawner of arm_controller that surely starts is given {FILE}, where its type stands." in match["why"] or not manager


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
    assert matched(facts)["endpoint"]["name"] == "/left/arm_controller/follow_joint_trajectory"


@pytest.mark.parametrize("words, name", [
    (["-c", "/controller_manager"], "/arm_controller/follow_joint_trajectory"), ([], "/arm_controller/follow_joint_trajectory"),
    (["-c", "/left/controller_manager"], None), (["--controller-manager", "left/controller_manager"], None),
    (["--controller-manager=/left/controller_manager"], None), (["-c", "{manager}"], None),
])
def test_without_a_manager_the_spawner_says_where_the_controller_runs(words, name):
    """A simulator can start the manager. The spawner runs in its own namespace, and the controller in that of the manager."""
    facts = own_type("arm_controller", "-p", FILE, *words)
    facts["launch_nodes"].remove(entry(facts, "ros2_control_node"))
    match = matched(facts)
    assert name == match.get("endpoint", {}).get("name") if name else match["level"] not in ("L3", "L4")
    assert name or "Its name at run time is not settled." in match["why"]
