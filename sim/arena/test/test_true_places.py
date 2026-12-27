"""The reader of Gazebo's true places, with made-up messages and a stand-in for the gz program."""

import json
import math
import os
import time

import pytest
from hive_sim_arena.true_places import Place, TruePlaces, place

YAW = 0.3
QUARTER = math.pi / 2
# (axis, angle) that brings each of the six sides to the top
SIDES = [("x", 0), ("x", QUARTER), ("x", -QUARTER), ("x", math.pi), ("y", QUARTER), ("y", -QUARTER)]


def around(axis, angle):
    half = math.sin(angle / 2)
    return math.cos(angle / 2), half * (axis == "x"), half * (axis == "y"), half * (axis == "z")


def after(a, b):
    """Turned by b first, then by a."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def pose(name, *turns, **position):
    """The last turn comes first, as in after()."""
    whole = (1, 0, 0, 0)
    for turn in turns:
        whole = after(whole, around(*turn))
    return {"name": name, "position": position, "orientation": dict(zip("wxyz", whole, strict=True))}


def test_mule():
    found = place(pose("mule_01", ("z", YAW), ("y", 0.05), x=1.0, y=-2.0))
    assert found == pytest.approx(Place(1.0, -2.0, 0.0, YAW, 0.05))
    assert place(pose("mule_01", ("z", YAW), ("x", 0.05))).tilt_rad == pytest.approx(0.05)


def test_mule_on_its_side_or_back_is_tilted():
    assert [place(pose("mule_01", side)).tilt_rad for side in SIDES] == pytest.approx(
        [0, QUARTER, QUARTER, math.pi, QUARTER, QUARTER]
    )


@pytest.mark.parametrize("side", SIDES)
def test_box_may_lie_on_any_side(side):
    flat = place(pose("red_box", ("z", YAW), side))
    assert flat.tilt_rad == pytest.approx(0, abs=1e-6)
    # a box looks the same after a quarter turn
    assert math.remainder(flat.yaw_rad - YAW, QUARTER) == pytest.approx(0, abs=1e-6)
    leaning = place(pose("red_box", ("z", YAW), ("x", 0.2), side))
    assert leaning.tilt_rad == pytest.approx(0.2)


def test_nothing_is_left_out_at_zero():
    """Gazebo's JSON leaves out zeros: a thing at the world's zero has no position."""
    assert place({"name": "mule_01", "orientation": {"w": 1}}) == Place(0, 0, 0, 0, 0)


def test_reads_what_gazebo_prints(tmp_path):
    messages = [
        {"header": {"stamp": {"nsec": 500000000}}, "pose": [pose("mule_01", x=1.0), pose("link", x=5.0)]},
        # a link with the name of a model does not hide it
        {"header": {"stamp": {"sec": "2"}}, "pose": [pose("mule_01", x=1.5), pose("mule_01", x=9.0)]},
        {"header": {"stamp": {"sec": "3", "nsec": 20000000}}},
    ]
    (tmp_path / "said").write_text("".join(json.dumps(message) + "\n" for message in messages))
    gz = tmp_path / "gz"
    gz.write_text(f'#!/bin/sh\necho "$@" > {tmp_path}/asked\ncat {tmp_path}/said\nexec sleep 60\n')
    gz.chmod(0o755)
    heard = []
    with TruePlaces(
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}"}, on_places=lambda *all_: heard.append(all_)
    ) as truth:
        end = time.monotonic() + 10
        while len(heard) < 3 and time.monotonic() < end:
            time.sleep(0.01)
        assert truth.of("mule_01") is None and truth.at_s == pytest.approx(3.02)
    assert [at_s for at_s, _ in heard] == pytest.approx([0.5, 2.0, 3.02])
    assert [places["mule_01"].x_m for _, places in heard[:2]] == [1.0, 1.5]
    assert "--topic /world/hive_arena/dynamic_pose/info" in (tmp_path / "asked").read_text()
