"""The rover believes only joint states from after its question or its command. No ROS program runs here."""

from types import SimpleNamespace

import pytest
from hive_sim_rover.loader import Loader
from hive_sim_rover.picker import BOX_M, folded_arm
from hive_sim_rover.rover import WHEELS
from rclpy.time import Time

TICK_S = 0.01
BEGAN_S = 100.0
STANDS, TURNS = dict.fromkeys(WHEELS, 0.0), dict.fromkeys(WHEELS, 5.0)
HOLDS = {"position": {"gripper_joint": BOX_M}}  # and no force, as from the driver of the real gripper
EMPTY = {"position": {"gripper_joint": 0.117}}
FOLDED = folded_arm()


class Pretend(Loader):
    """Takes the place of ROS below the rover. What it has heard is old, and then come the joint states of news(time)."""

    def __init__(self, old, news):
        self.sim, self.time_s, self.news, self.sent = True, BEGAN_S, news, []
        self.position, self.velocity = {}, {}
        self.folded = FOLDED
        self.stalled, self.asked_jaws, self.jaws_stall = True, [], True
        self.hear(old, BEGAN_S - 1)

    def hear(self, state, at_s):
        for kind, values in state.items():
            getattr(self, kind).update(values)
        self.joints_at_s = at_s

    def now_s(self):
        return self.time_s

    def get_clock(self):
        return self

    def now(self):
        return Time(seconds=self.time_s)

    def move_gripper(self, gap_m):
        self.asked_jaws.append(gap_m)
        return SimpleNamespace(stalled=self.jaws_stall)

    def let_messages_in(self, longest_s):
        self.time_s += TICK_S
        assert self.time_s < BEGAN_S + 60, "waits without an end"
        if state := self.news(self.time_s):
            self.hear(state, self.time_s)

    def send(self, forward_mps, turn_radps):
        sent, next_s = self.now(), self.time_s + 0.05
        self.sent.append((forward_mps, turn_radps))
        while self.time_s < next_s:
            self.let_messages_in(TICK_S)
        return sent


def silence(_):
    return None


def test_stop_sends_zero_also_when_the_wheels_stand():
    """The last speed stays valid for 0.5 s. Without a zero the rover would start after the stop."""
    rover = Pretend({"velocity": STANDS}, lambda _: {"velocity": STANDS})
    rover.stop()
    assert rover.sent and set(rover.sent) == {(0, 0)}


def test_stop_does_not_believe_what_was_heard_before():
    rover = Pretend({"velocity": STANDS}, lambda at_s: {"velocity": TURNS if at_s < BEGAN_S + 1 else STANDS})
    rover.stop()
    assert rover.time_s == pytest.approx(BEGAN_S + 1, abs=0.1)
    assert set(rover.sent) == {(0, 0)} and len(rover.sent) >= 19


def test_stop_says_so_when_the_wheels_still_turn():
    rover = Pretend({"velocity": TURNS}, lambda _: {"velocity": TURNS})
    with pytest.raises(RuntimeError, match="still turn"):
        rover.stop()


def test_stop_says_so_when_nobody_tells_whether_the_wheels_stand():
    rover = Pretend({"velocity": STANDS}, silence)
    with pytest.raises(RuntimeError, match="joint states"):
        rover.stop()
    assert set(rover.sent) == {(0, 0)}


@pytest.mark.parametrize(
    "ask, old",
    [("holds", HOLDS), ("is_folded", {"position": FOLDED}), ("open_jaws", {"position": {"gripper_joint": 0.140}})],
)
def test_without_new_joint_states_there_is_no_answer(ask, old):
    with pytest.raises(RuntimeError, match="joint states"):
        getattr(Pretend(old, silence), ask)()


def test_a_box_lost_since_the_last_look_is_not_held():
    assert not Pretend(HOLDS, lambda _: EMPTY).holds()
    assert Pretend(EMPTY, lambda _: HOLDS).holds()


def test_jaws_that_nothing_stopped_hold_no_box():
    """Also when their gap happens to be as wide as a box."""
    rover = Pretend(HOLDS, lambda _: HOLDS)
    rover.jaws_stall = False
    with pytest.raises(RuntimeError, match="no box between the jaws after closing the jaws: gap 127.0 mm, nothing stopped them"):
        rover.close_on_box()
    assert not rover.holds()
    rover.jaws_stall = True
    rover.close_on_box()
    assert rover.holds()


@pytest.mark.parametrize("stops, state, asked", [(True, HOLDS, [0.117]), (False, HOLDS, [0.117]), (True, EMPTY, [])])
def test_asks_the_jaws_when_another_program_has_closed_them(stops, state, asked):
    """Only when the gap fits a box: open jaws must not close because somebody asks."""
    rover = Pretend(state, lambda _: state)
    rover.stalled, rover.jaws_stall = None, stops
    assert bool(rover.holds()) == (stops and state is HOLDS)
    assert rover.asked_jaws == asked


def test_an_arm_moved_since_the_last_look_is_not_folded():
    up = {"position": FOLDED | {"joint_2": 0.9}}
    folded = {"position": FOLDED}
    assert not Pretend(folded, lambda _: up).is_folded()
    assert Pretend(up, lambda _: folded).is_folded()


def test_the_arm_does_not_fold_with_a_box():
    with pytest.raises(RuntimeError, match="with a box the arm cannot fold"):
        Pretend(HOLDS, lambda _: HOLDS).fold_arm()


def test_the_rover_does_not_drive_with_an_arm_that_is_not_folded():
    """The reason names the joints."""
    turned = {"position": FOLDED | {"joint_1": 2.8845}}
    rover = Pretend(turned, lambda _: turned)
    with pytest.raises(RuntimeError, match=r"the arm is not folded.*'joint_1': 2.8845"):
        rover.follow([])
    assert not rover.sent
