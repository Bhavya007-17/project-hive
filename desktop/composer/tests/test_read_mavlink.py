"""A drone: the made-up PX4 1.18.0 parameter file and made-up companion code."""

from pathlib import Path

import pytest

from hive_composer.read import facts, mavlink, parse
from hive_composer.read.intake import Intake, Taken
from hive_composer.read.code import File
from hive_composer.read.items import Found

PARAMS = Path(__file__).parent / "drone/made_up_px4_1.18.0.params"


def read(tmp_path, files, firmware="1.18.0"):
    for name, content in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(content)
    listed = [("param_file1", tmp_path, name, "parameter" if name.endswith(".params") else
               "source" if name.endswith((".py", ".cpp")) else "deploy_config") for name in sorted(files)]
    return parse.read_files(listed, firmware=firmware)


def test_every_line_is_a_typed_setting_with_what_the_release_says(tmp_path):
    found = read(tmp_path, {"d.params": PARAMS.read_bytes()})
    values = {name: (value, source["lines"][0]) for name, value, _, source, _ in found.settings}
    assert len(values) == 52 and values["SYS_AUTOSTART"][0] == 4001 and isinstance(values["SYS_AUTOSTART"][0], int)
    assert values["MPC_XY_VEL_MAX"][0] == 1.0 and "unit m/s" in found.hints["MPC_XY_VEL_MAX"]
    assert not found.unclear and not found.gaps
    line = values["GF_ACTION"][1]
    assert PARAMS.read_text().splitlines()[line - 1].split("\t")[2] == "GF_ACTION"


def test_another_release_never_lends_its_table(tmp_path):
    found = read(tmp_path, {"d.params": PARAMS.read_bytes()}, firmware="1.17.0")
    assert found.hints == {} and found.gaps[0]["blocks"] == "all_motion" and mavlink.metadata("1.17.0") == {}


def test_a_line_that_is_not_five_fields_with_a_number_is_a_gap(tmp_path):
    found = read(tmp_path, {"d.params": b"1\t1\tMPC_XY_VEL_MAX\tfast\t9\n1 1 X 2 6\n1\t1\tNOT_A_PX4_NAME\t2\t6\n"})
    assert [gap["id"] for gap in found.gaps] == ["param_line1", "param_line2"]
    assert [u.what for u in found.unclear] == ["NOT_A_PX4_NAME"]


def test_companion_messages_and_other_ground_stations(tmp_path):
    code = (b"master.mav.command_long_send(\n    1, 1,\n    mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 0)\n"
            b"msg = master.recv_match(type='LOCAL_POSITION_NED')\n# master.mav.heartbeat_send(1)\n")
    router = b"[General]\n[UdpEndpoint ground]\nAddress = 10.0.0.9\nPort = 14550\n"
    found = read(tmp_path, {"c.py": code, "main.conf": router})
    assert [(m.name, m.direction, m.command) for m in found.messages] == [
        ("COMMAND_LONG", "publishes", "MAV_CMD_NAV_TAKEOFF"), ("LOCAL_POSITION_NED", "subscribes", "")]
    gap, = found.gaps
    assert gap["kind"] == "command_source" and gap["source"]["lines"] == [2, 2]


@pytest.mark.parametrize("firmware, unknown", [("1.18.0", ["NOT_A_PARAM"]), ("1.17.0", ["MPC_XY_VEL_MAX", "NOT_A_PARAM"])])
def test_a_parameter_that_the_table_does_not_list_is_unresolved_and_no_fact(tmp_path, firmware, unknown):
    (tmp_path / "a.params").write_text("1\t1\tMPC_XY_VEL_MAX\t12.0\t9\n1\t1\tNOT_A_PARAM\t1\t6\n", encoding="utf-8")
    found = parse.read_files([("param_file1", tmp_path, "a.params", "parameter")], firmware=firmware)
    taken = Intake("drone-01", (Taken("param_file1", "param_file", "a.params", "sha256:" + "0" * 64),), (), (), ())
    built = facts.build(found, taken, "Drone")
    assert [one["name"] for one in built["unclear"]] == unknown
    assert not {one.get("name") for one in built["facts"]} & set(unknown)


def test_a_list_of_parameters_built_at_run_time_is_not_lost(tmp_path):
    (tmp_path / "a.py").write_text("class A(Node):\n    def f(self):\n        self.declare_parameters('', self.listed)\n",
                                   encoding="utf-8")
    found = parse.read_folder(tmp_path)
    taken = Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ())
    assert facts.build(found, taken, "Rover")["unclear"]


def test_the_firmware_of_an_export_header_is_kept_and_another_version_than_the_intake_stops_motion():
    text = b"# Stack: PX4\n# Version: 1.15.4\n1\t1\tASPD_SCALE_1\t1.0\t9\n"
    for given, stopped in (("1.15.4", False), ("1.18.0", True)):
        found = Found()
        mavlink.parameters(File("px4", "a.params", text), found, given)
        assert [(value, source["lines"][0]) for value, source in found.firmware] == [("1.15.4", 2)]
        assert any(gap["id"].startswith("px4_version") and gap["blocks"] == "all_motion" for gap in found.gaps) == stopped


@pytest.mark.parametrize("second", ["2\t1", "1\t100"], ids=["another vehicle", "another component"])
def test_an_export_with_more_than_one_vehicle_or_component_gives_no_value(tmp_path, second):
    text = f"# Stack: PX4\n1\t1\tNAV_DLL_ACT\t3\t6\n{second}\tNAV_RCL_ACT\t3\t6\n"
    found = Found()
    mavlink.parameters(File("param_file1", "drone.params", text.encode()), found, "1.18.0")
    assert not found.settings
    (gap,) = [one for one in found.gaps if "more than one vehicle" in one["text"]]
    assert gap["blocks"] == "all_motion" and "lines 2 and 3" in gap["text"]
