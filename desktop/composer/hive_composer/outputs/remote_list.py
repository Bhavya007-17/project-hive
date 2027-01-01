"""composer.remote-list: the hand-drive buttons of one robot. No matched command, no button.

A button is made from a command input of the join record and the limit rows of its part. It sends one fixed value: the
creep value of the notes, or the row's bound when that is lower. Without a row there is no button, and a gap says so.
"""

from __future__ import annotations

from collections import Counter

from hive_common import pages

# site/notes/software/composer.md, "Remote-control list", Numbers; the first hover: "First drone hover", same notes.
NOTES = "site/notes/software/composer.md"
CREEP_SPEED, CREEP_TURN = 0.1, 0.3  # rover and mule
CREEP_JOINT = 0.0872665  # at most 5 degrees per press
FLY_SPEED, FLY_VERTICAL = 0.25, 0.2
FIRST_HOVER = 0.5
NOTHING_STOPS = "The code shows no stop. Use the robot's own stop switch."
AIR_STOP = (
    "In the air: hold the present place, then land after the longest hover. Below 0.5 m: land at once. "
    "On the ground: motors off."
)


class _Buttons:
    def __init__(self, robot_id: str, limits: list[dict], stated_at: float):
        self.robot_id, self.limits, self.stated_at = robot_id, limits, stated_at
        self.controls: list[dict] = []
        self.gaps: list[dict] = []
        self.longer: dict[str, tuple[str, str]] = {}  # id of a button: its part, and a label that names more

    def rows(self, part: str, *quantities: str) -> list[dict] | None:
        """The rows that hold for hand driving, one for each quantity at least. None, and a gap, when one is missing."""
        found = []
        for quantity in quantities:
            mine = [
                row
                for row in self.limits
                if row["quantity"] == quantity and row.get("applies_to") == part and "skills" not in row
            ]
            if not mine:
                self.gap(part, quantity, f"No limit of {quantity} holds for {part}, so there is no button for it.")
                return None
            found += mine
        return found

    def gap(self, part: str, what: str, text: str) -> None:
        ident = f"remote.{part.partition('/')[2]}.{what}"
        gap = {"id": ident, "kind": "missing_role", "about": what, "text": text[:300], "blocks": "nothing"}
        if all(one["id"] != ident for one in self.gaps):
            self.gaps.append(pages.check(gap | {"closed_by": "person"}, "hive.gap/v1"))

    def capped(self, creep: float, rows: list[dict], quantity: str):
        """The creep value or the tightest bound of the rows, the lower one, and where it comes from."""
        bounds = [row for row in rows if row["quantity"] == quantity and "max" in row]
        tightest = min(bounds, key=lambda row: row["max"], default=None)
        if tightest and tightest["max"] <= creep:
            return tightest["max"], tightest["source"]
        return creep, {
            "kind": "safety_margin",
            "stated_by": NOTES,
            "stated_at": self.stated_at,
            "reason": "The creep value for hand driving, a guess until the drive tests.",
        }

    def add(self, ident, label, button, entry, values, rows, on_release, step, source, longer="") -> None:
        if entry["id"] != "gripper.command" and values and not any(value for _, value, _ in values):
            self.gap(entry["part"], ident, f"Its limit is zero, so the button {label} would do nothing.")
            return
        part = entry["part"].split("/")[1]
        name = f"{ident}.{part}" if ident in self.longer else ident
        if any(one.partition(".")[0] == ident and given == entry["part"] for one, (given, _) in self.longer.items()):
            raise ValueError(f"The join record names {entry['id']} of {entry['part']} twice.")
        self.longer[name] = entry["part"], longer or f"{label} {part}"
        self.controls.append(
            {
                "id": name,
                "label": label,
                "button": button,
                "input": entry["id"],
                "values": [{"field": field, "value": value, "unit": unit} for field, value, unit in values],
                "limits": [row["id"] for row in rows],
                "on_release": on_release,
                "needs_step": step,
                "passed": False,
                "source": source,
            }
        )

    def tell_apart(self) -> None:
        """No two buttons with one label. One that finds no label of its own, of at most 24 characters, is a gap."""
        seen = Counter(one["label"] for one in self.controls)
        for one in self.controls:
            if seen[one["label"]] > 1:
                one["label"] = self.longer[one["id"]][1]
        seen = Counter(one["label"] for one in self.controls)
        unclear = [one for one in self.controls if seen[one["label"]] > 1 or len(one["label"]) > 24]
        self.controls = [one for one in self.controls if one not in unclear]
        for one in unclear:
            words = "Its label would look like that of another button, so there is no such button."
            self.gap(self.longer[one["id"]][0], one["id"], words)


def _drive(made: _Buttons, entry: dict) -> None:
    rows = made.rows(entry["part"], "speed", "turn_rate")
    if rows is None:
        return
    speed, speed_source = made.capped(CREEP_SPEED, rows, "speed")
    turn, turn_source = made.capped(CREEP_TURN, rows, "turn_rate")
    for ident, label, value in (("drive_forward", "Forward", speed), ("drive_back", "Back", -speed)):
        values = [("twist.linear.x", value, "m/s")]
        made.add(ident, label, "hold", entry, values, rows, "zero_speed", "drive", speed_source)
    for ident, label, value in (("turn_left", "Turn left", turn), ("turn_right", "Turn right", -turn)):
        values = [("twist.angular.z", value, "rad/s")]
        made.add(ident, label, "hold", entry, values, rows, "zero_speed", "turn", turn_source)


def _jog(made: _Buttons, entry: dict, joints: list[tuple[str, str, str]]) -> None:
    if not joints:
        made.gap(entry["part"], "joints", "The description names no joint of this arm, so there is no jog button.")
        return
    rows = made.rows(entry["part"], "joint_speed")
    if rows is None:
        return
    step, source = made.capped(CREEP_JOINT, [], "step_angle")
    for joint, name, unit in joints:
        if unit != "rad/s":
            made.gap(
                entry["part"], joint, f"The joint {name} slides, and hand driving has no step for that: no button."
            )
            continue
        short = name if len(name) <= 22 else f"{name[:10]}…{name[-11:]}"  # a label has at most 24 characters
        for sign, way, value in (("+", "plus", step), ("-", "minus", -step)):
            values = [(name, value, "rad")]
            made.add(
                f"{joint}_{way}", f"{short} {sign}", "press", entry, values, rows, "nothing", "joint", source,
                longer=f"{joint} {sign}",
            )  # fmt: skip


def _grip(made: _Buttons, entry: dict) -> None:
    rows = made.rows(entry["part"], "grip_width")
    if rows is None:
        return
    for ident, label, side, pick in (("gripper_open", "Open", "max", min), ("gripper_close", "Close", "min", max)):
        bounds = [row for row in rows if side in row]
        if not bounds:
            made.gap(entry["part"], ident, f"No {side} of the grip width is known, so there is no {label} button.")
            continue
        row = pick(bounds, key=lambda one: one[side])
        values = [("position", row[side], "m")]
        made.add(ident, label, "press", entry, values, [row], "nothing", "gripper", row["source"])


def _fly(made: _Buttons, entry: dict) -> None:
    rows = made.rows(entry["part"], "speed", "vertical_speed")
    if rows is None:
        return
    speed, speed_source = made.capped(FLY_SPEED, rows, "speed")
    climb, climb_source = made.capped(FLY_VERTICAL, rows, "vertical_speed")
    for ident, label, field, value, source in (
        ("fly_forward", "Forward", "target_speed.x", speed, speed_source),
        ("fly_back", "Back", "target_speed.x", -speed, speed_source),
        ("fly_left", "Left", "target_speed.y", speed, speed_source),
        ("fly_right", "Right", "target_speed.y", -speed, speed_source),
        ("fly_up", "Up", "target_speed.z", climb, climb_source),
        ("fly_down", "Down", "target_speed.z", -climb, climb_source),
    ):
        made.add(ident, label, "hold", entry, [(field, value, "m/s")], rows, "hold_place", "fly", source)


def _take_off(made: _Buttons, entry: dict) -> None:
    if entry["message_type"] == "std_srvs/srv/Trigger":
        words = "The take-off of this drone climbs to a height of its own, which Hive can neither set nor check, so there is no button."
        made.gap(entry["part"], "take_off", words)
        return
    rows = made.rows(entry["part"], "altitude", "vertical_speed")
    if rows is None:
        return
    height, source = made.capped(FIRST_HOVER, rows, "altitude")
    made.add("take_off", "Take off", "press", entry, [("height", height, "m")], rows, "nothing", "take_off", source)


def _land(made: _Buttons, entry: dict) -> None:
    rows = made.rows(entry["part"], "vertical_speed")
    if rows is not None:
        _, source = made.capped(FLY_VERTICAL, rows, "vertical_speed")
        made.add("land", "Land", "press", entry, [], rows, "nothing", "land", source)


MAKERS = {
    "base.velocity_command": _drive,
    "gripper.command": _grip,
    "base.position_setpoint": _fly,
    "base.takeoff_command": _take_off,
    "base.land_command": _land,
}
ARM_PATHS = ("arm.trajectory_action", "arm.trajectory_topic")  # the first that the part has


def build(join: dict, description: dict, limits: list[dict], facts_gaps: list[dict], stated_at: float) -> tuple:
    """(hive.remote_control/v1, gaps). `limits` are the limit rows of the package, `facts_gaps` all gaps found before:
    while a command timeout is off there is no motion button at all."""
    pages.check(join, "hive.join_record/v1")
    made = _Buttons(join["robot_id"], limits, stated_at)
    stop = join.get("stop")
    if stop is None:
        words = NOTHING_STOPS
    elif "mavlink" in join:
        words = AIR_STOP
    else:
        words = f"Calls {stop['trigger']}."
    unsafe = [gap for gap in facts_gaps if gap["kind"] == "unsafe_setting"]
    jogged: set[str] = set()
    own_take_off = any(entry["id"] == "base.takeoff_command" for entry in join["command_inputs"])
    for entry in join["command_inputs"]:
        part = entry["part"]
        if not join["may_command"]:
            made.gap(part, entry["id"], "Hive may only read this robot, so there is no button for this command.")
        elif unsafe:
            made.gap(part, entry["id"], f"No motion button: {unsafe[0]['text']}")
        elif entry["id"] in ARM_PATHS:
            if part not in jogged:
                jogged.add(part)
                _jog(made, entry, _joints(description, part.partition("/")[2]))
        elif maker := MAKERS.get(entry["id"]):
            maker(made, entry)
            if entry["id"] == "base.position_setpoint" and not own_take_off:
                _take_off(made, entry)  # as in the example of the contract: a position target above the start
        else:
            made.gap(part, entry["id"], f"Hive has no button for the command {entry['id']}.")
    made.tell_apart()
    return pages.check({"stop": words, "controls": made.controls}, "hive.remote_control/v1"), made.gaps


def _joints(description: dict, part: str) -> list[tuple[str, str, str]]:
    """(word in Hive, name on the robot, unit of its speed) of each joint of a part whose speed limit is known."""
    facts = {one["id"]: one for one in description["facts"]}
    found = []
    for fact in facts.values():
        limit = facts.get(f"{fact['id'].rpartition('.')[0]}.velocity_limit")
        if fact["kind"] == "joint" and fact["id"].split(".")[0] == part and limit:
            if limit["status"] in ("confirmed", "set_by_rule"):
                found.append((fact["id"].split(".")[1], fact["value"], limit["unit"]))
    return found
