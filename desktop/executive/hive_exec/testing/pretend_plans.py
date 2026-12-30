"""Plan drafts for the pretend world, put together from single tasks in any order that a test wants.

A test helper: these are answers that a planner model could give. The order is always the caller's; nothing here says which
one is right. The checks of each task are those that contracts/mission/mission.jsonl shows for that sort of work.
"""

import copy

from ..shapes import check
from .pretend_world import DECK, DRONE, GRIPPER, MULE, ROVER
from .shadow import AREA, PAD


def _still(robot_id: str, prover: str = "self") -> dict:
    return check("still", robot_id, after="move_end", max_age="M-age-telemetry", prover=prover)


def _at(robot_id: str, place: str, prover: str = "self") -> dict:
    return check("at", robot_id, place, "M-at-tol", after="move_end", max_age="M-age-telemetry", prover=prover)


def _seen(pred: str, *args: str, after: str = "hover_start", prover: str = "executive") -> dict:
    return check(pred, *args, after=after, max_age="M-age-relation", prover=prover)


def _placed(robot_id: str) -> dict:
    return check("pose_known", robot_id, "M-sigma-pose", "M-sigma-yaw", after="person_done", max_age="M-age-telemetry")


GOAL = [_seen("in_zone", "target", "home_base", after="move_end"), _seen("color", "target", "red", after="move_end"),
        _seen("on", "target", DECK, after="move_end")]
_EMPTY = _seen("empty", "target.last_spot", after="grasp_end", prover="self")
_LET_GO = _seen("held_by", "target", GRIPPER, after="release_end", prover="self") | {"negate": True}

# name -> kind, words, checks. "person" tasks carry the step as a fourth part.
TASKS: dict[str, tuple] = {
    "map": ("task", "Drive a lap and map the floor.", [
        check("mapped", AREA, "M-coverage", after="move_end", max_age="M-age-box", prover="self"), _still(ROVER)]),
    "pilot": ("person", "Safety pilot: say that you are ready for the flight.", [_placed(DRONE)], "pilot_ready"),
    "battery": ("person", "Change the drone battery and leave the drone on its pad.", [_placed(DRONE)], "swap_battery"),
    "put_mule": ("person", "Put the mule on its square and re-arm it.", [_placed(MULE)], "place_robot"),
    "search": ("task", "Search for the red box.", [
        _seen("located", "target", "M-sigma-object", prover="self"), _seen("color", "target", "red", prover="self"),
        _seen("class", "target", "box", prover="self"), _seen("bound", "target")]),
    "look_again": ("observe", "Look again from another side.", [_seen("bound", "target")]),
    "point": ("observe", "Drive to the likelier box and stop in front of it.", [
        _at(ROVER, "{pose}", "executive"), _seen("refound", "target", ROVER, after="move_end"), _still(ROVER, "executive")]),
    "land": ("task", "Fly to the pad and land.", [check("landed", DRONE, PAD, after="move_end", max_age="M-age-telemetry", prover="self")]),
    "look_mule": ("observe", "Look at the mule with the LiDAR.", [
        check("pose_known", MULE, "M-mule-place", "M-mule-place-yaw", after="person_done", max_age="M-age-relation")]),
    "drive": ("task", "Drive to the box and stop where the arm reaches it.", [
        _at(ROVER, "{pose}"), _seen("refound", "target", ROVER, after="move_end", prover="self"), _still(ROVER)]),
    "dock": ("task", "Drive to the rover and close the gap to it.", [
        check("docked", DECK, ROVER, "M-deck-gap", after="move_end", max_age="M-age-telemetry", prover="self"), _still(MULE)]),
    "pick": ("task", "Grip the box and hold it.", [_seen("held_by", "target", GRIPPER, after="grasp_end", prover="self"), _EMPTY]),
    "bring": ("task", "Drive to home base with the box in the jaws.", [
        _at(ROVER, "home_base"), _seen("held_by", "target", GRIPPER, after="move_end", prover="self")]),
    "place": ("task", "Set the box on the deck and let go.", [_seen("on", "target", DECK, after="release_end"), _LET_GO]),
    "carry": ("task", "Carry the box to the square.", [_at(MULE, "home_base.slot_mule"), _still(MULE)]),
    "look_home": ("observe", "Take one picture of the mule and the box at home base.", GOAL),
}
WITNESS = {"look_mule": ("put_mule",), "look_home": ("carry",)}  # a look that must be newer than the end of another task


def draft(*names: str, first: int = 1, goal: list[dict] | None = None) -> dict:
    """A draft with these tasks, one after the other, with the ids t<first> and so on.

    "look_again" right after a search runs only if the search left open which box it is.
    """
    tasks: list[dict] = []
    newest: dict[str, str] = {}
    for number, name in enumerate(names, first):
        kind, words, success, *step = TASKS[name]
        task = {"task_id": f"t{number}", "kind": kind, "words": words}
        task |= {"person": step[0]} if step else {}
        task |= {"after": [tasks[-1]["task_id"]]} if tasks else {}
        task |= {"only_if_unproven": tasks[-1]["task_id"]} if name == "look_again" and names[number - first - 1] == "search" else {}
        task["success"] = copy.deepcopy(success)
        after_task = next((newest[other] for other in WITNESS.get(name, ()) if other in newest), None)
        for wanted in task["success"] if after_task else ():
            wanted["fresh"]["after_task"] = after_task
        newest[name] = task["task_id"]
        tasks.append(task)
    return {"schema": "hive.plan_draft/v1", "disposition": "plan", "words": "Bring the red box to home base.",
            "goal_checks": copy.deepcopy(goal or GOAL), "tasks": tasks}


def says(disposition: str, words: str) -> dict:
    """An answer of the planner that is no plan: reject, answer or clarify."""
    return {"schema": "hive.plan_draft/v1", "disposition": disposition, "words": words}


AGAIN = ("battery", "pilot", "look_again", "land")  # a fresh look at where the box is
FIND = ("map", "pilot", "search", "land", "battery", "put_mule", "look_mule")
HOME = ("pilot", "look_home", "land")
MULE_FIRST = (*FIND, "drive", "dock", "pick", "place", "carry", *HOME)
GRIP_FIRST = (*FIND, "drive", "pick", "dock", "place", "carry", *HOME)
