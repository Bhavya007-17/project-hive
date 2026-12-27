"""How a script looks for box and deck when MoveIt or the sender of their places starts later than the script. No simulator
runs here."""

import threading
import time

import pytest
import rclpy
from geometry_msgs.msg import PoseStamped
from hive_sim_rover.loader import LOOK_S, Loader
from hive_sim_rover.rover import ARM, NAME
from moveit_msgs.action import ExecuteTrajectory, MoveGroup
from moveit_msgs.srv import ApplyPlanningScene
from rclpy.action import ActionServer
from rclpy.time import Time
from rosgraph_msgs.msg import Clock

DOMAIN = 93
LATE_S = LOOK_S + 2.0


class Others:
    """The simulator's clock at once, and later MoveIt and the grip helper, which sends only what is in sight."""

    def __init__(self, moveit_at_s=0.0, sender_at_s=0.0, in_sight=("deck",)):
        self.moveit_at_s, self.sender_at_s, self.in_sight = moveit_at_s, sender_at_s, in_sight
        self.began_s, self.stop = time.monotonic(), threading.Event()
        self.thread = threading.Thread(target=self.run)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=10)

    def now_s(self):
        return 100 + time.monotonic() - self.began_s

    def run(self):
        context = rclpy.Context()
        rclpy.init(context=context, domain_id=DOMAIN)
        node = rclpy.create_node("others", namespace=NAME, context=context)
        clock, actions, topics = node.create_publisher(Clock, "/clock", 1), [], {}
        while not self.stop.wait(0.01):
            stamp = Time(seconds=self.now_s()).to_msg()
            clock.publish(Clock(clock=stamp))
            if not actions and self.now_s() > 100 + self.moveit_at_s:
                kinds = {"move_action": MoveGroup, "execute_trajectory": ExecuteTrajectory}
                actions = [ActionServer(node, kind, name, lambda _: None) for name, kind in kinds.items()]
                node.create_service(ApplyPlanningScene, "apply_planning_scene", lambda _, answer: answer)
            if not topics and self.now_s() > 100 + self.sender_at_s:
                topics = {name: node.create_publisher(PoseStamped, f"seen/{name}", 1) for name in ("box", "deck")}
            for name in self.in_sight if topics else ():
                message = PoseStamped()
                message.header.stamp = stamp
                message.pose.position.x, message.pose.orientation.w = 0.33, 1.0
                topics[name].publish(message)
        for action in actions:
            action.destroy()
        node.destroy_node()
        rclpy.shutdown(context=context)


@pytest.fixture
def loader():
    rclpy.init(domain_id=DOMAIN)
    node = Loader("looker", sim=True)
    node.geometry, node.position = "known", dict.fromkeys(ARM, 0.0)
    yield node
    node.destroy_node()
    rclpy.shutdown()


def test_the_clock_runs_on_while_the_script_waits_for_moveit(loader):
    """It once stood still there and then jumped over the whole time of the first look: no mule in sight, beside the mule."""
    with Others(moveit_at_s=LATE_S) as others:
        loader.wait_until_ready(20)
        assert loader.now_s() == pytest.approx(others.now_s(), abs=0.2)
        assert loader.look_for("deck") == pytest.approx((0.33, 0.0, 0.0, 0.0))


def test_sees_the_deck_although_the_sender_starts_late(loader):
    with Others(sender_at_s=LATE_S):
        loader.wait_until_ready(20)
        assert loader.look_for("deck") == pytest.approx((0.33, 0.0, 0.0, 0.0))


def test_nothing_in_sight_is_no_error_of_the_sender(loader):
    with Others(in_sight=()):
        loader.wait_until_ready(20)
        assert loader.look_for("deck") is None


def test_says_so_when_nobody_sends(loader):
    with Others(sender_at_s=60), pytest.raises(RuntimeError, match="nobody sends seen/box and seen/deck"):
        loader.wait_until_ready(2)
