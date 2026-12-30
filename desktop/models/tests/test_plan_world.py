"""The script that lets a planner model play whole missions. The answers here are written by hand; no model was asked."""

import json
import sys

import pytest
from hive_exec.testing.pretend_plans import HOME, MULE_FIRST, draft

from hive_models import plan_world
from hive_models.pretend_campus import PretendCampus, Reply


def start(tmp_path, monkeypatch, answers, *words, refuse=None):
    """Runs the script against the pretend campus service, which gives these answers one after the other."""
    (tmp_path / "keys").mkdir(exist_ok=True)
    (tmp_path / "keys/arc").write_text("pretend-key")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path / "keys"))
    monkeypatch.setattr(sys, "argv", ["plan_world", "--out", str(tmp_path / "out"), *words])
    left = iter(answers)
    with PretendCampus(lambda body: Reply(json.dumps(next(left))), refuse=refuse) as campus:
        code = plan_world.main(campus.endpoint)
    kept = tmp_path / "out/plan_world.json"
    return code, json.loads(kept.read_text("utf-8"))["results"] if kept.exists() else [], [body for _, body in campus.calls]


def test_a_good_plan_brings_the_box_home_and_everything_is_written_down(tmp_path, monkeypatch, capsys):
    code, [result], calls = start(tmp_path, monkeypatch, [draft(*MULE_FIRST)], "--goal", "nothing-known")
    assert code == 0 and len(calls) == 1
    assert result["home"] and result["ending_reason"] == "done" and result["safety"] == result["bugs"] == []
    assert [task["words"] for task in result["sent"]][:2] == ["Drive a lap and map the floor.", "Search for the red box."]
    assert result["calls"][0]["answer"] == draft(*MULE_FIRST) and result["calls"][0]["seconds"] is not None
    said = capsys.readouterr().out
    assert "red box at home: yes" in said and "the script, no person looked" in said and "[world] rover-01 holds box_6." in said
    assert len((tmp_path / "out/calls/executive.jsonl").read_text("utf-8").splitlines()) == 1


def test_two_empty_grips_are_seen_in_the_output(tmp_path, monkeypatch, capsys):
    code, [result], _ = start(tmp_path, monkeypatch, [draft(*MULE_FIRST)], "--goal", "grip-fails-twice")
    assert code == 0 and result["home"]
    assert sum("closed empty" in line for line in result["log"]) == 2


def test_the_limit_of_calls_holds(tmp_path, monkeypatch, capsys):
    bad = draft("pick")
    code, [result], calls = start(tmp_path, monkeypatch, [bad] * 9, "--goal", "nothing-known", "--calls", "1")
    assert code == 1 and len(calls) == 1
    assert result["limit_reached"] and not result["home"] and result["sent"] == []
    assert "red box at home: NO" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="The plan check refuses every plan in which the rover grips before the mule has docked, also that of the script.")
def test_the_model_gets_its_first_question_when_the_box_is_in_the_jaws(tmp_path, monkeypatch, capsys):
    code, [result], calls = start(tmp_path, monkeypatch, [draft("dock", "place", "carry", *HOME, first=31)], "--goal", "box-in-the-jaws")
    assert result["started"]
    assert len(calls) == 1 and "It is in the gripper." in str(calls[0]["messages"][-1])
    assert code == 0 and result["home"]


def test_only_one_goal_leaves_out_that_a_held_box_falls():
    told = {goal.name: sum("falls" in line for line in plan_world.packages(goal)["rover-01"]["cannot"]) for goal in plan_world.GOALS}
    assert told == {"nothing-known": 1, "fall-not-said": 0, "box-in-the-jaws": 1, "grip-fails-twice": 1}


def test_without_the_vpn_nothing_runs(tmp_path, monkeypatch, capsys):
    code, results, _ = start(tmp_path, monkeypatch, [], refuse="vpn")
    assert code == 1 and results == []
    assert capsys.readouterr().out.startswith("not run: The VT Campus VPN is off")


def test_two_refused_plans_end_the_goal_and_both_calls_are_kept(tmp_path, monkeypatch, capsys):
    code, [result], calls = start(tmp_path, monkeypatch, [draft("pick")] * 2, "--goal", "fall-not-said")
    assert code == 1 and len(calls) == len(result["calls"]) == 2
    assert result["ending_reason"] == "no_valid_plan" and result["sent"] == []
