"""The unclear spots of the made-up tiny robot, asked of the pretend campus."""

import json
import re
from pathlib import Path

import pytest

import hive_models.clean_copy
from hive_common import pages
from hive_common.models import ModelClient
from hive_composer import shapes
from hive_composer.read import fill_gaps, pipeline
from hive_models.pretend_campus import DEEPSEEK, GLM, PretendCampus, Reply
from hive_models.slots import CALLER, FixedSlots, slot

TINY = Path(__file__).parent / "shapes/tiny_robot"
PUBLIC = "https://example.org/made-up/r"
MODELS = fill_gaps.models_for(DEEPSEEK, GLM)
ODOM = {"file": "tiny_base/src/tiny_base_node.cpp", "lines": [12, 12],
        "quote": '"/cmd_vel", 10'}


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
    filled = await run(read, tmp_path, answers("/cmd_vel"))
    fact, = [one for one in filled.facts["facts"] if one["id"] == "odom_topic.topic"]
    assert (fact["value"], fact["message_type"], fact["direction"]) == ("/cmd_vel", "nav_msgs/msg/Odometry", "publishes")
    assert fact["sources"][0]["input"] == "code1" and fact["sources"][0]["kind"] == "code_line"
    assert "odom_topic.topic" not in {one["id"] for one in filled.facts["unclear"]}
    assert shapes.check("facts", filled.facts)


async def test_two_models_that_differ_leave_the_spot_open_for_a_person(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="odometry"))
    assert "odom_topic.topic" in {one["id"] for one in filled.facts["unclear"]}
    assert [one["id"] for one in filled.disagreed] == ["odom_topic.topic"] * len(filled.disagreed) and filled.disagreed


async def test_the_gap_of_two_readings_names_both_values_and_where_they_were_asked(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="odometry"))
    gap, = [one for one in filled.facts["gaps"] if ".two_values" in one["id"]]
    assert all(word in gap["text"] for word in ("/cmd_vel", "odometry", "odom_topic.topic", "stays open"))
    assert (gap["about"], gap["blocks"]) == ("odom_topic.topic", "nothing") and gap["source"]["file"]
    assert shapes.check("facts", filled.facts)


def test_long_paths_do_not_cut_the_place_out_of_the_gap():
    path = "a_package_with_a_very_long_name/" * 5 + "src/node.cpp"
    said = {"id": "odom_topic_of_a_long_name.topic", "reader": {"value": "x" * 80, "sources": [
        {"file": path, "lines": [118, 118], "quote": f'"{"x" * 80}"'}]}, "checker": {"found": True, "value": "y" * 80}}
    gap = fill_gaps._two_values(said, {"source": {"kind": "code_line", "file": path, "lines": [120, 120]}})
    assert "line 120 of ..." in gap["text"] and "line 118 of the same file" in gap["text"]
    assert gap["text"].endswith("until a person or a source settles it.")


def said(question, answer, choice=""):
    return ({"question": question, "answer": answer, "by": "Tester", "at": 5.0} | ({"choice": choice} if choice else {}),)


async def test_two_values_become_a_question_with_both_answers(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="odometry"))
    question, = fill_gaps.questions(filled.to_choose, ())
    assert (question["kind"], question["about"]) == ("models_disagree", "odom_topic.topic")
    assert [one["says"] for one in question["choices"]] == ["/cmd_vel", "odometry (the second model names no line)"]
    assert question["choices"][0]["source"]["quote"] == ODOM["quote"]
    assert pages.check({"schema": "hive.review_bundle/v1", "run_id": "c1", "robot_id": "rover-01", "version": 1,
                        "package_hash": "sha256:" + "0" * 64, "graph_hash": "sha256:" + "0" * 64,
                        "plan_hash": "sha256:" + "0" * 64, "warnings": [], "bundle_hash": "sha256:" + "0" * 64,
                        "questions": [{"item_id": "q1"} | question]})
    assert fill_gaps.decided(filled.facts, filled.to_choose, ()) == filled.facts  # no answer: it stays a gap


@pytest.mark.parametrize(("choice", "value", "quoted"), [("reader", "/cmd_vel", True), ("checker", "odometry", False)])
async def test_the_choice_of_a_person_is_a_source_of_its_own(read, tmp_path, choice, value, quoted):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="odometry"))
    question, = fill_gaps.questions(filled.to_choose, ())
    given = said(question, "choose", choice)
    facts = fill_gaps.decided(filled.facts, filled.to_choose, given)
    fact, = [one for one in facts["facts"] if one["id"] == "odom_topic.topic"]
    assert fact["value"] == value and fact["sources"][0]["file"] and fact["sources"][-1] == {
        "kind": "person_choice", "stated_by": "Tester", "stated_at": 5.0}
    assert (ODOM["quote"] in [one.get("quote") for one in fact["sources"][1:]]) is quoted
    assert "odom_topic.topic" not in {one["id"] for one in facts["unclear"]}
    assert not [one for one in facts["gaps"] if ".two_values" in one["id"]]
    assert fill_gaps.questions(filled.to_choose, given) == []


async def test_a_rejected_choice_is_not_asked_again_and_stays_open(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="odometry"))
    question, = fill_gaps.questions(filled.to_choose, ())
    given = said(question, "reject")
    assert fill_gaps.questions(filled.to_choose, given) == []
    assert fill_gaps.decided(filled.facts, filled.to_choose, given) == filled.facts


async def test_an_answer_holds_only_for_the_two_values_that_it_was_given_for(read, tmp_path):
    filled = await run(read, tmp_path, answers("/cmd_vel", checked="odometry"))
    question, = fill_gaps.questions(filled.to_choose, ())
    given = said(question | {"asks": question["asks"].replace("odometry", "odom")}, "choose", "checker")
    assert fill_gaps.decided(filled.facts, filled.to_choose, given) == filled.facts
    assert fill_gaps.questions(filled.to_choose, given) == [question]


async def test_private_code_reaches_no_model(read, tmp_path):
    calls = []
    filled = await run(read, tmp_path, answers("/cmd_vel", calls=calls), public=())
    assert calls == [] and filled.facts == read.facts


def test_a_settled_entry_holds_nobody_and_a_false_condition_stays():
    entry = {"id": "a.topic", "hangs_on": ["x.parameter", "y.parameter"]}
    assert fill_gaps._free(entry, {"x.parameter": 1}) == {"id": "a.topic", "hangs_on": ["y.parameter"]}
    assert fill_gaps._free(entry, {"x.parameter": 1, "y.parameter": 1}) == {"id": "a.topic"}


async def test_every_asked_spot_is_settled_disagreed_or_marked_not_found(read, tmp_path):
    asked = {one["id"] for one in read.facts["unclear"]}
    filled = await run(read, tmp_path, answers("/cmd_vel"))
    assert asked == {"odom_topic.topic"} | set(filled.not_found)


async def test_what_a_parser_could_not_even_name_is_not_asked(read, tmp_path):
    other = read.facts["unclear"][0] | {"id": "made_up.parameter", "why": "other", "question": "What is `NOT_A_PARAM`?"}
    read.facts["unclear"].append(other)
    filled = await run(read, tmp_path, answers("/cmd_vel"))
    assert "made_up.parameter" in {one["id"] for one in filled.facts["unclear"]}
    assert "made_up.parameter" not in filled.not_found


async def test_a_known_value_that_also_stands_in_a_private_file_is_not_shown(read, tmp_path):
    """The code is public, the name that it uses comes from a parameter file that is not."""
    secret, asked = "/plant_seven/cmd_vel", []
    fact = next(one for one in read.facts["facts"] if one["kind"] == "topic" and "cmd_vel" in str(one["value"]))
    read.facts["inputs"].append({"id": "param_file1", "kind": "param_file", "path": "robot.yaml",
                                 "content_hash": "sha256:" + "5" * 64})
    fact["value"] = secret
    fact["sources"].append({"kind": "param_file", "input": "param_file1", "file": "robot.yaml", "lines": [3, 3],
                            "quote": f"command_topic: {secret}"})

    def answer(body):
        asked.append(body["messages"][-1]["content"])
        return answers("/cmd_vel")(body)

    await run(read, tmp_path, answer)
    assert asked and not [text for text in asked if secret in text]
