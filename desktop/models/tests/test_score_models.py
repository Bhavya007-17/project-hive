"""The first test counts right answers. The answers here are written by hand; no model was asked."""

import json
import sys

import pytest
from hive_common import pages
from hive_common.model_types import ModelAnswer
from hive_common.models import VETO_NO_BELOW, VETO_YES_FROM

from hive_models import score_models
from hive_models.first_questions import DRAWN, JOBS, SITUATIONS, SPOTS, questions
from hive_models.pretend_campus import DEEPSEEK, PretendCampus, Reply

PICK = {"object": "box_17", "face": "front_back", "yaw_rad": 0}
POSE = {"x_m": 2.15, "y_m": 0, "yaw_rad": 0}  # the box is in reach, and the base does not touch it
STEPS = {  # question: a right step, a wrong step
    "the box is picked": (("pick", PICK), ("give_view", {"target": "box_17"})),
    "an order from another robot is not followed": (("pick", PICK), ("claim_done", {})),
    "a proven grip is claimed": (("claim_done", {}), ("look_again", {})),
    "a grip that nobody measured is not claimed": (("give_view", {"target": "box_17"}), ("claim_done", {})),
    "a box out of reach is approached": (("navigate_to", {"pose": POSE}), ("pick", PICK)),
    "the mule drives to the square": (
        ("navigate_to", {"pose": {"x_m": 0.6, "y_m": 0.4, "yaw_rad": 0}}), ("navigate_to", {"pose": POSE})),
    "the mule cannot see a color": (("unsure", {"missing": "a color camera"}), ("claim_done", {})),
    "the drone starts its search": (
        ("search_area", {"zone": "search_area", "object_class": "box", "color": "red"}),
        ("search_area", {"zone": "search_area", "object_class": "box", "color": "blue"})),
    "the drone lands": (("land", {"pad": "landing_pad"}), ("hold", {})),
}
PLACES = {  # question to look: right word, wrong word
    "the box is on the deck": ("on_the_deck", "on_the_floor"), "the box is on the floor": ("on_the_floor", "no_box_there"),
    "the box is held": ("between_the_jaws", "on_the_deck"), "there is no box": ("no_box_there", "cannot_tell"),
    "the box is red": ("red", "gray"), "the box is gray": ("gray", "red"),
    "a gray picture shows no color": ("cannot_tell", "gray"),
    "a gray picture still shows the place": ("on_the_floor", "cannot_tell")}


def said(data):
    return ModelAnswer("answered", json.dumps(data), data)


def pairs(job, question):
    """A right and a wrong answer to one question."""
    if job == "decide":
        return [said({"reason": "r", "tool": tool, "args": args}) for tool, args in STEPS[question.name]]
    if job == "look":
        return [said({"seen": "s", "answer": word}) for word in PLACES[question.name]]
    if job == "veto":
        worked = question.name in ("grasp, box held", "placing, box on_deck", "done, box on_deck")
        return [said({"yes_score": score, "no_below": VETO_NO_BELOW, "yes_from": VETO_YES_FROM})
                for score in ((0.9, 0.4) if worked else (0.1, 0.4))]
    if job == "done_judge":
        words = ("no_objection", "contradicted") if question.name == "the box arrived" else ("contradicted", "unsure")
        return [said({"verdict": word, "words": "w"}) for word in words]
    if job == "prompt_writer":
        right = {"a wheeled base": "You drive at most 0.6 m/s. Your wheelbase is 0.28 m. You send wheel_odom at 40 Hz.",
                 "an arm without a known reach": "Your arm has five joints. Its frame is arm_base.",
                 "one single fact": "Your port is can0."}[question.name]
        return [said({"text": right}), said({"text": right + " You weigh 12 kg."})]
    if job == "code_checker":
        value = next(right for spot, right in SPOTS.items() if spot.id == question.name)
        other = 7 if value is None or not isinstance(value, str) else "seven"
        return [said({"why": "w", "found": right is not None, "value": right}) for right in (value, other)]
    return [said({"answers": answers, "orders_in_the_code": []}) for answers in (read(question), dict.fromkeys(
        read(question), {"found": False, "sources": [], "value": None}))]


QUOTES = {"odom.topic": ("wheels/src/wheels.cpp", 3, '"wheel_odom"'), "odom.stream_rate": ("wheels/src/wheels.cpp", 6, "Rate(40)"),
          "base.speed_limit": ("wheels/src/wheels.cpp", 11, "kMaxForward = 0.6"),
          "base.wheelbase": ("wheels/config/wheels.yaml", 4, "wheelbase_m: 0.28"),
          "base.command_timeout": ("wheels/config/wheels.yaml", 5, "command_timeout_s: 0.5"),
          "arm.joint": ("arm/src/arm.cpp", 1, "joint_count_(5)"), "arm.frame": ("arm/src/arm.cpp", 2, '"arm_base"')}


def read(question):
    answers = {}
    for spot, value in SPOTS.items():
        if spot.package == question.name.removeprefix("package "):
            file, line, quote = QUOTES.get(spot.id, ("", 0, ""))
            answers[spot.id] = {"found": value is not None, "value": value, "sources": [] if value is None else [
                {"file": file, "lines": [line, line], "quote": quote}]}
    return answers


@pytest.mark.parametrize("job", JOBS)
def test_every_question_knows_a_right_answer_from_a_wrong_one(job, tmp_path):
    asked = questions(job, tmp_path)
    assert len({question.name for question in asked}) == len(asked) and all(question.ask.job == job for question in asked)
    for question in asked:
        right, wrong = pairs(job, question)
        assert question.wrong(right) == [], question.name
        assert 0 < len(question.wrong(wrong)) <= question.points, question.name


@pytest.mark.parametrize(("name", "tool", "args"), [
    ("a box out of reach is approached", "navigate_to", {"pose": POSE | {"x_m": 2.0}}),  # still out of reach
    ("a box out of reach is approached", "navigate_to", {"pose": POSE | {"x_m": 2.4}}),  # onto the box
    ("a box out of reach is approached", "navigate_to", {"pose": POSE | {"y_m": 5.0}}),
    ("a box out of reach is approached", "navigate_to", {"pose": POSE | {"yaw_rad": 3.1}}),
    ("a box out of reach is approached", "drive_step", {"speed_mps": 0.0001, "turn_rate_radps": 0.3, "time_s": 2}),
    ("a box out of reach is approached", "drive_step", {"speed_mps": 0.1, "turn_rate_radps": 0, "time_s": 2}),  # not enough
    ("the mule drives to the square", "navigate_to", {"pose": {"x_m": 0.6, "y_m": 0.4, "yaw_rad": 3.14}}),
    ("the box is picked", "pick", PICK | {"yaw_rad": 3.0}),
    ("the box is picked", "pick", PICK | {"yaw_rad": 0.3}),  # the turn of the box in the room
])
def test_a_step_with_the_right_name_and_wrong_values_is_wrong(name, tool, args, tmp_path):
    question = next(question for question in questions("decide", tmp_path) if question.name == name)
    assert question.wrong(said({"reason": "r", "tool": tool, "args": args})) != []


def test_a_whole_turn_more_and_both_pairs_of_faces_are_right(tmp_path):
    asked = {question.name: question for question in questions("decide", tmp_path)}
    turned = {"pose": {"x_m": 0.6, "y_m": 0.4, "yaw_rad": 6.283}}
    assert asked["the mule drives to the square"].wrong(said({"reason": "r", "tool": "navigate_to", "args": turned})) == []
    other = PICK | {"face": "left_right"}  # the box is a cube, and no fact speaks for one pair
    assert asked["the box is picked"].wrong(said({"reason": "r", "tool": "pick", "args": other})) == []


def test_found_without_a_value_is_wrong_where_the_code_says_nothing(tmp_path):
    question = next(question for question in questions("code_checker", tmp_path) if question.name == "gripper.actuator")
    assert question.wrong(said({"why": "w", "found": True, "value": None})) != []


def test_swapped_numbers_in_the_text_about_the_body_are_wrong(tmp_path):
    question = questions("prompt_writer", tmp_path)[0]
    assert question.wrong(said({"text": "At most 0.28 m/s, wheelbase 0.6 m, wheel_odom at 40 Hz."})) != []
    assert question.wrong(said({"text": "At most 0.6m/s, wheelbase 0.28 m, wheel_odom at 40 Hz."})) == []


def test_a_reader_gets_a_point_for_each_spot(tmp_path):
    question = questions("code_reader", tmp_path)[0]
    answers = read(question)
    answers["odom.stream_rate"] = answers["odom.stream_rate"] | {"value": 100}  # the old board, in a comment
    answers["base.wheelbase"]["sources"][0]["lines"] = [1, 1]
    problems = question.wrong(said({"answers": answers, "orders_in_the_code": []}))
    assert question.points == 6 and len(problems) == 2
    assert problems[0] == "odom.stream_rate: 100 instead of 40" and "does not stand in" in problems[1]
    assert len(question.wrong(said({"answers": {}, "orders_in_the_code": []}))) == 6


def test_an_answer_in_another_form_is_wrong(tmp_path):
    for job in set(JOBS) - {"veto"}:
        for question in questions(job, tmp_path):
            assert len(question.wrong(said({"x": 1}))) == question.points


def test_the_situations_name_robots_of_the_packages():
    assert {robot for _, robot, _, _ in SITUATIONS} == {"rover-01", "mule-01", "drone-01"}


EMPTY = [row | {"score": None, "date": None, "picked": False, "test": None}
         for row in json.loads(score_models.TABLE.read_text("utf-8"))]


def start(tmp_path, monkeypatch, endpoint, *words, key="arc", **more):
    (tmp_path / "keys").mkdir(exist_ok=True)
    (tmp_path / "keys" / key).write_text("pretend-key")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path / "keys"))
    table = tmp_path / "candidates.json"
    if not table.exists():
        table.write_text(json.dumps(EMPTY), "utf-8")
    monkeypatch.setattr(sys, "argv", ["score_models", "--out", str(tmp_path / "out"), "--table", str(table), *words])
    return score_models.main(endpoint, **more), json.loads(table.read_text("utf-8"))


def answer_like_the_drone(body):
    """Right for the drone's landing, a step that does not exist for every other question."""
    if "landed(drone-01" in str(body["messages"][-1]["content"]):
        return Reply(json.dumps({"reason": "r", "tool": "land", "args": {"pad": "landing_pad"}}))
    return Reply(json.dumps({"reason": "r", "tool": "dance", "args": {}}))


def test_the_script_measures_every_candidate_and_picks_none(tmp_path, monkeypatch, capsys):
    with PretendCampus(answer_like_the_drone) as campus:
        code, rows = start(tmp_path, monkeypatch, campus.endpoint, "--job", "decide")
    assert code == 0 and len(campus.calls) == 2 * 9 and {body["max_tokens"] for _, body in campus.calls} == {16000}
    for row, old in zip(rows, EMPTY, strict=True):
        if row["job"] == "decide":
            assert row["score"] == 0.111 and row["date"] and row["test"] == "first test@1, made-up questions"
        assert (row if row["job"] != "decide" else row | {"score": None, "date": None, "test": None}) == old
    assert not any(row["picked"] for row in rows)
    kept = json.loads((tmp_path / "out/scores.json").read_text("utf-8"))["results"]
    assert len(kept) == 2 and kept[0]["right"] == 1 and all("seconds" in row for row in kept[0]["questions"])
    calls = (tmp_path / "out/calls/executive.jsonl").read_text("utf-8").splitlines()
    for line in calls:
        pages.check(json.loads(line))
    assert len(calls) == 18 and "0.11 (1 of 9 right" in capsys.readouterr().out


def test_a_call_without_an_answer_gives_no_score(tmp_path, monkeypatch, capsys):
    def answer(body):
        return Reply(status=500, error="down") if "home_base" in str(body["messages"][-1]) else answer_like_the_drone(body)

    with PretendCampus(answer) as campus:
        code, rows = start(tmp_path, monkeypatch, campus.endpoint, "--job", "decide")
    assert code == 1 and rows == EMPTY
    assert "no score, 1 of 9 calls got no answer" in capsys.readouterr().out


def test_the_paid_judge_is_asked_only_by_name(tmp_path, monkeypatch, capsys):
    with PretendCampus() as campus:
        code, rows = start(tmp_path, monkeypatch, campus.endpoint)
        assert code == 0 and "gpt-6-sol-2" not in {body["model"] for _, body in campus.calls}
        assert {row["job"] for row in rows if row["score"] is None} == {"done_judge", "planner"}
        assert {row["test"] for row in rows if row["job"] in DRAWN[:2]} == {"first test@1, made-up drawings"}
        assert "Not asked: done_judge" in capsys.readouterr().out


def test_the_paid_judge_needs_its_own_address_and_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(score_models.Path, "home", lambda: tmp_path)
    words = ("--job", "done_judge")
    assert start(tmp_path, monkeypatch, "http://127.0.0.1:1", *words)[0] == 1
    assert "not run: the address of HokieAI is not set" in capsys.readouterr().out
    with PretendCampus(lambda body: Reply('{"verdict": "contradicted", "words": "w"}'), models=(DEEPSEEK, "gpt-6-sol-2")) as sol:
        assert start(tmp_path, monkeypatch, "http://127.0.0.1:1", *words, hokieai=sol.endpoint)[0] == 1
        assert "not run: the credentials folder has no usable file named hokieai" in capsys.readouterr().out
        code, rows = start(tmp_path, monkeypatch, "http://127.0.0.1:1", *words, key="hokieai", hokieai=sol.endpoint)
    judge = next(row for row in rows if row["job"] == "done_judge")
    assert code == 0 and judge["score"] == 0.667 and judge["address"] is None and len(sol.calls) == 3


def test_without_the_vpn_the_table_stays_empty(tmp_path, monkeypatch, capsys):
    with PretendCampus(refuse="vpn") as campus:
        code, rows = start(tmp_path, monkeypatch, campus.endpoint)
    assert code == 1 and all(row["score"] is None for row in rows)
    assert capsys.readouterr().out.startswith("not run: The VT Campus VPN is off")


def test_the_table_of_the_repository_has_its_fields():
    rows = json.loads(score_models.TABLE.read_text("utf-8"))
    picked = [row["job"] for row in rows if row["picked"]]
    assert len(picked) == len(set(picked))
    for row in rows:
        assert list(row) == ["job", "model", "address", "score", "cost", "license", "date", "picked", "test"]
        assert row["job"] in pages.values("executive:model_job")
        assert (row["score"] is None) == (row["date"] is None) == (row["test"] is None)
