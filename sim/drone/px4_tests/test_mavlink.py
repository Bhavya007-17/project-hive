"""The MAVLink rows of contracts/gateway/topics.json, both ways, against PX4 itself.

On the drone, mavlink-router passes the messages on to UDP 14550. In the simulation they come from PX4's link for
companion programs, UDP 14540, because PX4 sends the rates of the list there.
"""

import asyncio
import json
import math
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from hive_sim_arena.topic_check import RATE_TOLERANCE, rate_hz
from mavsdk.asyncio import ComponentType, Configuration, Mavsdk
from mavsdk.asyncio.plugins.mavlink_direct.mavlink_direct import MavlinkDirectAsync
from mavsdk.asyncio.plugins.param.param import ParamAsync

from hive_sim_drone import px4
from hive_sim_drone.flight import ADDRESS, Eyes, Flight

ROWS = {
    row["name"].removeprefix("/mavlink/"): row
    for row in json.loads(
        (Path(__file__).resolve().parents[3] / "contracts" / "gateway" / "topics.json").read_text(encoding="utf-8")
    )
    if row["kind"] == "mavlink"
}
NOT_IN_THE_SIMULATION = {
    "DISTANCE_SENSOR": "the notes on the drone name no height sensor",
    "RC_CHANNELS": "nobody holds a pilot's radio",
}
TO_PX4 = {"HEARTBEAT": 0, "SET_POSITION_TARGET_LOCAL_NED": 84}  # with a rate in the list, and their MAVLink numbers
MEASURE_S = 30  # the slowest rows come every 2 s


async def gather(system, clock, heard):
    async for message in MavlinkDirectAsync(system).subscribe_message(""):
        if message.system_id == 1:  # PX4
            heard[message.message_name].append(clock())


def test_px4_sends_the_rates_of_the_list(simulation):
    heard = defaultdict(list)

    async def listen():
        eyes = Eyes()
        try:
            async with Mavsdk(Configuration.create_with_component_type(ComponentType.GROUND_STATION)) as mavsdk:
                await mavsdk.add_any_connection(ADDRESS)
                system = await mavsdk.first_autopilot(timeout_s=30.0)
                await asyncio.sleep(3)  # PX4 first answers MAVSDK's questions
                listening = asyncio.create_task(gather(system, eyes.now_s, heard))
                begin = eyes.now_s()
                while eyes.now_s() - begin < MEASURE_S:
                    assert not listening.done()
                    await asyncio.sleep(0.05)
                listening.cancel()
        finally:
            eyes.close()

    asyncio.run(listen())
    wrong = []
    for name, row in ROWS.items():
        if "rate_hz" not in row or row["direction"] == "desktop to robot":
            continue
        rate, wanted = rate_hz(heard[name]), row["rate_hz"]
        if name in NOT_IN_THE_SIMULATION:
            print(f"SKIPPED: {name}: {NOT_IN_THE_SIMULATION[name]}")
            right = not heard[name]  # when it comes after all, the reason above is wrong
        else:
            print(f"FROM PX4: {name} {rate:.2f} Hz, the list says {wanted} Hz")
            right = math.isclose(rate, wanted, rel_tol=RATE_TOLERANCE)
        if not right:
            wrong.append((name, rate, wanted))
    assert not wrong


def mavlink_status():
    """PX4 counts what it gets from the first call on, and prints the counts into its own output, not into ours."""
    subprocess.run(
        [str(px4.build_folder(px4.default_folder()) / "bin" / "px4-mavlink"), "status"], timeout=20, check=True
    )


def test_px4_gets_and_answers_what_the_desktop_sends(simulation):
    heard = defaultdict(list)

    async def fly():
        async with Flight() as flight:
            listening = asyncio.create_task(gather(flight.system, flight.eyes.now_s, heard))
            mavlink_status()
            await flight.take_off()
            await flight.wait(12)
            value = await ParamAsync(flight.system).get_param_int("EKF2_EV_CTRL")
            assert value == 11
            mavlink_status()
            await flight.land_on_pad()
            listening.cancel()

    asyncio.run(fly())
    status = simulation.read_text(errors="replace").rpartition("instance #0")[2]
    rates = {int(number): float(rate) for number, rate in re.findall(r"msgid:\s*(\d+), Rate:\s*([\d.]+) Hz", status)}
    for name, number in TO_PX4.items():
        print(f"TO PX4: {name} {rates.get(number)} Hz by PX4's own count, the list says {ROWS[name]['rate_hz']} Hz")
        assert math.isclose(rates[number], ROWS[name]["rate_hz"], rel_tol=RATE_TOLERANCE)
    # COMMAND_LONG and PARAM_REQUEST_READ have no rate. PX4's answers show that they arrived
    answers = {name: len(heard[name]) for name in ("COMMAND_ACK", "PARAM_VALUE", "STATUSTEXT")}
    print("ANSWERS:", answers)
    assert all(answers.values())
