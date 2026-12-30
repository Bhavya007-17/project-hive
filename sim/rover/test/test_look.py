"""How a script looks for box and deck when MoveIt or the sender of their places starts later than the script. No simulator
runs here."""

import threading
import time

import pytest
import rclpy
from geometry_msgs.msg import PoseStamped
from hive_sim_arena.true_places import Place
from hive_sim_rover import grip_helper
from hive_sim_rover.loader import LOOK_S, Loader
from hive_sim_rover.rover import ARM, NAME
from moveit_msgs.action import ExecuteTrajectory, MoveGroup
from moveit_msgs.srv import ApplyPlanningScene
from rclpy.action import ActionServer
from rclpy.executors import SingleThreadedExecutor
from rclpy.parameter import Parameter
from rclpy.time import Time
from rosgraph_msgs.msg import Clock

DOMAIN = 93
LATE_S = LOOK_S + 2.0


class Others:
    """The simulator's clock at once, and later MoveIt and the grip helper, which sends only what is in sight."""

    def __init__(self, moveit_at_s=0.0, sender_at_s=0.0, in_sight=("deck",)):
        self.moveit_at_s, self.sender_at_s, self.in_sight = moveit_at_s, sender_at_s, in_sight
        self.began_s, self.stop, self.no_sender = time.monotonic(), threading.Event(), threading.Event()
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
        try:
            self.send(node)
        finally:
            node.destroy_node()
            rclpy.shutdown(context=context)

    def send(self, node):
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
            if self.no_sender.is_set():
                for topic in topics.values():
                    node.destroy_publisher(topic)
                topics, self.sender_at_s = {}, float("inf")
            for name in self.in_sight if topics else ():
                message = PoseStamped()
                message.header.stamp = stamp
                message.pose.position.x, message.pose.orientation.w = 0.33, 1.0
                topics[name].publish(message)
        for action in actions:
            action.destroy()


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


def test_says_so_when_the_sender_has_ended(loader):
    """Once this passed for "nothing in sight", and the rover drove on as if there was no mule."""
    with Others() as others:
        loader.wait_until_ready(20)
        assert loader.look_for("deck")
        others.no_sender.set()
        assert loader.wait(lambda: not loader.count_publishers("seen/deck"), 10)
        with pytest.raises(RuntimeError, match="nobody sends seen/deck any more"):
            loader.look_for("deck")


class Places:
    """Gazebo's true places: the mule's deck begins 0.33 m before the rover, no box. Their time runs on until they stand."""

    def __init__(self, others):
        self.others, self.stood_s = others, None

    @property
    def at_s(self):
        return self.stood_s or self.others.now_s()

    def of(self, name):
        at_x_m = {NAME: 0.0, grip_helper.MULE: 0.33 - grip_helper.DECK_FRONT_M}
        return Place(at_x_m[name], 0.0, 0.0, 0.0, 0.0) if name in at_x_m else None


@pytest.fixture
def places(loader, monkeypatch):
    """The real grip helper runs. It stands still while it asks Gazebo for the rover's number."""
    monkeypatch.setattr(grip_helper, "rover_number", lambda: time.sleep(LATE_S) or "8")
    helper, executor = grip_helper.GripHelper(), SingleThreadedExecutor()
    helper.set_parameters([Parameter("use_sim_time", value=True)])
    executor.add_node(helper)
    ended = threading.Event()

    def spin():
        while not ended.is_set():
            executor.spin_once(timeout_sec=0.1)

    thread = threading.Thread(target=spin)
    with Others(sender_at_s=60) as others:
        helper.truth = Places(others)
        thread.start()
        try:
            yield helper.truth
        finally:
            ended.set()
            thread.join(timeout=10)  # first, because shutdown() does not wait for a thread that still spins
            executor.shutdown()
            helper.destroy_node()


def test_sees_the_deck_although_the_grip_helper_still_waits_for_gazebo(loader, places):
    """Until the helper has the rover's number it is no sender."""
    loader.wait_until_ready(20)
    assert loader.look_for("deck")[:2] == pytest.approx((0.33, 0.0))


def test_an_old_place_is_not_seen(loader, places):
    """Gazebo's places stand still while the clock runs on."""
    loader.wait_until_ready(20)
    assert loader.look_for("deck")
    places.stood_s = places.at_s
    loader.wait(lambda: False, 0.5)
    assert loader.look_for("deck") is None


def test_says_so_when_nobody_sends(loader):
    with Others(sender_at_s=60), pytest.raises(RuntimeError, match="nobody sends seen/box and seen/deck"):
        loader.wait_until_ready(2)
