"""The order of the scripted run and when it says no, with stand-ins for the five programs and for Gazebo."""

import json
import sys
import time

import pytest
from hive_sim_arena.rooms import BOX_SIZE_M, DRONE_START, MULE_START, make_room
from hive_sim_bringup import scripted_run
from hive_sim_bringup.scorer import DECK_HEIGHT_M
from hive_sim_bringup.scripted_run import STEPS, main
from hive_sim_drone.drone import HEIGHT_ON_GROUND_M

GAZEBO = """#!{python}
import itertools, json, time
for tick in itertools.count(1):
    nanoseconds = tick * {period_ns}
    stamp = {{"sec": str(nanoseconds // 10**9), "nsec": nanoseconds % 10**9}}
    print(json.dumps({{"header": {{"stamp": stamp}}, "pose": json.loads({poses!r})}}), flush=True)
    time.sleep(0.002)
"""


@pytest.fixture
def stage(tmp_path, monkeypatch):
    """stage(*options, box_x_m=, codes=, period_ns=): puts the stand-ins in place. period_ns is the time between two
    messages of Gazebo. Returns what the programs wrote about their start."""

    def build(*options, box_x_m=0.1, codes=None, period_ns=20_000_000):
        def pose(name, x, y, z):
            return {"name": name, "position": {"x": x, "y": y, "z": z}, "orientation": {"w": 1}}

        poses = [
            pose("mule_01", *MULE_START[:2], 0),
            pose("red_box", box_x_m, MULE_START[1], DECK_HEIGHT_M + BOX_SIZE_M / 2),
            pose("drone_01", *DRONE_START[:2], HEIGHT_ON_GROUND_M),
        ]
        gazebo = GAZEBO.format(python=sys.executable, period_ns=period_ns, poses=json.dumps(poses))
        (tmp_path / "gz").write_text(gazebo)
        (tmp_path / "gz").chmod(0o755)
        for step in STEPS:
            file = tmp_path / step.program
            file.write_text(f'#!/bin/sh\necho "{step.program} $ROS_DOMAIN_ID${{*:+ $*}}" >> {tmp_path}/started\n')
            with file.open("a") as script:
                script.write(f"exit {(codes or {}).get(step.program, 0)}\n")
            file.chmod(0o755)
        monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
        monkeypatch.setattr(scripted_run, "program_file", lambda step: tmp_path / step.program)
        monkeypatch.setattr(sys, "argv", ["scripted_run", "--mule-domain", "22", *options])
        (tmp_path / "started").touch()
        return tmp_path / "started"

    return build


def test_one_program_after_the_other_in_its_robots_domain(stage, capfd):
    started = stage()
    main()
    assert started.read_text().splitlines() == [
        "search_flight 13",
        "fetch_box 11 --box 4.034 1.097",  # where the red box stood in Gazebo in room 1, the default of the launch file
        "mule_to_rover 22",
        "load_box 11",
        "mule_home 22",
    ]
    said = capfd.readouterr().out
    assert said.count("ok ") == 3 + 4 and "DELIVERED" in said
    assert "from the written room 1, not from the flight" in said


def test_the_rover_gets_the_place_of_the_red_box_in_the_given_room(stage):
    started = stage("--seed", "7")
    main()
    red = make_room(7)["boxes"][0]
    assert red["name"] == "red_box"
    assert f"fetch_box 11 --box {red['x_m']} {red['y_m']}" in started.read_text().splitlines()


def test_stops_at_the_first_program_that_fails(stage):
    started = stage(codes={"mule_to_rover": 3})
    with pytest.raises(SystemExit, match="FAILED: mule_to_rover ended with exit code 3"):
        main()
    assert [line.split()[0] for line in started.read_text().splitlines()] == [
        "search_flight",
        "fetch_box",
        "mule_to_rover",
    ]


def test_a_program_that_does_not_end_is_ended(stage, monkeypatch, tmp_path):
    started = stage()
    (tmp_path / "search_flight").write_text('#!/bin/sh\ntrap "" TERM\nexec sleep 20\n')
    monkeypatch.setattr(scripted_run, "STEP_LIMIT_S", 0.5)
    monkeypatch.setattr(scripted_run, "ENDING_S", 0.5)
    began = time.monotonic()
    with pytest.raises(SystemExit, match="FAILED: search_flight was not done after 0.5 s"):
        main()
    assert time.monotonic() - began < 10
    assert started.read_text() == ""


def test_true_places_with_gaps_are_a_failure_too(stage):
    stage(period_ns=200_000_000)
    with pytest.raises(SystemExit, match="FAILED: no position for 0.20 s"):
        main()


def test_no_more_true_places_are_a_failure_too(stage, tmp_path):
    stage()
    (tmp_path / "gz").write_text("#!/bin/sh\nexit 0\n")
    with pytest.raises(SystemExit, match="FAILED: gz topic has ended"):
        main()


def test_true_places_that_end_during_a_step_are_told_at_once(stage, tmp_path):
    started = stage()
    with (tmp_path / "gz").open("a") as gazebo:  # goes on until the first program runs
        gazebo.write(f"    if open({str(started)!r}).read():\n        break\n")
    (tmp_path / "search_flight").write_text(f"#!/bin/sh\necho search_flight >> {started}\nsleep 0.5\n")
    began = time.monotonic()
    with pytest.raises(SystemExit, match="FAILED: gz topic has ended"):
        main()
    assert time.monotonic() - began < 10


def test_the_scorer_has_the_last_word(stage, capfd):
    stage(box_x_m=3.0)
    with pytest.raises(SystemExit, match="FAILED: the scorer says no"):
        main()
    assert "NOT red_box is in the home square" in capfd.readouterr().out


def test_a_missing_program_is_said_before_anything_moves(stage, monkeypatch, tmp_path):
    started = stage()
    monkeypatch.undo()
    monkeypatch.setattr(scripted_run, "get_package_prefix", lambda package: str(tmp_path))
    with pytest.raises(scripted_run.RunError, match="hive_sim_drone has no program search_flight"):
        scripted_run.scripted_run({"rover": 11, "mule": 12, "drone": 13}, seed=1)
    assert started.read_text() == ""
