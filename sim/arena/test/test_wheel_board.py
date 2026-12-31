"""The stand-in for the wheel board: its lock alone, and then between the simulated mule and a program that drives it."""

import subprocess

import pytest
import rclpy
from diagnostic_msgs.msg import DiagnosticStatus
from hive_sim_arena.mule import COMMAND_PERIOD_S, Mule, seconds
from hive_sim_arena.simulation import Simulation
from hive_sim_arena.wheel_board import WHEELS, Board
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool
from std_srvs.srv import Trigger

DOMAIN = 100
WHEEL_RADIUS_M = 0.0965
STILL_MPS = 0.01  # at the rim, as in test_driving.py
STANDS_WITHIN_S = 0.5  # test_driving.py allows 1.0 s after the last command, and 0.5 s of it is the wait for the next one


def standing(button_pressed=False, now_s=10.0):
    """A board with new wheel data, all wheels still."""
    board = Board(button_pressed)
    board.wheels, board.wheels_at_s = dict.fromkeys(WHEELS, 0.0), now_s
    return board


def test_starts_locked_and_opens_only_by_a_reset():
    board = standing()
    assert board.locked and board.cause == "start-up"
    assert board.reset(10.0) is None
    assert not board.locked


def test_starts_with_the_button_as_the_cause_when_it_is_pressed():
    assert standing(button_pressed=True).cause == "physical_stop"


def test_a_trigger_locks_and_the_first_cause_stays():
    board = standing()
    board.trigger()
    assert board.cause == "start-up"
    board.reset(10.0)
    board.trigger()
    assert board.locked and board.cause == "e_stop_trigger"


def commanded(speed_mps, turn_radps, at_s=9.6):
    def spoil(board):
        board.last_command, board.last_command_at_s = (speed_mps, turn_radps), at_s

    return spoil


def test_a_program_that_has_gone_silent_does_not_keep_it_locked():
    board = standing()
    commanded(0.4, 0.0, at_s=9.4)(board)
    assert board.reset(10.0) is None


def turning(board):
    board.wheels["rl_wheel_joint"] = -0.06


def without_a_wheel(board):
    del board.wheels["rl_wheel_joint"]


@pytest.mark.parametrize(
    "spoil, sentence",
    [
        (lambda board: board.button(True, 9.0), "button pressed or wire broken"),
        (commanded(0.1, 0.0), "the last speed command is not zero"),
        (commanded(0.0, -0.1), "the last speed command is not zero"),
        (turning, "the wheels are not still"),
        (without_a_wheel, "wheel data missing"),
        (lambda board: setattr(board, "wheels_at_s", 9.7), "wheel data missing"),
    ],
)
def test_a_refused_reset_says_why_and_leaves_it_locked(spoil, sentence):
    board = standing()
    spoil(board)
    assert board.reset(10.0) == sentence
    assert board.locked


def test_letting_go_of_the_button_never_opens_it():
    board = standing()
    board.reset(10.0)
    board.button(True, 10.0)
    assert board.locked and board.cause == "physical_stop"
    board.button(False, 11.0)
    board.wheels_at_s = 11.4
    assert board.reset(11.4) == "the button is out for less than 0.5 s"
    board.wheels_at_s = 60.0
    assert board.locked and board.cause == "physical_stop"
    assert board.reset(60.0) is None


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """(simulation, mule, its rims as (time, [m/s]), what the board says). The board is as it starts."""
    with Simulation(DOMAIN, tmp_path_factory.mktemp("board")) as sim:
        software = {"LIBGL_ALWAYS_SOFTWARE": "1"}
        sim.start("ros2", "launch", "hive_sim_arena", "room.launch.py", "gui:=false", f"domain:={DOMAIN}", env=software)
        sim.start("ros2", "launch", "mule_bringup", "mule.launch.py", "sim:=true", f"domain:={DOMAIN}")
        rclpy.init(domain_id=DOMAIN)
        mule, rims, said = Mule(), [], {}

        def on_wheels(message):
            rims.append((seconds(message.header.stamp), [speed * WHEEL_RADIUS_M for speed in message.velocity]))

        def on_state(message):
            said.update({one.key: one.value for one in message.values})

        mule.create_subscription(JointState, "joint_states", on_wheels, qos_profile_sensor_data)
        mule.create_subscription(DiagnosticStatus, "base/state", on_state, qos_profile_sensor_data)
        mule.create_subscription(
            Bool, "hardware/e_stop", lambda message: said.update(locked=message.data), qos_profile_sensor_data
        )
        try:
            try:
                mule.wait_until_ready()
                mule.wait(lambda: rims and len(said) == 3, 60)
            except TimeoutError as error:
                pytest.fail(f"{error}\n{sim.logs()}")
            yield sim, mule, rims, said
        finally:
            mule.close()
            rclpy.shutdown()


def drive(mule, duration_s=2.0, forward_mps=0.4, turn_radps=0.0):
    end = mule.now() + duration_s
    while mule.now() < end:
        mule.command(forward_mps, turn_radps)
        mule.pause(COMMAND_PERIOD_S)


def fastest(rims):
    """The fastest wheel now."""
    return max(map(abs, rims[-1][1]))


def test_starts_locked_and_a_reset_with_zero_commands_opens_it(world):
    _, mule, rims, said = world
    assert said == {"locked": True, "e_stop": "on", "cause": "start-up"}
    rims.clear()
    drive(mule)
    assert max(abs(speed) for _, now in rims for speed in now) < 0.001
    answer = mule.ask_board("reset")
    assert (answer.success, answer.message) == (False, "Re-arm refused: the last speed command is not zero.")
    mule.re_arm()
    drive(mule)
    assert fastest(rims) > 0.35
    assert said == {"locked": False, "e_stop": "off", "cause": ""}


def test_a_trigger_stops_the_driving_mule_and_it_stays_locked(world, record_property):
    _, mule, rims, said = world
    mule.steer(lambda: None)
    mule.re_arm()
    drive(mule)
    assert fastest(rims) > 0.35
    told = mule.now()
    mule.board["trigger"].call_async(Trigger.Request())
    drive(mule)  # the commands go on
    still = max(at for at, now in rims if max(map(abs, now)) > STILL_MPS) - told + 0.02
    print(f"0.4 m/s: still {still:.2f} s after the trigger")
    record_property("still_after_the_trigger_s", round(still, 3))
    assert still <= STANDS_WITHIN_S
    assert said == {"locked": True, "e_stop": "on", "cause": "e_stop_trigger"}
    assert not mule.ask_board("reset").success
    mule.pause(1.0)  # no command at all, as when a person types the re-arm
    assert mule.ask_board("reset").success


def test_the_button_stops_the_turning_mule_and_letting_go_does_not_open_it(world):
    sim, mule, rims, said = world

    def button(value):
        """The command of sim/README.md. It takes some seconds, so the mule turns on the spot and meets no wall."""
        options = "--no-daemon", "--spin-time", "5"
        command = "ros2", "param", "set", *options, "/mule_01/wheel_board", "button_pressed", value
        return subprocess.Popen(command, env=sim.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def turn(duration_s):
        drive(mule, duration_s, 0, 1.0)

    mule.steer(lambda: None)
    mule.re_arm()
    turn(1.5)
    assert fastest(rims) > 0.1
    pressing, end = button("true"), mule.now() + 30
    while not said["locked"]:
        assert mule.now() < end, "the button does not lock it"
        turn(0.1)
    turn(1.0)
    assert said["cause"] == "physical_stop"
    assert fastest(rims) < 0.001
    assert "successful" in pressing.communicate(timeout=30)[0]
    with pytest.raises(RuntimeError, match="button pressed or wire broken"):
        mule.re_arm()
    assert "successful" in button("false").communicate(timeout=30)[0]
    mule.pause(1.0)
    rims.clear()
    turn(2.0)
    assert max(abs(speed) for _, now in rims for speed in now) < 0.001
    assert said == {"locked": True, "e_stop": "on", "cause": "physical_stop"}
    mule.re_arm()
    turn(1.5)
    assert fastest(rims) > 0.1
