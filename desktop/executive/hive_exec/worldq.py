"""One helper for each question to shared perception, so that nobody fills in empty fields by hand.

Every request holds every field of its .srv file in contracts/perception/srv/. A field that does not matter is empty
or 0, as the .srv file says.
"""

from collections.abc import Iterable

from . import rules
from .ctx import Ctx
from .ports import WorldPort


def _query(question: str, name: str = "", *, object_class: str = "", color: str = "", size: str = "", relation: str = "",
           other: str = "", max_age_s: float = 0.0, min_confidence: float = 0.0) -> dict:
    return {"question": question, "name": name, "object_class": object_class, "color": color, "size": size,
            "relation": relation, "other": other, "max_age_s": max_age_s, "min_confidence": min_confidence}


def _targets(names: Iterable[str]) -> list[dict]:
    return [{"name": name, "elsewhere": False} for name in names]


def map_session(answer: dict) -> str | None:
    """The map that an answer belongs to. Takes the whole answer of a service, or only its head as `find_boxes` gives it."""
    head = answer.get("answer", answer)
    return head.get("map_session") or None


async def robot_pose(w: WorldPort, robot_id: str, max_age_s: float) -> dict | None:
    """The RobotPose of one robot, or None when the world does not know it."""
    reply = await w.call("query", _query("get_robot_pose", robot_id, max_age_s=max_age_s))
    return next((r for r in reply["robots"] if r["robot_id"] == robot_id), None)


async def find_boxes(w: WorldPort, max_age_s: float) -> tuple[dict, list[dict]]:
    """The head of the answer, with `find_status` added, and every WorldObject of class box."""
    reply = await w.call("query", _query("find_object", object_class="box", max_age_s=max_age_s))
    return {**reply["answer"], "find_status": reply["find_status"]}, reply["objects"]


async def find_named(w: WorldPort, name: str, max_age_s: float) -> dict | None:
    reply = await w.call("query", _query("find_object", name, max_age_s=max_age_s))
    return next((o for o in reply["objects"] if o["name"] == name), None)


async def find_target(w: WorldPort, name: str, looks: dict) -> dict | None:
    """What fits the words of the goal best, however long ago it was seen. `name` is empty until red is tied to a box."""
    reply = await w.call("query", _query("find_object", name, object_class=looks["class"], color=looks.get("color", "")))
    return next(iter(reply["objects"]), None)


async def relations(w: WorldPort, name: str, max_age_s: float, relation: str = "", other: str = "") -> list[dict]:
    """The beliefs about a thing that the world holds with confidence of at least rules.RELATION_CONFIDENCE."""
    reply = await w.call("query", _query("get_relations", name, relation=relation, other=other, max_age_s=max_age_s,
                                         min_confidence=rules.RELATION_CONFIDENCE))
    # Only the thing that was asked about: a belief about another box must never prove a check of this one.
    # The confidence is looked at here once more, because some callers take what they get.
    return [belief for found in reply["objects"] if found["name"] == name for belief in found["beliefs"]
            if belief.get("subject") == name and rules.RELATION_CONFIDENCE <= belief["confidence"] <= 1.0]


async def zone(w: WorldPort, name: str) -> dict | None:
    """The zone itself (its slots come after it in the answer)."""
    reply = await w.call("query", _query("get_zone", name))
    return next((z for z in reply["zones"] if z["name"] == name), None)


async def zones(ctx: Ctx, names: Iterable[str]) -> list[dict]:
    """The zones with these names as the world has them now, in the order of the names. An unknown name is left out.

    One question, however many names there are.
    """
    names = list(dict.fromkeys(names))
    if not names:
        return []
    reply = await ctx.world.call("query", _query("get_zone", names[0] if len(names) == 1 else ""))  # empty: all zones
    known = {found["name"]: found for found in reply["zones"]}
    return [known[name] for name in names if name in known]


async def coverage(w: WorldPort, zone: str = "", corners: Iterable[dict] | None = None, grow_m: float = 0.0,
                   except_names: Iterable[str] = (), seen_after: float = 0.0) -> dict:
    return await w.call("coverage", {"zone": zone, "corners": list(corners or ()), "grow_m": grow_m,
                                     "except_names": list(except_names), "seen_after": seen_after})


async def can_see(w: WorldPort, robot_id: str, stream: str, targets: list[dict], poses: Iterable[dict] = (),
                  arm_pose: str = "") -> dict:
    """`targets` are Target messages as dicts; use [{"name": n, "elsewhere": False}] for named things."""
    return await w.call("can_see", {"robot_id": robot_id, "stream": stream, "arm_pose": arm_pose,
                                    "robot_poses": list(poses), "targets": targets})


async def propose(w: WorldPort, robot_id: str, purpose: str, targets: list[str], *, stream: str = "", arm_pose: str = "",
                  min_expected: int = 0, min_clearance_m: float = 0.0, keep_clear_of: Iterable[str] = (),
                  max_count: int = 1) -> dict:
    return await w.call("propose_pose", {"robot_id": robot_id, "purpose": purpose, "targets": _targets(targets),
                                         "stream": stream, "arm_pose": arm_pose, "min_expected": min_expected,
                                         "min_clearance_m": min_clearance_m, "keep_clear_of": list(keep_clear_of),
                                         "max_count": max_count})


async def write_plans(w: WorldPort, plans: Iterable[dict] = (), expected: Iterable[dict] = ()) -> dict:
    return await w.call("write_plan", {"plans": list(plans), "expected": list(expected)})


async def match(w: WorldPort, action: str, match_id: str = "", object_name: str = "") -> dict:
    """The answer with `match` already read into a dict (empty dict when there is none)."""
    return await w.call("match", {"action": action, "match_id": match_id, "object_name": object_name})


async def run_filter(w: WorldPort, filter_id: str, robot_id: str, stream: str, max_age_s: float) -> list[dict]:
    """Runs a filter for the Executive's own look. The observations come back stored and already read into dicts."""
    reply = await w.call("run_filter", {"filter_id": filter_id, "robot_id": robot_id, "stream": stream, "picture_id": "",
                                        "words": "", "max_age_s": max_age_s, "attempt_id": ""})
    return reply["observations"]
