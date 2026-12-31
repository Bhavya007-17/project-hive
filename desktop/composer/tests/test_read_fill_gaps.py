"""The unclear spots of the made-up tiny robot, asked of the pretend campus."""

import json
import re
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_common.models import ModelClient
from hive_composer import shapes
from hive_composer.read import fill_gaps, pipeline
from hive_models.pretend_campus import DEEPSEEK, GLM, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

TINY = Path(__file__).parent / "shapes/tiny_robot"
PUBLIC = "https://example.org/made-up/r"
MODELS = fill_gaps.models_for(DEEPSEEK, GLM)
ODOM = {"file": "tiny_base/src/tiny_base_node.cpp", "lines": [13, 13],
        "quote": "create_publisher<nav_msgs::msg::Odometry>(odom_topic_, 10);"}


@pytest.fixture
def read(tmp_path, monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])

    def fetch(repo, commit, folder):
        for file in TINY.rglob("*"):
            if file.is_file():
                (folder / file.relative_to(TINY)).parent.mkdir(parents=True, exist_ok=True)
                (folder / file.relative_to(TINY)).write_bytes(file.read_bytes())

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester", "inputs": [
        {"kind": "code", "repo": PUBLIC, "commit": "1" * 40, "path": "."}]}
    return pipeline.read(message, tmp_path / "read", Path("betterleaks"), "Tiny Base", fetcher=fetch)


def answers(value, checked=None, calls=None):
    """The reader finds the odometry topic, the checker agrees or says `checked`. Every other spot stays open."""

    def answer(body):
        if calls is not None:
            calls.append(body["model"])
        if body["model"] == GLM:
            return Reply(json.dumps({"why": "made up", "found": True, "value": value if checked is None else checked}))
        text = body["messages"][-1]["content"]
        asked = re.findall(r"^([a-z0-9_.]+): ", text.rpartition("QUESTIONS:\n")[2], re.MULTILINE)
        said = {name: {"found": name == "odom_topic.topic", "sources": [ODOM] if name == "odom_topic.topic" else [],
                       "value": value if name == "odom_topic.topic" else None} for name in asked}
        return Reply(json.dumps({"answers": said, "orders_in_the_code": []}))
    return answer


async def run(read, tmp_path, answer, public=(PUBLIC,)):
    with PretendCampus(answer) as service:
        client = ModelClient(CALLER, FixedSlots(*(slot(job, model, service.endpoint) for job, model in MODELS.items())),
                             service.keys())
        try:
            return await fill_gaps.fill(read.facts, read.cleaned.folders, list(public), client, MODELS, tmp_path / "m",
                                        say=lambda _: None, wait_s=0.0)
        finally:
            await client.aclose()


async def test_what_both_models_confirm_with_a_quote_becomes_a_fact(read, tmp_path):
    filled = await run(read, tmp_path, answers("odom"))
    fact, = [one for one in filled.facts["facts"] if one["id"] == "odom_topic.topic"]
    assert (fact["value"], fact["message_type"], fact["direction"]) == ("odom", "nav_msgs/msg/Odometry", "publishes")
    assert fact["sources"][0]["input"] == "code1" and fact["sources"][0]["kind"] == "code_line"
    assert "odom_topic.topic" not in {one["id"] for one in filled.facts["unclear"]}
    assert shapes.check("facts", filled.facts)


async def test_two_models_that_differ_leave_the_spot_open_for_a_person(read, tmp_path):
    filled = await run(read, tmp_path, answers("odom", checked="odometry"))
    assert "odom_topic.topic" in {one["id"] for one in filled.facts["unclear"]}
    assert [one["id"] for one in filled.disagreed] == ["odom_topic.topic"] * len(filled.disagreed) and filled.disagreed


async def test_private_code_reaches_no_model(read, tmp_path):
    calls = []
    filled = await run(read, tmp_path, answers("odom", calls=calls), public=())
    assert calls == [] and filled.facts == read.facts


def test_a_settled_entry_holds_nobody_and_a_false_condition_stays():
    entry = {"id": "a.topic", "hangs_on": ["x.parameter", "y.parameter"]}
    assert fill_gaps._free(entry, {"x.parameter": 1}) == {"id": "a.topic", "hangs_on": ["y.parameter"]}
    assert fill_gaps._free(entry, {"x.parameter": 1, "y.parameter": 1}) == {"id": "a.topic"}


async def test_every_asked_spot_is_settled_disagreed_or_marked_not_found(read, tmp_path):
    asked = {one["id"] for one in read.facts["unclear"]}
    filled = await run(read, tmp_path, answers("odom"))
    assert asked == {"odom_topic.topic"} | set(filled.not_found)


async def test_what_a_parser_could_not_even_name_is_not_asked(read, tmp_path):
    other = read.facts["unclear"][0] | {"id": "made_up.parameter", "why": "other", "question": "What is `NOT_A_PARAM`?"}
    read.facts["unclear"].append(other)
    filled = await run(read, tmp_path, answers("odom"))
    assert "made_up.parameter" in {one["id"] for one in filled.facts["unclear"]}
    assert "made_up.parameter" not in filled.not_found
