"""The whole path for the tests of the skills: every skill that waits for its test has one, or a gap that names it."""

import importlib.util
import json
from pathlib import Path

import pytest
from hive_composer import compose, configure
from hive_composer.service import work

import hive_models.clean_copy

SPEC = importlib.util.spec_from_file_location("made_up_arm", Path(__file__).with_name("test_break_whole_arm.py"))
arm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(arm)


def answered(facts, matches, description, library, cards, join, gaps, margins):
    """configure, as it is, after a person has given the stop and the right to command."""
    said = ("join.", "missing.urdf", "missing.param_file")
    gaps[:] = [one for one in gaps if not (one["blocks"] == "all_motion" and one["id"].startswith(said))]
    join["may_command"] = True
    join["stop"] = {"trigger": "/arm_01/e_stop_trigger", "state_stream": "e_stop"}
    return configure.configure(facts, matches, description, library, cards, join, gaps, margins)


def built(tmp_path, monkeypatch, **setting):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for name, text in arm.FILES.items():
            (Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(folder) / name).write_text(text, encoding="utf-8", newline="\n")

    inputs = [("code", "."), ("urdf", arm.BODY), ("param_file", arm.PARAMETERS)]
    intake = {
        "schema": "hive.intake/v1",
        "robot_id": "arm-01",
        "by": "Tester",
        "security": "none",
        "other_command_sources": [],
        "command_entry": "/arm_cont/follow_joint_trajectory",
        "not_provided": ["deploy_config"],
        "inputs": [{"kind": kind, "path": path} | arm.PLACE for kind, path in inputs],
    }
    network = {"host_name": "arm-01.hive.lan", "ip": "10.42.0.12", "ros_domain_id": 12, "ros_distro": "jazzy"}
    settings = compose.Settings(
        Path("betterleaks"),
        {"arm-01": network | setting},
        drafts=True,
        fetcher=fetch,
        setups=arm.WAYS["after the sandbox"],
        configure=answered,
    )
    return compose.compose(work.Order("c1", "arm-01", 1, intake), tmp_path / "work", settings)


@pytest.mark.parametrize("setting", [{}, {"skill_test_time_s": 60}], ids=["no time", "a time"])
def test_every_skill_that_waits_for_its_test_has_one_or_a_gap_that_names_it(tmp_path, monkeypatch, setting):
    made, extra = built(tmp_path, monkeypatch, **setting)
    pending = {card["skill"] for card in made.package["skills"] if card["state"] == "granted_pending_test"}
    assert pending == {"move_arm", "arm_step"}
    tested = {test["test_id"] for test in made.plan["tests"] if test["kind"] == "skill"}
    named = {
        skill for gap in made.package["gaps"] if gap["id"].startswith("compose.test") for skill in gap.get("skills", [])
    }
    assert pending <= tested | named
    assert extra["gap-report.json"]["gaps"] == made.package["gaps"]
    said = [sentence for sentence, _ in extra["not-tested.json"]]
    assert said and all(any(gap["text"] == sentence for gap in made.package["gaps"]) for sentence in said)
    assert made.bundle["package_hash"] == made.package["package_hash"]
    json.dumps(extra["not-tested.json"])


@pytest.mark.parametrize("wrong", ["60", 0, -5, True, float("inf")])
def test_a_time_that_is_no_number_of_seconds_stops_the_run(tmp_path, monkeypatch, wrong):
    with pytest.raises(work.NotRead, match="skill_test_time_s"):
        built(tmp_path, monkeypatch, skill_test_time_s=wrong)
