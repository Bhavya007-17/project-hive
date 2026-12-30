"""The rover fetches the red box in the demo room, the mule comes to it, and the rover loads the box. The three scripts run
in the order of the demo. The judge is Gazebo's true place of box and mule."""

import math
import subprocess
import sys
import time
from pathlib import Path

import pytest
from ament_index_python.packages import get_package_prefix
from hive_sim_arena.rooms import BOX_SIZE_M, MULE_START, ROVER_HANDOFF, ROVER_START, make_room
from hive_sim_arena.trips import DECK_FRONT_M, HANDOFF_GAP_M, ROVER_FRONT_M
from hive_sim_arena.true_places import TruePlaces
from nav2_msgs.msg import CollisionMonitorState

DOMAIN = 79
SEED = 8  # the red box looks 41 degrees past the way of the rover, which has to drive around its corner
X_M, Y_M, YAW_RAD = ROVER_START
LAUNCH = [
    ("hive_sim_arena", "room.launch.py", f"seed:={SEED}", "gui:=false"),
    ("rover_bringup", "rover.launch.py", "sim:=true", f"x:={X_M}", f"y:={Y_M}", f"yaw:={YAW_RAD}"),
    ("rover_bringup", "arm_planner.launch.py", "sim:=true"),
    ("mule_bringup", "mule.launch.py", "sim:=true", *(f"{k}:={v}" for k, v in zip(("x", "y", "yaw"), MULE_START))),
]
RUN = [("hive_sim_rover", "grip_helper", "--ros-args", "-p", "use_sim_time:=true")]
DECK_HEIGHT_M = 0.2179


FETCH_BOX = sys.executable, "-m", "hive_sim_rover.fetch_box"
LOAD_BOX = sys.executable, "-m", "hive_sim_rover.load_box"
MULE_TO_ROVER = (Path(get_package_prefix("hive_sim_arena")) / "lib" / "hive_sim_arena" / "mule_to_rover",)


def script(rover, *command, limit_s):
    """Runs a script to its end. Its exit code is the result."""
    program = subprocess.Popen(
        [str(part) for part in command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    began_s, end_s = rover.now_s(), time.monotonic() + limit_s
    try:
        while program.poll() is None and time.monotonic() < end_s:
            rover.let_messages_in(0.1)
    finally:
        program.kill()
        said = program.communicate()[0]
    print(f"{command[:3]}: exit code {program.returncode} after {rover.now_s() - began_s:.0f} s\n{said[-1500:]}")
    return program.returncode


def test_the_box_ends_on_the_mule(rover):
    red = make_room(SEED)["boxes"][0]
    states = []
    rover.create_subscription(CollisionMonitorState, "collision_monitor_state", lambda m: states.append((rover.now_s(), m)), 10)
    with TruePlaces() as truth:
        assert rover.wait(lambda: truth.of("red_box") and truth.of("mule_01") and truth.of("rover_01"), 30)
        rover.wait(lambda: False, 2)  # until the mule stands on its wheels
        assert script(rover, *FETCH_BOX, "--box", red["x_m"], red["y_m"], limit_s=400) == 0
        assert script(rover, *MULE_TO_ROVER, limit_s=200) == 0
        rover.wait(lambda: False, 1)
        stands, before = truth.of("rover_01"), truth.of("mule_01")
        gap_m = stands.x_m - ROVER_FRONT_M - before.x_m - DECK_FRONT_M
        print(f"gap to the deck {1000 * gap_m:.0f} mm, turned {math.remainder(stands.yaw_rad - ROVER_HANDOFF[2], math.tau):+.3f} rad to the mule's edge")
        assert gap_m == pytest.approx(HANDOFF_GAP_M, abs=0.02)  # site/notes/mule.md
        assert script(rover, *LOAD_BOX, limit_s=200) == 0
        rover.wait(lambda: False, 1)
        box, mule = truth.of("red_box"), truth.of("mule_01")
    changes = [f"{at_s:.0f} s {state.polygon_name or 'free'}" for at_s, state in states]
    print(f"places at the end: {tuple(box)} {tuple(mule)}")
    print(f"changes of the obstacle stop: {', '.join(changes) or 'none'}")
    assert math.dist(mule[:2], before[:2]) < 0.002, "the rover has pushed the mule"
    x, y, cos, sin = box.x_m - mule.x_m, box.y_m - mule.y_m, math.cos(mule.yaw_rad), math.sin(mule.yaw_rad)
    ahead, left = x * cos + y * sin, y * cos - x * sin
    print(f"room {SEED}: box {1000 * ahead:+.1f} and {1000 * left:+.1f} mm off, tilt {box.tilt_rad:.4f}")
    assert box.z_m == pytest.approx(DECK_HEIGHT_M + BOX_SIZE_M / 2, abs=0.003)
    assert box.tilt_rad < 0.01
    assert abs(ahead) < 0.015 and abs(left) < 0.02, "the box is not in the middle of the cargo zone"
