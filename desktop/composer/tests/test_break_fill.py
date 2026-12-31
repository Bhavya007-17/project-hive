"""Answers about unclear spots on which both models agree and which the quoted line does not carry."""

import pytest
from hive_composer.read.fill_gaps import _written

from . import test_read_fill_gaps as made
from .test_read_fill_gaps import read  # noqa: F401


@pytest.mark.parametrize("value", ["om_top", "odom", "dom", "1", "nav_msgs", "create_publisher"])
async def test_a_name_that_the_quoted_line_does_not_write_as_a_name_is_no_fact(read, tmp_path, value):  # noqa: F811
    """The line is `create_publisher<nav_msgs::msg::Odometry>(odom_topic_, 10);`: it says no topic name at all."""
    filled = await made.run(read, tmp_path, made.answers(value))
    assert "odom_topic.topic" not in {one["id"] for one in filled.facts["facts"]}
    assert "odom_topic.topic" in {one["id"] for one in filled.facts["unclear"]}


async def test_a_name_from_a_line_that_writes_it_is_a_fact(read, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(made, "ODOM", {"file": made.ODOM["file"], "lines": [12, 12], "quote": '"/cmd_vel", 10'})
    filled = await made.run(read, tmp_path, made.answers("/cmd_vel"))
    assert "odom_topic.topic" in {one["id"] for one in filled.facts["facts"]}


@pytest.mark.parametrize("quote, stands", [("declare_parameter<bool>(name, kWatchdog);", False),
                                           ('declare_parameter<bool>("watchdog", true);', True),
                                           ('self.declare_parameter("watchdog", True)', True)])
def test_a_yes_that_no_quote_writes_is_no_value(quote, stands):
    answer = {"id": "watchdog.parameter", "kind": "parameter", "value": True, "sources": [
        {"file": "p/src/a.cpp", "lines": [1, 1], "quote": quote}]}
    assert _written(answer) is stands
