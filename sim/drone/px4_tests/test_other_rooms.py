"""The search flight in other rooms than the usual one. All numbers are the drone's own estimate."""

import asyncio

import pytest
from hive_sim_arena.rooms import WALL_X_M, WALL_Y_M
from mavsdk.plugins.telemetry.telemetry import LandedState

from hive_sim_drone import search_flight
from hive_sim_drone.flight import Flight
from hive_sim_drone.route import longest_silence_s

REACH_M = 0.5  # more than from the middle of the drone to the tip of a propeller


@pytest.mark.parametrize("simulation", [2, 3], indirect=True, ids=lambda seed: f"seed{seed}")
def test_search_flight_stays_inside_and_lands_on_the_pad(simulation):
    async def fly():
        async with Flight() as flight:
            await search_flight.plan(flight)  # an error when the down camera does not see the pad
            print(f"the simulation ran at {flight.simulator_speed():.2f} of real time")
            return flight

    flight = asyncio.run(fly())
    times = [when for when, _ in flight.track]
    places = flight.places_between(times[0], times[-1])
    to_a_wall = min(min(x - WALL_X_M[0], WALL_X_M[1] - x, y - WALL_Y_M[0], WALL_Y_M[1] - y) for x, y, _ in places)
    silent_s = longest_silence_s(times, times[0], times[-1])
    print(f"OWN ESTIMATE: at least {to_a_wall:.2f} m from a wall, {len(places)} places, silent for {silent_s:.2f} s")
    assert len(places) > 1000
    assert to_a_wall > REACH_M
    assert flight.landed == LandedState.ON_GROUND and flight.armed is False
