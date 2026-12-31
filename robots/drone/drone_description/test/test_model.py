"""Checks the numbers in the written model, for the real drone and for the simulated one."""

import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

MODEL = Path(__file__).parents[1] / "urdf" / "drone.urdf.xacro"
GRAVITY = 9.8


def build(sim):
    text = subprocess.run(["xacro", str(MODEL), f"sim:={sim}"], check=True, capture_output=True, text=True).stdout
    return ET.fromstring(text)


@pytest.fixture(scope="module")
def simulated():
    return build("true")


@pytest.fixture(scope="module")
def real():
    return build("false")


def numbers(text):
    return [float(part) for part in text.split()]


def rotation(rpy):
    (cr, sr), (cp, sp), (cy, sy) = ((math.cos(a), math.sin(a)) for a in rpy)
    return [
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr],
    ]


def place_in_base(robot, link):
    """Rotation and position of a link in base_link, with all moving joints at zero."""
    turn, position = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], [0, 0, 0]
    joints = {joint.find("child").get("link"): joint for joint in robot.findall("joint")}
    while link != "base_link":
        origin = joints[link].find("origin")
        own_turn = rotation(numbers(origin.get("rpy", "0 0 0")))
        position = [
            sum(own_turn[i][k] * position[k] for k in range(3)) + numbers(origin.get("xyz"))[i] for i in range(3)
        ]
        turn = [[sum(own_turn[i][k] * turn[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
        link = joints[link].find("parent").get("link")
    return turn, position


def view_direction(robot, optical_frame):
    turn, _ = place_in_base(robot, optical_frame)
    return [row[2] for row in turn]


def test_weight(simulated):
    masses = [float(mass.get("value")) for mass in simulated.iter("mass")]
    assert sum(masses) == pytest.approx(2.8)


def test_center_of_mass_is_in_the_middle_of_the_motors(simulated):
    """Without the propellers, which sit higher. The gimbal hangs low, so the body's own center has to make up for it."""
    moments = [0, 0, 0]
    for link in simulated.findall("link"):
        if link.find("inertial") is None or link.get("name").startswith("rotor"):
            continue
        turn, position = place_in_base(simulated, link.get("name"))
        origin = link.find("inertial/origin")
        own = numbers(origin.get("xyz")) if origin is not None else [0, 0, 0]
        center = [position[i] + sum(turn[i][k] * own[k] for k in range(3)) for i in range(3)]
        mass = float(link.find("inertial/mass").get("value"))
        moments = [moment + mass * part for moment, part in zip(moments, center, strict=True)]
    assert moments == pytest.approx([0, 0, 0], abs=1e-9)


def test_motors_are_438_mm_apart_and_in_the_order_of_px4(simulated):
    places = [place_in_base(simulated, f"rotor_{i}")[1][:2] for i in range(4)]
    assert places == [pytest.approx(xy) for xy in [(0.219, -0.219), (-0.219, 0.219), (0.219, 0.219), (-0.219, -0.219)]]


def test_hovers_at_47_percent_throttle(simulated):
    """PX4 turns 0 to 100 % throttle into 150 to 1000 rad/s, and the thrust is the motor constant times the speed squared."""
    motors = [plugin for plugin in simulated.iter("plugin") if plugin.find("motorConstant") is not None]
    constants = {float(motor.findtext("motorConstant")) for motor in motors}
    assert len(motors) == 4 and len(constants) == 1
    speed_rad_s = math.sqrt(2.8 * GRAVITY / 4 / constants.pop())
    assert (speed_rad_s - 150) / (1000 - 150) == pytest.approx(0.47, abs=0.01)


@pytest.mark.parametrize("which", ["real", "simulated"])
def test_cameras_look_the_right_way(which, request):
    robot = request.getfixturevalue(which)
    tilt = math.radians(30)
    for frame in ("front_color_optical_frame", "front_depth_optical_frame"):
        assert view_direction(robot, frame) == pytest.approx([math.cos(tilt), 0, -math.sin(tilt)], abs=1e-9)
    assert view_direction(robot, "down_optical_frame") == pytest.approx([0, 0, -1], abs=1e-9)
    turn, _ = place_in_base(robot, "down_optical_frame")
    assert [row[1] for row in turn] == pytest.approx([-1, 0, 0], abs=1e-9)  # down in the picture is the drone's rear


def test_nothing_hangs_lower_than_the_feet(real):
    base = next(link for link in real.findall("link") if link.get("name") == "base_link")
    feet = [
        numbers(part.find("origin").get("xyz"))[2] - float(part.find("geometry/sphere").get("radius"))
        for part in base.findall("collision")
        if part.get("name").startswith("foot")
    ]
    assert len(feet) == 4 and max(feet) == pytest.approx(min(feet))
    lens = place_in_base(real, "down_optical_frame")[1][2]
    assert lens > min(feet) + 0.02


@pytest.mark.parametrize("which", ["real", "simulated"])
def test_gimbal_turns_both_ways(which, request):
    """Roll sits on the body and pitch on roll: hive_sim_drone/gimbal.py counts on this order. Task m5 asks for 20 degrees."""
    joints = {joint.get("name"): joint for joint in request.getfixturevalue(which).findall("joint")}
    for name, parent, axis in (
        ("gimbal_roll_joint", "base_link", [1, 0, 0]),
        ("gimbal_pitch_joint", "gimbal_roll_link", [0, 1, 0]),
    ):
        joint = joints[name]
        assert joint.get("type") == "revolute" and joint.find("parent").get("link") == parent
        assert numbers(joint.find("axis").get("xyz")) == axis
        limit = joint.find("limit")
        assert float(limit.get("upper")) == -float(limit.get("lower")) > math.radians(20)


def test_the_real_drone_gets_nothing_from_gazebo(real):
    assert not list(real.iter("gazebo")) and not list(real.iter("plugin"))


def test_simulation_has_no_gps_and_no_compass(simulated):
    kinds = sorted(sensor.get("type") for sensor in simulated.iter("sensor"))
    assert kinds == ["air_pressure", "camera", "camera", "depth_camera", "imu"]
