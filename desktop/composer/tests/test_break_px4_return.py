"""Attacks on the rule that a drone whose failsafes can make it return does not fly: only the export of the drone itself
may say what a PX4 setting is. Every drone here is made up."""

import pytest

from hive_composer import compose
from hive_composer.service import work

from .robots import made_up
from .test_compose import no_scanner, settings  # noqa: F401

LINE = "1\t1\tNAV_DLL_ACT\t3\t6\n"


def gaps_of(tmp_path, monkeypatch, export, files=None, named=""):
    """The gaps about PX4 settings after a whole run. `export` is put in the place of the line of NAV_DLL_ACT.
    With `named` the intake names the export at that place in the code, instead of an upload."""
    text = made_up.DRONE_PARAMS.read_text("utf-8")
    assert LINE in text
    params = tmp_path / made_up.DRONE_PARAMS.name
    params.write_bytes(text.replace(LINE, export).encode())
    monkeypatch.setattr(made_up, "DRONE_PARAMS", params)
    message = made_up.message("gray_camera_drone", tmp_path) | {"security": "none", "other_command_sources": []}
    if named:
        code = next(one for one in message["inputs"] if one["kind"] == "code")
        uploaded = [one for one in message["inputs"] if "content_hash" not in one]
        message["inputs"] = [
            *uploaded,
            {"kind": "param_file", "path": named, "repo": code["repo"], "commit": code["commit"]},
        ]
        files = (files or {}) | {named: params.read_text("utf-8")}

    def fetch(repo, commit, folder):
        made_up.fetcher(repo, commit, folder)
        for name, content in (files or {}).items():
            (package,) = [one.parent for one in folder.rglob("package.xml")]
            place = folder / name if name == named else package / name
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_bytes(content.encode())

    network = {"drone-01": {"host_name": "drone-01.hive.lan", "ip": "10.42.0.20", "ros_domain_id": 20}}
    built, _ = compose.compose(
        work.Order("c1", "drone-01", 1, message),
        tmp_path / "work",
        settings(network=network, uploads=tmp_path, fetcher=fetch, configure=None),
    )
    return [gap["about"] for gap in built.package["gaps"] if gap["id"].startswith("unsafe.px4.")]


def test_the_made_up_drone_has_no_such_gap(tmp_path, monkeypatch):
    assert gaps_of(tmp_path, monkeypatch, LINE) == []


@pytest.mark.parametrize(("name", "content"), [
    ("config/px4.yaml", "/**:\n  ros__parameters:\n    NAV_DLL_ACT: 3\n"),
    ("config/monitor.yaml", "link_monitor:\n  ros__parameters:\n    NAV_DLL_ACT: 3\n"),
    ("swift_drone/monitor.py", "from rclpy.node import Node\n\n\nclass Monitor(Node):\n    def __init__(self):\n"
                               "        super().__init__('monitor')\n        self.declare_parameter('NAV_DLL_ACT', 3)\n"),
])  # fmt: skip
def test_a_ros_parameter_of_the_same_name_does_not_speak_for_the_firmware(tmp_path, monkeypatch, name, content):
    assert gaps_of(tmp_path, monkeypatch, "", {name: content}) == ["NAV_DLL_ACT"]


@pytest.mark.parametrize("export", [
    LINE + LINE.replace("\t3\t6", "\t2\t6"), LINE.replace("\t3\t6", "\t2\t6") + LINE,  # the same setting twice
    LINE.replace("\t3\t6", "\t2.0\t6"), LINE.replace("\t3\t6", "\t2\t9"),
    LINE.replace("\t3\t6", "\t3.5\t9"), LINE.replace("\t3\t6", "\tnan\t9"), LINE.replace("\t3\t6", "\t\t6"),
    LINE.replace("NAV_DLL_ACT", "nav_dll_act"), "# " + LINE,
])  # fmt: skip
def test_an_export_that_does_not_plainly_say_land_keeps_the_gap(tmp_path, monkeypatch, export):
    assert gaps_of(tmp_path, monkeypatch, export) == ["NAV_DLL_ACT"]


def test_the_line_of_another_vehicle_does_not_speak_for_this_drone(tmp_path, monkeypatch):
    assert gaps_of(tmp_path, monkeypatch, LINE.replace("1\t1", "2\t1", 1)) == ["px4_failsafes"]  # no line of the file counts


@pytest.mark.parametrize(("export", "gaps"), [(LINE, []), (LINE.replace("\t3\t6", "\t2\t6"), ["NAV_DLL_ACT"])])
def test_an_export_that_lies_in_the_code_counts_when_the_intake_names_it(tmp_path, monkeypatch, export, gaps):
    other = made_up.DRONE_PARAMS.read_text("utf-8").replace(LINE, LINE.replace("\t3\t6", "\t2\t6"))
    found = gaps_of(tmp_path, monkeypatch, export, {"old/other.params": other}, named="params/drone.params")
    assert found == gaps
