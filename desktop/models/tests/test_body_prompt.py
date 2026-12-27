"""No number gets into the text about a robot's body unless a checked fact has it."""

import asyncio
import json

import pytest
from hive_common.models import ModelClient

from hive_models.body_prompt import WRITER, draft, without_a_fact
from hive_models.code_readers import Asker
from hive_models.pretend_campus import DEEPSEEK, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

FACTS = [{"id": "odom.stream_rate", "value": 50, "unit": "Hz"}, {"id": "port.parameter", "value": "can0"},
         {"id": "base.acceleration_limit", "value": 0.5, "unit": "m/s^2"}, {"id": "arm.joint", "value": 4}]


@pytest.mark.parametrize(("text", "wrong"), [
    ("You publish at 50 Hz over can0. Speed up with 0.50 m/s^2 at most.", []),
    ("You have four joints. No one else has them.", []),
    ("You publish at 20 Hz over can1.", ["20", "can1"]),
    ("You have two arms, and -50 is wrong.", ["two", "-50"]),
    ("About 50Hz, 1/2 of it.", ["50Hz", "1/2"]),
])
def test_numbers_without_a_fact_are_named(text, wrong):
    assert without_a_fact(text, FACTS) == wrong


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
    assert "No fact has 12." in asked[1] and "not one JSON object" in asked[2]


def test_after_three_refused_drafts_there_is_none(tmp_path):
    result, asked = run(tmp_path, *(Reply(json.dumps({"text": f"You weigh {number} kg."})) for number in (11, 12, 13)))
    assert result["text"] is None and "No fact has 13." in result["why"] and len(asked) == 3


def test_without_facts_no_model_is_asked(tmp_path):
    result, asked = run(tmp_path, facts=[])
    assert result["text"] is None and asked == []
