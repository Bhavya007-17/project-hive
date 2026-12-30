"""When the helper holds the box, when it lets go and when it drops it, and what it lets the rover see."""

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import xacro
import yaml
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from hive_sim_arena.rooms import BOX_NAMES
from hive_sim_arena.true_places import Place
from hive_sim_rover import grip_helper
from hive_sim_rover.grip_helper import (
    BOX,
    BOX_IN_GRIPPER_M,
    DECK_FRONT_M,
    DECK_HEIGHT_M,
    STILL_MPS,
    STILL_RADPS,
    GripHelper,
    deck_edge,
    decide,
    drives,
    has_ended,
    seen_from,
    sight,
    speed,
)
from hive_sim_rover.rover import NAME
from rclpy.time import Time
from std_msgs.msg import String

GOOD = BOX_IN_GRIPPER_M
LISTS = Path(__file__).resolve().parents[3] / "contracts" / "executive" / "lists.json"


@pytest.mark.parametrize(
    "held, may_hold, ended, gap_m, box, order",
    [
        (False, True, True, 0.127, GOOD, "attach"),
        (False, True, False, 0.127, GOOD, None),  # held now, the pressing jaws would tremble and the grip might never end
        (False, True, True, 0.140, GOOD, None),  # jaws still open around the box
        (False, True, True, 0.117, GOOD, None),  # jaws closed further than a box allows
        (False, True, True, 0.127, (GOOD[0] + 0.05, 0.0, 0.0), None),  # box is somewhere else
        (False, True, True, 0.127, (GOOD[0], 0.0, -0.05), None),  # box is too low
        (True, True, True, 0.127, GOOD, None),
        (True, True, False, 0.1295, GOOD, None),
        (True, True, False, 0.131, GOOD, "detach"),
        (True, False, True, 0.127, GOOD, "detach"),  # the rover drives with the box
        (False, False, True, 0.127, GOOD, None),  # it drives, or the jaws have not been open since it dropped the box
    ],
)
def test_decide(held, may_hold, ended, gap_m, box, order):
    assert decide(held, may_hold, ended, gap_m, box) == order


def test_standing_still_is_what_the_contract_says():
    starts = {}
    json.loads(LISTS.read_text(), object_hook=lambda row: starts.update({row.get("value"): row["start"]}) if "start" in row else row)
    assert (starts["M-still"], starts["M-still-yaw"]) == (STILL_MPS, STILL_RADPS)


@pytest.mark.parametrize(
    "way_m, turned_rad, driven",
    [(0.0, 0.0, False), (0.00008, 0.0003, False), (0.00011, 0.0, True), (-0.00011, 0.0, True), (0.0, -0.00035, True)],
)
def test_the_rover_drives_when_its_base_moves_or_turns_on_the_spot(way_m, turned_rad, driven):
    """Between two of Gazebo's messages, 0.02 s apart. The heading goes over the jump from pi to -pi."""
    before = Place(2.0, 1.0, 0.0, math.pi, 0.0)
    now = Place(2.0 - way_m, 1.0, 0.0, math.remainder(math.pi + turned_rad, math.tau), 0.0)
    assert drives(*speed(before, now, 0.02)) is driven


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


def test_the_rover_sees_the_deck_of_a_mule_that_stands_before_it():
    """With 70 mm between the front of the rover and the deck."""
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
    """The helper without ROS. It is its own clock, its own true places, its own topics and its own log. One box is well
    gripped between the jaws, wherever the rover stands. The others lie 2 m to its left."""

    def __init__(self, in_jaws=BOX):
        self.in_jaws, self.box = in_jaws, None
        self.truth, self.world, self.number, self.looked_at_s, self.at_s, self.clock_s = self, "", "8", None, 5.0, 5.0
        self.seen, self.sent_s, self.said, self.told = {"box": self}, [], [], []
        self.gap_m, self.ended, self.held, self.dropped, self.rover_before = 0.141, True, False, False, None
        self.joints_added, self.joints_ready = set(BOX_NAMES), set(BOX_NAMES)
        self.rover = Place(0.0, 0.0, 0.0, 0.0, 0.0)
        self.orders = {(box, order): Told(self, box, order) for box in BOX_NAMES for order in ("attach", "detach")}

    def of(self, name):
        jaws = Place(0.3, 0.0, 0.0, 0.0, 0.0)  # as seen from the rover
        x_m, y_m, yaw_rad = self.rover.x_m, self.rover.y_m, self.rover.yaw_rad
        ahead_m = jaws.x_m + GOOD[0]
        box = Place(x_m + ahead_m * math.cos(yaw_rad), y_m + ahead_m * math.sin(yaw_rad), 0.0, yaw_rad, 0.0)
        others = dict.fromkeys(BOX_NAMES, Place(0.0, 2.0, 0.0635, 0.0, 0.0))
        return {**others, NAME: self.rover, "gripper_body": jaws, self.in_jaws: box}.get(name)

    def get_clock(self):
        return self

    def now(self):
        return Time(seconds=self.clock_s)

    def publish(self, message):
        self.sent_s.append(Time.from_msg(message.header.stamp).nanoseconds / 1e9)

    def get_logger(self):
        return self

    def error(self, text):
        self.said.append(text)

    def info(self, text):
        pass

    def after(self, rover=None, gap_m=None):
        """What the helper orders when it looks again 0.02 s later. Gazebo obeys at once."""
        self.told.clear()
        self.at_s, self.rover, self.gap_m = self.at_s + 0.02, rover or self.rover, gap_m or self.gap_m
        self.look()
        return self.told[:]


class Told:
    def __init__(self, helper, box, order):
        self.helper, self.box, self.order = helper, box, order

    def publish(self, _):
        assert self.box == self.helper.in_jaws, "an order to the joint of another box"
        self.helper.told.append(self.order)
        self.helper.held = self.order == "attach"


def test_a_place_carries_its_own_time_and_is_sent_once():
    """When Gazebo's places stand still, the clock runs on. An old place with a new stamp would pass for a new look."""
    helper = Pretend()
    for helper.at_s, helper.clock_s in ((5.0, 5.0), (5.02, 5.05), (5.02, 5.1), (5.02, 9.0), (9.04, 9.05)):
        helper.look()
    assert helper.sent_s == pytest.approx([5.0, 5.02, 9.04])


@pytest.mark.parametrize("moved", [Place(0.001, 0.0, 0.0, 0.0, 0.0), Place(0.0, 0.0, 0.0, 0.01, 0.0)])
def test_drops_the_box_when_the_rover_drives_and_holds_it_again_only_after_a_new_grip(moved):
    helper = Pretend()
    helper.look()
    assert helper.after(gap_m=0.127) == ["attach"]
    assert helper.after() == [] and not helper.said  # it stands still with the box
    assert helper.after(rover=moved) == ["detach"]
    assert len(helper.said) == 1 and "DROPPED" in helper.said[0] and "drives while it holds the box" in helper.said[0]
    assert helper.after() == []  # it stands again, and the jaws are still closed around the box
    assert helper.after(gap_m=0.140) == []
    assert helper.after(gap_m=0.127) == ["attach"]
    assert len(helper.said) == 1


def test_the_joint_is_ready_before_the_first_grip_has_ended(monkeypatch):
    """Gazebo's new joint holds the box from the moment it is added, and the jaws still have to close."""
    added = []
    monkeypatch.setattr(grip_helper, "add_joint", lambda *where: added.append(where))
    helper = Pretend()
    helper.joints_added, helper.joints_ready, helper.ended = set(), set(), False
    helper.look()
    assert helper.after() == [] and not added  # the jaws are open
    assert helper.after(gap_m=0.129) == [] and len(added) == 1
    helper.on_state(String(data="attached"))
    assert helper.told == ["detach"] and not helper.held
    helper.ended = True
    assert helper.after(gap_m=0.127) == []  # the joint has not let go yet
    helper.on_state(String(data="detached"))
    assert helper.after() == ["attach"] and len(added) == 1


def test_does_not_take_hold_of_a_box_while_the_rover_drives():
    helper = Pretend()
    helper.look()
    assert helper.after(rover=Place(0.001, 0.0, 0.0, 0.0, 0.0), gap_m=0.127) == []
    assert helper.after() == ["attach"] and not helper.said


@pytest.mark.parametrize("box", BOX_NAMES)
def test_holds_the_box_that_is_between_the_jaws_and_no_other(box):
    """A gray box taken by mistake is a gray box in the jaws. The rover still sees only the red one."""
    helper = Pretend(in_jaws=box)
    helper.look()
    assert helper.after(gap_m=0.127) == ["attach"] and helper.held
    helper.on_state(String(data="attached"))
    assert helper.after(gap_m=0.131) == ["detach"]
    assert len(helper.sent_s) == (3 if box == BOX else 0)  # the others lie too far away to be seen


def test_a_second_box_gets_a_joint_of_its_own(monkeypatch):
    added = []
    monkeypatch.setattr(grip_helper, "add_joint", lambda world, number, box: added.append(box))
    helper = Pretend()
    helper.joints_added, helper.joints_ready = set(), set()
    helper.look()
    for box in (BOX, "gray_box_2", BOX):
        helper.after(gap_m=0.140)
        helper.in_jaws = box
        helper.after(gap_m=0.129)
        helper.on_state(String(data="detached"))
        assert helper.after(gap_m=0.127) == ["attach"], box
    assert added == [BOX, "gray_box_2"]


def test_the_bridge_carries_the_orders_for_every_box():
    file = Path(get_package_share_directory("rover_bringup")) / "config" / "bridge.yaml"
    names = [row["ros_topic_name"] for row in yaml.safe_load(file.read_text()) if row["direction"] == "ROS_TO_GZ"]
    assert sorted(names) == sorted(f"/{NAME}/grip/{box}/{order}" for box in BOX_NAMES for order in ("attach", "detach"))
