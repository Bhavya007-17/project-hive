"""The question about a picture, its form, and which answers count."""

import json

import pytest
from hive_common.model_types import ModelAnswer
from hive_common.model_wire import read_json

from hive_models.look import CANNOT_TELL, NoLook, question, read_look
from hive_models.made_up import rover_at_the_box


def test_the_choices_always_have_a_way_out():
    [wrist, _] = rover_at_the_box().pictures
    ask = question("Which box is between the jaws?", ("box_17", "none"), (wrist,), "rover-01")
    assert ask.schema["properties"]["answer"]["enum"] == ["box_17", "none", CANNOT_TELL]
    assert "CHOICES: box_17, none, cannot_tell" in ask.messages[-1]["content"][0]["text"]
    assert (ask.job, ask.robot_id, ask.pictures, ask.max_output) == ("look", "rover-01", ("o721",), 16000)


def look(text, result="answered", reason=""):
    ask = question("Which color?", ("red", "blue"), rover_at_the_box().pictures[:1])
    return read_look(ModelAnswer(result, text, read_json(text), reason), ask)


def test_a_look_is_one_of_the_choices():
    assert look('{"seen": "A red box.", "answer": "red"}') == {"seen": "A red box.", "answer": "red"}
    assert look(json.dumps({"seen": "It is gray.", "answer": CANNOT_TELL}))["answer"] == CANNOT_TELL


@pytest.mark.parametrize(("text", "why"), [
    ('{"seen": "s", "answer": "purple"}', "'purple' is not one of"),
    ('{"answer": "red"}', "'seen' is a required property"),
    ('{"seen": "s", "answer": "red", "sure": true}', "'sure' was unexpected"),
    ('{"seen": "s", "answer": "blue", "answer": "red"}', "exactly one JSON object"),
])
def test_any_other_answer_is_refused(text, why):
    with pytest.raises(NoLook, match=why):
        look(text)


def test_without_an_answer_the_reason_is_told():
    with pytest.raises(NoLook, match="No complete answer"):
        look("", "quiet", "No complete answer in 60 s.")
