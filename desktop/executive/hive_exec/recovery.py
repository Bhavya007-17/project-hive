"""What follows from a failure: the class of its reason code, and what code does about it. Pure, no model."""

from hive_common import pages

from .predicates import gone_from_deck
from .rules import PRE_WAIT_S
from .shapes import shape_of
from .types import AttemptRec, MissionView, Outcome, TaskRec

ENDS = "Write a message, or press End."  # every question to the lead closes with the two ways on
WORDS_MAX = 300  # hive.mission_state/v1, ask.words

_ACTIONS = {  # by class; the exceptions are in _BY_CODE
    "retry_in_agent": "ask", "world_changed": "replan", "cannot_here": "replan", "busy": "reorder", "person_or_stop": "suspend",
    "unknown_outcome": "look", "robot_health": "suspend", "hive_fault": "suspend",
}
_BY_CODE = {"PATH_BLOCKED": "replan", "PRECONDITION_MISSING": "replan", "ATTEMPT_UNKNOWN": "suspend", "PLANNER_FAILED": "ask",
            "CONTEXT_TOO_BIG": "ask"}
_BUDGETS = {"world_changed": ("repeat_after_look", "M-budget-look-repeat"), "unknown_outcome": ("extra_look", "M-budget-look-again"),
            "busy": ("reorder", "M-budget-reorder")}
_SPENT = {"world_changed": "The plan was already repeated as often as the budget allows.", "unknown_outcome": "The extra look is used up.",
          "busy": "The order was already changed as often as the budget allows."}

_DOES = {"map": "map the floor", "search": "search the floor", "look_bound": "look at the boxes", "look_point": "point at a box",
         "look_confirm": "look at the boxes", "take_off": "take off", "fly": "fly to the zone", "land": "land", "look_robot": "look at the mule",
         "drive": "drive to the box", "dock": "dock", "pick": "grip the box", "place": "set the box down", "carry": "carry the box",
         "bring": "drive with the box", "look_home": "look at home base", "look_deck": "look at the deck"}


def classify(reason: str) -> dict:
    """The entry of the list executive:reason_code with the usual `action` for it. A code that the list lacks: ask the lead."""
    if reason not in pages.values("executive:reason_code"):
        return {"value": reason, "means": "The list of reasons does not hold this code.", "class": "hive_fault",
                "next": "Hold and ask the lead.", "asks_person": "yes", "action": "ask"}
    entry = pages.entry("executive:reason_code", reason)
    return entry | {"action": _BY_CODE.get(reason, _ACTIONS[entry["class"]])}


def decide(state: MissionView, task: TaskRec, attempt: AttemptRec | None, other_robot: bool, why: str = "") -> Outcome:
    """What to do about a failed task. `other_robot`: another robot of the fleet could do it. `why`: what the Composer says about it."""
    reason = task.reason or (attempt.reason if attempt else None) or "PROOF_FAILED"
    entry = classify(reason)
    klass, action = entry["class"], entry["action"]
    shape = shape_of(task.task)
    kind = shape.name if shape else "person"
    robot = robot_words(task.task)

    def out(what: str, words: str, envelope_class: str | None = None) -> Outcome:
        return Outcome(reason, klass, what, envelope_class, words[:WORDS_MAX])

    def ask(*sentences: str) -> Outcome:
        return out("ask", question(*sentences))

    if action == "suspend":
        return out("suspend", _SUSPENDS.get(reason, "{robot} stopped: {means}").format(robot=robot, means=entry["means"]))
    if action == "ask":
        return ask(f"{entry['means']} ({reason})")
    if kind == "person":
        return ask("The person's step is not proved.", entry["means"])
    if floor_unfit(state, task.task, reason):
        return out("replan", f"The floor does not fit the rules. {_floor(state)} A person changes it, then the check runs again.")
    if two := _two_fit(task):
        return ask(two, "Which one is meant?")
    if reason == "OBJECT_NOT_FOUND" and kind == "search":
        return out("end", f"No {thing_of(state)} after two rounds. The drone lands, then the mission ends.")
    if klass == "cannot_here":
        may_not = reason in ("SKILL_PAUSED", "SKILL_NOT_GRANTED")
        said = f"{robot} may not {_DOES[kind]} any more. {why}".rstrip() if may_not else f"{robot} cannot {_DOES[kind]}. {entry['means']}"
        return out("replan", f"{said} Another robot takes its place.") if other_robot else ask(said, "No other robot can take its place.")
    if attempt and attempt.cancel_reason == "PATH_BLOCKED":
        return ask(f"{robot} could not {_DOES[kind]}: its way stayed blocked.")
    if kind == "look_confirm" and klass == "unknown_outcome":
        return ask(f"The rover pointed at a box and the drone looked at both, but it is still not sure which box is the {thing_of(state)}.")
    if _failed_before(state, task, attempt, reason):
        return ask(f"{robot} tried again to {_DOES[kind]} and failed for the same reason. {entry['means']}")

    envelope_class, budget = _BUDGETS[klass]
    left = state.budgets.get(budget, 0) > 0
    if klass == "busy":
        return out("reorder", f"{robot} still has another goal. The task is sent again after it.", envelope_class) if left else (
            ask(f"{robot} still has another goal.", _SPENT[klass]))
    if klass == "unknown_outcome":
        if left and kind in _LOOKS_AGAIN:
            seen = "The box is not on the deck." if kind == "place" and reason == "PROOF_FAILED" else _UNCLEAR[kind]
            return out("look", f"{seen.format(thing=thing_of(state))} The drone takes one more look.", envelope_class)
        if kind == "look_home" and _seen_elsewhere(task):
            return out("replan", f"{_UNCLEAR[kind].format(thing=thing_of(state))} The rest of the mission is planned again.")
        known = _UNCLEAR.get(kind, "{means}").format(thing=thing_of(state), box=state.target or "the box", means=entry["means"])
        return ask(known, _SPENT[klass]) if kind in _LOOKS_AGAIN else ask(known)
    nowhere = no_place(task.task) if reason == "PATH_BLOCKED" and attempt is None else None
    if not left:
        return ask(nowhere or f"{robot} could not {_DOES[kind]}. {entry['means']}", _SPENT[klass])
    if nowhere:
        return out("replan", f"{nowhere} The rest of the mission is planned again.", envelope_class)
    return out(*_repeat(kind, reason, robot), envelope_class)


def goal_open(state: MissionView, still_open: list[str]) -> Outcome:
    """What to do when the plan is over and a check of the goal is not proved: the budget of an unknown outcome holds here, too."""
    klass = classify("PROOF_FAILED")["class"]
    envelope_class, budget = _BUDGETS[klass]
    if state.budgets.get(budget, 0) <= 0:
        return Outcome("PROOF_FAILED", klass, "ask", None, question("The plan is over.", *still_open, _SPENT[klass]))
    words = whole_sentences(" ".join(["The plan is over.", *still_open]), WORDS_MAX - len(_AGAIN) - 1)
    return Outcome("PROOF_FAILED", klass, "replan", envelope_class, f"{words} {_AGAIN}")


_AGAIN = "The rest of the mission is planned again."
_FLIGHTS = ("take_off", "fly", "search", "look_bound", "look_confirm", "look_home", "look_deck", "land")
_LOOKS_AGAIN = ("place", "look_bound", "look_home")
_SUSPENDS = {
    "LINK_LOST": "{robot} lost its Wi-Fi link. The mission is suspended.",
    "MODEL_OUTAGE": "The model of {robot} does not answer. The mission is suspended.",
}
_UNCLEAR = {
    "place": "It is not clear whether the box is on the deck.",
    "look_deck": "The rover let go of {box}, but neither the rover nor the drone sees it on the deck. Please look where the box is.",
    "look_bound": "It is not sure which box is the {thing}.",
    "look_home": "The {thing} is not proved on the mule in home base.",
}


def _repeat(kind: str, reason: str, robot: str) -> tuple[str, str]:
    """The way back into the plan after the world changed. What to do when the box moved or fell is the planner's work."""
    if reason == "BATTERY_LOW" and kind == "search":
        return "look", "The drone battery ran low. After a battery change the search goes on."
    if reason == "PATH_BLOCKED" and kind not in _FLIGHTS:
        return "replan", f"{robot} found no way through. The task is done again with the newest map."
    if reason == "PRECONDITION_MISSING" and kind not in _FLIGHTS:
        return "replan", f"{robot} could not start: something that must be true was not. The task is done again."
    return "replan", f"{robot} could not {_DOES[kind]}. The rest of the mission is planned again."


def floor_unfit(state: MissionView, task: dict, reason: str) -> bool:
    """True when the task may not start because the newest check of the floor is not proved."""
    asks = any(check["pred"] == "arena_ok" for check in task.get("pre", []))
    return reason == "PRECONDITION_MISSING" and asks and state.arena is not None and state.arena["verdict"] != "proved"


def _seen_elsewhere(task: TaskRec) -> bool:
    """The look at home base did not only miss the proof, it showed something else: the box is off the deck, or it is on the mule
    outside the square."""
    verdicts = {entry["check"]["pred"]: entry["verdict"] for entry in task.proof["checks"]} if task.proof else {}
    return gone_from_deck(task) is not None or verdicts.get("on") == "proved" and verdicts.get("in_zone", "proved") != "proved"


def _two_fit(task: TaskRec) -> str | None:
    """What the check of the tie says when two boxes fit the description: it fails for that alone (predicates.bound)."""
    entries = task.proof["checks"] if task.proof else []
    return next((e["words"] for e in entries if e["check"]["pred"] == "bound" and e["verdict"] == "failed"), None)


def thing_of(state: MissionView) -> str:
    """What the mission is about in two words, for example "red box", from the checks of the goal."""
    checks = state.goal_pins or (state.plan or {}).get("goal_checks", [])
    said = {check["pred"]: check["args"][1] for check in checks if check["pred"] in ("color", "class") and not check.get("negate")}
    return f"{said.get('color', '')} {said.get('class', 'box')}".strip().replace("_", " ")


def no_place(task: dict) -> str:
    """The fact about a task that could not begin, because shared perception offered nowhere to stand for it."""
    return f"{task['robot_id']} found no free place for {task['task_id']} in {PRE_WAIT_S:.0f} s."


def robot_words(task: dict) -> str:
    """"The rover" for rover-01, as long as there is only one of its kind."""
    return f"The {task['robot_id'].split('-')[0]}" if "robot_id" in task else "The person"


def question(*sentences: str) -> str:
    """The question to the lead: what is known, then the two ways on. Of what is known, the last sentences go if they do not fit."""
    return f"{whole_sentences(' '.join(sentences), WORDS_MAX - len(ENDS) - 1)} {ENDS}"


def whole_sentences(words: str, most: int = WORDS_MAX) -> str:
    """The sentences that fit into `most` characters. Only a first sentence that is too long by itself breaks off."""
    line = " ".join(words.split())
    if len(line) <= most:
        return line
    end = line.rfind(". ", 0, most + 1) + 1
    return line[:end] if end else f"{line[:most - 3].rstrip()}..."


def _floor(state: MissionView) -> str:
    """The rules that the floor does not meet, in words."""
    bad = [rule for rule in state.arena["rules"] if rule["verdict"] != "proved"]
    return " ".join(rule.get("words") or f"The rule {rule['rule']} is not met." for rule in bad)


def _failed_before(state: MissionView, task: TaskRec, attempt: AttemptRec | None, reason: str) -> bool:
    """An earlier attempt at the same task ended the same way."""
    earlier = [a for a in state.attempts.values() if a.task_id == task.task["task_id"] and a is not attempt]
    return any(reason in (a.reason, a.cancel_reason) for a in earlier)
