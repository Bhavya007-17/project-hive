"""Made-up files, written as the sandbox's job.py writes them, added to the facts of a tiny robot."""

import json
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_composer.read import pipeline
from hive_composer.read.parse_setup import Job

PLAIN = {
    "p/package.xml": "<package><name>p</name><version>1</version></package>",
    "p/urdf/r.urdf.xacro": '<robot name="r" xmlns:xacro="http://www.ros.org/wiki/xacro"><link name="${prefix}base"/></robot>',
    "p/launch/a.launch.py": 'ns = LaunchConfiguration("ns")\nNode(package="p", executable="drive", namespace=ns)\n',
}
URDF = """<robot name="r">
 <link name="left_base"/><link name="wheel"/>
 <joint name="left_wheel" type="continuous"><parent link="left_base"/><child link="wheel"/>
  <limit velocity="2.0" effort="1.0"/></joint>
</robot>
"""
RESULT = {"file": "p/launch/a.launch.py", "arguments": {"ns": "left"}, "declared": [], "processes": [], "not_followed": [],
          "nodes": [{"what": "node", "package": "p", "program": "drive", "name": None, "namespace": "/left",
                     "arguments": ["--fast"], "settings": [{"name": "max_speed", "value": 0.5}],
                     "renames": [{"from": "cmd_vel", "to": "cmd_vel_safe"}]}]}


@pytest.fixture(autouse=True)
def no_scanner(monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])


def run(tmp_path, jobs):
    def fetch(repo, commit, folder):
        for name, content in PLAIN.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(content, encoding="utf-8")

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
               "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}
    return pipeline.read(message, tmp_path, Path("betterleaks"), "Tiny", fetcher=fetch,
                         jobs=lambda taken, cleaned: jobs).facts


def job(program, files, why=""):
    return Job(("code1",), program, "1", "p/launch/a.launch.py", {"ns": "left"}, files, why)


def both():
    result = json.dumps(RESULT, indent=1) + "\n"
    return [job("xacro", {"robot_1.urdf": URDF.encode()}), job("launch", {"result.json": result.encode()})]


def values(facts, kind):
    return [one["value"] for one in facts["facts"] if one["kind"] == kind]


def test_the_expanded_files_take_the_place_of_the_plain_ones(tmp_path):
    found = run(tmp_path, both())
    assert values(found, "link") == ["left_base", "wheel"] and values(found, "joint") == ["left_wheel"]
    assert values(found, "velocity_limit") == [2.0]
    node, = found["launch_nodes"]
    assert (node["namespace"], node["arguments"], node["renames"][0]["to"]) == ("/left", ["--fast"], "cmd_vel_safe")
    assert node["settings"][0]["value"] == 0.5 and node["source"]["input"] == "expanded2"
    assert not found["unclear"]
    assert [one["recipe"]["program"] for one in found["inputs"][1:]] == ["xacro", "launch"]


def test_a_failed_job_is_a_gap_and_the_plain_findings_stay(tmp_path):
    found = run(tmp_path, [job("launch", {}, "The sandbox did not start.")])
    assert [one["namespace"] for one in found["launch_nodes"]] == ["{ns}"]
    assert any("did not start" in one["text"] for one in found["gaps"])


@pytest.mark.parametrize("result", ["no json", '{"nodes": 1}', json.dumps(RESULT)])  # the last one: not job.py's layout
def test_a_result_that_cannot_be_read_is_a_gap(tmp_path, result):
    found = run(tmp_path, [job("launch", {"result.json": result.encode()})])
    assert any("cannot be read" in one["text"] for one in found["gaps"])
    assert [one["namespace"] for one in found["launch_nodes"]] == ["{ns}"]
