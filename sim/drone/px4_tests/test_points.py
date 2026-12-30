"""A flight to points all over the room, measured with Gazebo's true places on Gazebo's clock.

Only this test knows where the walls are, because it has to check the flight. No program of the drone is told.
"""

import asyncio
import math
from bisect import bisect

from hive_sim_arena.rooms import DRONE_START, WALL_X_M, WALL_Y_M
from hive_sim_bringup.scorer import score_landing
from mavsdk.plugins.telemetry.telemetry import LandedState
from rclpy.time import Time
from tf2_msgs.msg import TFMessage
from truth import Truth, product, quaternion, told

from hive_sim_drone.drone import SPEED_ACROSS_MPS, SPEED_UP_DOWN_MPS, WORK_HEIGHT_M
from hive_sim_drone.flight import Flight
from hive_sim_drone.route import Arrival, longest_silence_s

# The drone package allows 0.5 m to a wall. The points keep twice that, because the drone flies past a point a little
# before it stands. The four corners and the middle make the drone cross the whole floor, both ways and diagonally.
WALL_DISTANCE_M = 0.5  # flight.wall_distance in contracts/package/examples/package--drone-01.json
TILT_RAD = 0.349  # flight.tilt, same file
LEFT, RIGHT = WALL_Y_M[1] - 2 * WALL_DISTANCE_M, WALL_Y_M[0] + 2 * WALL_DISTANCE_M
BACK, FRONT = WALL_X_M[0] + 2 * WALL_DISTANCE_M, WALL_X_M[1] - 2 * WALL_DISTANCE_M
CORNERS = [(BACK, LEFT), (FRONT, LEFT), (FRONT, RIGHT), (BACK, RIGHT)]
MIDDLE = (sum(WALL_X_M) / 2, sum(WALL_Y_M) / 2)
TURNS_RAD = [math.pi / 2, math.pi, -math.pi / 2, 0.0]  # once around, so that the front camera sees every side
ARRIVAL_M = 0.25  # M-at-tol-drone of contracts/executive/lists.json
CAMERA_TILT_RAD = math.radians(1)  # guess. site/notes/software/drone.md wants the camera within 3 degrees
CAMERA_TF_RAD = 0.01  # guess: 2 cm on the floor from 2.25 m up
SPEEDING_UP_M = 1.5  # guess: further than this from every stop, the drone neither speeds up nor brakes


def test_flies_to_points_turns_on_the_spot_and_lands_where_it_started(simulation):
    stood = []  # (yaw it should have, begin, end) at the middle
    in_tf = []  # messages of the gimbal's joints

    async def fly():
        async with Flight() as flight:
            flight.clock.node.create_subscription(TFMessage, "/drone_01/tf", in_tf.append, 100)
            await flight.take_off()
            for x, y in [*CORNERS, MIDDLE]:
                await flight.fly_to((x, y, WORK_HEIGHT_M))
            for yaw_rad in TURNS_RAD:
                await flight.fly_to((*MIDDLE, WORK_HEIGHT_M), yaw_rad)
                begin_s = flight.clock.now_s()
                await flight.wait(2)
                stood.append((yaw_rad, begin_s, flight.clock.now_s()))
            await flight.land_at_start()
            print(f"the simulation ran at {flight.simulator_speed():.2f} of real time")
            return flight

    with Truth() as truth:
        flight = asyncio.run(fly())
    times = [when for when, _ in flight.track]
    believed = flight.places_between(times[0], times[-1])
    silent_s = longest_silence_s(times, times[0], times[-1])
    air = [(when, place) for when, place in truth.drone() if place.z_m > 2.0]
    # Half a second between two places, so that the times of single messages do not count
    fastest = max(math.dist(a[:2], b[:2]) / (t1 - t0) for (t0, a), (t1, b) in zip(air, air[30:], strict=False))
    climb = max(
        (b.z_m - a.z_m) / (t1 - t0) for (t0, a), (t1, b) in zip(truth.drone(), truth.drone()[30:], strict=False)
    )
    to_a_wall = min(wall_distance(*place[:2]) for places in (believed, [p for _, p in air]) for place in places)
    in_the_air = [(when, place) for when, place in flight.track if air[0][0] <= when <= air[-1][0]]
    off_m, off = furthest_off(in_the_air, truth.drone())
    print(
        f"TRUE FLIGHT TO POINTS: at most {fastest:.3f} m/s to the side and {climb:.3f} m/s up, at least {to_a_wall:.2f} m from a wall; "
        f"{len(believed)} reports, silent for {silent_s:.2f} s\n"
        f"ESTIMATOR: PX4's own place at most {off}; with start and landing {furthest_off(flight.track, truth.drone())[1]}"
    )

    passed = [min(math.dist(point, place[:2]) for _, place in air) for point in [*CORNERS, MIDDLE]]
    turning = [place for when, place in air if stood[0][1] <= when <= stood[-1][2]]
    beside = max(math.dist(MIDDLE, place[:2]) for place in turning)
    wrong_yaw = max(
        abs(math.remainder(place.yaw_rad - yaw_rad, math.tau))
        for yaw_rad, begin_s, end_s in stood
        for when, place in air
        if begin_s <= when <= end_s
    )
    print(
        f"TRUE TURN ON THE SPOT: yaw at most {wrong_yaw:.3f} rad off while it stood, at most {beside:.3f} m from the "
        f"middle; came within {max(passed):.3f} m of every point"
    )

    hover = max(place.tilt_rad for _, begin_s, end_s in stood for when, place in air if begin_s <= when <= end_s)
    stops = [*CORNERS, MIDDLE, DRONE_START[:2]]
    cruise = max(p.tilt_rad for _, p in air if min(math.dist(stop, p[:2]) for stop in stops) > SPEEDING_UP_M)
    most = max(place.tilt_rad for _, place in air)
    print(f"TRUE TILT: {in_words(hover)} in hover, {in_words(cruise)} at full speed, {in_words(most)} at most")

    began_s, ended_s = air[0][0], air[-1][0]
    plate = [(when, on_body, tilt) for when, on_body, tilt in truth.plate if began_s <= when <= ended_s]
    camera = max(tilt for _, _, tilt in plate)
    turned = [(when, turn) for when, turn in map(camera_turn, in_tf) if began_s <= when <= ended_s]
    tf_off = max(angle_between(turn, on_body) for turn, on_body in same_time(turned, plate))
    print(
        f"DOWN CAMERA: {in_words(camera)} from level at most; its frame in tf {in_words(tf_off)} from the true one at most, "
        f"{len(turned) / (ended_s - began_s):.0f} times a second"
    )

    landing = score_landing(truth.track)
    print(f"TRUE LANDING: {told(landing)}")
    assert camera < CAMERA_TILT_RAD and tf_off < CAMERA_TF_RAD
    assert fastest <= SPEED_ACROSS_MPS and climb <= SPEED_UP_DOWN_MPS
    assert to_a_wall > WALL_DISTANCE_M and most < TILT_RAD
    assert len(believed) > 1000 and off_m < ARRIVAL_M
    assert max(passed) < ARRIVAL_M and beside < ARRIVAL_M and wrong_yaw < Arrival.NEAR_RAD
    assert flight.landed == LandedState.ON_GROUND and flight.armed is False
    assert all(check.ok for check in landing)


def camera_turn(message):
    """Time and turn of the camera's plate on the body, from the two joints in a tf message."""
    roll, pitch = (
        next(one for one in message.transforms if one.child_frame_id == f"drone_01/gimbal_{axis}_link")
        for axis in ("roll", "pitch")
    )
    turn = product(quaternion(roll.transform.rotation), quaternion(pitch.transform.rotation))
    return Time.from_msg(roll.header.stamp).nanoseconds / 1e9, turn


def same_time(turned, plate):
    """Pairs of turns, one from tf and one from Gazebo, not more than 5 ms apart."""
    times = [when for when, _, _ in plate]
    for when, turn in turned:
        at = min(
            range(max(0, (i := bisect(times, when)) - 1), min(len(times), i + 1)), key=lambda k: abs(times[k] - when)
        )
        if abs(times[at] - when) <= 0.005:
            yield turn, plate[at][1]


def angle_between(p, q):
    return 2 * math.acos(min(1.0, abs(sum(a * b for a, b in zip(p, q, strict=True)))))


def wall_distance(x, y):
    return min(x - WALL_X_M[0], WALL_X_M[1] - x, y - WALL_Y_M[0], WALL_Y_M[1] - y)


def in_words(tilt_rad):
    return f"{tilt_rad:.3f} rad ({math.degrees(tilt_rad):.1f} degrees)"


def furthest_off(believed, true):
    """How far PX4's own estimate was from the true place at the time its report came in, at worst: meters and words."""
    worst, last = (-1.0, ""), 0
    for when, place in believed:
        while last + 1 < len(true) and true[last + 1][0] <= when:
            last += 1
        (now, real), (before, earlier) = true[last], true[max(0, last - 10)]
        speed = math.dist(real[:3], earlier[:3]) / (now - before) if now > before else 0.0
        off = math.dist(place, real[:3])
        text = f"{off:.3f} m off ({math.dist(place[:2], real[:2]):.3f} m sideways, {place[2] - real.z_m:+.3f} m in height, "
        text += f"at {when:.1f} s, flying {speed:.2f} m/s at {real.z_m:.2f} m)"
        worst = max(worst, (off, text))
    return worst
