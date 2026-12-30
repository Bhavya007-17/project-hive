"""The rover holds the box and stands still, the test puts the mule before it, and the rover sets the box on the deck.
The judge is Gazebo's true place of box and mule."""

import math

import pytest
from conftest import pause
from hive_sim_arena.rooms import BOX_SIZE_M, MULE_START, ROVER_START
from hive_sim_arena.simulation import set_pose
from hive_sim_arena.true_places import TruePlaces
from hive_sim_rover.bench import DECK_GAP_M, DECK_HEIGHT_M, ROVER_FRONT_M
from hive_sim_rover.grip_helper import DECK_FRONT_M
from hive_sim_rover.loader import Loader
from hive_sim_rover.picker import Box
from hive_sim_rover.route import in_odometry

DOMAIN = 79
NODE = Loader
LAUNCH = [
    ("hive_sim_arena", "room.launch.py", "gui:=false"),
    ("rover_bringup", "rover.launch.py", "sim:=true", *(f"{k}:={v}" for k, v in zip(("x", "y", "yaw"), ROVER_START))),
    ("rover_bringup", "arm_planner.launch.py", "sim:=true"),
    ("mule_bringup", "mule.launch.py", "sim:=true", *(f"{k}:={v}" for k, v in zip(("x", "y", "yaw"), MULE_START))),
]
RUN = [("hive_sim_rover", "grip_helper", "--ros-args", "-p", "use_sim_time:=true")]
BOX = Box(0.521, 0.0)  # both as seen from the rover: in reach of its arm, and the mule with its front toward it
MULE = (ROVER_FRONT_M + DECK_GAP_M + DECK_FRONT_M, 0.0, math.pi)


def test_the_box_ends_on_the_mule(rover):
    rover.wait_until_ready()
    with TruePlaces() as truth:
        assert rover.wait(lambda: truth.of("red_box") and truth.of("mule_01") and truth.of("rover_01"), 30)
        pause(rover, 2.0)  # until the mule stands on its wheels
        stands = truth.of("rover_01")

        def put(name, seen, z_m):
            x_m, y_m, yaw_rad = in_odometry((stands.x_m, stands.y_m, stands.yaw_rad), seen)
            set_pose("hive_arena", name, x_m, y_m, z_m, yaw_rad)
            pause(rover, 1.0)

        put("red_box", (BOX.x_m, BOX.y_m, BOX.yaw_rad), BOX_SIZE_M / 2)
        rover.pick(BOX)
        put("mule_01", MULE, truth.of("mule_01").z_m)
        before = truth.of("mule_01")
        rover.load()
        pause(rover, 1.0)
        box, mule, rover_after = truth.of("red_box"), truth.of("mule_01"), truth.of("rover_01")
    print(f"places at the end: {tuple(box)} {tuple(mule)}")
    assert math.dist(rover_after[:2], stands[:2]) < 0.002, "the rover has driven with the box"
    assert math.dist(mule[:2], before[:2]) < 0.002, "the rover has pushed the mule"
    x, y, cos, sin = box.x_m - mule.x_m, box.y_m - mule.y_m, math.cos(mule.yaw_rad), math.sin(mule.yaw_rad)
    ahead, left = x * cos + y * sin, y * cos - x * sin
    print(f"box {1000 * ahead:+.1f} and {1000 * left:+.1f} mm off, tilt {box.tilt_rad:.4f}")
    assert box.z_m == pytest.approx(DECK_HEIGHT_M + BOX_SIZE_M / 2, abs=0.003)
    assert box.tilt_rad < 0.01
    assert abs(ahead) < 0.015 and abs(left) < 0.02, "the box is not in the middle of the cargo zone"
