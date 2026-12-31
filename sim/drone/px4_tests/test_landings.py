"""Five flights that hover, leave the start and come back to land there, measured with Gazebo's true places."""

import math
import random

from hive_sim_arena.rooms import DRONE_START
from hive_sim_bringup.scorer import STILL_TIME_S, score_hover, score_landing
from truth import Truth, told

from hive_sim_drone.flight import run
from hive_sim_drone.hover_flight import hover

FLIGHTS = 5
AWAY_M = 0.4  # more than the landing may be off, so a drone that does not fly back fails


def test_hovers_and_lands_where_it_started_5_times_out_of_5(simulation):
    chance = random.Random(5)
    good = []

    async def plan(flight, truth):
        for number in range(1, FLIGHTS + 1):
            await flight.take_off()
            begin_s = flight.clock.now_s()
            await hover(flight)
            end_s = flight.clock.now_s()
            turn = chance.uniform(0, 2 * math.pi)
            away = [DRONE_START[0] + AWAY_M * math.cos(turn), DRONE_START[1] + AWAY_M * math.sin(turn)]
            await flight.fly_to((*away, flight.target[2]))
            await flight.land_at_start()
            await flight.wait(STILL_TIME_S)
            checks = [score_hover(truth.track, begin_s, end_s), *score_landing(truth.track)]
            good.append(all(check.ok for check in checks))
            print(f"TRUE FLIGHT {number}: {told(checks)}", flush=True)

    with Truth() as truth:
        run(lambda flight: plan(flight, truth))
    assert good == [True] * FLIGHTS
