"""ros2 run hive_sim_drone hover_flight: up to 2.25 m, hover 20 s, 1 m to the side, back, land on the pad."""

from hive_sim_drone.drone import WORK_HEIGHT_M
from hive_sim_drone.flight import FlightError, run

HOVER_S = 20.0
HOVER_ERROR_M = 0.2


async def plan(flight):
    await flight.take_off()
    x, y, z = flight.target
    begin = flight.eyes.now_s()
    print(f"HOVER BEGIN {begin:.3f}", flush=True)
    await flight.wait(HOVER_S)
    end = flight.eyes.now_s()
    print(f"HOVER END {end:.3f}", flush=True)
    heights = [place[2] for when, place in flight.track if begin <= when <= end]
    worst = max(abs(height - WORK_HEIGHT_M) for height in heights)
    print(
        f"hovered {end - begin:.1f} s, at most {worst:.3f} m from {WORK_HEIGHT_M} m by PX4's own estimate", flush=True
    )
    if worst > HOVER_ERROR_M:
        raise FlightError(f"the height was {worst:.2f} m off")
    await flight.fly_to((x, y - 1.0, z))
    print("1 m to the side", flush=True)
    await flight.fly_to((x, y, z))
    print(f"LANDED {await flight.land_on_pad():.3f} m from the middle of the pad", flush=True)


def main():
    run(plan)


if __name__ == "__main__":
    main()
