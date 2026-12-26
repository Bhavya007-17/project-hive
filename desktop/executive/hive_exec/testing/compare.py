"""Compares what the Executive sent with a line of the mission script.

Every field counts, also an absent one. Each exception has a name here and the reason beside it.
"""

import copy
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from .script import Line, is_call, kind, service
from .shadow import question

LATE_S = 1.5  # an expected line finds what was sent up to this long after its own time
EARLY_S = 12.0  # and from this long before: the script's people and models take their time, the player's do not
TIME_S = 1.5
POSE_M, POSE_RAD = 0.05, 0.1  # first and last point of a path
VALUE = 0.02  # a measured value of a check
OWN_TIMES = ("at", "made_at", "sent_at")  # the Executive's clock: early and late with the sending itself
TIMES = (*OWN_TIMES, "anchor_at", "captured_at")
PAIRED = ("digest", "zones_hash", "cancel_id", "plan_id", "answer_id")  # made new in every run: the same pair everywhere
FREE_WORDS = ("hive.log_event/v1", "hive.cancel/v1", "hive.proof/v1", "hive.ask/v1")  # words a program wrote: not empty
AGENT_EVENTS = ("move_end", "hover_start", "grasp_end", "release_end", "take_off_end")  # anchors that an attempt itself makes
ROW_KINDS = ("row", "published")
COMMANDS = ("goal", "grant", "revoke", "cancel", "session", "answer")
EXTRA_READS = (
    "query get_robot_pose", "query get_zone",  # the script does not show these two
    # FLOOR_CHECK, an accepted difference: the Executive measures the floor before a robot moves on it; the script
    # has no such call.
    "coverage ",
    # READ_AGAIN, an accepted difference: the Executive reads the boxes when it checks a plan (intake.known_now) and the box on
    # the deck while a hand-over runs and after a restart (predicates, track._where_is_the_box). The script shows the
    # observations and not every read of them.
    "query get_relations", "query find_object box",
    # CHANGES_GAP, an accepted difference: the script shows a part of /hive/world/changes; the Executive reads a gap in the
    # numbers again (dispatch.on_change).
    "since")
SHOWN_ONLY = {  # GET /api/exec/state shows more than the script's lines, which are cut to what their step is about
    # arena and proof came into the page after the script was written
    "hive.mission_state/v1": ("arena",),
    "task": ("proof",),
}


@dataclass
class Sent:
    kind: str  # row, goal, grant, revoke, cancel, session, answer, world, state, http, published, snapshot, file
    key: str
    body: Any
    t: float
    index: int


@dataclass
class Maps:
    """Digest and id pairs learned on the way, and the rows that the script does not count."""

    pairs: dict[tuple[str, Any], Any] = field(default_factory=dict)  # (field, value of the script) -> value of this run
    back: dict[tuple[str, Any], Any] = field(default_factory=dict)
    hidden: list[int] = field(default_factory=list)  # numbers of rows that the script leaves out of its count
    moved_s: float = 0.0  # how much later than its line the thing that is compared now was sent
    looks: dict[str, tuple[float, float]] = field(default_factory=dict)  # observe -> its status working and completed in the script
    end: Sent | None = None  # what the last line of the script found
    ends_at: float = math.inf  # the time of the script's last line
    last_row: int | None = None  # our number of the row that the script's last row found

    def pair(self, name: str, theirs: Any, ours: Any) -> bool:
        """True when the pair is new or the one known. A value that met another one before is a difference."""
        known, known_back = self.pairs.setdefault((name, theirs), ours), self.back.setdefault((name, ours), theirs)
        return known == ours and known_back == theirs

    def ours(self, name: str, theirs: Any) -> Any:
        return self.pairs.get((name, theirs))

    def shown(self, seq: int) -> int:
        """The number that the script gives to our row."""
        return seq - len([n for n in self.hidden if n <= seq])


def row_key(row: dict) -> str:
    """Event, task and robot."""
    return " ".join(str(row[name]) for name in ("event", "task_id", "robot_id") if row.get(name))


def session_key(session: dict) -> str:
    return f"{session['robot_id']} {session['mission_epoch']} {str(session['suspended']).lower()}"


def expects(line: Line) -> tuple[str, str] | None:
    """Kind and key of what the Executive must send for a line, or None when the line asks for nothing to be sent."""
    carrier, body = line.carrier, line.body
    if kind(line) == "world":
        return ("world", question(service(line), body["request"])) if is_call(line) and line.from_.startswith("executive.") else None
    if kind(line) != "expected":
        return None
    if carrier.startswith("file "):  # what the log on the disk says after a restart
        return "file", carrier
    if carrier == "/hive/executive/events":
        return "published", row_key(json.loads(body["data"]))
    if carrier == "GET /api/exec/events":
        return "row", row_key(body)
    if carrier.startswith("GET /api/exec/"):
        return "state", carrier
    if carrier.startswith(("POST /api/exec/", "PUT /api/exec/", "DELETE /api/exec/")):
        return "http", carrier
    if carrier == "PUT /v1/session":
        return "session", session_key(body)
    for found, pattern in (("goal", r"PUT /v1/attempts/([^/]+)"), ("cancel", r"POST /v1/attempts/([^/]+)/cancel"),
                           ("answer", r"POST /v1/attempts/([^/]+)/answer"), ("grant", r"PUT /v1/grants/([^/]+)"),
                           ("revoke", r"POST /v1/grants/([^/]+)/revoke")):
        if match := re.fullmatch(pattern, carrier):
            return found, match[1]
    return None


def wanted(line: Line) -> Any:
    """The part of a line that the Executive must have sent."""
    if kind(line) == "world":
        return line.body["request"]
    if line.carrier == "/hive/executive/events":
        return json.loads(line.body["data"])
    return line.body


def same(expected: Line, sent: Sent, maps: Maps) -> list[str]:
    """The differences between a line and what was sent; empty is good."""
    found: list[str] = []
    maps.moved_s = sent.t - expected.t
    _walk(_looked(wanted(expected), sent.body, maps), sent.body, "", "", maps, found)
    return found


def _looked(theirs: Any, ours: Any, maps: Maps) -> Any:
    """The anchors of a proof that may differ by more than 1.5 s.

    The anchor of an observe may be any time between its status working and completed: a robot arrives when it does. The
    anchor goal_sent is the sending of a goal, which may be early or late as every sending.
    """
    proof = theirs.get("message") if isinstance(theirs, dict) else None
    mine = ours.get("message") if isinstance(ours, dict) else None
    if not isinstance(proof, dict) or not isinstance(mine, dict) or proof.get("schema") != "hive.proof/v1":
        return theirs
    look = maps.looks.get(proof["attempt_id"])
    theirs = copy.deepcopy(theirs)
    for entry, made in zip(theirs["message"]["checks"], mine.get("checks", []), strict=False):
        if not _is_number(entry.get("anchor_at")) or not _is_number(made.get("anchor_at")):
            continue
        fresh, first, last = entry["check"]["fresh"], math.inf, -math.inf
        if fresh["after"] == "goal_sent":
            first, last = entry["anchor_at"] - EARLY_S, entry["anchor_at"] + LATE_S
        elif look and fresh["after"] in AGENT_EVENTS and "after_task" not in fresh:
            first, last = look[0] - TIME_S, look[1] + TIME_S
        if first <= made["anchor_at"] <= last:
            entry["anchor_at"] = made["anchor_at"]
    return theirs


def _is_time(name: str) -> bool:
    return name in TIMES or name.endswith("_mono_s")


def _walk(theirs: Any, ours: Any, path: str, page: str, maps: Maps, found: list[str]) -> None:
    name = path.rsplit(".", 1)[-1].split("[")[0]
    if isinstance(theirs, dict) and isinstance(ours, dict):
        page = theirs.get("schema", "task" if page == "hive.mission_state/v1" and name == "tasks" else page)
        over = theirs.get("state") in ("canceled", "failed") and page == "task"
        for key in sorted(set(theirs) | set(ours)):
            where = f"{path}.{key}" if path else key
            if key not in ours:
                found.append(f"{where}: missing, the script has {_short(theirs[key])}")
            elif key not in theirs:
                if key in SHOWN_ONLY.get(page, ()) or (over and key == "reason"):  # the script may leave the reason out
                    continue
                found.append(f"{where}: {_short(ours[key])}, not in the script")
            else:
                _walk(theirs[key], ours[key], where, page, maps, found)
    elif isinstance(theirs, list) and isinstance(ours, list):
        _walk_list(theirs, ours, path, name, page, maps, found)
    elif not _same_value(theirs, ours, name, page, maps):
        found.append(f"{path}: {_short(ours)}, the script has {_short(theirs)}")


def _walk_list(theirs: list, ours: list, path: str, name: str, page: str, maps: Maps, found: list[str]) -> None:
    if name == "budgets_left":  # only the margins that the line lists
        by_margin = {entry["margin"]: entry for entry in ours}
        theirs, ours = theirs, [by_margin.get(entry["margin"]) for entry in theirs]
    elif name == "poses" and theirs and ours:  # the points between are the planner's own
        for end in (0, -1):
            if not _near(theirs[end], ours[end]):
                found.append(f"{path}[{end}]: {_short(ours[end])}, the script has {_short(theirs[end])}")
        return
    elif name == "evidence":  # the first entry says what was looked at
        theirs, ours = theirs[:1], ours[:1]
    if len(theirs) != len(ours):
        found.append(f"{path}: {len(ours)} entries {_short(ours)}, the script has {len(theirs)} {_short(theirs)}")
        return
    for index, (one, other) in enumerate(zip(theirs, ours, strict=True)):
        _walk(one, other, f"{path}[{index}]", page, maps, found)


def _near(theirs: dict, ours: dict) -> bool:
    turn = abs(math.remainder(theirs["yaw_rad"] - ours["yaw_rad"], math.tau))
    return math.dist((theirs["x_m"], theirs["y_m"]), (ours["x_m"], ours["y_m"])) <= POSE_M and turn <= POSE_RAD


def _same_value(theirs: Any, ours: Any, name: str, page: str, maps: Maps) -> bool:
    number = _is_number(theirs) and _is_number(ours)
    if (name in OWN_TIMES or name.endswith("_mono_s")) and number:
        return min(abs(ours - theirs), abs(ours - theirs - maps.moved_s)) <= TIME_S + 1e-6  # as the script says it, or moved as the sending
    if _is_time(name) and number:
        return abs(theirs - ours) <= TIME_S
    if name in ("seq", "last_event") and number:
        return theirs == maps.shown(ours)
    if name in PAIRED:
        return type(theirs) is type(ours) and maps.pair(name, theirs, ours)
    if name == "replaces" and theirs and ours:  # the id of an older plan: the same pair as that plan's own id
        return maps.pair("plan_id", theirs, ours)
    if name == "store_version":
        return number
    if name == "words" and page in FREE_WORDS:
        return isinstance(ours, str) and bool(ours.strip())
    if name == "value" and number:
        return abs(theirs - ours) <= VALUE + 1e-9
    if number:
        return math.isclose(theirs, ours, rel_tol=1e-9, abs_tol=1e-6)
    return type(theirs) is type(ours) and theirs == ours


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _short(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 120 else text[:117] + "..."


def problems(lines: list[Line], sent: list[Sent], maps: Maps, robot_of: dict[int, str]) -> tuple[list[str], list[str], list[str], int]:
    """Missing, different and extra, each as sentences, and how many lines found what was sent."""
    used: dict[int, Line] = {}
    missing, different, pairs = [], [], []
    observes = {ln.body["attempt_id"] for ln in lines if ln.schema == "hive.goal/v1" and ln.body["kind"] == "observe"}
    at = {(ln.body["attempt_id"], ln.body["state"]): ln.body["at"] for ln in lines if ln.schema == "hive.status/v1"}
    maps.looks = {a: (at[a, "working"], at[a, "completed"]) for a in observes if (a, "working") in at and (a, "completed") in at}
    for line in lines:
        if (wants := expects(line)) is None:
            continue
        early_s = _early(line, lines)
        fits = [s for s in sent if s.index not in used and (s.kind, s.key) == wants and line.t - early_s <= s.t <= line.t + LATE_S]
        found = next((s for s in fits if _numbered(line, s, maps)), fits[0] if fits else None)
        if found is None:
            near = [f"{s.t:.1f}" for s in sent if s.index not in used and (s.kind, s.key) == wants]
            missing.append(f"{_at(line)} {wants[0]} {wants[1]}{' (sent at ' + ', '.join(near) + ')' if near else ''}: {line.note}")
            continue
        used[found.index] = line
        pairs.append((line, found))
        if wanted(line) is not None and (differences := same(line, found, maps)):
            different.append(f"{_at(line)} {wants[0]} {wants[1]}: {'; '.join(differences)}: {line.note}")
    different += _order(pairs, robot_of)
    last = [line for line in lines if expects(line)][-1:]
    maps.end, maps.ends_at = next((made for line, made in pairs if [line] == last), None), lines[-1].t
    maps.last_row = max((made.body["seq"] for _, made in pairs if made.kind in ROW_KINDS), default=None)
    top = _top(lines)
    extra = [f"t {s.t:.1f} {s.kind} {s.key}: {why}" for s in sent if s.index not in used and (why := _not_allowed(s, sent, maps, top))]
    return missing, different, extra, len(pairs)


def _early(line: Line, lines: list[Line]) -> float:
    """How long before its line a thing may be sent.

    PERSON_EARLY, an accepted difference: nothing but the row before it brings a planned person step. The script lets up to
    20 s pass there, the Executive shows the step at once. So the step counts from the row before it.
    """
    wants = expects(line)
    if wants and wants[0] in ROW_KINDS and wants[1].startswith("person_step") and "operator_name" not in wanted(line):
        before = [ln.t for ln in lines if ln.carrier == line.carrier and ln.t < line.t]
        return line.t - max(before, default=line.t) + EARLY_S
    return EARLY_S


def _numbered(line: Line, made: Sent, maps: Maps) -> bool:
    """Several rows have one key, such as the proofs of one task. Then the row with the number of the script is meant."""
    return made.kind not in ROW_KINDS or wanted(line)["seq"] == maps.shown(made.body["seq"])


def _at(line: Line) -> str:
    return f"n {line.n} t {line.t:.1f}"


def _order(pairs: list[tuple[Line, Sent]], robot_of: dict[int, str]) -> list[str]:
    """Rows among themselves and commands to one robot among themselves keep the order of the script."""
    found, earlier = [], {}
    for line, made in pairs:
        group = "rows" if made.kind in ROW_KINDS[:1] else robot_of.get(made.index, "") if made.kind in COMMANDS else None
        if group is None:
            continue
        pairs_before = [pair for pair in earlier.setdefault(group, []) if pair[0].t < line.t]
        before = max(pairs_before, key=lambda pair: pair[1].index, default=None)
        if before and before[1].index > made.index:
            found.append(f"{_at(line)} {made.kind} {made.key}: sent before {before[1].kind} {before[1].key} of line {before[0].n}, "
                         f"the script has it after: {line.note}")
        earlier[group].append((line, made))
    return found


def _top(lines: list[Line]) -> int:
    """The highest number of a row that the script names."""
    bodies = [wanted(line) for line in lines if expects(line) and expects(line)[0] != "world"]
    return max((b.get("seq") or b.get("last_event") or 0 for b in bodies if isinstance(b, dict)), default=0)


def _not_allowed(made: Sent, sent: list[Sent], maps: Maps, top: int) -> str | None:
    """Why something that no line expects is an error; None when it may be sent all the same."""
    why = "no line of the script expects it"
    # AFTER_THE_END: the script stops with its last line and the mission does not. In the script's last moment this holds
    # for what the Executive sends after the last thing that the script expects.
    if made.t > maps.ends_at or (made.t == maps.ends_at and maps.end is not None and made.index > _done(maps.end, sent)):
        return None
    earlier = any(s.index < made.index and (s.kind, s.key) == (made.kind, made.key) for s in sent)
    match made.kind:
        case "grant" | "session":  # a grant renewed, a session repeated after a reconnect
            return None if earlier else why
        case "snapshot":
            return None
        case "row" | "published":
            # The script shows a part of the rows and counts all of them. A row that it does not count moves every number
            # after it, and the next row of the script then differs in `seq`. So only a row after the script's last is open.
            # AFTER_THE_END also holds for the rows that come in the script's last moment, after its last row.
            seq = made.body["seq"]
            after_end = maps.last_row is not None and seq > maps.last_row
            return None if seq in maps.hidden or maps.shown(seq) <= top or after_end else f"the script ends with row {top}"
        case "world":
            return None if _call_allowed(made, sent) else why
    return why


def _done(end: Sent, sent: list[Sent]) -> int:
    """The place of the script's last thing in the order in which the Executive did things: a row is published when it is
    written, and the app reads it later."""
    if end.kind not in ROW_KINDS:
        return end.index
    return next((s.index for s in sent if s.kind == "published" and s.body["seq"] == end.body["seq"]), end.index)


def _call_allowed(made: Sent, sent: list[Sent]) -> bool:
    """A call to shared perception that no line expects."""
    asked = made.key
    if asked.startswith(EXTRA_READS):
        return True
    goal = next((s for s in sent if s.index > made.index and s.kind == "goal"), None)  # the next goal of the Executive
    soon = goal is not None and goal.t - made.t <= LATE_S
    if asked.startswith("propose_pose "):  # a pose that the script leaves out, directly before its goal
        return soon and goal.body["robot_id"] == made.body["robot_id"]
    if asked.startswith("write_plan ") and made.body["plans"] and not made.body["expected"]:
        closed = all(plan["state"] != "active" for plan in made.body["plans"])  # an ended claim, not in the script
        return closed or (soon and all(f".{plan['task_id']}." in goal.body["attempt_id"] for plan in made.body["plans"]))
    return False
