"""Which file a walked launch file means. The sandbox says it exactly, so nothing that only looks alike may count."""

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
    facts["launch_nodes"][0] |= {"settings": [], "arguments": ["arm", "--param-file", word]}
    assert startup.loading(facts, facts["facts"][0]["sources"][0])


@pytest.mark.parametrize("word", ["/opt/ros/jazzy/share/nav2/config/base.yaml", "code1/other/config/base.yaml", "base.yaml", ""])
def test_a_file_that_only_looks_alike_is_not_loaded(word):
    facts = robot(("expanded1", "front", word), files=[("code1", "own/config/base.yaml", 0.4)], packages=[("own", "own/")])
    assert not startup.loading(facts, facts["facts"][0]["sources"][0])
