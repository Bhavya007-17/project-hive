"""One flight of the drone over MAVLink, on the simulator's clock.

The script plays the ground station: MAVSDK sends its heartbeat once a second. PX4 flies in Offboard mode, and the only
way out of it is Land. Hold and Return are never used.
"""

import asyncio
import math
import threading
import time

import cv2
import numpy as np
import rclpy
from hive_sim_arena.rooms import DRONE_START
from mavsdk.asyncio import ComponentType, Configuration, Mavsdk
from mavsdk.asyncio.plugins.action.action import ActionAsync
from mavsdk.asyncio.plugins.offboard.offboard import OffboardAsync, PositionNedYaw
from mavsdk.asyncio.plugins.telemetry.telemetry import TelemetryAsync
from mavsdk.plugins.telemetry.telemetry import LandedState
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, CompressedImage

from hive_sim_drone import pad as pad_finder
from hive_sim_drone import route
from hive_sim_drone.drone import DOWN_CAMERA_BELOW_BASE_M, HEIGHT_ON_GROUND_M, NAME, WORK_HEIGHT_M

ADDRESS = "udpin://0.0.0.0:14540"
STEP_S = 0.05
CENTERED_M = 0.05  # guess
ON_THE_PAD_M = 0.35  # the feet stand 0.12 m from the middle, the pad ends at 0.5 m
ON_THE_FLOOR_M = 0.1  # guess: how far the height may be off on the ground
CLOCK_STANDS_S = 20  # real seconds without a tick of the simulator's clock
SILENT_S = 0.5  # guess: PX4 reports its place 30 times a second. After so long without a report nobody knows the place


class FlightError(RuntimeError):
    """The flight did not do what it should."""


class Eyes:
    """The simulator's clock and the newest picture of the down camera, read in a thread of their own."""

    def __init__(self):
        rclpy.init()
        self.node = rclpy.create_node(
            "practice_flight", parameter_overrides=[rclpy.Parameter("use_sim_time", value=True)]
        )
        self.picture = self.lens = None
        topic = f"/{NAME}/down"
        self.node.create_subscription(
            CompressedImage, f"{topic}/image_raw/compressed", self._see, qos_profile_sensor_data
        )
        self.node.create_subscription(CameraInfo, f"{topic}/camera_info", self._learn_lens, qos_profile_sensor_data)
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        self.thread = threading.Thread(target=self.executor.spin, daemon=True)
        self.thread.start()

    def _see(self, message):
        self.picture = message

    def _learn_lens(self, message):
        self.lens = message

    def now_s(self):
        return self.node.get_clock().now().nanoseconds / 1e9

    def close(self):
        self.executor.shutdown()
        self.thread.join(timeout=5)
        self.node.destroy_node()
        rclpy.try_shutdown()


class Flight:
    """Use it with "async with". When anything goes wrong in the air, the drone lands where it is."""

    def __init__(self):
        self.ned = self.speed = self.heading = self.landed = self.armed = self.health = None
        self.reported_s = -math.inf  # when PX4 reported its place the last time
        self.track = []  # (time, place in the room), all that PX4 reported since the start
        self.frame = self.target = None
        self.search, self.found = route.Settled(), False  # PX4 looks for its position after the start
        self.followers = []

    async def __aenter__(self):
        self.eyes = Eyes()
        try:
            await self._begin()
        except BaseException:  # Python calls __aexit__ only after a start that worked
            await self._end()
            raise
        return self

    async def _begin(self):
        self.mavsdk = Mavsdk(Configuration.create_with_component_type(ComponentType.GROUND_STATION))
        await self.mavsdk.add_any_connection(ADDRESS)
        self.system = system = await self.mavsdk.first_autopilot(timeout_s=60.0)
        if system is None:
            raise FlightError(f"no PX4 heard on {ADDRESS}")
        self.action, self.offboard, self.telemetry = ActionAsync(system), OffboardAsync(system), TelemetryAsync(system)
        followed = [
            (self.telemetry.subscribe_position_velocity_ned(), self._moved),
            (
                self.telemetry.subscribe_attitude_euler(),
                lambda turn: setattr(self, "heading", math.radians(turn.yaw_deg)),
            ),
            (self.telemetry.subscribe_landed_state(), lambda state: setattr(self, "landed", state)),
            (self.telemetry.subscribe_armed(), lambda armed: setattr(self, "armed", armed)),
            (self.telemetry.subscribe_health(), lambda health: setattr(self, "health", health)),
            (self.telemetry.subscribe_status_text(), lambda said: print(f"PX4: {said.text}", flush=True)),
        ]
        self.followers = [asyncio.create_task(self._follow(*pair)) for pair in followed]
        await self._until(lambda: self.eyes.now_s() > 0, 60, "the simulator's clock")
        self.began_s, self.began_real_s = self.eyes.now_s(), time.monotonic()

    async def __aexit__(self, kind, error, _):
        try:
            if kind is not None and self.armed:
                print(f"stopped by {error!r}. Landing", flush=True)
                await self.action.land()
        finally:
            await self._end()

    async def _end(self):
        for task in self.followers:
            task.cancel()
        await asyncio.gather(*self.followers, return_exceptions=True)
        self.eyes.close()

    async def _follow(self, messages, use):
        async for message in messages:
            use(message)

    def _moved(self, message):
        position, speed = message.position, message.velocity
        self.ned = (position.north_m, position.east_m, position.down_m)
        self.speed = (speed.north_m_s**2 + speed.east_m_s**2 + speed.down_m_s**2) ** 0.5
        self.reported_s = now = self.eyes.now_s()
        if now > 0 and not self.found:  # 0 means that the clock has not come yet
            self.found = self.search.hear(now, self.ned)
        if self.frame:
            self.track.append((now, self.frame.to_room(self.ned)))

    def _silent_s(self):
        return self.eyes.now_s() - self.reported_s

    def places_between(self, begin_s, end_s):
        """All places in the room that PX4 reported in this time. An error when it was silent in between."""
        reports = [(when, place) for when, place in self.track if begin_s <= when <= end_s]
        silent_s = route.longest_silence_s([when for when, _ in reports], begin_s, end_s)
        if silent_s > SILENT_S:
            raise FlightError(f"PX4 has not reported its place for {silent_s:.1f} s")
        return [place for _, place in reports]

    async def _until(self, done, limit_s, what):
        """Waits on the simulator's clock. From the start on, PX4 must go on reporting its place."""
        start = self.eyes.now_s()
        last_tick, last_real = start, time.monotonic()
        while True:
            if self.frame and self._silent_s() > SILENT_S:
                raise FlightError(f"PX4 has not reported its place for {self._silent_s():.1f} s, waiting for {what}")
            if done():
                return
            now = self.eyes.now_s()
            if now != last_tick:
                last_tick, last_real = now, time.monotonic()
            elif time.monotonic() - last_real > max(CLOCK_STANDS_S, limit_s if start == 0 else 0):
                raise FlightError(f"the simulator's clock stands still while waiting for {what}")
            if start and now - start > limit_s:
                raise FlightError(f"waited {limit_s} s for {what}")
            for task in self.followers:
                if task.done():
                    raise FlightError(f"PX4 sends nothing more: {task.exception()!r}")
            await asyncio.sleep(0.01)

    async def wait(self, seconds):
        end = self.eyes.now_s() + seconds
        await self._until(lambda: self.eyes.now_s() >= end, seconds + 5, "the time to pass")

    @property
    def place(self):
        return self.frame.to_room(self.ned)

    async def _aim(self, place):
        self.target = place
        north, east, down = self.frame.to_ned(place)
        await self.offboard.set_position_ned(PositionNedYaw(north, east, down, np.degrees(self.frame.heading)))

    def _knows_its_place(self):
        valid = self.health and self.health.is_local_position_ok and self.heading is not None
        return valid and self.found and self._silent_s() <= SILENT_S

    async def take_off(self, height_m=WORK_HEIGHT_M):
        await self._until(self._knows_its_place, 60, "PX4's position and heading")
        if self.frame is None:
            x, y, yaw = DRONE_START
            self.frame = route.StartFrame((x, y, HEIGHT_ON_GROUND_M), yaw, self.ned, self.heading)
        start = self.place
        # Offboard comes first. PX4 starts in Hold, and with no GPS it does not arm in Hold
        await self._aim(start)
        await self.offboard.start()
        await self._arm()
        await self.fly_to((*start[:2], height_m))

    async def _arm(self):
        started = self.eyes.now_s()
        while True:
            try:
                return await self.action.arm()
            except Exception as error:
                if self.eyes.now_s() - started > 60:
                    raise FlightError(f"PX4 does not arm: {error}") from error
                await self.wait(1)

    async def fly_to(self, goal):
        """Flies a straight line and waits until PX4 reports that the drone stands still there."""
        began, began_real = self.eyes.now_s(), time.monotonic()
        try:
            await self._fly_line(goal, began)
        except FlightError as error:
            share = (self.eyes.now_s() - began) / (time.monotonic() - began_real)
            place = ", ".join(f"{one:.2f}" for one in self.place)
            raise FlightError(
                f"{error}; last place ({place}) by PX4's own estimate, last speed {self.speed:.2f} m/s, "
                f"since the start of this line the simulation ran at {share:.2f} of real time"
            ) from error

    async def _fly_line(self, goal, began):
        start = self.target
        total = route.travel_time_s(start, goal)
        while (elapsed := self.eyes.now_s() - began) < total:
            await self._aim(route.place_at(start, goal, elapsed))
            await self.wait(STEP_S)
        await self._aim(goal)
        arrival = route.Arrival(goal)
        await self._until(lambda: arrival.reached(self.reported_s, self.place, self.speed), 20, f"arriving at {goal}")

    async def find_pad(self):
        """Middle of the pad in the room, from one new picture, or None."""
        self.eyes.picture = None
        await self._until(lambda: self.eyes.picture and self.eyes.lens, 5, "a picture of the down camera")
        message, lens, place = self.eyes.picture, self.eyes.lens, self.place
        picture = cv2.imdecode(np.frombuffer(message.data, np.uint8), cv2.IMREAD_COLOR)
        focal, middle, height = lens.k[0], (lens.k[2], lens.k[5]), place[2] - DOWN_CAMERA_BELOW_BASE_M
        seen = pad_finder.find_pad(picture, focal, height)
        if seen is None:
            return None
        # The drone keeps yaw 0 in the room, so its front and left are the room's x and y
        forward, left = pad_finder.offset_m(seen, focal, middle, height)
        return place[0] + forward, place[1] + left

    async def center_over_pad(self):
        for _ in range(5):
            middle = await self.find_pad()
            if middle is None:
                raise FlightError(f"no pad in the down camera at {self.place}")
            off = float(np.hypot(middle[0] - self.place[0], middle[1] - self.place[1]))
            print(f"pad seen at x {middle[0]:.2f} y {middle[1]:.2f}, {off:.2f} m from the drone", flush=True)
            if off < CENTERED_M:
                return middle
            await self.fly_to((*middle, self.target[2]))
        raise FlightError("the drone does not get over the middle of the pad")

    async def land_on_pad(self):
        """Lands on the middle of the pad that the down camera sees. Returns the distance to it by PX4's own estimate."""
        middle = await self.center_over_pad()
        await self.action.land()
        await self._until(lambda: self.landed == LandedState.ON_GROUND and self.armed is False, 40, "the landing")
        x, y, z = self.place
        off = float(np.hypot(x - middle[0], y - middle[1]))
        if off > ON_THE_PAD_M or abs(z - HEIGHT_ON_GROUND_M) > ON_THE_FLOOR_M:
            raise FlightError(f"stands {off:.2f} m from the middle of the pad, at height {z:.2f} m")
        print(f"LANDED {off:.3f} m from the middle of the pad by PX4's own estimate", flush=True)
        return off

    def simulator_speed(self):
        """Simulated seconds per real second since the start."""
        return (self.eyes.now_s() - self.began_s) / (time.monotonic() - self.began_real_s)


def run(flight_plan):
    """Runs a flight plan. Exit code 0 means that PX4's own estimate and the down camera agree with the plan."""

    async def fly():
        async with Flight() as flight:
            await flight_plan(flight)
            print(f"the simulation ran at {flight.simulator_speed():.2f} of real time", flush=True)

    try:
        asyncio.run(fly())
    except FlightError as error:
        raise SystemExit(f"FAILED: {error}") from error
