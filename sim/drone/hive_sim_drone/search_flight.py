"""ros2 run hive_sim_drone search_flight: takes off, flies back and forth over the boxes, lands on the pad."""

from hive_sim_drone.drone import WORK_HEIGHT_M
from hive_sim_drone.flight import run
from hive_sim_drone.search_points import search_points


async def plan(flight):
    await flight.take_off()
    home = flight.target
    for x, y in search_points():
        await flight.fly_to((x, y, WORK_HEIGHT_M))
        print(f"searched up to x {x:.2f} y {y:.2f}", flush=True)
    await flight.fly_to(home)
    print(f"LANDED {await flight.land_on_pad():.3f} m from the middle of the pad", flush=True)


def main():
    run(plan)


if __name__ == "__main__":
    main()
