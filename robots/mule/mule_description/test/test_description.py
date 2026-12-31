"""The mule's description: sizes of the task, and what the switch between real robot and simulation may change."""

import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

FILE = Path(__file__).parents[1] / "urdf" / "mule.urdf.xacro"


def describe(*args):
    text = subprocess.run(["xacro", FILE, *args], check=True, capture_output=True, text=True).stdout
    return ET.fromstring(text)


@pytest.fixture(scope="module")
def real():
    return describe()


@pytest.fixture(scope="module")
def simulated():
    return describe("sim:=true", "controllers:=/controllers.yaml")


def joints(robot):
    return {
        joint.get("name"): (
            joint.get("type"),
            joint.find("parent").get("link"),
            [float(number) for number in joint.find("origin").get("xyz").split()],
        )
        for joint in robot.findall("joint")
    }


def test_sizes_are_those_of_the_task(real):
    found = joints(real)
    left, right = found["fl_wheel_joint"][2], found["fr_wheel_joint"][2]
    rear = found["rl_wheel_joint"][2]
    assert left[1] - right[1] == pytest.approx(0.610)
    assert left[0] - rear[0] == pytest.approx(0.3556)
    assert found["deck_joint"][2] == pytest.approx([0, 0, 0.2179])
    for name in ("fl", "fr", "rl", "rr"):
        assert found[f"{name}_wheel_joint"][2][2] == pytest.approx(0.0965)
        wheel = real.find(f"link[@name='{name}_wheel']/collision/geometry/cylinder")
        assert float(wheel.get("radius")) == pytest.approx(0.0965)
        assert float(wheel.get("length")) == pytest.approx(0.051)


def test_mass_is_inside_the_estimate_of_the_cad(real):
    assert 14 <= sum(float(mass.get("value")) for mass in real.iter("mass")) <= 18


def test_nothing_touches_the_wheels(real):
    """At least 1/4 in between tyre and frame."""
    track = joints(real)["fl_wheel_joint"][2][1]
    width = float(real.find("link[@name='fl_wheel']/collision/geometry/cylinder").get("length"))
    frame = float(real.find("link[@name='body']/collision/geometry/box").get("size").split()[1])
    assert track - width / 2 - frame / 2 >= 0.00635


def test_switch_keeps_links_and_joints(real, simulated):
    assert joints(real) == joints(simulated)
    assert [link.get("name") for link in real.findall("link")] == [
        link.get("name") for link in simulated.findall("link")
    ]


def test_switch_changes_the_motor_plugin(real, simulated):
    def motors(robot):
        system = robot.find("ros2_control[@type='system']")
        return system.findtext("hardware/plugin"), [ET.tostring(joint).strip() for joint in system.findall("joint")]

    plugin, wheels = motors(real)
    simulated_plugin, simulated_wheels = motors(simulated)
    assert plugin == "rosbot_hardware_interfaces/RosbotSystem"
    assert simulated_plugin == "gz_ros2_control/GazeboSimSystem"
    assert wheels == simulated_wheels and len(wheels) == 4
    assert not real.findall("gazebo")


def test_simulated_gyro_drifts_like_the_real_one(simulated):
    """About 0.5 degrees a minute, site/notes/software/mule.md."""
    offset = simulated.findtext("gazebo/sensor[@name='imu']/imu/angular_velocity/z/noise/bias_mean")
    assert math.degrees(float(offset)) * 60 == pytest.approx(0.5)


def test_simulated_wheels_are_a_little_wrong(simulated):
    """Left and right differ, so the wheel odometry drifts as on a real robot."""
    radius = {
        name: float(simulated.find(f"link[@name='{name}_wheel']/collision/geometry/cylinder").get("radius"))
        for name in ("fl", "fr")
    }
    assert 0.0005 < radius["fl"] - radius["fr"] < 0.002
