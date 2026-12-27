"""The question about a picture and its form."""

from hive_models.look import CANNOT_TELL, question
from hive_models.made_up import rover_at_the_box


def test_the_choices_always_have_a_way_out():
    [wrist, _] = rover_at_the_box().pictures
    ask = question("Which box is between the jaws?", ("box_17", "none"), (wrist,), "rover-01")
    assert ask.schema["properties"]["answer"]["enum"] == ["box_17", "none", CANNOT_TELL]
    assert "CHOICES: box_17, none, cannot_tell" in ask.messages[-1]["content"][0]["text"]
    assert (ask.job, ask.robot_id, ask.pictures, ask.max_output) == ("look", "rover-01", ("o721",), 16000)
