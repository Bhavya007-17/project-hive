"""Which answers become a step, what is cut to a limit, and what is sent to the service."""

import asyncio
import json
import math

import pytest
from hive_common import pages
from hive_common.model_types import ModelAnswer
from hive_common.model_wire import read_json
from hive_common.models import ModelClient

from hive_models.decide import NoStep, Situation, allowed, answer_form, decide, fixed_part, question, read_step
from hive_models.made_up import package, rover_at_the_box
from hive_models.pretend_campus import DEEPSEEK, PretendCampus, Reply
from hive_models.slots import FixedSlots, slot

ROVER, DRONE = package(), package("drone-01")
AT_THE_BOX = rover_at_the_box()
PICK = {"object": "box_17", "face": "front_back", "yaw_rad": 0}


def said(tool, args, reason="Because.", **more):
    return json.dumps({"reason": reason, "tool": tool, "args": args} | more)


def read(text, robot=ROVER, names=AT_THE_BOX.names):
    return read_step(ModelAnswer("answered", text, read_json(text)), robot, names)


def refused(text, words, robot=ROVER, names=AT_THE_BOX.names):
    with pytest.raises(NoStep) as wrong:
        read(text, robot, names)
    assert words in str(wrong.value)


def test_the_shared_example_is_an_allowed_step():
    call = json.loads((pages.FOLDER / "executive/examples/model_call--rover-picks.json").read_text("utf-8"))
    answer = json.loads(call["answer"])
    step = read(said(answer["tool"], answer["args"], call["reason"]))
    assert (step.tool, step.args, step.reason, step.caps) == ("pick", PICK, call["reason"], ())
    assert "gripper.width" in step.not_checked


def test_every_example_on_every_skill_card_is_allowed():
    count = 0
    for robot in (ROVER, package("mule-01"), DRONE):
        for card in robot["skills"]:
            for args in card.get("param_examples", []):
                step = read(said(card["skill"], args), robot, tuple(value for value in args.values() if isinstance(value, str)))
                assert step.args == args and step.caps == (), card["skill"]
                count += 1
    assert count > 10


@pytest.mark.parametrize(("text", "words"), [
    (said("fly_to", {}), "'fly_to' is not one of"),
    (said("pick", {"object": "box_17"}), "'face' is a required property"),
    (said("pick", PICK | {"force_n": 3}), "'force_n' was unexpected"),
    (said("pick", PICK | {"face": "top"}), "'top' is not one of"),
    (said("pick", PICK | {"yaw_rad": "0"}), "'0' is not of type 'number'"),
    (said("pick", PICK | {"object": "box_18"}), "'box_18' is not in the list of names"),
    (said("pick", PICK | {"object": "box_1"}), "'box_1' is not in the list of names"),
    (said("pick", PICK, next="place"), "'next' was unexpected"),
    (said("drive_step", {"speed_mps": True, "turn_rate_radps": 0, "time_s": 1}), "True is not of type 'number'"),
    (said("drive_step", {"speed_mps": 0.05, "turn_rate_radps": 0, "time_s": 0}), "time_s"),
    (said("unsure", {"missing": ""}), "missing"),
    ('{"tool": "hold", "args": {}}', "'reason' is a required property"),
])
def test_what_is_wrong_in_kind_is_refused(text, words):
    refused(text, words)


@pytest.mark.parametrize("name", ["", " ", "box", "the", "TASK", "gripper", "17", "BOX_17", "held_by"])
def test_a_word_of_the_facts_is_not_a_name(name):
    refused(said("pick", PICK | {"object": name}), f"{name!r} is not in the list of names")


def test_a_situation_without_names_allows_no_step_that_needs_one():
    refused(said("pick", PICK), "'box_17' is not in the list of names", names=())
    assert read(said("look_again", {}), names=()).tool == "look_again"
    refused(said("pick", PICK), "is not in the list of names", names=AT_THE_BOX.text)  # the text is no list


@pytest.mark.parametrize("text", [
    said("look_again", {}) + "\n" + said("pick", PICK),
    said("look_again", {}) + '\n{"reason": "And then", "tool": "pick", "args"',  # the second one is cut off
    said("look_again", {}) + "}",
    "[" + said("look_again", {}),
    "Steps: [" + said("look_again", {}) + "]",
    '{"reason": "r", "tool": "pick", "tool": "look_again", "args": {}}',
    '{"reason": "r", "tool": "drive_step", "args": {"speed_mps": 0.1, "speed_mps": -0.1, "turn_rate_radps": 0, "time_s": 1}}',
    "<think>" + said("look_again", {}),  # cut off while it still thought
    "<think>one</think><think>" + said("look_again", {}),
    "<think>one</think>" + said("pick", PICK) + "</think>" + said("look_again", {}),
    "<THINK>" + said("pick", PICK) + "</THINK>" + said("look_again", {}),
])
def test_an_answer_that_is_not_exactly_one_object_is_refused(text):
    refused(text, "The answer is not exactly one JSON object.")


def test_words_before_the_step_and_a_code_fence_do_no_harm():
    text = f"{{no}} {said('hold', {})}</think>\nMy step:\n```json\n{said('pick', PICK)}\n```\nThat is all."
    assert read(text).tool == read("<think>" + text).tool == "pick"


def test_a_skill_that_is_not_tested_is_not_offered():
    robot = ROVER | {"skills": [card | ({"state": "paused"} if card["skill"] == "pick" else {}) for card in ROVER["skills"]]}
    assert "pick" not in allowed(robot) and "- pick:" not in fixed_part(robot)
    refused(said("pick", PICK), "'pick' is not one of", robot)


def test_too_fast_is_cut_to_the_limit_and_said():
    step = read(said("drive_step", {"speed_mps": -0.5, "turn_rate_radps": 0.9, "time_s": 5}))
    assert step.args == {"speed_mps": -0.1, "turn_rate_radps": 0.3, "time_s": 2}
    assert step.caps[0] == "speed 0.5 was cut to the limit of 0.1 m/s (creep.speed)"
    assert "step_time" in step.caps[-1] and step.not_checked == ("base.clearance",)


def test_a_long_way_at_allowed_speed_is_cut_too():
    limits = [row | ({"max": 0.05} if row["id"] == "step.distance" else {}) for row in ROVER["limits"]]
    step = read(said("drive_step", {"speed_mps": 0.1, "turn_rate_radps": 0, "time_s": 2}), ROVER | {"limits": limits})
    assert step.args["time_s"] == 0.5 and "step_distance 0.2 was cut to the limit of 0.05 m" in step.caps[0]


def test_a_slanted_step_is_measured_along_its_way():
    step = read(said("fly_step", {"x_m": 0.5, "y_m": 0.5, "z_m": 0, "yaw_rad": -1}), DRONE)
    assert math.hypot(step.args["x_m"], step.args["y_m"]) == pytest.approx(0.5, abs=1e-5)
    assert step.args["yaw_rad"] == -0.524


def test_a_flight_under_the_lowest_height_is_refused():
    pose = {"x_m": 1, "y_m": 0, "z_m": 0.3, "yaw_rad": 0}
    refused(said("fly_to", {"pose": pose}), "altitude 0.3 is under the limit of 0.5 m", DRONE)


def test_a_take_off_under_the_lowest_height_is_refused():
    # No limit row measures the height of a take-off. Only the form of the skill card has it, checked last.
    refused(said("take_off", {"pad": "landing_pad", "height_m": 0.3}), "take_off: height_m: 0.3 is less than the minimum of 0.5",
            DRONE)
    assert read(said("take_off", {"pad": "landing_pad", "height_m": 0.5}), DRONE).args["height_m"] == 0.5


def test_the_fixed_part_is_the_same_for_every_question_and_the_facts_go_last():
    first = question(ROVER, AT_THE_BOX)
    second = question(ROVER, Situation("TASK: hold still.", step=5))
    assert first.messages[0] == second.messages[0] and len(first.messages) == 2
    assert "box_17: x" not in first.messages[0]["content"].lower() and "speed at most 0.1 m/s" in first.messages[0]["content"]
    parts = first.messages[-1]["content"]
    assert [part["type"] for part in parts] == ["text", "text", "image_url", "text", "image_url"]
    assert "GRAY" in parts[1]["text"]


def ask(reply, now=AT_THE_BOX, calls_file=None, **client):
    async def run(campus):
        asker = ModelClient("rover-01", FixedSlots(slot("decide", DEEPSEEK, campus.endpoint)), campus.keys(), **client)
        try:
            return await decide(asker, ROVER, now, calls_file)
        finally:
            await asker.aclose()

    with PretendCampus(lambda body: reply) as campus:
        return asyncio.run(run(campus)), campus


def test_one_question_gives_one_step_and_the_time_it_took(tmp_path):
    decided, campus = ask(Reply(said("pick", PICK)), calls_file=tmp_path / "rover-01.jsonl")
    assert decided.step.tool == "pick" and decided.reason == ""
    record = pages.check(decided.answer.record, "hive.model_call/v1")
    assert record["prompt_version"] == "agent rules@1, package 1" and record["ended_at"] >= record["sent_at"]
    assert record["saw"]["pictures"][0]["observation_id"] == "o721" and record["reason"] == "Because."
    [(path, body)] = campus.calls
    assert path.endswith("/chat/completions") and body["stream"] is True and body["max_tokens"] == 16000
    assert body["response_format"] == {"type": "json_object"}
    assert json.dumps(answer_form(ROVER)) in body["messages"][0]["content"]


def test_a_silent_model_gives_no_step_and_nobody_else_is_asked():
    slow = []
    decided, campus = ask(Reply(said("pick", PICK), delay_s=5), slow_s=0.1, quiet_s=0.4, on_slow=slow.append)
    assert decided.step is None and decided.answer.result == "quiet" and "No complete answer" in decided.reason
    assert len(campus.calls) == 1 and len(slow) == 1


def test_a_refused_step_keeps_the_answer_for_the_record():
    decided, _ = ask(Reply(said("pick", PICK | {"object": "box_99"})))
    assert decided.step is None and "'box_99'" in decided.reason and "box_99" in decided.answer.record["answer"]
