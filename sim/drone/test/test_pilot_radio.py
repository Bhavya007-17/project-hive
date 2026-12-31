from pathlib import Path

import pytest

from hive_sim_drone import px4

try:
    from hive_sim_drone import pilot_radio as radio
except ModuleNotFoundError:
    radio = None
# Not importorskip: ROS loads the test files by itself too, and there that skip ends the search for the whole package.
pytestmark = pytest.mark.skipif(radio is None, reason="pymavlink comes with PX4")
SETTINGS = px4.read_settings([Path(__file__).parents[1] / "config" / "px4_simulation.yaml"])


def test_sticks_stand_in_the_middle_and_switches_are_off():
    assert radio.channels_us(kill_switch=False) == [1500] * 4 + [1000] * 4


def test_only_the_kill_switch_moves():
    moved = zip(radio.channels_us(kill_switch=False), radio.channels_us(kill_switch=True), strict=True)
    assert [number for number, (off, on) in enumerate(moved, 1) if (off, on) == (1000, 2000)] == [5]


def test_px4_expects_the_channels_that_the_radio_sends():
    sticks = [SETTINGS[f"RC_MAP_{stick}"] for stick in ("ROLL", "PITCH", "THROTTLE", "YAW")]
    assert sticks == list(range(1, radio.STICKS + 1))
    assert (SETTINGS["RC_CHAN_CNT"], SETTINGS["RC_MAP_KILL_SW"]) == (radio.CHANNELS, radio.KILL_CHANNEL)
