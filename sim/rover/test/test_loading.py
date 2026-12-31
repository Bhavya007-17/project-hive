"""The rover stands still and picks a box, the test puts the mule before it, and the rover sets the box on the deck: a gray
box that it takes by mistake, and then the red one from five places. The judge is Gazebo's true place of box and mule."""

import math

import pytest
from conftest import DECKS_LEFT_M, pause, random_places
from hive_sim_arena.rooms import BOX_SIZE_M, MULE_START, ROVER_START
from hive_sim_arena.simulation import set_pose
from hive_sim_arena.true_places import TruePlaces
from hive_sim_rover.bench import DECK_GAP_M, DECK_HEIGHT_M, ROVER_FRONT_M
from hive_sim_rover.grip_helper import DECK_FRONT_M
from hive_sim_rover.loader import Loader
from hive_sim_rover.picker import FREE_POSE_M, Box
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
GRAY_BOX = Box(0.521, 0.0)  # as seen from the rover, in reach of its arm
MULE_X_M = ROVER_FRONT_M + DECK_GAP_M + DECK_FRONT_M  # as seen from the rover, with the front of the mule toward it


@pytest.fixture(scope="module")
def truth(rover):
    """Gazebo's true places in the room."""
    rover.wait_until_ready()
    with TruePlaces() as places:
        assert rover.wait(lambda: all(map(places.of, ("red_box", "gray_box_1", "mule_01", "rover_01"))), 30)
        pause(rover, 2.0)  # until the mule stands on its wheels
        yield places


def pick_and_load(rover, truth, name, box, mule_left_m):
    """Returns the error that the rover ends with, or None. Before that it checks the way of the box."""
    stands, on_wheels_m = truth.of("rover_01"), truth.of("mule_01").z_m

    def put(thing, seen, z_m):
        x_m, y_m, yaw_rad = in_odometry((stands.x_m, stands.y_m, stands.yaw_rad), seen)
        set_pose("hive_arena", thing, x_m, y_m, z_m, yaw_rad)
        pause(rover, 1.0)

    set_pose("hive_arena", "mule_01", *MULE_START[:2], on_wheels_m, MULE_START[2])  # out of the way of the arm
    put(name, (box.x_m, box.y_m, box.yaw_rad), BOX_SIZE_M / 2)
    began_s = rover.now_s()
    rover.pick(box)
    assert rover.holds()
    assert truth.of(name).z_m == pytest.approx(FREE_POSE_M[1], abs=0.01)
    put("mule_01", (MULE_X_M, mule_left_m, math.pi), on_wheels_m)
    before, problem = truth.of("mule_01"), None
    try:
        rover.load()
    except RuntimeError as error:
        problem = str(error)
    took_s = rover.now_s() - began_s
    pause(rover, 1.0)
    loaded, mule, rover_after = truth.of(name), truth.of("mule_01"), truth.of("rover_01")
    print(f"places at the end: {tuple(loaded)} {tuple(mule)}")
    assert math.dist(rover_after[:2], stands[:2]) < 0.002, "the rover has driven with the box"
    assert math.dist(mule[:2], before[:2]) < 0.002, "the rover has pushed the mule"
    x, y, cos, sin = loaded.x_m - mule.x_m, loaded.y_m - mule.y_m, math.cos(mule.yaw_rad), math.sin(mule.yaw_rad)
    ahead, left = x * cos + y * sin, y * cos - x * sin
    print(f"{name} {1000 * ahead:+.1f} and {1000 * left:+.1f} mm off, tilt {loaded.tilt_rad:.4f}, {took_s:.0f} s")
    assert loaded.z_m == pytest.approx(DECK_HEIGHT_M + BOX_SIZE_M / 2, abs=0.003)
    assert loaded.tilt_rad < 0.01
    assert abs(ahead) < 0.015 and abs(left) < 0.02, "the box is not in the middle of the cargo zone"
    return problem


def test_a_gray_box_taken_by_mistake_ends_on_the_mule(rover, truth):
    """Nothing in the simulation keeps the rover from the wrong box. Only the red one is seen, so the rover misses it."""
    red, gray = truth.of("red_box"), truth.of("gray_box_1")
    try:
        problem = pick_and_load(rover, truth, "gray_box_1", GRAY_BOX, 0.0)
    finally:
        set_pose("hive_arena", "gray_box_1", *gray[:4])  # else it lies in the way of the mule in the next test
    assert problem == "the box is not in sight after loading"
    assert truth.of("red_box") == pytest.approx(red, abs=0.001)


@pytest.mark.parametrize("box, mule_left_m", zip(random_places(5), DECKS_LEFT_M))
def test_the_red_box_ends_on_the_mule(rover, truth, box, mule_left_m):
    assert pick_and_load(rover, truth, "red_box", box, mule_left_m) is None
