"""One flight of the drone over MAVLink, on the simulator's clock.

The script plays the ground station: MAVSDK sends its heartbeat once a second. PX4 flies in Offboard mode, and the only
way out of it is Land. Hold and Return are never used.
"""

import asyncio
import math
import threading
import time

import rclpy
from hive_sim_arena.rooms import DRONE_START
from mavsdk.asyncio import ComponentType, Configuration, Mavsdk
from mavsdk.asyncio.plugins.action.action import ActionAsync
from mavsdk.asyncio.plugins.offboard.offboard import OffboardAsync, PositionNedYaw
from mavsdk.asyncio.plugins.telemetry.telemetry import TelemetryAsync
from mavsdk.plugins.telemetry.telemetry import LandedState
from rclpy.executors import SingleThreadedExecutor

from hive_sim_drone import route
from hive_sim_drone.drone import HEIGHT_ON_GROUND_M, WORK_HEIGHT_M

ADDRESS = "udpin://0.0.0.0:14540"
STEP_S = 0.05
LANDING_ERROR_M = 0.3  # task s9: the drone lands at most this far from its start
LIFT_OFF_GOAL_M = 0.3  # guess: PX4 climbs with 1 m/s for each meter that the goal is away (MPC_Z_P), so 0.3 m/s here
OFF_THE_FLOOR_M = 0.05  # guess
ON_THE_FLOOR_M = 0.1  # guess: how far the height may be off on the ground
CLOCK_STANDS_S = 20  # real seconds without a tick of the simulator's clock
SILENT_S = 0.5  # guess: PX4 reports its place 30 times a second. After so long without a report nobody knows the place


class FlightError(RuntimeError):
    """The flight did not do what it should."""


class Clock:
    """The simulator's clock, read in a thread of its own."""

    def __init__(self):
        rclpy.init()
        self.node = rclpy.create_node(
            "practice_flight", parameter_overrides=[rclpy.Parameter("use_sim_time", value=True)]
        )
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        self.thread = threading.Thread(target=self.executor.spin, daemon=True)
        self.thread.start()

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
        self.frame = self.target = self.target_yaw_rad = None
        self.settled, self.found = route.Settled(), False  # PX4 finds its position some time after the start
        self.followers = []

    async def __aenter__(self):
        self.clock = Clock()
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
        await self._until(lambda: self.clock.now_s() > 0, 60, "the simulator's clock")
        self.began_s, self.began_real_s = self.clock.now_s(), time.monotonic()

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
        self.clock.close()

    async def _follow(self, messages, use):
        async for message in messages:
            use(message)

    def _moved(self, message):
        position, speed = message.position, message.velocity
        self.ned = (position.north_m, position.east_m, position.down_m)
        self.speed = (speed.north_m_s**2 + speed.east_m_s**2 + speed.down_m_s**2) ** 0.5
        self.reported_s = now = self.clock.now_s()
        if now > 0 and not self.found:  # 0 means that the clock has not come yet
            self.found = self.settled.hear(now, self.ned)
        if self.frame:
            self.track.append((now, self.frame.to_room(self.ned)))

    def _silent_s(self):
        return self.clock.now_s() - self.reported_s

    def places_between(self, begin_s, end_s):
        """All places in the room that PX4 reported in this time. An error when it was silent in between."""
        reports = [(when, place) for when, place in self.track if begin_s <= when <= end_s]
        silent_s = route.longest_silence_s([when for when, _ in reports], begin_s, end_s)
        if silent_s > SILENT_S:
            raise FlightError(f"PX4 has not reported its place for {silent_s:.1f} s")
        return [place for _, place in reports]

    async def _until(self, done, limit_s, what):
        """Waits on the simulator's clock. From the start on, PX4 must go on reporting its place."""
        start = self.clock.now_s()
        last_tick, last_real = start, time.monotonic()
        while True:
            if self.frame and self._silent_s() > SILENT_S:
                raise FlightError(f"PX4 has not reported its place for {self._silent_s():.1f} s, waiting for {what}")
            if done():
                return
            now = self.clock.now_s()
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
        end = self.clock.now_s() + seconds
        await self._until(lambda: self.clock.now_s() >= end, seconds + 5, "the time to pass")

    @property
    def place(self):
        return self.frame.to_room(self.ned)

    @property
    def yaw_rad(self):
        return self.frame.to_room_yaw(self.heading)

    async def _aim(self, place, yaw_rad):
        self.target, self.target_yaw_rad = place, yaw_rad
        north, east, down = self.frame.to_ned(place)
        heading = math.degrees(self.frame.to_ned_yaw(yaw_rad))
        await self.offboard.set_position_ned(PositionNedYaw(north, east, down, heading))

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
        await self._aim(start, self.yaw_rad)
        await self.offboard.start()
        await self._arm()
        # The motors take time to speed up. A goal that already climbs meanwhile runs away from the drone, and the drone
        # then chases it with 0.46 m/s (measured). So the climb begins when the drone has left the floor.
        await self._aim((*start[:2], start[2] + LIFT_OFF_GOAL_M), self.target_yaw_rad)
        await self._until(lambda: self.place[2] > start[2] + OFF_THE_FLOOR_M, 20, "leaving the floor")
        await self.fly_to((*start[:2], height_m))

    async def _arm(self):
        started = self.clock.now_s()
        while True:
            try:
                return await self.action.arm()
            except Exception as error:
                if self.clock.now_s() - started > 60:
                    raise FlightError(f"PX4 does not arm: {error}") from error
                await self.wait(1)

    async def fly_to(self, goal, yaw_rad=None):
        """Flies a straight line and waits until PX4 reports that the drone stands still there.

        On the way it turns to the yaw, the short way around. Without a yaw it keeps the one it has.
        """
        yaw_rad = self.target_yaw_rad if yaw_rad is None else yaw_rad
        began, began_real = self.clock.now_s(), time.monotonic()
        try:
            await self._fly_line(goal, yaw_rad, began)
        except FlightError as error:
            share = (self.clock.now_s() - began) / (time.monotonic() - began_real)
            place = ", ".join(f"{one:.2f}" for one in self.place)
            raise FlightError(
                f"{error}; last place ({place}) by PX4's own estimate, last speed {self.speed:.2f} m/s, "
                f"last yaw {self.yaw_rad:.2f} rad, "
                f"since the start of this line the simulation ran at {share:.2f} of real time"
            ) from error

    async def _fly_line(self, goal, yaw_rad, began):
        start, start_yaw = self.target, self.target_yaw_rad
        total = max(route.travel_time_s(start, goal), route.turn_time_s(start_yaw, yaw_rad))
        while (elapsed := self.clock.now_s() - began) < total:
            await self._aim(route.place_at(start, goal, elapsed), route.yaw_at(start_yaw, yaw_rad, elapsed))
            await self.wait(STEP_S)
        await self._aim(goal, yaw_rad)
        arrival = route.Arrival(goal, yaw_rad)
        await self._until(
            lambda: arrival.reached(self.reported_s, self.place, self.yaw_rad, self.speed),
            20,
            f"arriving at {goal} with a yaw of {yaw_rad:.2f} rad",
        )

    async def land_at_start(self):
        """Flies over the place where the drone first took off and lands. Returns how far from it PX4 says it stands."""
        x, y, ground = self.frame.room_place
        await self.fly_to((x, y, self.target[2]))
        await self.action.land()
        await self._until(lambda: self.landed == LandedState.ON_GROUND and self.armed is False, 40, "the landing")
        off, higher = math.dist(self.place[:2], (x, y)), self.place[2] - ground
        if off > LANDING_ERROR_M or abs(higher) > ON_THE_FLOOR_M:
            raise FlightError(f"stands {off:.2f} m from its start, {higher:.2f} m higher")
        print(f"LANDED {off:.3f} m from its start by PX4's own estimate", flush=True)
        return off

    def simulator_speed(self):
        """Simulated seconds per real second since the start."""
        return (self.clock.now_s() - self.began_s) / (time.monotonic() - self.began_real_s)


def run(flight_plan):
    """Runs a flight plan. Exit code 0 means that PX4's own estimate agrees with the plan."""

    async def fly():
        async with Flight() as flight:
            await flight_plan(flight)
            print(f"the simulation ran at {flight.simulator_speed():.2f} of real time", flush=True)

    try:
        asyncio.run(fly())
    except FlightError as error:
        raise SystemExit(f"FAILED: {error}") from error
