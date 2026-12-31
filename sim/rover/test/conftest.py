"""One rover on its bench for all tests of a file. Every file has a ROS domain of its own, 74, 76 to 80, 88 to 93 and 101.
A test file names its DOMAIN, the class of its rover in NODE when Rover is not enough, its START when it drives, its LAUNCH
files with their arguments when it does not use the bench, and what else to RUN. The rover gets re-armed, as a person would
do it, unless the file says LOCKED = True."""

import gc
import math
import random
import time

import pytest
import rclpy
from controller_manager_msgs.srv import ListControllers
from hive_sim_arena.simulation import Simulation, set_pose
from hive_sim_arena.true_places import TruePlaces
from hive_sim_rover import bench
from hive_sim_rover.picker import BOX_M, SQUARE_RAD, Box
from hive_sim_rover.rover import NAME, Rover

CONTROLLERS = {"joint_state_broadcaster", "diff_drive_controller", "arm_controller", "gripper_controller"}
ARM_AXIS_X_M = 0.131
DECKS_LEFT_M = (0.0, 0.12, -0.12, 0.06, -0.06)  # so far beside the rover the deck may stand, one for each box


def random_places(count, seed=1):
    """In reach of the arm and with one side toward it, as the rover stands after it has lined up."""
    dice = random.Random(seed)
    places = []
    for _ in range(count):
        reach, bearing = dice.uniform(0.365, 0.42), math.radians(dice.uniform(-50, 25))
        yaw = bearing + dice.randrange(4) * math.pi / 2 + dice.uniform(-0.98, 0.98) * SQUARE_RAD
        places.append(Box(ARM_AXIS_X_M + reach * math.cos(bearing), reach * math.sin(bearing), yaw))
    return places


def controllers_run(rover):
    ask = rover.create_client(ListControllers, "controller_manager/list_controllers")
    if not ask.wait_for_service(timeout_sec=90):
        return False
    end_s = time.monotonic() + 90
    while time.monotonic() < end_s:
        answer = ask.call_async(ListControllers.Request())
        rclpy.spin_until_future_complete(rover, answer, timeout_sec=1.0)
        if answer.done() and {c.name for c in answer.result().controller if c.state == "active"} >= CONTROLLERS:
            return True
        time.sleep(0.5)
    return False


@pytest.fixture(scope="module")
def rover(request, tmp_path_factory, monkeypatch_module):
    gc.collect()  # the ROS nodes of the files before go now, and not in the middle of a message
    domain = request.module.DOMAIN
    with Simulation(domain, tmp_path_factory.mktemp("bench")) as simulation:
        for name in ("ROS_DOMAIN_ID", "GZ_PARTITION"):
            monkeypatch_module.setenv(name, simulation.env[name])
        x_m, y_m = getattr(request.module, "START", (0.0, 0.0))
        bench = "hive_sim_rover", "bench.launch.py", "gui:=false", f"x:={x_m}", f"y:={y_m}"
        for launch in getattr(request.module, "LAUNCH", [bench]):
            simulation.start("ros2", "launch", *launch, f"domain:={domain}")
        for program in getattr(request.module, "RUN", []):
            simulation.start("ros2", "run", *program)
        rclpy.init()
        node = getattr(request.module, "NODE", Rover)("rover_test", sim=True)
        try:
            assert controllers_run(node), simulation.logs()
            assert node.wait(lambda: node.position and node.odom, 10), f"/{NAME} sends no joint states or odometry"
            if not getattr(request.module, "LOCKED", False):
                node.re_arm()
            yield node
        finally:
            node.destroy_node()
            rclpy.shutdown()


@pytest.fixture(scope="module")
def truth(rover):
    """Gazebo's true places on the bench."""
    rover.wait_until_ready()
    with TruePlaces(bench.NAME) as places:
        assert rover.wait(lambda: places.of("red_box"), 20)
        yield places


def set_place(name, x_m, y_m, z_m, yaw_rad=0.0):
    set_pose(bench.NAME, name, x_m, y_m, z_m, yaw_rad)


def set_box(box):
    set_place("red_box", box.x_m, box.y_m, BOX_M / 2, box.yaw_rad)


def empty_jaws(rover):
    rover.open_jaws()
    rover.show_box_in_jaws()  # MoveIt refuses to forget a box that it does not know
    rover.forget_box()


def pause(rover, time_s):
    end_s = rover.now_s() + time_s
    rover.wait(lambda: rover.now_s() > end_s, time_s + 5)


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as patch:
        yield patch
