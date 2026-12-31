"""Two things in the facts that stop motion or need a person, whatever else is found: no command timeout, and another
source of commands."""

TIMEOUTS = ("cmd_vel_timeout", "command_timeout", "cmd_timeout", "velocity_timeout")
# Released packages that drive a robot by hand or from a second place.
COMMANDERS = ("joy", "joy_linux", "teleop_twist_joy", "teleop_twist_keyboard", "joy_teleop", "teleop_tools")


def sender(command: list[str]) -> str:
    """The known sender of commands that a started program belongs to, or ""."""
    words = (part.rpartition("/")[2].strip("'\"") for word in command for part in str(word).split())
    return next((word for word in words if word in COMMANDERS), "")


def gaps(facts: list[dict], launch_nodes: list[dict]) -> list[dict]:
    """Gaps of the kinds unsafe_setting and command_source, each with its source."""
    found = []
    for fact in facts:
        name = fact.get("name", "").rpartition(".")[2]
        if fact["kind"] == "parameter" and name in TIMEOUTS and _switched_off(fact["value"]):
            found.append(_gap(f"timeout{len(found) + 1}", "unsafe_setting", fact["id"],
                              f"The setting {name} is {fact['value']}: the robot would not stop on its own.",
                              "all_motion", "robot_owner", fact["sources"][0]))
    for node in launch_nodes:
        if node.get("package") in COMMANDERS:
            found.append(_gap(f"commander{len(found) + 1}", "command_source", "other_command_source",
                              f"{node['package']} can command the robot beside Hive.", "nothing", "person",
                              node["source"]))
    return found


def _switched_off(value) -> bool:
    return value is False or isinstance(value, (int, float)) and value <= 0


def _gap(ident, kind, about, text, blocks, closed_by, source) -> dict:
    return {"id": ident, "kind": kind, "about": about, "text": text[:300], "blocks": blocks, "closed_by": closed_by,
            "source": source}
