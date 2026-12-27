"""The room's launch file with a stand-in for Gazebo, so that no simulation runs: what is left when the launch ends?"""

import os
import signal
import subprocess
import time

import pytest

DOMAIN = "84"
GAZEBO_THAT = {
    "ends": "",
    "runs": "exec sleep 60",
}


@pytest.fixture
def launch(tmp_path):
    """Starts the launch file. gazebo: what the stand-in does after it has noted that the world file is there."""
    temporary, programs = tmp_path / "temporary", tmp_path / "programs"
    temporary.mkdir()
    programs.mkdir()

    def start(gazebo, *arguments):
        gz = programs / "gz"
        gz.write_text(
            f'#!/bin/sh\nfor world; do :; done\ntest -s "$world" && echo "$world" > {tmp_path}/started\n{gazebo}\n'
        )
        gz.chmod(0o755)
        env = os.environ | {"PATH": f"{programs}:{os.environ['PATH']}", "TMPDIR": str(temporary)}
        command = ["ros2", "launch", "hive_sim_arena", "room.launch.py", "gui:=false", f"domain:={DOMAIN}", *arguments]
        process = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 30
        while not (tmp_path / "started").exists() and time.monotonic() < end:
            time.sleep(0.1)
        return process, (tmp_path / "started").read_text().strip()

    return start


@pytest.mark.parametrize("gazebo", GAZEBO_THAT)
def test_the_temporary_folder_goes_when_the_launch_ends(launch, tmp_path, gazebo):
    process, world = launch(GAZEBO_THAT[gazebo])
    assert world.startswith(f"{tmp_path}/temporary/hive_room_")
    if gazebo == "runs":
        assert os.path.exists(world)
        process.send_signal(signal.SIGINT)
    process.wait(timeout=30)
    assert list((tmp_path / "temporary").glob("hive_room_*")) == []


def test_a_folder_that_somebody_named_stays(launch, tmp_path):
    mine = tmp_path / "mine"
    mine.mkdir()
    process, world = launch(GAZEBO_THAT["ends"], f"folder:={mine}")
    process.wait(timeout=30)
    assert world == f"{mine}/hive_arena.sdf"
    assert sorted(file.name for file in mine.iterdir()) == ["hive_arena.sdf", "room.json"]
