"""When the helper holds the box and when it lets go, and what it lets the rover see."""

import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import xacro
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.true_places import Place
from hive_sim_rover.grip_helper import (
    BOX,
    BOX_IN_GRIPPER_M,
    DECK_FRONT_M,
    DECK_HEIGHT_M,
    GripHelper,
    deck_edge,
    decide,
    has_ended,
    seen_from,
    sight,
)
from hive_sim_rover.rover import NAME
from rclpy.time import Time

GOOD = BOX_IN_GRIPPER_M


@pytest.mark.parametrize(
    "held, ended, gap_m, box, order",
    [
        (False, True, 0.127, GOOD, "attach"),
        (False, False, 0.127, GOOD, None),  # held now, the pressing jaws would tremble and the grip might never end
        (False, True, 0.140, GOOD, None),  # jaws still open around the box
        (False, True, 0.117, GOOD, None),  # jaws closed further than a box allows
        (False, True, 0.127, (GOOD[0] + 0.05, 0.0, 0.0), None),  # box is somewhere else
        (False, True, 0.127, (GOOD[0], 0.0, -0.05), None),  # box is too low
        (True, True, 0.127, GOOD, None),
        (True, False, 0.1295, GOOD, None),
        (True, False, 0.131, GOOD, "detach"),
    ],
)
def test_decide(held, ended, gap_m, box, order):
    assert decide(held, ended, gap_m, box) == order


def goal(at_s, status):
    message = GoalStatus(status=status)
    message.goal_info.stamp.sec = at_s
    return message


@pytest.mark.parametrize(
    "goals, ended",
    [
        ([], False),
        ([goal(5, GoalStatus.STATUS_SUCCEEDED)], True),
        ([goal(5, GoalStatus.STATUS_SUCCEEDED), goal(9, GoalStatus.STATUS_EXECUTING)], False),
        ([goal(9, GoalStatus.STATUS_SUCCEEDED), goal(5, GoalStatus.STATUS_CANCELED)], True),  # in any order
        ([goal(9, GoalStatus.STATUS_CANCELED)], False),
    ],
)
def test_only_the_newest_goal_of_the_jaws_counts(goals, ended):
    assert has_ended(goals) == ended


def test_seen_from():
    rover = Place(x_m=2.0, y_m=1.0, z_m=0.1, yaw_rad=math.pi / 2, tilt_rad=0.0)
    assert seen_from(rover, 2.0, 1.5, 0.3) == pytest.approx((0.5, 0.0, 0.2))
    assert seen_from(rover, 1.5, 1.0, 0.1) == pytest.approx((0.0, 0.5, 0.0))


def test_the_rover_sees_a_box_from_where_it_stands():
    rover = Place(2.0, 1.0, 0.0, math.pi / 2, 0.0)
    assert sight(rover, Place(1.9, 1.5, 0.0635, math.pi / 4, 0.0)) == pytest.approx((0.5, 0.1, 0.0635, -math.pi / 4))


def test_the_rover_sees_nothing_that_is_farther_away_than_one_meter():
    rover = Place(2.0, 1.0, 0.0, 0.0, 0.0)
    assert sight(rover, Place(2.9, 1.0, 0.0, 0.0, 0.0))
    assert sight(rover, Place(3.1, 1.0, 0.0, 0.0, 0.0)) is None


def test_the_deck_of_the_mule_at_the_handoff_place():
    """The rover at (2.2, -0.5) looks at the mule, with 70 mm between its front and the mule's deck."""
    mule = Place(2.2 - 0.181 - 0.07 - 0.254, -0.5, 0.0, 0.0, 0.0)
    rover = Place(2.2, -0.5, 0.0, math.pi, 0.0)
    assert sight(rover, deck_edge(mule)) == pytest.approx((0.251, 0.0, 0.2179, 0.0))


def test_the_box_is_held_where_the_model_of_the_rover_has_its_grip_point():
    file = Path(get_package_share_directory("rover_description")) / "urdf" / "rover.urdf.xacro"
    robot = ET.fromstring(xacro.process_file(str(file)).toxml())
    joint = robot.find("joint[@name='grip_point_joint']")
    assert joint.find("parent").get("link") == "gripper_body"
    assert tuple(float(part) for part in joint.find("origin").get("xyz").split()) == BOX_IN_GRIPPER_M


def test_the_deck_is_as_large_as_in_the_description_of_the_mule():
    file = Path(get_package_share_directory("mule_description")) / "urdf" / "mule.urdf.xacro"
    robot = ET.fromstring(xacro.process_file(str(file)).toxml())
    size = robot.find("link[@name='deck']/collision/geometry/box").get("size").split()
    height = robot.find("joint[@name='deck_joint']/origin").get("xyz").split()[2]
    assert (float(size[0]) / 2, float(height)) == (DECK_FRONT_M, DECK_HEIGHT_M)


class Pretend(GripHelper):
    """The helper without ROS. It is its own clock, its own true places and its own topics."""

    def __init__(self):
        self.truth, self.number, self.gap_m, self.looked_at_s = self, "8", None, None
        self.seen, self.sent_s, self.at_s, self.clock_s = {"box": self}, [], 5.0, 5.0

    def of(self, name):
        return {NAME: Place(0.0, 0.0, 0.0, 0.0, 0.0), BOX: Place(0.4, 0.0, 0.0, 0.0, 0.0)}.get(name)

    def get_clock(self):
        return self

    def now(self):
        return Time(seconds=self.clock_s)

    def publish(self, message):
        self.sent_s.append(Time.from_msg(message.header.stamp).nanoseconds / 1e9)


def test_a_place_carries_its_own_time_and_is_sent_once():
    """When Gazebo's places stand still, the clock runs on. An old place with a new stamp would pass for a new look."""
    helper = Pretend()
    for helper.at_s, helper.clock_s in ((5.0, 5.0), (5.02, 5.05), (5.02, 5.1), (5.02, 9.0), (9.04, 9.05)):
        helper.look()
    assert helper.sent_s == pytest.approx([5.0, 5.02, 9.04])
