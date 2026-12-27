"""The settings of the controllers against the rover's model. Both name the wheels' size and places."""

import subprocess
from pathlib import Path

import pytest
import yaml
from ament_index_python.packages import get_package_share_directory
from urdf_parser_py.urdf import URDF

CONTROLLERS = Path(__file__).parents[1] / "config" / "controllers.yaml"


@pytest.fixture(scope="module")
def robot():
    model = Path(get_package_share_directory("rover_description")) / "urdf" / "rover.urdf.xacro"
    done = subprocess.run(["xacro", str(model), "sim:=false"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return URDF.from_xml_string(done.stdout.encode())


def test_wheel_controller_knows_the_wheels_of_the_model(robot):
    drive = yaml.safe_load(CONTROLLERS.read_text())["/rover_01/diff_drive_controller"]["ros__parameters"]
    joints = {joint.name: joint for joint in robot.joints}
    left, right = drive["left_wheel_names"], drive["right_wheel_names"]
    assert sorted(left + right) == sorted(name for name in joints if name.endswith("_wheel_joint"))
    for side, names in ((1, left), (-1, right)):
        for name in names:
            assert joints[name].origin.xyz[1] == pytest.approx(side * drive["wheel_separation"] / 2), name
            wheel = next(link for link in robot.links if link.name == joints[name].child)
            assert wheel.collision.geometry.radius == pytest.approx(drive["wheel_radius"]), name
