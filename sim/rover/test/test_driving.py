"""When the commands end, the wheels stop in time and the arm holds. Times are on the simulation's clock."""

import pytest
from hive_sim_rover.rover import ARM, WHEELS

DOMAIN = 88
STANDS_STILL_RADPS = 0.02  # 1 mm/s at the edge of a wheel
WATCH_S = 3.0
ARM_HOLDS_RAD = 0.01
STRAIGHT = 0.3 / 0.0508  # wheel speeds in rad/s at full speed
TURNING = 0.75 * 0.51 * 1.34 / 2 / 0.0508


def stop_time(rover, forward_mps, turn_radps):
    """Seconds from the last command until all wheels stand still for good, and the largest arm motion meanwhile."""
    assert rover.wait(lambda: all(abs(rover.velocity[w]) < STANDS_STILL_RADPS for w in WHEELS), 5)
    arm = {joint: rover.position[joint] for joint in ARM}
    last_command_s = rover.drive(forward_mps, turn_radps, 2.0)
    fastest = max(abs(rover.velocity[w]) for w in WHEELS)
    moved_at_s, slip = last_command_s, 0.0

    def watch():
        nonlocal moved_at_s, slip
        slip = max(slip, *(abs(rover.position[j] - arm[j]) for j in ARM))
        if any(abs(rover.velocity[w]) >= STANDS_STILL_RADPS for w in WHEELS):
            moved_at_s = rover.joints_at_s
        return rover.joints_at_s > last_command_s + WATCH_S

    assert rover.wait(watch, WATCH_S + 5)
    return moved_at_s - last_command_s, fastest, slip


@pytest.mark.parametrize(
    "forward_mps, turn_radps, limit_s, wheel_radps",
    [(0.3, 0, 1.0, STRAIGHT), (-0.3, 0, 1.0, STRAIGHT), (0, 0.75, 1.3, TURNING), (0, -0.75, 1.3, TURNING)],
)
def test_wheels_stop_after_the_last_command(rover, forward_mps, turn_radps, limit_s, wheel_radps):
    stopped_after_s, fastest, slip = stop_time(rover, forward_mps, turn_radps)
    print(f"stopped after {stopped_after_s:.2f} s, wheels {fastest:.2f} rad/s, arm moved {slip:.4f} rad")
    assert fastest == pytest.approx(wheel_radps, rel=0.05)
    assert 0.5 < stopped_after_s <= limit_s
    assert slip < ARM_HOLDS_RAD


def test_arm_holds_after_its_last_command(rover):
    """The arm goes to a stretched pose, where gravity pulls most, and must stay there."""
    goal = {"joint_1": 0.0, "joint_2": 0.9, "joint_3": 0.5, "joint_4": 0.5}
    rover.move_arm_directly(goal, 4.0)
    assert rover.wait(lambda: all(abs(rover.position[j] - goal[j]) < ARM_HOLDS_RAD for j in ARM), 8)
    worst = 0.0
    end_s = rover.now_s() + 5.0

    def watch():
        nonlocal worst
        worst = max(worst, *(abs(rover.position[j] - goal[j]) for j in ARM))
        return rover.now_s() > end_s

    assert rover.wait(watch, 8)
    print(f"arm at most {worst:.4f} rad away from its goal in 5 s without a command")
    assert worst < ARM_HOLDS_RAD


@pytest.mark.parametrize("gap_m", [0.110, 0.147])
def test_empty_gripper_reaches_its_gap(rover, gap_m):
    result = rover.move_gripper(gap_m)
    print(f"gap {result.state.position[0]:.4f} m, reached {result.reached_goal}, stalled {result.stalled}")
    assert result.reached_goal and not result.stalled
    assert result.state.position[0] == pytest.approx(gap_m, abs=0.0015)
