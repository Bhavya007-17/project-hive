"""How sure a match is, from L4 to L0. Only the way in which it was proven counts, and no model sets a level."""

from . import shapes


def decide(match: dict) -> dict:
    """The match with its level, the reason for it, and the name of its gap when it does not bind.

    A level that is already written in the match is not looked at."""
    match = {key: value for key, value in match.items() if key not in ("level", "why", "gap")}
    level, why = _level(match)
    if level in ("L1", "L0"):
        match["reads"] = {}  # nothing is known for sure, so no value of it counts
        match.pop("behind", None)
    done = match | {"level": level, "why": why[:300]}
    if level != "L4":
        done.pop("release", None)
    return done if shapes.binds(done) else done | {"gap": f"match.{match['role']}"}


def confirm(match: dict, by: str, at: float) -> dict:
    """A person confirms an L2 match, and its role is bound. The set-up has to run again for the skills that need it."""
    if match["level"] != "L2":
        raise ValueError(f"{match['role']} is {match['level']}. A person confirms L2 only.")
    return decide(match | {"confirmed": {"by": by, "at": at}})


def _level(match: dict) -> tuple[str, str]:
    """The strongest proof that holds, and the sentence that says so."""
    fits = {one["how"]: one["why"] for one in match["tried"] if one["fits"] and one["brick"] == match["brick"]}
    if "exact" in fits and "release" in match:
        return "L4", fits["exact"]
    if "structure" in fits:
        return "L3", fits["structure"]
    if match["brick"] is None and not match.get("readers"):
        return "L0", match["tried"][0]["why"] if match["tried"] else "The library has no brick for this role."
    if problem := _doubt(match):
        return "L1", problem
    return "L2", "Two different models name this brick, their quotes stand, and the counter-example did not break it."


def _doubt(match: dict) -> str | None:
    """Why the two models together prove nothing yet. None: every condition of L2 holds."""
    readers, question = match.get("readers", []), match.get("counter_example")
    if not readers:
        return next((one["why"] for one in reversed(match["tried"]) if one["brick"] == match["brick"]), "A check failed.")
    if any(not one["quotes_stand"] for one in readers):
        return "A model quotes a line that does not say this."
    if len({one["model"] for one in readers}) < 2:
        return "Only one model says so."
    if len({one["brick"] for one in readers} | {match["brick"]}) != 1 or match["brick"] is None:
        return "The two models name different bricks."
    if not question:
        return "Nobody asked for the strongest reason against it."
    return f"There is a strong reason against it: {question['why']}" if question["broke_it"] else None
