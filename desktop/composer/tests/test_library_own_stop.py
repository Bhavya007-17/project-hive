"""The robot's own software stop on made-up facts: both ways to offer one, and what only looks like it."""

import pytest

from hive_composer import library
from hive_composer.library import recognize

SOURCE = {"kind": "code_line", "input": "code1", "file": "a.cpp", "lines": [1, 1], "quote": "x"}
ROLES = ("base.stop_state", "base.stop_command", "base.stop_reset")
BRICKS = [one for one in library.load(drafts=True).bricks.values() if one["role"] in ROLES]
TRIGGER, TRUTH = "std_srvs/srv/Trigger", "std_msgs/msg/Bool"


def fact(kind, direction, message_type, value, package="base"):
    return {"kind": kind, "direction": direction, "message_type": message_type, "value": value, "package": package}


def services(prefix="", package="base"):
    return [fact("topic", "publishes", TRUTH, f"{prefix}hardware/e_stop", package),
            fact("service", "serves", TRIGGER, f"{prefix}hardware/e_stop_trigger", package),
            fact("service", "serves", TRIGGER, f"{prefix}hardware/e_stop_reset", package)]


def topics(prefix="/", package="base"):
    return [fact("topic", "publishes", TRUTH, f"{prefix}soft_estop/status", package),
            fact("topic", "subscribes", TRUTH, f"{prefix}soft_estop/trigger", package),
            fact("topic", "subscribes", TRUTH, f"{prefix}soft_estop/reset", package)]


def found(*listed):
    """Every role with the name that fills it."""
    made = [{"id": f"x{at}.{one['kind']}", "status": "confirmed", "sources": [SOURCE]} | one for at, one in enumerate(listed)]
    names = sorted({one["package"] for one in made})
    facts = {"facts": made, "packages": [{"name": one, "depends": [], "programs": []} for one in names], "launch_nodes": []}
    by_id = {one["id"]: one["value"] for one in made}
    return {(brick["role"], by_id[hit.interface[0]]) for brick in BRICKS for hit in recognize.run_brick(brick, facts)}


@pytest.mark.parametrize("offered", [services(), services("/rover_01/"), topics(), topics("")])
def test_a_stop_is_found_with_its_reset_and_the_topic_that_shows_it(offered):
    assert found(*offered) == set(zip(ROLES, (one["value"] for one in offered), strict=True))


@pytest.mark.parametrize("offered", [services(), topics()])
def test_who_uses_the_stop_does_not_offer_one(offered):
    """A joystick program calls the services and listens to the state; the driver offers them."""
    turned = {"publishes": "subscribes", "subscribes": "publishes", "serves": "calls"}
    assert found(*(one | {"direction": turned[one["direction"]]} for one in offered)) == set()
    joystick = [one | {"direction": turned[one["direction"]], "package": "teleop"} for one in offered]
    assert found(*offered, *joystick) == found(*offered)


@pytest.mark.parametrize("offered", [services(), topics()])
def test_a_state_without_a_command_and_a_command_without_a_state_are_no_stop(offered):
    state, command, reset = offered
    assert found(state) == found(command) == found(command, reset) == found(state, reset) == set()
    assert {role for role, _ in found(state, command)} == {"base.stop_state", "base.stop_command"}
    assert found(state, command | {"package": "other"}) == set()


@pytest.mark.parametrize("name, message_type", [
    ("hardware/e_stop_trigger", "std_srvs/srv/SetBool"), ("arm/hardware/e_stop_triggered", TRIGGER),
    ("hardware/e_stop_trigger_count", TRIGGER), ("hardware/motor_trigger", TRIGGER)])  # fmt: skip
def test_another_service_is_no_stop(name, message_type):
    state, command, reset = services()
    assert found(state, command | {"value": name, "message_type": message_type}, reset) == set()
