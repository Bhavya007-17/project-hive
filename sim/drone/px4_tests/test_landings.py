"""Five flights that come back beside the pad, find it with the down camera and land on it."""

import math
import random

from truth import Truth

from hive_sim_arena.rooms import PAD_CENTER_M
from hive_sim_drone.flight import run

LANDINGS = 5


def test_lands_on_the_pad_5_times_out_of_5(simulation):
    truth = Truth()
    chance = random.Random(5)
    landings = []

    async def plan(flight):
        for number in range(1, LANDINGS + 1):
            await flight.take_off()
            turn = chance.uniform(0, 2 * math.pi)
            beside = [PAD_CENTER_M[0] + 0.4 * math.cos(turn), PAD_CENTER_M[1] + 0.4 * math.sin(turn)]
            await flight.fly_to((*beside, flight.target[2]))
            believed = await flight.land_on_pad()
            await flight.wait(1)
            _, x, y, z, tilt = truth.now()
            off = math.hypot(x - PAD_CENTER_M[0], y - PAD_CENTER_M[1])
            landings.append((off, z, tilt))
            print(
                f"LANDING {number}: true {off:.3f} m from the middle, the drone believes {believed:.3f} m, z {z:.3f}",
                flush=True,
            )

    run(plan)
    good = [off for off, z, tilt in landings if off < 0.35 and z < 0.2 and tilt < 0.1]
    assert len(good) == LANDINGS
