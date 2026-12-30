"""One rover on its bench for all tests of a file. Every file has a ROS domain of its own, 76 to 80 and 88 to 93.
A test file names its DOMAIN, the class of its rover in NODE when Rover is not enough, its START when it drives, and its
LAUNCH files with their arguments when it does not use the bench, and what else to RUN."""

import time

import pytest
import rclpy
from controller_manager_msgs.srv import ListControllers
from hive_sim_arena.simulation import Simulation
from hive_sim_rover.rover import NAME, Rover

CONTROLLERS = {"joint_state_broadcaster", "diff_drive_controller", "arm_controller", "gripper_controller"}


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
            yield node
        finally:
            node.destroy_node()
            rclpy.shutdown()


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as patch:
        yield patch
