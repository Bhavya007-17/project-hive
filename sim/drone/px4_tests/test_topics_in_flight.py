"""The ROS rows of the list while PX4 flies the drone. test/test_topics.py checks the same with the drone on the ground."""

import asyncio
import os
from pathlib import Path

from hive_sim_arena.topic_check import check_topics

from hive_sim_drone.flight import Flight

TOPICS_FILE = Path(__file__).resolve().parents[3] / "contracts" / "gateway" / "topics.json"


def test_ros_rows_keep_their_rates_in_the_air(simulation):
    async def fly():
        async with Flight() as flight:
            await flight.take_off()
            x, y, z = flight.target
            begin = flight.clock.now_s()
            domain = int(os.environ["ROS_DOMAIN_ID"])
            checking = asyncio.create_task(asyncio.to_thread(check_topics, TOPICS_FILE, "drone_01", domain, frames=()))
            while not checking.done():
                await flight.fly_to((x, y - 1.0, z))
                await flight.fly_to((x, y, z))
            end = flight.clock.now_s()
            await flight.land_at_start()
            return await checking, [height for _, _, height in flight.places_between(begin, end)], end - begin

    results, heights, lasted_s = asyncio.run(fly())
    print(f"IN THE AIR: {lasted_s:.1f} s, at least {min(heights):.2f} m high by the drone's own estimate")
    assert min(heights) > 2.0
    assert not [result for result in results if result[1] == "wrong"]
    assert sorted(name for name, state, _ in results if state == "skipped") == [
        "/drone_01/<node>/get_parameters",
        "/drone_01/odometry",  # Thomas's gateway makes these two on the desktop from MAVLink
        "/drone_01/tf",
    ]
