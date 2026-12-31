"""Robots that somebody else commands too. Written by the reviewer, not by the owner of the join record."""

import copy

import pytest

from . import test_outputs_join_record as made_up


def second_sender(name):
    """The code has a program of its own that sends the same command, such as a keyboard teleop."""
    def change(facts):
        command = next(one for one in facts["facts"] if one["kind"] == "topic" and one["direction"] == "subscribes")
        facts["facts"].append(copy.deepcopy(command) | {"id": "teleop.topic", "value": name, "direction": "publishes"})
    return change


@pytest.mark.parametrize("name", ["cmd_vel", "/cmd_vel"])
def test_a_sender_in_the_code_that_the_person_did_not_name_stops_commanding(name):
    record, _ = made_up.complete(facts_change=second_sender(name))
    assert record["may_command"] is False
    assert [one["declared"] for one in record["other_command_sources"]] == [False]


def test_a_sender_of_another_topic_is_no_second_commander():
    record, _ = made_up.complete(facts_change=second_sender("/light"))
    assert record["may_command"] is True and record["other_command_sources"] == []


@pytest.mark.parametrize("message_type, allowed", [("geometry_msgs/msg/Twist", False), ("std_msgs/msg/String", True)])
def test_a_sender_whose_topic_nobody_can_read_may_be_a_second_commander(message_type, allowed):
    """The name is built when the program runs. Its message type is the one of the command, so it may be the command."""
    def change(facts):
        command = next(one for one in facts["facts"] if one["kind"] == "topic" and one["direction"] == "subscribes")
        facts["unclear"].append({"id": "teleop.topic", "package": command["package"], "type": "text", "why": "variable",
                                 "files": [command["sources"][0]["file"]], "source": command["sources"][0],
                                 "question": "On which topic does it publish?", "direction": "publishes",
                                 "message_type": message_type})
    record, _ = made_up.complete(facts_change=change)
    assert record["may_command"] is allowed
