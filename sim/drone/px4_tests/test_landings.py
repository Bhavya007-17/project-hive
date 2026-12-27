"""Five flights that come back beside the pad, find it with the down camera and land on it."""

import math
import random

from hive_sim_arena.rooms import PAD_CENTER_M
from hive_sim_bringup.scorer import STILL_TIME_S, score_landing
from truth import Truth, told

from hive_sim_drone.flight import run

LANDINGS = 5


def test_lands_on_the_pad_5_times_out_of_5(simulation):
    chance = random.Random(5)
    good = []

    async def plan(flight, truth):
        for number in range(1, LANDINGS + 1):
            await flight.take_off()
            turn = chance.uniform(0, 2 * math.pi)
            beside = [PAD_CENTER_M[0] + 0.4 * math.cos(turn), PAD_CENTER_M[1] + 0.4 * math.sin(turn)]
            await flight.fly_to((*beside, flight.target[2]))
            await flight.land_on_pad()
            await flight.wait(STILL_TIME_S)
            _, place = truth.drone()[-1]
            landing = score_landing(truth.track)
            good.append(all(check.ok for check in landing))
            off = math.dist(place[:2], PAD_CENTER_M)
            print(f"TRUE LANDING {number}: {off:.3f} m from the middle; {told(landing)}", flush=True)

    with Truth() as truth:
        run(lambda flight: plan(flight, truth))
    assert good == [True] * LANDINGS
