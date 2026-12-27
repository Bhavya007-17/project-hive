"""MoveIt moves the arm between poses of a pick, over a free floor, and the elbow stays in its range all the way."""

import math

import pytest
from hive_sim_rover.arm_geometry import ELBOW_MAX_RAD, ELBOW_MIN_RAD, OutOfReach, elbow_rad
from hive_sim_rover.planned_arm import PlannedArm
from hive_sim_rover.rover import ARM

DOMAIN = 91
NODE = PlannedArm
ASIDE_RAD = -0.44  # beside the box, which stands straight ahead of the arm


def test_elbow_stays_in_its_range_on_the_way_to_a_floor_pick(rover):
    rover.wait_until_ready()
    poses = [rover.geometry.joints_at(reach_m, z_m, ASIDE_RAD) for reach_m, z_m in ((0.26, 0.545), (0.40, 0.335), (0.40, 0.266), (0.40, 0.197))]
    seen_rad = []
    watch = rover.create_timer(0.02, lambda: seen_rad.append(elbow_rad(rover.position)))
    for pose in [*poses, *reversed(poses[:-1])]:
        rover.move_arm(pose)
    rover.destroy_timer(watch)
    print(f"elbow {math.degrees(min(seen_rad)):.1f} to {math.degrees(max(seen_rad)):.1f} degrees in {len(seen_rad)} looks")
    assert len(seen_rad) > 100
    assert ELBOW_MIN_RAD <= min(seen_rad) and max(seen_rad) <= ELBOW_MAX_RAD


@pytest.mark.parametrize("elbow_deg", [96, 151])
def test_goal_just_outside_the_elbow_range_does_not_move_the_arm(rover, elbow_deg):
    rover.wait_until_ready()
    before = {joint: rover.position[joint] for joint in ARM}
    goal = {"joint_1": ASIDE_RAD, "joint_2": 0.6, "joint_3": math.pi / 2 + 0.6 - math.radians(elbow_deg), "joint_4": 0.0}
    for move in (rover.move_arm, lambda place: rover.move_arm_directly(place, 3.0)):
        with pytest.raises(OutOfReach, match="elbow"):
            move(goal)
    end_s = rover.now_s() + 1.0
    rover.wait(lambda: rover.now_s() > end_s, 5)
    assert all(abs(rover.position[joint] - before[joint]) < 0.002 for joint in ARM)
