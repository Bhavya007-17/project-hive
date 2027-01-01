"""A block of the preprocessor inside a `switch`: what stands in it is built only sometimes."""

import os

import pytest

from .test_break_full_names import FILES, facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
CODE = """#include <rclcpp/rclcpp.hpp>
void Own::handle(const mavlink_message_t *msg)
{
  switch (msg->msgid) {
#if defined(MAVLINK_MSG_ID_RANGING_BEACON)
  case MAVLINK_MSG_ID_RANGING_BEACON:
    handle_beacon(msg);
    break;
#endif
  }
}
"""


def test_a_message_in_a_block_inside_a_switch_hangs_on_the_block(tmp_path):
    facts = facts_of(FILES | {"own/src/own.cpp": CODE}, tmp_path)
    found = [one for one in facts["facts"] if one["value"] == "RANGING_BEACON"]
    assert found and all(one.get("hangs_on") for one in found)
