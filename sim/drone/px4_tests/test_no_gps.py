"""Shows that PX4 flies with the tracking alone: our settings are really in PX4, and nothing comes from GPS or compass."""

import asyncio
import json
import re
import subprocess
import time
from pathlib import Path

import pytest
from ament_index_python.packages import get_package_share_directory
from mavsdk.asyncio import ComponentType, Configuration, Mavsdk
from mavsdk.asyncio.plugins.param.param import ParamAsync

from hive_sim_drone import px4

# docs/notes/drone.md keeps these at PX4's defaults and wants them checked
KEPT = {
    "EKF2_NOAID_TOUT": 5_000_000,  # microseconds
    "COM_RCL_EXCEPT": 0,
    "COM_DLL_EXCEPT": 0,
    "COM_FAIL_ACT_T": 5,
    "CBRK_FLIGHTTERM": 121212,
    "CP_DIST": -1,
}
LOSSES = ("COM_OBL_RC_ACT", "NAV_DLL_ACT", "NAV_RCL_ACT", "GF_ACTION", "COM_LOW_BAT_ACT")


def listen(topic):
    """The newest message of a PX4 topic, as text."""
    program = px4.build_folder(px4.default_folder()) / "bin" / "px4-listener"
    return subprocess.run([str(program), topic, "-n", "1"], capture_output=True, text=True, timeout=20).stdout


def with_parameters(use):
    async def connect():
        async with Mavsdk(Configuration.create_with_component_type(ComponentType.GROUND_STATION)) as mavsdk:
            await mavsdk.add_any_connection("udpin://0.0.0.0:14540")
            return await use(ParamAsync(await mavsdk.first_autopilot(timeout_s=30.0)))

    return asyncio.run(connect())


def position_is_valid():
    return re.search(r"xy_valid: (\w+)", listen("vehicle_local_position"))[1] == "True"


@pytest.fixture(scope="module")
def found(simulation):
    """All settings as they are in the running PX4."""

    async def read(parameters):
        values = await parameters.get_all_params()
        return {p.name: p.value for p in [*values.int_params, *values.float_params]}

    return with_parameters(read)


def test_every_setting_reads_back(found):
    share = Path(get_package_share_directory("hive_sim_drone")) / "config"
    settings = px4.read_settings(sorted(share.glob("*.yaml")))
    wrong = {
        name: (value, found.get(name))
        for name, value in settings.items()
        if found.get(name) != pytest.approx(value, abs=1e-5)
    }
    print(f"READ BACK: {len(settings) - len(wrong)} of {len(settings)} settings")
    assert not wrong


def test_settings_that_nobody_changes_have_the_values_of_the_notes(found):
    assert {name: found[name] for name in KEPT} == pytest.approx(KEPT)
    assert found["MAN_OVERRIDE_SPD"] > 0 and found["SYS_VEHICLE_RESP"] < 0 and found["MPC_XY_VEL_ALL"] < 0


def test_every_loss_ends_in_a_landing(found):
    """PX4's own list says what each number means."""
    listed = json.loads((px4.build_folder(px4.default_folder()) / "parameters.json").read_text(encoding="utf-8"))
    values = {one["name"]: one.get("values", []) for one in listed["parameters"]}
    means = {name: next(v["description"] for v in values[name] if v["value"] == found[name]) for name in LOSSES}
    print("AFTER A LOSS:", means)
    assert all(meaning in ("Land", "Land mode") for meaning in means.values())


def test_position_height_and_heading_come_from_the_tracking(simulation):
    flags = dict(re.findall(r"(cs_\w+): (\w+)", listen("estimator_status_flags")))
    on = {name for name, value in flags.items() if value == "True"}
    print("ESTIMATOR USES:", sorted(on))
    assert {"cs_ev_pos", "cs_ev_hgt", "cs_ev_yaw"} <= on
    # The air pressure sensor may help with the height (cs_baro_hgt). The height reference is the tracking (EKF2_HGT_REF)
    assert not {name for name in on if re.search(r"gnss|gps|mag|opt_flow|rng", name)}


@pytest.mark.parametrize("topic", ["sensor_gps", "vehicle_gps_position", "sensor_mag", "vehicle_magnetometer"])
def test_there_is_no_gps_and_no_compass_message(simulation, topic):
    assert "never published" in listen(topic)


def test_without_the_tracking_no_position_is_left(simulation):
    """The last check in this file, because it switches the tracking off."""
    assert position_is_valid()
    with_parameters(lambda parameters: parameters.set_param_int("EKF2_EV_CTRL", 0))
    end = time.monotonic() + 40
    while position_is_valid():
        assert time.monotonic() < end, "PX4 still has a position, so it comes from somewhere else"
        time.sleep(1)
