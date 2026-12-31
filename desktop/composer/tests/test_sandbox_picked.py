"""A robot that one start script brings up with two launch files. Once a person picked that setup, both files start and
nothing hangs on the choice any more, also when the sandbox could expand none of them."""

from functools import partial
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_composer import compose
from hive_composer.describe import startup
from hive_composer.sandbox import box, setups
from hive_composer.service import work

from .test_break_whole import FILES, LAUNCH, PLACE

LIDAR = """from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([Node(package="swallow_base", executable="lidar")])
"""
TWO = FILES | {"swallow_base/launch/lidar.launch.py": LIDAR,
               "start.sh": "#!/bin/bash\nros2 launch swallow_base swallow.launch.py &\nros2 launch swallow_base lidar.launch.py\n"}


class NoBox:
    def run(self, *_):
        raise box.JobFailed("no_box", "No sandbox here.")


@pytest.fixture
def composed(tmp_path, monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def run(files: dict[str, str], setup_id: str = "") -> tuple[dict, dict]:
        def fetch(repo, commit, folder):
            for name, text in files.items():
                (Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(folder) / name).write_text(text, encoding="utf-8", newline="\n")

        message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Tester", "not_provided": ["urdf", "param_file", "deploy_config"],
                   "inputs": [{"kind": "code", "path": "."} | PLACE]}
        network = {"rover-01": {"host_name": "rover-01.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11, "ros_distro": "jazzy"}}
        settings = compose.Settings(Path("betterleaks"), network, drafts=True, fetcher=fetch, setups=partial(setups.jobs, box=NoBox()))
        order = work.Order("c1", "rover-01", 1, message, setup_id=setup_id)
        built, extra = compose.compose(order, tmp_path / f"run{setup_id}" / "work", settings)
        return built.package, extra["facts.json"]

    return run


def waiting(facts: dict) -> dict[str, list]:
    return {node["program"]: node.get("hangs_on", []) for node in startup.started(facts)}


def test_both_launch_files_of_a_picked_setup_start(composed):
    with pytest.raises(setups.Several) as several:
        composed(TWO)
    both = next(one["setup_id"] for one in several.value.listed if one["title"].startswith("start.sh"))
    package, facts = composed(TWO, both)
    assert waiting(facts) == {"ros2_control_node": [], "spawner": [], "lidar": []}
    assert facts["picked"] is True
    assert "/diff_cont/cmd_vel" in [one["value"] for one in package["facts"]]
    assert not [gap["text"] for gap in package["gaps"] if "nobody has picked" in gap["text"]]


def test_with_one_of_its_files_picked_the_other_does_not_start(composed):
    with pytest.raises(setups.Several) as several:
        composed(TWO)
    one = next(one["setup_id"] for one in several.value.listed if one["title"].startswith(LAUNCH))
    _, facts = composed(TWO, one)
    assert waiting(facts) == {"ros2_control_node": [], "spawner": []} and facts["picked"] is True


def test_nobody_picked_where_there_is_only_one_setup(composed):
    _, facts = composed(FILES)
    assert "picked" not in facts and waiting(facts) == {"ros2_control_node": [], "spawner": []}
