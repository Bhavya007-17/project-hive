"""Which file a walked launch file means. The sandbox says it exactly, so nothing that only looks alike may count."""

import json
import random
from pathlib import Path

import pytest
from hive_composer.describe import startup


def source(place, file, kind="param_file"):
    return {"kind": kind, "input": place, "file": file, "lines": [1, 1], "quote": "x"}


def robot(*nodes, files, packages=()):
    """`nodes` are (expanded input, node name, the file it gets), `files` are (input, file, value of `speed`)."""
    walked = {one[0] for one in nodes}
    return {
        "inputs": [{"id": "code1"}, {"id": "code2"}, *({"id": one, "recipe": {}} for one in sorted(walked))],
        "packages": [{"name": name, "programs": [], "source": source("code1", f"{folder}package.xml")}
                     for name, folder in packages],
        "facts": [{"id": f"speed_{at}.parameter", "kind": "parameter", "name": "speed", "node": "/**", "value": value,
                   "status": "confirmed", "sources": [source(place, file)]} for at, (place, file, value) in enumerate(files)],
        "launch_nodes": [{"id": f"own.{name}", "what": "node", "package": "own", "program": name, "name": name,
                          "renames": [], "source": source(place, "result.json", "launch_file"),
                          "settings": [{"file": file, "source": source(place, "result.json", "launch_file")}]}
                         for place, name, file in nodes],
        "unclear": []}


def values(facts):
    """What each node gets as `speed`."""
    return {node["name"]: [one.value for one in startup.values_of(facts | {"launch_nodes": [node]}, facts["facts"]) or []]
            for node in facts["launch_nodes"]}


def test_two_launch_files_that_each_wrote_a_file_of_the_same_name_keep_their_own():
    facts = robot(("expanded1", "front", "params_1.yaml"), ("expanded2", "rear", "params_1.yaml"),
                  files=[("expanded1", "params_1.yaml", 0.2), ("expanded2", "params_1.yaml", 0.9)])
    assert values(facts) == {"front": [0.2], "rear": [0.9]}


def test_the_same_path_in_two_repositories_is_two_files():
    facts = robot(("expanded1", "front", "code2/own/config/base.yaml"),
                  files=[("code1", "own/config/base.yaml", 0.2), ("code2", "own/config/base.yaml", 0.9)])
    assert values(facts) == {"front": [0.9]}


def test_a_repository_with_the_name_of_one_of_its_packages():
    """The usual layout: rover/rover/package.xml beside rover/rover_base/package.xml."""
    facts = robot(("expanded1", "front", "code1/rover/rover_base/config/base.yaml"), files=[
        ("code1", "rover/rover_base/config/base.yaml", 0.4)], packages=[("rover", "rover/rover/"), ("rover_base", "rover/rover_base/")])
    assert startup.loading(facts, facts["facts"][0]["sources"][0])


@pytest.mark.parametrize("word", ["/tmp/robot/share/own/config/base.yaml", "/code/code1/own/config/base.yaml"])
def test_the_spawner_gets_its_file_by_the_path_in_the_sandbox(word):
    facts = robot(("expanded1", "spawner", ""), files=[("code1", "own/config/base.yaml", 0.4)], packages=[("own", "own/")])
    facts["launch_nodes"][0] |= {"package": "controller_manager", "settings": [], "arguments": ["arm", "--param-file", word]}
    assert startup.loading(facts, facts["facts"][0]["sources"][0])


@pytest.mark.parametrize("word", ["/opt/ros/jazzy/share/nav2/config/base.yaml", "code1/other/config/base.yaml", "base.yaml", ""])
def test_a_file_that_only_looks_alike_is_not_loaded(word):
    facts = robot(("expanded1", "front", word), files=[("code1", "own/config/base.yaml", 0.4)], packages=[("own", "own/")])
    assert not startup.loading(facts, facts["facts"][0]["sources"][0])


@pytest.mark.parametrize("more, sure, maybe", [
    ({}, True, True), ({"hangs_on": ["sim.parameter"]}, False, True), ({"arguments": ["{names}"]}, None, None),
    ({"arguments": ["{names}"], "hangs_on": ["sim.parameter"]}, False, None),
    ({"arguments": ["arm", "--inactive"], "hangs_on": ["sim.parameter"]}, False, False), ({"arguments": ["gripper"]}, False, False),
], ids=["sure", "on a condition", "unread", "unread and on a condition", "never active", "another one"])
def test_a_spawner_that_hangs_on_a_condition_counts_only_when_it_is_asked_for(more, sure, maybe):
    facts = robot(("expanded1", "spawner", ""), files=[])
    facts["launch_nodes"][0] |= {"package": "controller_manager", "settings": [], "arguments": ["arm"]} | more
    assert (startup.spawned(facts, "arm"), startup.spawned(facts, "arm", maybe=True)) == (sure, maybe)


def include(ident, home, file, **node):
    return {"id": ident, "what": "include", "file": file, "settings": [], "renames": [],
            "source": source("code1", home, "launch_file")} | node


def launches(*includes):
    """part.launch.py starts one node. The includes say how one gets there from up.launch.py."""
    node = {"id": "own.base", "what": "node", "package": "own", "program": "base", "settings": [], "renames": [],
            "source": source("code1", "launch/part.launch.py", "launch_file")}
    return robot(files=[], packages=[("own", "")]) | {"launch_nodes": [node, *includes]}


def hanging(facts):
    return [node.get("hangs_on", []) for node in startup.started(facts)]


def test_a_node_in_a_file_that_is_included_under_a_condition_hangs_on_that_condition():
    assert hanging(launches(include("a", "launch/up.launch.py", "own/launch/part.launch.py", hangs_on=["if_sim"]))) == [["if_sim"]]


def test_the_condition_reaches_through_a_second_include():
    assert hanging(launches(include("a", "launch/up.launch.py", "launch/middle.launch.py", hangs_on=["if_sim"]),
                            include("b", "launch/middle.launch.py", "launch/part.launch.py"))) == [["if_sim"]]


def test_one_sure_way_to_the_file_is_enough():
    assert hanging(launches(include("a", "launch/up.launch.py", "launch/part.launch.py", hangs_on=["if_sim"]),
                            include("b", "launch/up.launch.py", "launch/part.launch.py"))) == [[]]


def test_launch_files_that_only_include_each_other_are_no_sure_start():
    facts = launches(include("a", "launch/part.launch.py", "launch/other.launch.py"),
                     include("b", "launch/other.launch.py", "launch/part.launch.py", hangs_on=["if_sim"]))
    assert hanging(facts) == [[startup.SETUP]]
    assert startup.setups(facts) == ["launch/other.launch.py", "launch/part.launch.py"]


def test_a_circle_below_the_first_launch_file_comes_to_an_end():
    assert hanging(launches(include("a", "launch/up.launch.py", "launch/part.launch.py", hangs_on=["if_sim"]),
                            include("b", "launch/part.launch.py", "launch/middle.launch.py", hangs_on=["if_arm"]),
                            include("c", "launch/middle.launch.py", "launch/part.launch.py"))) == [["if_arm", "if_sim"]]


def test_a_circle_that_nothing_reaches_is_one_more_setup():
    facts = launches(include("a", "launch/part.launch.py", "launch/other.launch.py"),
                     include("b", "launch/other.launch.py", "launch/part.launch.py"),
                     include("c", "launch/up.launch.py", "launch/far.launch.py"))
    assert hanging(facts) == [[startup.SETUP]]
    assert startup.setups(facts) == ["launch/other.launch.py", "launch/part.launch.py", "launch/up.launch.py"]


def test_any_net_of_includes_comes_to_an_end_and_gives_the_ways_that_are_there():
    """Compared with the plain answer: walk every way from the top, without going through a file twice."""
    compared = 0
    for turn in range(100):
        chance = random.Random(turn)
        names = [f"f{at}" for at in range(7)]
        edges = [(chance.choice(names), chance.choice(names[1:]), chance.choice([(), (), (f"if_{at}",)])) for at in range(14)]
        ways = {name: [(home, list(needs)) for home, there, needs in edges if there == name] for name in names}
        if startup._tops(ways) != names[:1]:
            continue
        compared += 1
        found, walks = {name: [] for name in names}, [(names[0], names[:1], set())]
        while walks:
            place, seen, needs = walks.pop()
            found[place].append(needs)
            walks += [(there, [*seen, there], needs | set(more)) for home, there, more in edges if home == place and there not in seen]
        got = startup._conditions(ways)
        assert {name for name in names if not got[name]} == {name for name in names if set() in found[name]}, turn
        assert all(any(needs <= set(got[name]) for needs in found[name]) for name in names), turn
    assert compared > 20


def test_a_start_script_that_starts_two_launch_files():
    """Both belong to the picked setup. The sandbox walked one of them, of the other one only the plain code is there."""
    facts = launches(include("a", "launch/up.launch.py", "launch/part.launch.py", hangs_on=["if_sim"]))
    facts["inputs"].append({"id": "expanded1", "recipe": {}})
    facts["launch_nodes"] += [
        {"id": "own.arm", "what": "node", "package": "own", "program": "arm", "settings": [], "renames": [],
         "source": source("expanded1", "result.json", "launch_file")},
        {"id": "own.teleop", "what": "node", "package": "own", "program": "teleop", "settings": [], "renames": [],
         "source": source("code1", "launch/teleop.launch.py", "launch_file")}]
    assert hanging(facts) == [[startup.SETUP]] * 3
    assert hanging(facts | {"picked": True}) == [["if_sim"], [], []]


def renamed(topic, *rules, **node):
    """`rules` are (from, to) or (from, to, the only node it is for)."""
    renames = [dict(zip(("from", "to", "node"), one)) | {"source": source("code1", "a.launch.py")} for one in rules]
    return startup.renamed(topic, node | {"renames": renames})[0]


def test_a_new_name_for_another_node_changes_nothing_here():
    assert renamed("/cmd_vel", ("/cmd_vel", "/lidar/cmd_vel", "lidar"), name="base") == "/cmd_vel"
    assert renamed("/cmd_vel", ("/cmd_vel", "/drive", "base"), name="base") == "/drive"


def test_the_first_new_name_that_is_for_this_node_counts():
    rules = ("/cmd_vel", "/a", "lidar"), ("/cmd_vel", "/b", "base"), ("/cmd_vel", "/c")
    assert renamed("/cmd_vel", *rules, name="base") == "/b"
    assert renamed("/cmd_vel", *rules, name="arm") == "/c"


@pytest.mark.parametrize("node", [{}, {"name": "{robot_name}"}])
def test_nobody_knows_the_name_when_the_node_of_the_rule_may_be_this_one(node):
    assert renamed("/cmd_vel", ("/cmd_vel", "/drive", "base"), **node) == "{/cmd_vel}"
    assert renamed("/scan", ("/cmd_vel", "/drive", "base"), **node) == "/scan"


def test_a_rule_for_another_node_that_nobody_can_read_leaves_this_one_alone():
    assert renamed("/cmd_vel", ("{words}", "{words}", "lidar"), name="base") == "/cmd_vel"
    assert renamed("/cmd_vel", ("{words}", "{words}"), name="base") == "{/cmd_vel}"


@pytest.mark.parametrize("some", (slice(None), slice(None, None, -1), slice(1, None)))  # code first, file first, the file alone
def test_a_file_of_another_package_hides_no_value_that_the_launch_file_leaves_open(some):
    """The package of the first entry decided which nodes count. That of a parameter file is not that of the program."""
    facts = json.loads((Path(__file__).parent / "shapes/facts.json").read_text(encoding="utf-8"))
    entries = [one for one in facts["facts"] if one["kind"] == "parameter" and one["name"] == "max_speed"]
    node, = [one for one in facts["launch_nodes"] if one["what"] == "node" and one["package"] == "tiny_base"]
    assert not startup.left_open(facts, entries[some])
    node["settings"].append({"name": "max_speed", "source": node["source"]})
    entries[1]["package"] = "tiny_bringup"
    assert startup.left_open(facts, entries[some])


@pytest.mark.parametrize("some", (slice(None), slice(1, None)))
def test_the_same_word_at_a_node_of_another_program_leaves_nothing_open(some):
    facts = json.loads((Path(__file__).parent / "shapes/facts.json").read_text(encoding="utf-8"))
    entries = [one for one in facts["facts"] if one["kind"] == "parameter" and one["name"] == "max_speed"]
    node, = [one for one in facts["launch_nodes"] if one["what"] == "node" and one["package"] == "tiny_base"]
    facts["launch_nodes"].append(node | {"id": "joy.joy", "package": "joy", "program": "joy", "name": "joy",
                                         "settings": [{"name": "max_speed", "source": node["source"]}]})
    assert not startup.left_open(facts, entries[some])
