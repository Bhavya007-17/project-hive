"""What the tests of a loss in the air share. All times are on PX4's own clock, which is the simulator's."""

import asyncio
import time

from inside_px4 import field

from hive_sim_drone.drone import HEIGHT_ON_GROUND_M
from hive_sim_drone.flight import Flight

OFFBOARD, LAND, DESCEND = "14", "18", "12"  # nav_state in vehicle_status. Descend is a landing without a position
ARMED = "2"  # arming_state in vehicle_status
LIMIT_S = 60  # real seconds


def fly_up(height_m):
    """A drone that hovers over its start. MAVSDK goes on sending the last target and the ground station's heartbeat."""

    async def up():
        async with Flight() as flight:
            await flight.take_off(height_m)
            await flight.wait(2)
        return flight

    return asyncio.run(up())


def seconds(topic, name="timestamp"):
    return int(field(topic, name)) / 1e6


def now_s():
    return seconds("vehicle_local_position")


def wait_until(done, what):
    end = time.monotonic() + LIMIT_S
    while not done():
        assert time.monotonic() < end, f"waited {LIMIT_S} s for {what}"
        time.sleep(0.05)


def reaction():
    """What PX4 does by itself and since when. To be asked in the air: after the landing PX4 changes its mode again."""
    wait_until(lambda: field("vehicle_status", "nav_state") != OFFBOARD, "PX4 to react")
    return field("vehicle_status", "nav_state"), seconds("vehicle_status", "nav_state_timestamp")


def down_s(truth, since_s):
    """When the drone reached the ground after this moment, by Gazebo's true places."""
    return min(when for when, place in truth.drone() if when > since_s and place.z_m < HEIGHT_ON_GROUND_M + 0.02)


def motors_off():
    wait_until(lambda: field("vehicle_status", "arming_state") != ARMED, "the motors to stop")
