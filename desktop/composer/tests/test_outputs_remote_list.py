"""Buttons only for matched commands, never over a limit, none while a command timeout is off."""

import json
from pathlib import Path

from hive_common import pages

from hive_composer.outputs import remote_list

EXAMPLES = Path(__file__).parents[3] / "contracts/package/examples"
DESCRIPTION = {
    "facts": [
        {"id": f"arm.joint_{number}.velocity_limit", "kind": "velocity_limit", "status": "confirmed"}
        for number in (1, 2)
    ]
}


def rover():
    join = json.loads((EXAMPLES / "join_record--rover.json").read_text(encoding="utf-8"))
    for entry, role in zip(join["command_inputs"], ("base.velocity_command", "arm.trajectory_action",
                                                    "gripper.command"), strict=True):  # fmt: skip
        entry["id"] = role
    limits = json.loads((EXAMPLES / "package--rover-01.json").read_text(encoding="utf-8"))["limits"]
    by_name = {"base.speed": "speed", "base.turn_rate": "turn_rate", "arm.speed_share": "joint_speed"}
    for row in limits:
        if row["id"] in by_name:
            row["quantity"] = by_name[row["id"]]
    for row in limits:
        if row["id"] == "arm.speed_share":
            row["unit"] = "rad/s"
    return join, limits


def build(join, limits, gaps=()):
    return remote_list.build(join, DESCRIPTION, limits, list(gaps), 1.0)


def test_every_matched_command_has_a_button_with_source_limit_and_release():
    join, limits = rover()
    card, gaps = build(join, limits)
    pages.check(card, "hive.remote_control/v1")
    assert {one["input"] for one in card["controls"]} == {entry["id"] for entry in join["command_inputs"]}
    assert all(one["source"] and one["limits"] and one["on_release"] and not one["passed"] for one in card["controls"])
    assert {"joint_1_plus", "joint_2_minus", "gripper_open", "drive_forward"} <= {one["id"] for one in card["controls"]}


def test_a_button_never_sends_more_than_its_row_allows():
    join, limits = rover()
    for row in limits:
        if row["quantity"] == "speed" and "skills" not in row:
            row["max"] = 0.05
    card, _ = build(join, limits)
    forward = next(one for one in card["controls"] if one["id"] == "drive_forward")
    assert forward["values"][0]["value"] == 0.05


def test_without_a_row_there_is_no_button_and_a_gap():
    join, limits = rover()
    card, gaps = build(join, [row for row in limits if row["quantity"] != "turn_rate"])
    assert not any(one["input"] == "base.velocity_command" for one in card["controls"])
    assert "remote.base.turn_rate" in {gap["id"] for gap in gaps}


def test_no_motion_button_while_a_command_timeout_is_off():
    join, limits = rover()
    off = {"kind": "unsafe_setting", "text": "The command timeout of the base is off."}
    card, gaps = build(join, limits, [off])
    assert card["controls"] == [] and len(gaps) == 3
