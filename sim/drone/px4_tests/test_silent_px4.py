"""What a flight says when PX4 stops reporting its place, or when the drone does not arrive or lands somewhere else.

Only the last check needs PX4 and Gazebo. For the others the reports are made here.
"""

import asyncio
import math
import re
import subprocess
import time
from types import SimpleNamespace

import pytest
from mavsdk.plugins.telemetry.telemetry import LandedState

from hive_sim_drone import flight as flight_module
from hive_sim_drone import hover_flight, px4
from hive_sim_drone.drone import TURN_SPEED_RADPS
from hive_sim_drone.flight import Flight, FlightError
from hive_sim_drone.route import StartFrame

TICK_S = 0.03  # PX4 reports its place 30 times a second
PORT_OF_PX4 = "14580"  # PX4's own end of the link to UDP 14540


class Clock:
    """In place of the simulator's clock."""

    def __init__(self):
        self.seconds = 100.0

    def now_s(self):
        return self.seconds


@pytest.fixture
def flight():
    """A drone in the air at 2.25 m."""
    flight = Flight()
    flight.clock = Clock()

    async def set_position_ned(_):
        pass

    flight.offboard = SimpleNamespace(set_position_ned=set_position_ned)
    flight.frame, flight.target = StartFrame((0, 0, 0), 0.0, (0, 0, 0), 0.0), (0, 0, 2.25)
    flight.heading = flight.target_yaw_rad = 0.0
    return flight


def report(flight, height_m, speed_mps=0.0, north_m=0.0):
    flight._moved(
        SimpleNamespace(
            position=SimpleNamespace(north_m=north_m, east_m=0.0, down_m=-height_m),
            velocity=SimpleNamespace(north_m_s=speed_mps, east_m_s=0.0, down_m_s=0.0),
        )
    )


def fly(flight, part, height_m=2.25, silent=lambda second: False, tick_real_s=0.0005, speed_mps=0.0, drone=None):
    """Runs a part of a flight. silent tells for each second since the beginning whether PX4 says nothing.

    drone: a drone that moves. Without it all reports tell the same height."""

    async def px4():
        begin = flight.clock.now_s()
        while True:
            if not silent(flight.clock.now_s() - begin):
                report(flight, *(drone.reported() if drone else (height_m, speed_mps)))
            await asyncio.sleep(tick_real_s)
            flight.clock.seconds += TICK_S

    async def both():
        reports = asyncio.create_task(px4())
        await asyncio.sleep(0)
        try:
            await part
        finally:
            reports.cancel()

    asyncio.run(both())


@pytest.mark.parametrize("height_m", [2.06, 2.44])
def test_hover_with_all_reports(flight, capsys, height_m):
    """Task s9: 20 s within 0.2 m of 2.25 m."""
    fly(flight, hover_flight.hover(flight), height_m=height_m)
    said = capsys.readouterr().out
    begin, end = (float(said.split(f"HOVER {word} ")[1].split()[0]) for word in ("BEGIN", "END"))
    assert end - begin >= 20
    assert "at most 0.190 m from 2.25 m by PX4's own estimate" in said


@pytest.mark.parametrize("height_m", [2.04, 2.46])
def test_hover_too_far_off(flight, height_m):
    with pytest.raises(FlightError, match="0.21 m off"):
        fly(flight, hover_flight.hover(flight), height_m=height_m)


def test_hover_after_which_px4_was_silent_for_most_of_the_time(flight, capsys):
    with pytest.raises(FlightError, match="PX4 has not reported its place"):
        fly(flight, hover_flight.hover(flight), silent=lambda second: second > 5)
    assert "hovered" not in capsys.readouterr().out


def test_hover_with_a_gap_that_nobody_waited_for(flight, capsys):
    """The reports are back before the script looks again. The place in between is still unknown."""

    async def wait(seconds):
        begin = flight.clock.now_s()
        for second in range(int(seconds) + 1):
            flight.clock.seconds = begin + second
            report(flight, 2.25)

    flight.wait = wait
    with pytest.raises(FlightError, match="PX4 has not reported its place for 1.0 s"):
        asyncio.run(hover_flight.hover(flight))
    assert "hovered" not in capsys.readouterr().out


def test_silent_px4_never_arrives(flight):
    """An arrival needs one second of reports. Here only 0.7 s of them come."""
    report(flight, 2.25)
    with pytest.raises(FlightError, match="PX4 has not reported its place"):
        fly(flight, flight.fly_to((0, 0, 2.25)), silent=lambda second: second > 0.7, tick_real_s=0.005)


def test_error_of_a_drone_that_does_not_arrive(flight):
    """The log alone must tell why: too far off, too fast, or a simulation that hardly ran."""
    report(flight, 2.13, 0.17)
    began_s, began_real_s = flight.clock.now_s(), time.monotonic()
    with pytest.raises(FlightError, match=r"waited 20 s for arriving at \(0, 0, 2.25\)") as stopped:
        fly(flight, flight.fly_to((0, 0, 2.25)), height_m=2.13, speed_mps=0.17)
    share = (flight.clock.now_s() - began_s) / (time.monotonic() - began_real_s)
    said = str(stopped.value)
    assert "last place (0.00, 0.00, 2.13) by PX4's own estimate, last speed 0.17 m/s" in said
    assert float(re.search(r"ran at ([\d.]+) of real time", said)[1]) == pytest.approx(share, rel=0.2)


class DroneThatMoves:
    """Stands 2 m north of its start in the air and follows every target at once. Land puts it onto the floor."""

    def __init__(self, flight, beside_m, height_m):
        self.flight, self.beside_m, self.landed_height_m = flight, beside_m, height_m
        self.north_m, self.height_m, self.called_land_at = 2.0, 2.25, None
        flight.target = (2.0, 0, 2.25)
        flight.offboard = SimpleNamespace(set_position_ned=self.follow)
        flight.action = SimpleNamespace(land=self.land)

    def reported(self):
        return self.height_m, 0.0, self.north_m

    async def follow(self, target):
        self.north_m, self.height_m = target.north_m, -target.down_m
        self.flight.heading = math.radians(target.yaw_deg)

    async def land(self):
        self.called_land_at = self.north_m, self.height_m
        self.north_m, self.height_m = self.north_m + self.beside_m, self.landed_height_m
        report(self.flight, *self.reported())
        self.flight.landed, self.flight.armed = LandedState.ON_GROUND, False


def test_turns_on_the_spot_and_keeps_its_yaw_until_the_next_one(flight):
    drone = DroneThatMoves(flight, beside_m=0.0, height_m=0.0)
    began_s = flight.clock.now_s()
    fly(flight, flight.fly_to((2.0, 0, 2.25), math.pi / 2), drone=drone)
    assert flight.clock.now_s() - began_s > math.pi / 2 / TURN_SPEED_RADPS
    assert flight.heading == pytest.approx(-math.pi / 2)  # left in the room is less for PX4
    fly(flight, flight.fly_to((1.0, 0, 2.25)), drone=drone)
    assert flight.yaw_rad == pytest.approx(math.pi / 2) and flight.place == pytest.approx((1.0, 0, 2.25))


def test_a_drone_that_does_not_turn_has_not_arrived(flight):
    report(flight, 2.25)
    with pytest.raises(FlightError, match="with a yaw of 1.57 rad.*last yaw 0.00 rad"):
        fly(flight, flight.fly_to((0, 0, 2.25), math.pi / 2))


def test_lands_where_it_started(flight, capsys):
    drone = DroneThatMoves(flight, beside_m=0.29, height_m=0.0)
    fly(flight, flight.land_at_start(), drone=drone)
    assert drone.called_land_at == pytest.approx((0.0, 2.25))
    assert "LANDED 0.290 m from its start by PX4's own estimate" in capsys.readouterr().out


@pytest.mark.parametrize(("beside_m", "height_m"), [(0.31, 0.0), (0.0, 0.127)], ids=["beside", "on a box"])
def test_a_landing_somewhere_else_is_an_error(flight, capsys, beside_m, height_m):
    drone = DroneThatMoves(flight, beside_m, height_m)
    with pytest.raises(FlightError, match=f"stands {beside_m:.2f} m from its start, {height_m:.2f} m higher"):
        fly(flight, flight.land_at_start(), drone=drone)
    assert "LANDED" not in capsys.readouterr().out


def test_no_start_without_a_heading(flight):
    """An attitude that never comes must not hold the script up forever, and must not count as a heading."""
    flight.frame, flight.heading, flight.found = None, None, True
    flight.health = SimpleNamespace(is_local_position_ok=True)
    flight.telemetry = SimpleNamespace(attitude_euler=lambda: asyncio.sleep(3600))
    with pytest.raises(FlightError, match="waited 60 s for PX4's position and heading"):
        fly(flight, asyncio.wait_for(flight.take_off(), 20))


def test_a_start_without_px4_leaves_nothing_behind(monkeypatch):
    class NobodyThere:
        def __init__(self, _):
            pass

        async def add_any_connection(self, _):
            pass

        async def first_autopilot(self, timeout_s):
            return None

    async def start():
        async with Flight():
            pass

    monkeypatch.setattr(flight_module, "Mavsdk", NobodyThere)
    for _ in range(2):  # what the first start leaves behind breaks the second one
        with pytest.raises(FlightError, match="no PX4 heard"):
            asyncio.run(start())


def ask_px4(program, *words):
    program = px4.build_folder(px4.default_folder()) / "bin" / f"px4-{program}"
    return subprocess.run([str(program), *words], capture_output=True, text=True, timeout=20, check=True).stdout


def test_px4_itself_goes_silent_in_the_air(simulation):
    """PX4 flies on and still knows its place, it only stops reporting it. The script must stop the flight and land."""

    async def hover():
        async with Flight() as flight:
            await flight.take_off()
            hovering = asyncio.create_task(hover_flight.hover(flight))
            await flight.wait(5)
            ask_px4("mavlink", "stream", "-u", PORT_OF_PX4, "-s", "LOCAL_POSITION_NED", "-r", "0")
            await hovering

    with pytest.raises(FlightError, match="PX4 has not reported its place") as stopped:
        asyncio.run(hover())
    print("STOPPED:", stopped.value)
    end = time.monotonic() + 40
    while "landed: True" not in ask_px4("listener", "vehicle_land_detected", "-n", "1"):
        assert time.monotonic() < end, "the drone does not land"
        time.sleep(1)
