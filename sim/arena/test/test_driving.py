"""The simulated mule stands, drives a square, stops after the last command and stops at a wall."""

import math
import time

import pytest
import rclpy
from hive_sim_arena.mule import Mule, angle_between, seconds
from hive_sim_arena.rooms import MULE_START
from hive_sim_arena.simulation import Simulation
from hive_sim_arena.true_places import TruePlaces
from nav2_msgs.msg import CollisionMonitorState
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState

DOMAIN = 97
WHEEL_RADIUS = 0.0965
TURNING_TRACK = 0.610 * 1.34  # distance of the wheels times the turning factor of a skid drive
RIM_MPS = 4.97 * WHEEL_RADIUS  # no wheel turns faster, site/notes/software/mule.md
FRONT = 0.2743  # front end of the tyres
WALL_Y = -3.5


class Witness:
    """Hears the wheels and keeps the true places. Only the test uses it, the mule never does."""

    def __init__(self, mule):
        self.wheel_odometry = self.zone = None
        self.places, self.rims = [], []
        mule.create_subscription(JointState, "joint_states", self.on_wheels, qos_profile_sensor_data)
        mule.create_subscription(
            Odometry, "diff_drive_controller/odom", self.on_wheel_odometry, qos_profile_sensor_data
        )
        mule.create_subscription(CollisionMonitorState, "collision_monitor_state", self.on_zone, 10)

    @property
    def place(self):
        return self.places[-1] if self.places else None

    def on_places(self, at_s, places):
        if "mule_01" in places:
            self.places.append(places["mule_01"])

    def on_wheels(self, message):
        self.rims.append((seconds(message.header.stamp), [speed * WHEEL_RADIUS for speed in message.velocity]))

    def on_wheel_odometry(self, message):
        pose = message.pose.pose
        yaw = 2 * math.atan2(pose.orientation.z, pose.orientation.w)
        self.wheel_odometry = (pose.position.x, pose.position.y, yaw)

    def on_zone(self, message):
        self.zone = message.polygon_name if message.action_type else None


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    folder = tmp_path_factory.mktemp("driving")
    with Simulation(DOMAIN, folder) as sim:
        software = {"LIBGL_ALWAYS_SOFTWARE": "1"}
        sim.start("ros2", "launch", "hive_sim_arena", "room.launch.py", "gui:=false", f"domain:={DOMAIN}", env=software)
        sim.start("ros2", "launch", "mule_bringup", "mule.launch.py", "sim:=true", f"domain:={DOMAIN}")
        rclpy.init(domain_id=DOMAIN)
        mule = Mule()
        try:
            witness = Witness(mule)
            with TruePlaces(env=sim.env, on_places=witness.on_places):
                try:
                    mule.wait_until_ready()
                    mule.wait(lambda: witness.place and witness.wheel_odometry and witness.rims, 60)
                    mule.pause(2)
                    mule.re_arm()
                except TimeoutError as error:
                    pytest.fail(f"{error}\n{sim.logs()}")
                yield mule, witness
        finally:
            mule.close()
            rclpy.shutdown()


def test_stands_on_the_floor(world):
    mule, witness = world
    first = witness.place
    mule.pause(2)
    x, y, z, _, tilt = witness.place
    print(f"height {z * 1000:.2f} mm, tilt {tilt:.4f} rad, moved {math.dist(first[:2], (x, y)) * 1000:.2f} mm")
    assert abs(z) < 0.001 and tilt < 0.005  # so the deck is at 217.9 mm
    assert math.dist(first[:2], (x, y)) < 0.001
    assert (x, y) == pytest.approx(MULE_START[:2], abs=0.02)


def test_square(world):
    mule, witness = world
    true_start, wheels_start, own_start = witness.place, witness.wheel_odometry, mule.place
    x, y, yaw = own_start
    side = 1.0
    corners = [(side, 0), (side, side), (0, side), (0, 0)]
    for number, (ahead, left) in enumerate(corners):
        mule.turn_to(yaw + number * math.pi / 2)
        mule.drive_to(
            x + ahead * math.cos(yaw) - left * math.sin(yaw), y + ahead * math.sin(yaw) + left * math.cos(yaw)
        )
    mule.turn_to(yaw)
    mule.pause(1)
    truth = moved(flat(true_start), flat(witness.place))
    own_error = off(truth, moved(own_start, mule.place))
    wheel_error = off(truth, moved(wheels_start, witness.wheel_odometry))
    print(f"true end {truth[0]:.3f} {truth[1]:.3f} m {truth[2]:.3f} rad from the start")
    print(
        f"error of the filter {own_error[0]:.3f} m {own_error[1]:.3f} rad, of the wheels alone "
        f"{wheel_error[0]:.3f} m {wheel_error[1]:.3f} rad"
    )
    reached = [max(place[axis] - true_start[axis] for place in witness.places) for axis in (0, 1)]
    assert min(reached) > 0.9 * side
    assert math.hypot(*truth[:2]) < 0.10
    assert own_error[0] < wheel_error[0], "the filter must be better than the wheels alone"
    assert wheel_error[0] > 0.01, "the wheel odometry must have errors"


def flat(place):
    x, y, _, yaw, _ = place
    return x, y, yaw


def moved(start, end):
    """From start to end, seen from start."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    c, s = math.cos(start[2]), math.sin(start[2])
    return c * dx + s * dy, -s * dx + c * dy, angle_between(end[2], start[2])


def off(a, b):
    return math.dist(a[:2], b[:2]), abs(angle_between(a[2], b[2]))


@pytest.mark.parametrize(
    ("speed", "turn", "limit"), [(0.4, 0.0, 1.0), (-0.1, 0.0, 1.0), (0.4, 1.0, 1.3), (0.0, 1.0, 1.3)]
)
def test_drives_as_told_and_stops_after_the_last_command(world, record_property, speed, turn, limit):
    """0.4 m/s and 1.0 rad/s at once are more than the outer wheels can do, so the mule drives and turns slower than told.
    The turn on the spot comes last: from another place a box would stand between the mule and the wall."""
    mule, witness = world
    left, right = (max(-RIM_MPS, min(RIM_MPS, speed + side * turn * TURNING_TRACK / 2)) for side in (-1, 1))
    began = mule.now()
    end = began + 2.5
    while mule.now() < end:
        mule.command(speed, turn)
        mule.pause(0.05)
    last = mule.last_command_at
    mule.pause(2)
    steady = [rims for at, rims in witness.rims if at <= last][-1]
    after = [(at - last, rims) for at, rims in witness.rims if at > last]
    speeding_up = [at - began for at, rims in witness.rims if began < at <= last and max(map(abs, rims)) < 0.95 * max(map(abs, steady))]
    braking = next(at for at, rims in after if max(abs(a - b) for a, b in zip(rims, steady, strict=True)) > 0.012)
    still = max((at for at, rims in after if max(map(abs, rims)) > 0.01), default=0) + 0.02
    print(
        f"full speed after {max(speeding_up):.2f} s, "
        f"{speed} m/s {turn} rad/s: rims {[round(rim, 2) for rim in steady]}, brakes after {braking:.2f} s, still "
        f"after {still:.2f} s"
    )
    record_property("full_speed_after_s", round(max(speeding_up), 3))
    record_property("brakes_after_s", round(braking, 3))
    record_property("still_after_s", round(still, 3))
    assert sorted(steady) == pytest.approx(sorted([left, left, right, right]), abs=0.02)
    if speed >= 0 and not (speed and turn):  # 0.5 m/s2 and 1.5 rad/s2, to 95 % of the speed
        assert max(speeding_up) == pytest.approx(0.95 * (speed / 0.5 + turn / 1.5), abs=0.1)
    assert 0.4 < braking <= 0.6
    assert still <= limit


def test_stops_at_a_wall(world, record_property):
    mule, witness = world
    mule.turn_to(-math.pi / 2)
    limit = time.monotonic() + 180
    fast = 0
    while not (witness.zone == "stop_zone" and abs(mule.speed[0]) < 0.005):
        assert time.monotonic() < limit, "the mule did not stop"
        mule.command(0.4, 0)
        mule.pause(0.05)
        fast = max(fast, mule.speed[0])
    for _ in range(40):  # still pushing for 2 s
        mule.command(0.4, 0)
        mule.pause(0.05)
    gap = witness.place[1] - FRONT - WALL_Y
    print(f"fastest {fast:.2f} m/s, gap to the wall {gap:.3f} m")
    record_property("fastest_mps", round(fast, 3))
    record_property("gap_to_the_wall_m", round(gap, 3))
    assert fast > 0.38
    assert 0.02 < gap < 0.10
    mule.drive_to(mule.place[0], mule.place[1] + 0.5, speed_mps=0.1, backward=True)  # it may back off
    assert witness.place[1] - FRONT - WALL_Y > gap + 0.4
