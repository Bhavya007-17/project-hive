"""No number gets into the text about a robot's body unless a checked fact has it."""

import asyncio
import json

import pytest
from hive_common.models import ModelClient

from hive_models.body_prompt import WRITER, draft, names, without_a_fact
from hive_models.code_readers import Asker
from hive_models.pretend_campus import DEEPSEEK, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

FACTS = [{"id": "odom.stream_rate", "value": 50, "unit": "Hz"}, {"id": "port.parameter", "value": "can0"},
         {"id": "base.acceleration_limit", "value": 0.5, "unit": "m/s^2"}, {"id": "arm.joint", "value": 4}]


@pytest.mark.parametrize(("text", "wrong"), [
    ("You publish at 50 Hz over can0. Speed up with 0.50 m/s^2 at most.", []),
    ("You have four joints. No one else has them.", []),
    ("**50 Hz**, a 50-Hz stream, a 4-joint arm. At most 0.5m/s².", []),
    ("You publish at 20 Hz over can1.", ["20 Hz", "can1"]),
    ("You have two arms, and -50 is wrong.", ["two", "-50"]),
    ("About 50Hz, 1/2 of it.", ["1/2"]),
    ("You speed up with 50 m/s^2 and publish at 0.5 Hz.", ["50 m/s^2", "0.5 Hz"]),
    ("At most 0.5 km/h, or 0.5 m/s.", ["0.5 km/h", "0.5 m/s"]),
    ("At most 0,5 m/s^2.", ["0", "5 m/s^2"]),
    ("You publish at 50, or 50 times a second.", ["50 without its unit", "50 without its unit"]),
    ("You carry 4 kg, four kilograms or one kg.", ["4 kg", "four kilograms", "one kg"]),
    ("You have fifteen joints and twenty-four wheels, half a meter apart.", ["fifteen", "twenty", "half"]),
])
def test_numbers_without_a_fact_are_named(text, wrong):
    assert without_a_fact(text, FACTS) == wrong


def test_a_text_has_a_fact_only_with_its_unit_and_its_whole_name():
    stream, port, _, joint = FACTS
    assert names("You publish at 50 Hz over can0.", stream) and names("over can0.", port) and names("four joints", joint)
    assert not names("You weigh 50 kg.", stream) and not names("over can01", port) and not names("4 m", joint)


def run(tmp_path, *answers, facts=FACTS):
    left = iter(answers)

    async def work(campus):
        client = ModelClient(CALLER, FixedSlots(slot(WRITER, DEEPSEEK, campus.endpoint)), campus.keys())
        try:
            return await draft(Asker(client, {WRITER: DEEPSEEK}, tmp_path, 0.0), facts)
        finally:
            await client.aclose()

    with PretendCampus(lambda body: next(left)) as campus:
        return asyncio.run(work(campus)), [body["messages"][-1]["content"] for _, body in campus.calls]


def test_a_refused_draft_is_written_again_with_the_reason(tmp_path):
    good = "You publish at 50 Hz."
    result, asked = run(tmp_path, Reply(json.dumps({"text": "You weigh 12 kg."})), Reply("no JSON"),
                        Reply(json.dumps({"text": good})))
    assert result == {"text": good, "why": "It waits for the approval of a person."}
    assert "base.acceleration_limit = 0.5 m/s^2" in asked[0] and "refused" not in asked[0]
    assert "No fact has 12 kg." in asked[1] and "not one JSON object" in asked[2]


def test_after_three_refused_drafts_there_is_none(tmp_path):
    result, asked = run(tmp_path, *(Reply(json.dumps({"text": f"You weigh {number} kg."})) for number in (11, 12, 13)))
    assert result["text"] is None and "No fact has 13 kg." in result["why"] and len(asked) == 3


def test_the_same_refused_draft_is_really_asked_for_three_times(tmp_path):
    result, asked = run(tmp_path, *[Reply(json.dumps({"text": "You weigh 12 kg."}))] * 3)
    assert len(asked) == len(set(asked)) == 3
    assert result == {"text": None, "why": "3 drafts were refused. The last one: No fact has 12 kg."}


def test_without_facts_no_model_is_asked(tmp_path):
    result, asked = run(tmp_path, facts=[])
    assert result["text"] is None and asked == []
