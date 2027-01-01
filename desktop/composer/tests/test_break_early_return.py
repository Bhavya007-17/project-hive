"""A node behind an early `return`, or in a function that the launch calls only under a condition, does not surely start.

Both stand in real launch files: a sensor that is off in its settings file ends the function before its node is given back."""

import os

import pytest

from .test_break_held_out import launched
from .test_break_second_round import HEAD, sure

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
NODE = "Node(package='own', executable='own', name='{}')"
START = "def generate_launch_description():\n"
SETUP = START + "    return LaunchDescription([OpaqueFunction(function=setup)])\n"
MAKES = f"def setup(context):\n    return [{NODE.format('first')}]\n\n\n"


@pytest.mark.parametrize("text", [
    START + f"    if not active:\n        return LaunchDescription([])\n    first = {NODE.format('first')}\n    return LaunchDescription([first])\n",
    START + f"    first = {NODE.format('first')}\n    if not active:\n        return LaunchDescription()\n    return LaunchDescription([first])\n",
    f"def setup(context):\n    if sim == 'true':\n        return [{NODE.format('second')}]\n    return [{NODE.format('first')}]\n\n\n" + SETUP,
    MAKES + START + "    return LaunchDescription([OpaqueFunction(function=setup, condition=IfCondition('false'))])\n",
    MAKES + START + "    made = LaunchDescription()\n    if sim:\n        made.add_action(OpaqueFunction(function=setup))\n    return made\n",
], ids=["off in the settings", "built before the return", "one of two in a setup function", "a function with a condition", "a function under an if"])
def test_a_node_that_a_condition_can_leave_out_is_not_sure(tmp_path, text):
    facts = launched(HEAD + text, tmp_path)
    assert "first" in {one.get("name") for one in facts["launch_nodes"]}
    assert sure(facts) == set()


@pytest.mark.parametrize("text", [
    START + f"    if not found:\n        raise RuntimeError('no robot')\n    return LaunchDescription([{NODE.format('first')}])\n",
    START + f"    def port():\n        if usb:\n            return 'a'\n        return 'b'\n\n    return LaunchDescription([{NODE.format('first')}])\n",
    "def port():\n    if usb:\n        return 'a'\n    return 'b'\n\n\n" + START + f"    return LaunchDescription([{NODE.format('first')}])\n",
], ids=["a stop with an error", "a return of a function inside", "a return of another function"])
def test_a_return_that_leaves_nothing_out_keeps_it_sure(tmp_path, text):
    assert sure(launched(HEAD + text, tmp_path)) == {"first"}
