"""Launch files that start a controller with the command line of ros2_control instead of its spawner."""

import pytest

from hive_composer.describe import startup
from hive_composer.read import launch
from hive_composer.read.code import File
from hive_composer.read.items import Found

HEAD = "def generate_launch_description():\n    sim = LaunchConfiguration('sim')\n"
LOADS = "'ros2', 'control', 'load_controller'"
WORDS = "ros2 control load_controller --set-state active diff_cont"


def read(text, name="a.launch.py", head=HEAD):
    found = Found()
    launch.read(File("code1", name, (head + text).encode()), "mower", found)
    return found


def spawned(found):
    nodes = [{"what": one.what, "package": one.package, "program": one.executable, "arguments": list(one.arguments), "source": one.source,
              **({"hangs_on": "x"} if one.condition else {})} for one in found.launch]
    return startup.spawned({"facts": [], "launch_nodes": nodes}, "diff_cont")


COMMANDS = {
    f"[{LOADS}, '--set-state', 'active', 'diff_cont']": True,
    f"[{LOADS}, 'diff_cont', '--set-state=active']": True,
    f"[{LOADS}, 'diff_cont', '-c', '/own/controller_manager', '--set-state', 'active']": True,
    f"['{WORDS}'], shell=True": True,
    f"['bash', '-c', '{WORDS}']": True,
    f"['/bin/sh', '-ec', '{WORDS}']": True,
    f"'{WORDS}'.split()": True,
    "['/opt/ros/jazzy/bin/ros2 control load_controller --set-state active diff_cont'], shell=True": True,
    f"[{LOADS}, '--set-state', 'start', 'diff_cont']": True,  # before Humble
    f"[{LOADS}, 'diff_cont']": False,  # loaded, and nothing switches it on
    f"[{LOADS}, '--set-state', 'inactive', 'diff_cont']": False,
    f"[{LOADS}, '--set-state', 'active', 'other_cont']": False,
    f"[{LOADS}, '--set-state', 'active', LaunchConfiguration('diff_cont')]": None,
    f"[{LOADS}, '--set-state', LaunchConfiguration('active'), 'diff_cont']": None,
}


@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_that_loads_a_controller_counts_as_its_spawner(command):
    found = read(f"    return LaunchDescription([ExecuteProcess(cmd={command})])\n")
    assert spawned(found) is COMMANDS[command] and not found.gaps


def test_such_a_command_behind_a_condition_loads_nothing_for_sure():
    found = read(f"    return LaunchDescription([ExecuteProcess(condition=IfCondition(sim), cmd=[{LOADS}, "
                 "'--set-state', 'active', 'diff_cont'])])\n")
    assert spawned(found) is False and found.launch[0].condition


@pytest.mark.parametrize("name, text", [
    ("a.launch.xml", f'<launch><executable cmd="{WORDS}"/></launch>'),
    ("a.launch.yaml", f"launch:\n- executable:\n    cmd: {WORDS}\n"),
])
def test_such_a_command_in_xml_and_yaml(name, text):
    assert spawned(read(text, name, "")) is True


def test_such_a_command_in_xml_behind_a_condition():
    found = read(f'<launch><group if="$(var sim)"><executable cmd="{WORDS}"/></group></launch>', "a.launch.xml", "")
    assert spawned(found) is False and found.launch[0].condition


@pytest.mark.parametrize("actions", ["RegisterEventHandler(OnShutdown(on_shutdown=[load]))",
                                     "GroupAction([RegisterEventHandler(event_handler=OnShutdown(on_shutdown=load))])"])
def test_such_a_command_at_shutdown_loads_nothing_for_sure(actions):
    found = read(f"    load = ExecuteProcess(cmd={WORDS!r}.split())\n    return LaunchDescription([{actions}])\n")
    assert spawned(found) is False and found.launch[0].condition


OTHER, OFF = WORDS.replace("diff_cont", "other_cont"), WORDS.replace(" active", " inactive")


@pytest.mark.parametrize("command", [
    "['ros2', 'control', 'list_controllers']", "['echo', 'load_controller', 'diff_cont']", f"['echo', '{WORDS}']",
    *(f"['{words}'], shell=True" for words in (
        f"{OTHER} && {OFF}", f"{OTHER}; {OFF}", f"{WORDS} && {OFF}", f"{WORDS} && ./start_base.sh", f"true || {WORDS}", f"true # {WORDS}",
        f'[ -n "$ARM" ] && {WORDS}', f"{WORDS} $MORE")),
    f"['bash', '-c', '{OTHER} && {OFF}']", f"['bash', '-c', *'{WORDS}'.split()]", f"[prefix, {LOADS}, '--set-state', 'active', 'diff_cont']"])
def test_any_other_command_stays_a_program_that_was_not_read(command):
    found = read(f"    return LaunchDescription([ExecuteProcess(cmd={command})])\n")
    assert not found.launch and len(found.gaps) == 1
