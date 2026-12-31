"""What a person may answer before the first click, checked against the bundle that was on the screen."""

from .refused import Refused

FITS = {"l2_match": ("confirm", "reject"), "conflict": ("choose", "reject"), "models_disagree": ("choose", "reject"),
        "body_prompt": ("confirm", "reject"), "glue": ("opt_in", "reject"), "kept_measurement": ("confirm", "reject")}


def check(decision: dict, bundle: dict, limits: list[dict]) -> None:
    """Refused for the first answer without a question, and for the first margin that would loosen a limit."""
    open_ones = {one["item_id"]: one for one in bundle["questions"]}
    for answer in decision.get("answers", []):
        name = answer["item_id"]
        question = open_ones.pop(name, None)  # taken out, so a second answer to it finds nothing
        if question is None:
            raise Refused("unknown_id", f"There is no open question {name}.")
        if answer["answer"] not in FITS[question["kind"]]:
            raise Refused("unknown_id", f"The question {name} cannot be answered with {answer['answer']}.")
        if answer["answer"] == "choose" and answer["choice"] not in [one["choice"] for one in question["choices"]]:
            raise Refused("unknown_id", f"The question {name} has no such choice.")
    rows = {one["id"]: one for one in limits}
    for margin in decision.get("margins", []):
        if margin["limit_id"] not in rows:
            raise Refused("unknown_id", f"There is no limit {margin['limit_id']}.")
        stricter(rows[margin["limit_id"]], margin)


def stricter(limit: dict, margin: dict) -> dict:
    """The bound of this limit that the margin sets, for example {"max": 0.2}. Refused when it would not make it stricter."""
    name, value, unit = limit["id"], margin["value"], limit["unit"]
    if margin["unit"] != unit:
        raise Refused("margin_loosens", f"{name} is in {unit}. Give the margin in the same unit.")
    if "min" in limit and "max" in limit:
        raise Refused("margin_loosens", f"{name} has a lowest and a highest value, and one margin does not say which it means.")
    side = "max" if "max" in limit else "min"
    if value > limit[side] if side == "max" else value < limit[side]:
        raise Refused("margin_loosens", f"{name} is {limit[side]} {unit} now. A margin may only make it stricter.")
    if value < 0 <= limit[side]:  # -1 m/s is less than 0.3 m/s, but it is no speed. Zero is a fair wish: it does not move.
        raise Refused("margin_loosens", f"{name} is {limit[side]} {unit} now. A margin below zero is no stricter limit.")
    return {side: value}


def answers(decision: dict, at: float, bundle: dict) -> list[dict]:
    """Each answer with its question, because the numbers of the questions change with every bundle."""
    asked = {one["item_id"]: one for one in bundle["questions"]}
    return [{"question": asked[one["item_id"]], "by": decision["by"], "at": at}
            | {key: one[key] for key in ("answer", "choice") if key in one} for one in decision.get("answers", [])]


def not_known(join: dict) -> list[str]:
    """What the join record misses, so that Hive may not command the robot."""
    if join["may_command"]:
        return []
    missing = [] if join["command_inputs"] else ["the command input"]
    missing += ["the security state"] if join["security_mode"] == "unknown" else []
    return missing or ["the list of other command sources"]
