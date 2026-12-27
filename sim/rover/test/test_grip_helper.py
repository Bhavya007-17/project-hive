"""When the helper holds the box and when it lets go, and what it lets the rover see."""

import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import xacro
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.true_places import Place
from hive_sim_rover.grip_helper import BOX_IN_GRIPPER_M, DECK_FRONT_M, DECK_HEIGHT_M, deck_edge, decide, has_ended, seen_from, sight

GOOD = BOX_IN_GRIPPER_M


@pytest.mark.parametrize(
    "held, ended, gap_m, box, order",
    [
        (False, True, 0.127, GOOD, "attach"),
        (False, False, 0.127, GOOD, None),  # held now, the pressing jaws would tremble and the grip might never end
        (False, True, 0.146, GOOD, None),  # jaws still open around the box
        (False, True, 0.117, GOOD, None),  # jaws closed further than a box allows
        (False, True, 0.127, (0.05, 0.0, GOOD[2]), None),  # box is somewhere else
        (False, True, 0.127, (0.0, 0.0, GOOD[2] - 0.05), None),  # box is too low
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
    """The rover at (2.2, -0.5) with yaw 90 degrees, the mule with yaw 0 and 50 mm between its deck and the rover's side."""
    mule = Place(2.2 - 0.275 - 0.05 - 0.254, -0.5, 0.0, 0.0, 0.0)
    rover = Place(2.2, -0.5, 0.0, math.pi / 2, 0.0)
    assert sight(rover, deck_edge(mule)) == pytest.approx((0.0, 0.325, 0.2179, math.pi / 2))


def test_the_deck_is_as_large_as_in_the_description_of_the_mule():
    file = Path(get_package_share_directory("mule_description")) / "urdf" / "mule.urdf.xacro"
    robot = ET.fromstring(xacro.process_file(str(file)).toxml())
    size = robot.find("link[@name='deck']/collision/geometry/box").get("size").split()
    height = robot.find("joint[@name='deck_joint']/origin").get("xyz").split()[2]
    assert (float(size[0]) / 2, float(height)) == (DECK_FRONT_M, DECK_HEIGHT_M)
