"""Whether the joints that a controller names are those of an arm. The model of the robot shows it, and never their names:
right_j0, J1, axis1 and Wrist_Pitch are joints of arms, and lift_joint_1 may be one of a lift.
"""

from __future__ import annotations

from hive_composer.describe import body

TURNING = ("revolute", "continuous")
BEHIND = 4  # joints in a row behind the last one of an arm: a finger has no more. What carries more of them carries an arm
ALIKE = 0.99  # the cosine between two axes that count as one: a model drawn by a CAD program is off by a little


def rows(facts: dict) -> list[list[list[dict]]]:
    """For each file of a model the rows of joints that move one after another. Two files may be two robots."""
    files: dict[tuple, list[dict]] = {}
    for one in facts["facts"]:
        if one["kind"] == "joint" and one["status"] == "confirmed" and "hangs_on" not in one:
            source = one["sources"][0]
            files.setdefault((source.get("input"), source.get("file")), []).append(one)
    return [body.rows(joints) for joints in files.values()]


def is_arm(names, models: list[list[list[dict]]]) -> bool:
    """Whether one of the models has these joints in rows as an arm has: three or more move one after another, and two of
    them turn about the same axis, as a shoulder and an elbow do. A lift does not turn, and the three axes of a camera
    mount all differ. More than two such rows are fingers or legs."""
    named = {one for one in names if isinstance(one, str)} if isinstance(names, list) else set()
    return any(_has_arm(named, one) for one in models)


def why_not(names, models: list[list[list[dict]]]) -> str:
    """What is missing, for joints that are not shown to be those of an arm."""
    shown = {joint["value"] for model in models for row in model for joint in row}
    if not shown:
        return "No model with moving joints was read, so nothing shows that they are those of an arm."
    if missing := [one for one in names if one not in shown]:
        return f"The model that was read has no moving joint {str(missing[0])[:30]}, so nothing shows that they are those of an arm."
    return f"The model does not show them as an arm: {body.ARM_JOINTS} or more one after another, and two that turn the same way."


def _has_arm(named: set[str], model: list[list[dict]]) -> bool:
    mine = [[one for one in row if one["value"] in named] for row in model]
    long = [row for row in mine if len(row) >= body.ARM_JOINTS]
    if not any(map(_bends, long)) or len({row[0]["id"] for row in long}) > body.MOST_ARMS:
        return False
    return all(len(row) - 1 - row.index(own[-1]) <= BEHIND for row, own in zip(model, mine) if own)


def _bends(row: list[dict]) -> bool:
    axes = [one["axis"] for one in row if one.get("joint_type") in TURNING and len(one.get("axis", ())) == 3]
    return any(_along(one, other) for at, one in enumerate(axes) for other in axes[:at])


def _along(one: list[float], other: list[float]) -> bool:
    size = (sum(x * x for x in one) * sum(x * x for x in other)) ** 0.5
    return size > 0 and abs(sum(x * y for x, y in zip(one, other))) >= ALIKE * size
