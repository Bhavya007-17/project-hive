"""Launch files in which an action gets to what the file gives back by a longer way, or only looks as if it did."""

import os

import pytest

from .test_break_held_out import XML, launched, said
from .test_break_second_round import HEAD, sure

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
OWN = "Node(package='own', executable='own', name='{}')"


@pytest.mark.parametrize("text", [
    "def generate_launch_description():\n    first = " + OWN.format("first") + "\n"
    "    def later(context):\n        return [first]\n"
    "    return LaunchDescription([OpaqueFunction(function=later)])\n",
    "def generate_launch_description():\n    if 1:\n        node = " + OWN.format("first") + "\n"
    "    else:\n        node = " + OWN.format("other") + "\n    return LaunchDescription([node])\n",
], ids=["a function inside reads it", "one of two branches"])
def test_a_node_that_gets_there_is_not_asked_about(tmp_path, text):
    facts = launched(HEAD + text, tmp_path)
    assert [one for one in facts["launch_nodes"] if one.get("name") == "first"]  # under an `if` it hangs on that
    assert not [one for one in facts["unclear"] if one["id"].startswith("started_")]


TWO = "    first = " + OWN.format("first") + "\n    second = " + OWN.format("second") + "\n"


@pytest.mark.parametrize("text", [
    "def generate_launch_description():\n" + TWO + "    nodes = [first, second]\n    nodes.remove(second)\n"
    "    return LaunchDescription(nodes)\n",
    "def generate_launch_description():\n" + TWO + "    nodes = [first, second]\n    return LaunchDescription(nodes[:1])\n",
    "def generate_launch_description():\n" + TWO + "    nodes = {'a': first, 'b': second}\n"
    "    return LaunchDescription([nodes['a']])\n",
    "def make(side):\n    return " + OWN.format("second") + "\n\n\n"
    "def generate_launch_description():\n    return LaunchDescription([make('left'), make('right')])\n",
], ids=["removed", "a slice", "one by its name", "a function called twice"])
def test_what_is_not_plainly_started_is_asked_about(tmp_path, text):
    facts = launched(HEAD + text, tmp_path)
    assert "second" not in sure(facts)
    assert [one for one in facts["unclear"] if one["id"].startswith("started_")]


@pytest.mark.parametrize("written", ["1e3", "on"])
def test_a_value_in_xml_that_yaml_reads_another_way_is_not_a_fact(tmp_path, written):
    text = XML.format(f'  <node pkg="own" exec="own" name="own">\n    <param name="port" value="{written}" />\n  </node>')
    facts = launched(text, tmp_path, "own.launch.xml")
    values = [one.get("value") for node in facts["launch_nodes"] for one in node["settings"] if one.get("name") == "port"]
    assert values in ([None], [True]) and (values == [True] or said(facts, "own.launch.xml", 3))
