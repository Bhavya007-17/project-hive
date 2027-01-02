"""A drone: the made-up PX4 1.18.0 parameter file and made-up companion code."""

from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_composer.read import facts, mavlink, parse, pipeline, px4_metadata
from hive_composer.read.intake import Intake, Taken
from hive_composer.read.code import File
from hive_composer.read.items import Found
from hive_models.clean_copy import HIDDEN

PARAMS = Path(__file__).parent / "drone/made_up_px4_1.18.0.params"
SIMULATED = Path(__file__).parent / "drone/simulated_px4_1.18.0.params"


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


def test_every_setting_of_a_full_export_is_a_typed_setting_or_listed_as_unresolved(tmp_path):
    text, hidden = SIMULATED.read_text("utf-8"), []
    for line in text.splitlines():
        if "\tCOM_ARM_AUTH_" in line:  # the secret filter takes these for passwords
            hidden.append(line.split("\t")[2])
            text = text.replace(line, f"1\t1\t{hidden[-1]}\t{HIDDEN}")
    names = {line.split("\t")[2] for line in text.splitlines() if not line.startswith("#")}
    found = read(tmp_path, {"d.params": text.encode()})
    typed, asked = {setting[0] for setting in found.settings}, {one.what for one in found.unclear}
    assert (len(names), len(typed), len(asked), len(hidden)) == (955, 934, 17, 4)
    assert names == typed | asked | set(hidden)
    assert [(gap["about"], gap["blocks"], gap["source"]["quote"]) for gap in found.gaps] == [
        (name, "nothing", f"1\t1\t{name}\t{HIDDEN}") for name in hidden]
    assert found.gaps[0]["text"] == "The secret filter hid the value of `COM_ARM_AUTH_ID`, so Hive does not know it."
    table = mavlink.metadata("1.18.0")
    assert all(f"unit {table[name]['unit']}" in found.hints[name] for name in typed if "unit" in table[name])


@pytest.mark.parametrize("line, about", [
    (f"1\t1\tEKF2_EN\t{HIDDEN}\t6", "EKF2_EN"), (f"1\t1\tCA_AIRFRAME\t{HIDDEN}", "CA_AIRFRAME"),
    (f"1\t1\tMPC_Z_VEL_MAX_UP\t{HIDDEN}", "MPC_Z_VEL_MAX_UP"), (f"1\t1\t{HIDDEN}\t0\t6", "d.params"),
    (f"1\t1\tEKF2_{HIDDEN}\t0\t6", "d.params"), (HIDDEN, "d.params"), (f"1\t{HIDDEN}", "d.params")])
def test_a_hidden_setting_blocks_all_motion_because_its_value_may_forbid_it(tmp_path, line, about):
    """EKF2_EN 0 means no position at all. Hidden, it must not count as if the line were not there."""
    found = read(tmp_path, {"d.params": PARAMS.read_bytes() + line.encode() + b"\n"})
    (gap,) = found.gaps
    assert (gap["about"], gap["blocks"]) == (about, "all_motion") and "secret filter hid" in gap["text"]


def test_the_table_holds_the_port_settings_that_px4_makes_for_its_drivers(tmp_path):
    (tmp_path / "src/link").mkdir(parents=True)
    (tmp_path / "src/link/module.yaml").write_text("""module_name: Link
serial_config:
    - command: link start
      port_config_param:
        name: LNK_${i}_CONFIG
        group: Link
      num_instances: 2
    - command: eye start
      label: Eye
      port_config_param:
        name: EYE_CFG
        group: Link
parameters:
    - group: Link
      definitions:
        LNK_RATE: {description: {short: Rate}, type: int32, unit: Hz}
""")
    (tmp_path / "src/empty.yaml").write_text("")
    assert px4_metadata.table(tmp_path) == {
        "LNK_0_CONFIG": {"type": "enum", "short": "Serial Configuration for Link"},
        "LNK_1_CONFIG": {"type": "enum", "short": "Serial Configuration for Link"},
        "EYE_CFG": {"type": "enum", "short": "Serial Configuration for Eye"},
        "LNK_RATE": {"type": "int32", "unit": "Hz", "short": "Rate"},
    }


def test_another_release_never_lends_its_table(tmp_path):
    found = read(tmp_path, {"d.params": PARAMS.read_bytes()}, firmware="1.17.0")
    assert found.hints == {} and found.gaps[0]["blocks"] == "all_motion" and mavlink.metadata("1.17.0") == {}


def test_lines_that_are_not_five_fields_with_a_number_are_one_gap_with_their_number(tmp_path):
    found = read(tmp_path, {"d.params": b"# note\n1\t1\tMPC_XY_VEL_MAX\tfast\t9\n1 1 X 2 6\n1\t1\tNOT_A_PX4_NAME\t2\t6\n"})
    gap, = found.gaps
    assert gap["text"] == "2 of the 3 lines of d.params are not five fields with a number. The first is line 2."
    assert gap["source"]["lines"] == [2, 2] and gap["blocks"] == "nothing"
    assert [u.what for u in found.unclear] == ["NOT_A_PX4_NAME"]


ARDUPILOT = "It looks like a parameter file of ArduPilot, which Hive does not read."


@pytest.mark.parametrize("text, says, more", [
    (b"# AAS\nRTL_ALTITUDE     -1\nGPS1_TYPE 0  # No GPS receiver\n\nEK3_ALT_M_NSE 0.5\n", "none of its 3 lines has five fields", True),
    (b"RTL_ALTITUDE,-1\r\nGPS1_TYPE,0\r\nSCALE,1.5e-05\r\n", "none of its 3 lines has five fields", True),
    (b"RTL_ALTITUDE -1\nGPS1_TYPE 0\nSERIAL_PASS1 <hidden>\n", "none of its 3 lines has five fields", True),
    (b"The names are:\nsee the manual\nGPS1_TYPE 0\n", "none of its 3 lines has five fields", False),
    (b"MPC_XY_VEL_MAX\t1.0\n", "none of its 1 lines has five fields", True),
    (b"TODO\n", "none of its 1 lines has five fields", False),
    (b"1 1 NAV_DLL_ACT 3 6\n1 1 NAV_RCL_ACT 3 6\n", "none of its 2 lines has five fields", False),
    (b"# Stack: PX4\n# Version: 1.15.4\nNAV_DLL_ACT 3\n", "none of its 1 lines has five fields", False),
    (b"# nothing yet\n\n", "it holds no value", False),
    (b"", "it holds no value", False),
    (b"# Stack: ArduPilot\n# Version: 4.6.3\n1\t1\tNAV_DLL_ACT\t3\t6\n1\t1\tMPC_XY_VEL_MAX\t2\t9\n", "its first lines name ArduPilot", False),
])
def test_a_file_that_is_no_export_of_px4_is_one_gap_and_gives_no_value(tmp_path, text, says, more):
    found = read(tmp_path, {"d.params": text})
    gap, = found.gaps
    assert gap["text"].startswith(f"d.params is no parameter export of PX4: {says}") and (ARDUPILOT in gap["text"]) == more
    assert not found.settings and not found.unclear and not found.firmware


REAL = b"1\t1\tNAV_DLL_ACT\t3\t6\n"


@pytest.mark.parametrize("firmware, files, told", [
    ("1.17.0", {"a.params": REAL, "b.params": REAL, "c.params": b"RTL_ALTITUDE -1\n"}, ["1.17.0"]),
    ("1.17.0", {"c.params": b"RTL_ALTITUDE -1\n"}, ["1.17.0"]),
    ("1.17.0", {"a.py": b"a = 1\n"}, ["1.17.0"]),
    ("1.18.0", {"a.params": REAL, "a.py": b"a = 1\n"}, []),
    ("", {"a.params": REAL, "b.params": REAL}, ["of an unknown version"]),
    ("", {"c.params": b"RTL_ALTITUDE -1\n", "a.py": b"a = 1\n"}, []),
])
def test_a_release_without_a_table_is_told_once_also_where_no_file_is_given(tmp_path, firmware, files, told):
    gaps = [gap for gap in read(tmp_path, files, firmware).gaps if "parameter table" in gap["text"]]
    assert [gap["text"] for gap in gaps] == [f"Hive has no parameter table for PX4 {one}." for one in told]
    assert all(gap["blocks"] == "all_motion" for gap in gaps)


@pytest.mark.parametrize("autopilot, told", [("px4", True), ("ardupilot", False)])
def test_the_form_names_the_autopilot_whose_release_has_no_table(tmp_path, monkeypatch, autopilot, told):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])
    message = {"schema": "hive.intake/v1", "robot_id": "drone-01", "not_provided": ["urdf", "param_file", "deploy_config"], "by": "Tester",
               "firmware": {"autopilot": autopilot, "version": "4.6.3", "build_target": "x", "airframe": "4001"},
               "inputs": [{"kind": "code", "repo": "https://example.org/made-up/r", "commit": "1" * 40, "path": "."}]}

    def fetch(repo, commit, folder):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "a.py").write_text("a = 1\n", "utf-8")

    built = pipeline.read(message, tmp_path, "betterleaks", "Made Up", fetcher=fetch).facts
    assert any(gap["text"] == "Hive has no parameter table for PX4 4.6.3." for gap in built["gaps"]) == told


def test_companion_messages_and_other_ground_stations(tmp_path):
    code = (b"master.mav.command_long_send(\n    1, 1,\n    mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 0)\n"
            b"msg = master.recv_match(type='LOCAL_POSITION_NED')\n# master.mav.heartbeat_send(1)\n")
    router = b"[General]\n[UdpEndpoint ground]\nAddress = 10.0.0.9\nPort = 14550\n"
    found = read(tmp_path, {"c.py": code, "main.conf": router})
    assert [(m.name, m.direction, m.command) for m in found.messages] == [
        ("COMMAND_LONG", "publishes", "MAV_CMD_NAV_TAKEOFF"), ("LOCAL_POSITION_NED", "subscribes", "")]
    gap, = found.gaps
    assert gap["kind"] == "command_source" and gap["source"]["lines"] == [2, 2]


def test_the_cable_to_the_flight_controller_is_no_second_ground_station(tmp_path):
    found = read(tmp_path, {"main.conf": b"[UartEndpoint fc]\nDevice = /dev/ttyS1\n\n[TcpEndpoint desk]\nAddress = 10.0.0.9\n"})
    gap, = found.gaps
    assert gap["kind"] == "command_source" and gap["source"]["lines"] == [4, 4]


GCS = b"mavutil.mavlink.MAV_TYPE_GCS"


@pytest.mark.parametrize("name, code, line", [
    ("gcs.py", b"link.mav.heartbeat_send(" + GCS + b", 8, 0, 0, 0)\nlink.mav.heartbeat_send(" + GCS + b", 8, 0, 0, 0)\n", 1),
    ("gcs.py", b"while True:\n    link.mav.heartbeat_send(  # once a second\n        " + GCS + b",\n        8, 0, 0, 0)\n", 2),
    ("gcs.py", b"link.mav.heartbeat_send(6, 8, 0, 0, 0)\n", 1),
    ("gcs.py", b"KIND = " + GCS + b"\n\nlink.mav.heartbeat_send(KIND, 8, 0, 0, 0)\n", 3),
    ("gcs.cpp", b"void f() {\n  mavlink_msg_heartbeat_pack(255, 190, &msg, MAV_TYPE_GCS, 8, 0, 0, 0);\n}\n", 2),
    ("gcs.cpp", b"void f() {\n  hb.type = MAV_TYPE_GCS;\n  mavlink_msg_heartbeat_encode(255, 190, &msg, &hb);\n}\n", 3),
])
def test_a_program_that_sends_the_heartbeat_of_a_ground_station_is_another_command_source(tmp_path, name, code, line):
    gap, = read(tmp_path, {f"scripts/{name}": code}).gaps
    assert gap["kind"] == "command_source" and gap["source"]["lines"] == [line, line]
    assert gap["text"].startswith(f"{name} ")


@pytest.mark.parametrize("name, code, asked", [
    ("own.py", b"link.mav.heartbeat_send(mavutil.mavlink.MAV_TYPE_ONBOARD_CONTROLLER, 8, 0, 0, 0)  # not MAV_TYPE_GCS\n"
     b"if beat.type == " + GCS + b":\n    pass\n", []),
    ("own.py", b"link.mav.heartbeat_send(18, 8, 0, 0, 0)\nother(" + GCS + b")\n", []),
    ("own.py", b"# link.mav.heartbeat_send(" + GCS + b", 8, 0, 0, 0)\n", []),
    ("own.cpp", b"void f() {\n  hb.type = MAV_TYPE_ONBOARD_CONTROLLER;\n  mavlink_msg_heartbeat_encode(1, 191, &msg, &hb);\n}\n", []),
    ("own.cpp", b"void f() {\n  mavlink_msg_heartbeat_decode(&msg, &hb);\n  if (hb.type == MAV_TYPE_GCS) return;\n}\n", []),
    ("own.py", b"link.mav.heartbeat_send(self.kind, 8, 0, 0, 0)\n", ["self.kind"]),
])
def test_a_heartbeat_of_another_type_is_no_ground_station_and_an_unreadable_type_is_asked(tmp_path, name, code, asked):
    found = read(tmp_path, {name: code})
    assert not found.gaps and [one.what for one in found.unclear] == asked


@pytest.mark.parametrize("arguments, asked, station", [
    (b"autopilot=8, type=6, base_mode=0, custom_mode=0, system_status=0", [], True),
    (b"autopilot=8, type=" + GCS + b", base_mode=0, custom_mode=0, system_status=0", [], True),
    (b"autopilot=6, type=18, base_mode=0, custom_mode=0, system_status=0", [], False),
    (b"autopilot=8, type=self.kind, base_mode=0, custom_mode=0, system_status=0", ["self.kind"], False),
    (b"autopilot=8, base_mode=0, **rest", ["heartbeat"], False),
])
def test_the_type_of_a_heartbeat_is_found_by_its_name_wherever_it_stands(tmp_path, arguments, asked, station):
    found = read(tmp_path, {"own.py": b"link.mav.heartbeat_send(" + arguments + b")\n"})
    assert [one.what for one in found.unclear] == asked and bool(found.gaps) == station


PACK = b"""#pragma once
#define MAVLINK_MSG_ID_HEARTBEAT 0
static inline uint16_t mavlink_msg_heartbeat_pack(uint8_t system_id, uint8_t component_id, mavlink_message_t* msg,
                               uint8_t type, uint8_t autopilot, uint8_t base_mode, uint32_t custom_mode, uint8_t system_status)
{
    return 0;
}
"""


@pytest.mark.parametrize("name, code", [
    ("include/mavlink/common/mavlink_msg_heartbeat.cpp", PACK),
    ("include/mavlink/common/testsuite.cpp", b"static void mavlink_test_heartbeat(uint8_t a, uint8_t b, mavlink_message_t *last)\n{\n"
     b"    mavlink_msg_heartbeat_encode(a, b, &msg, &packet1);\n}\n"),
    ("dialect.py", b"class MAVLink(object):\n    def heartbeat_send(self, type, autopilot, base_mode, custom_mode, system_status, v=3):\n"
     b"        self.send(self.heartbeat_encode(type, autopilot, base_mode, custom_mode, system_status, v))\n"),
])
def test_the_generated_library_itself_sends_nothing(tmp_path, name, code):
    found = read(tmp_path, {name: code})
    assert not found.messages and not found.unclear and not found.gaps


def test_an_own_function_around_the_heartbeat_is_no_library(tmp_path):
    code = (b"class Link:\n    def heartbeat_send(self, autopilot):\n"
            b"        self.link.mav.heartbeat_send(" + GCS + b", autopilot, 0, 0, 0)\n")
    found = read(tmp_path, {"own.py": code})
    assert [one.name for one in found.messages] == ["HEARTBEAT"] and len(found.gaps) == 1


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


def test_a_file_without_a_mavlink_word_costs_no_tree(monkeypatch):
    """Generated headers of a megabyte or more took most of the time of a whole reading."""
    asked = []
    monkeypatch.setattr(mavlink.tree, "walk", lambda node: asked.append(node) or [])
    for content in (b"int a = 1;\n", b"// mavlink_msg_heartbeat_send(x);\nint a = 1;\n"):
        mavlink.companion(File("code1", "src/a.pb.h", content), "own", found := Found())
        assert not asked and not found.messages
    mavlink.companion(File("code1", "src/a.cpp", b"mavlink_msg_heartbeat_send(x);\n"), "own", found)
    assert len(asked) == 1 and [one.name for one in found.messages] == ["HEARTBEAT"]
