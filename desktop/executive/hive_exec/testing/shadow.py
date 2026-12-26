"""Stand-ins that play the mission script: the robots between its lines, shared perception and the agents.

Nothing here compares anything. Each port tells `note` what the Executive sent, and a caller may leave `note` out.
"""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from hive_common import pages

from .. import events as ev
from ..clock import FakeClock
from ..errors import AgentConflict
from ..ports import Put
from ..types import LIVE_ATTEMPT_STATES
from . import build
from .fakes import FakeWorld
from .script import Line, is_call, kind, service

Note = Callable[..., None]  # kind, key, body of one thing that the Executive sent, and the robot when the body does not name it
AHEAD_S = 5.0  # an answer of the script is used when its line is at most this far ahead
BEHIND_S = 2.0  # a line this far back still answers; an older one is the answer to a question that never came
RECEIPT_AHEAD_S = 13.0  # the Executive may send up to 12 s before the script; the script's receipt follows its own goal
BEAT_S = 1.0  # an agent sends a heartbeat every second: the script shows the one after an attempt 1.0 s after its last status
BOX_FREE_M, AREA_WALL_M, SEEN_SHARE = 0.62, 2.4, 0.97  # the floor check of the script's arena: notes for the player
PAD, AREA, PARKED = "landing_pad", "search_area", "rover-01.parked"
ZONES = {  # name -> type, source, robot, corners. The script names its zones and never draws them; these hold what it puts in them
    "home_base": ("parking", "declared", "", [(-0.8, -1.8), (0.8, -1.8), (0.8, 3.2), (-0.8, 3.2)]),
    "home_base.slot_mule": ("parking", "declared", "mule-01", [(-0.4, -1.3), (0.4, -1.3), (0.4, -0.7), (-0.4, -0.7)]),
    PARKED: ("keep_out", "stated_margin", "rover-01", [(-0.4, -0.4), (0.4, -0.4), (0.4, 0.4), (-0.4, 0.4)]),
    PAD: ("parking", "stated_margin", "drone-01", [(-0.4, 2.1), (0.4, 2.1), (0.4, 2.9), (-0.4, 2.9)]),
    AREA: ("search", "observed", "", [(-1.5, -2.5), (6.5, -2.5), (6.5, 3.5), (-1.5, 3.5)]),
}
LATER = (PAD, AREA)  # shared perception makes the pad when the drone has seen it, and the area during the mapping lap


def _quiet(kind_: str, key: str, body: Any, robot_id: str = "") -> None:
    """Nobody listens."""


def question(service_: str, request: dict) -> str:
    """What a call to shared perception asks, without the fields that only tune it. Two calls with one question are the same call."""
    match service_:
        case "query":
            parts = [request["question"], request["name"] or request["object_class"], request["color"], request["relation"], request["other"]]
        case "propose_pose":
            parts = [request["robot_id"], request["purpose"]]
        case "match":
            parts = [request["action"]]
        case "write_plan":
            plans = [f"{p['kind']} {p['robot_id']} {p['task_id']} {p['state']}" for p in request["plans"]]
            parts = [*plans, *(f"expected {e['attempt_id']}" for e in request["expected"])]
        case "coverage":
            parts = [request["zone"] or "corners"]
        case "run_filter":
            parts = [request["filter_id"], request["robot_id"]]
        case "open_mission" | "close_mission":
            parts = [request["mission_id"]]
        case _:
            parts = [str(request.get("robot_id", ""))]
    return " ".join([service_, *(p for p in parts if p)])


class RobotShadow:
    """Keeps one robot alive between the lines: it repeats the newest heartbeat and the newest feed of the script."""

    def __init__(self, robot_id: str) -> None:
        self.robot_id = robot_id
        self.beat: dict = build.heartbeat(robot_id)
        self.feed: dict = build.gateway(robot_id)
        self.held: list[str] = []  # the rights as the Executive names them
        self.statuses: dict[str, dict] = {}
        self.proofs: dict[str, dict] = {}
        self.needs: dict[str, list[str]] = {}  # attempt -> the rights that its goal needs
        self._rearm_by: str | None = None
        self._take_off: str | None = None  # the attempt of a take-off that the feed does not show yet
        self._over: float | None = None  # when the attempt ended whose right to move the next heartbeat gives back

    def take(self, line: Line) -> None:
        """A line about this robot changes what it repeats: feed, heartbeat, hello, status, proof, take-off and re-arm."""
        body = line.body
        match line.schema:
            case "hive.gateway_state/v1":
                self.feed = copy.deepcopy(body)
                if self.beat.get("mode", body["mode"]) != body["mode"]:  # the agent reads who has the robot from this feed
                    self.beat["mode"] = body["mode"]
                flight = body.get("drone", {})
                if flight.get("landed_state") == "on_ground" and not flight.get("armed", True):
                    self.beat["holding_still"] = True  # motors off on the floor; pilot-takes-over shows no heartbeat after line 309
            case "hive.heartbeat/v1":
                self.beat = copy.deepcopy(body)  # the rights it holds are the shadow's own count: the Executive may give one earlier
                self._give_back(body["at"], said=not any(_resource(grant_id) == "motion" for grant_id in body["grants_held"]))
            case "hive.hello/v1" if body["runtime_epoch"] == self.beat["runtime_epoch"]:  # the same run connects again
                self.statuses |= {status["attempt_id"]: copy.deepcopy(status) for status in body["live"]}
            case "hive.hello/v1":
                self.beat = build.heartbeat(self.robot_id) | {"runtime_epoch": body["runtime_epoch"]}
                self.held, self.statuses, self.proofs, self._over = [], {}, {}, None  # a new run knows nothing of the old one
            case "hive.status/v1":
                self.statuses[body["attempt_id"]] = copy.deepcopy(body)
                if body["state"] not in LIVE_ATTEMPT_STATES and any(_resource(grant_id) == "motion" for grant_id in self.held):
                    self._over = body["at"]
                self._fly()
            case "hive.proof/v1":
                self.proofs[body["attempt_id"]] = copy.deepcopy(body)
            case "hive.flight_command/v1" if body["kind"] == "take_off":
                self._take_off = body["attempt_id"]
                self._fly()
            case "hive.rearm_request/v1":
                self._rearm_by = body["by"]
            case "hive.gateway_answer/v1" if line.carrier.endswith("/rearm") and body["accepted"]:
                link = self.feed["link"] | ({"state": "ok"} if self.feed["link"]["state"] == "back" else {})  # "back" waits for this
                self.feed = {k: v for k, v in self.feed.items() if k != "cause"} | {
                    "latched": False, "latch_epoch": body["latch_epoch"], "stop_state": "none", "link": link,
                    **({"rearmed_by": self._rearm_by} if self._rearm_by else {})}

    def _fly(self) -> None:
        """A drone is in the air from its take-off on. The script often shows no feed of it before the one after the landing."""
        if self.statuses.get(self._take_off or "", {}).get("state", "submitted") != "submitted":  # its attempt has begun here too
            self.feed["drone"] = self.feed["drone"] | {"landed_state": "in_air", "armed": True}
            self._take_off = None

    def _give_back(self, at: float, said: bool = False) -> None:
        """An agent gives the right to move back when its attempt is over, and says so in its next heartbeat."""
        if self._over is not None and (said or at - self._over >= BEAT_S):
            self.held, self._over = [grant_id for grant_id in self.held if _resource(grant_id) != "motion"], None

    def waits(self, line: Line) -> bool:
        """An agent cannot speak of an attempt before it has the goal, nor work on it before it has the rights of the goal."""
        body = line.body
        if line.schema not in ("hive.status/v1", "hive.proof/v1"):
            return False
        if body["attempt_id"] not in self.needs:
            return True
        have = {_resource(grant_id) for grant_id in self.held}
        return body.get("state") == "working" and any(need not in have for need in self.needs[body["attempt_id"]])

    def granted(self, grant_id: str) -> None:
        if grant_id not in self.held:
            self.held.append(grant_id)

    def gave_back(self, grant_id: str) -> None:
        """A revoke. An agent with an open attempt ends that first and lists the right to move until then (see _give_back)."""
        working = any(status["state"] in LIVE_ATTEMPT_STATES for status in self.statuses.values())
        if grant_id in self.held and not (working and _resource(grant_id) == "motion"):
            self.held.remove(grant_id)

    def heartbeat(self, at: float) -> dict:
        self._give_back(at)
        return copy.deepcopy(self.beat) | {"at": at, "grants_held": list(self.held)}

    def gateway(self, at: float) -> dict:
        """The newest feed, sent again at `at`. A gateway with a link reads the jaws anew for every feed."""
        feed = copy.deepcopy(self.feed)
        if "gripper" in feed and feed["link"]["state"] == "ok":
            feed["gripper"]["seen_at"] += at - feed["sent_at"]
        return feed | {"sent_at": at}

    def events(self, t: float) -> list[ev.Event]:
        """One heartbeat and one feed with the time t."""
        at = FakeClock(t=t).now()
        return [ev.AgentBeat(self.robot_id, self.heartbeat(at)), ev.GatewayState(self.robot_id, self.gateway(at))]


def _resource(grant_id: str) -> str:
    return grant_id.rsplit("-", 1)[0]


class _Recorded:
    """The lines of the script that answer the Executive, each used once."""

    def __init__(self, lines: list[Line], clock: FakeClock) -> None:
        self.lines, self.clock, self.used = lines, clock, set()

    def t(self) -> float:
        return self.clock.now() - FakeClock().now()

    def next(self, fits: Callable[[Line], bool], ahead_s: float = AHEAD_S) -> Line | None:
        now = self.t()
        for index, line in enumerate(self.lines):
            if index not in self.used and now - BEHIND_S <= line.t <= now + ahead_s and fits(line):
                self.used.add(index)
                return line
        return None


class ScriptAgents:
    """AgentsPort: receipts and cancel answers come from the script. What the script leaves out, an agent of the pages answers."""

    def __init__(self, lines: list[Line], clock: FakeClock, shadows: dict[str, RobotShadow], note: Note = _quiet) -> None:
        self._recorded, self.clock, self.shadows, self.note = _Recorded(lines, clock), clock, shadows, note
        self.goals: dict[str, dict] = {}
        self.cancels: dict[str, tuple[dict, dict]] = {}  # cancel_id -> the cancel and its answer
        self.answers: dict[str, dict] = {}  # answer_id -> the answer
        self._listed: tuple[float, list[dict]] = (-1.0, [])
        self.put: Put | None = None

    async def start(self, robot_ids: list[str], put: Put) -> None:
        self.put = put

    async def stop(self) -> None:
        self.put = None

    def _answer(self, carrier: str, ahead_s: float = AHEAD_S) -> Any:
        line = self._recorded.next(lambda ln: kind(ln) == "answer" and ln.carrier == carrier, ahead_s)
        return copy.deepcopy(line.body) if line else None

    async def put_attempt(self, robot_id: str, goal: dict) -> dict:
        self.note("goal", goal["attempt_id"], pages.check(goal, "hive.goal/v1"))
        attempt_id, shadow = goal["attempt_id"], self.shadows[robot_id]
        if attempt_id in self.goals:  # the same goal again gets the status that the agent has by now
            if self.goals[attempt_id] != goal:
                raise AgentConflict(attempt_id)
            return copy.deepcopy(shadow.statuses[attempt_id])
        self.goals[attempt_id] = copy.deepcopy(goal)
        shadow.needs[attempt_id] = list(goal["needs"])
        status = self._answer(f"PUT /v1/attempts/{attempt_id}", RECEIPT_AHEAD_S) or build.status(
            attempt_id, "submitted", robot_id=robot_id, at=self.clock.now())
        shadow.statuses[attempt_id] = status
        return copy.deepcopy(status)

    async def get_attempt(self, robot_id: str, attempt_id: str) -> tuple[dict | None, dict | None]:
        shadow = self.shadows[robot_id]
        return copy.deepcopy((shadow.statuses.get(attempt_id), shadow.proofs.get(attempt_id)))

    async def live_attempts(self, robot_id: str, mission_id: str) -> list[dict]:
        if (listed := self._answer(f"GET /v1/attempts?mission={mission_id}&live=true")) is not None:
            self._listed = (self.clock.t, listed)  # one line holds the lists of all agents that were asked in this moment
        if self._listed[0] == self.clock.t:
            return [copy.deepcopy(status) for status in self._listed[1] if status["robot_id"] == robot_id]
        return [copy.deepcopy(s) for s in self.shadows[robot_id].statuses.values() if s["state"] in LIVE_ATTEMPT_STATES]

    async def cancel(self, robot_id: str, cancel: dict) -> dict:
        self.note("cancel", cancel["attempt_id"], pages.check(cancel, "hive.cancel/v1"), robot_id)
        cancel_id, attempt_id = cancel["cancel_id"], cancel["attempt_id"]
        if cancel_id in self.cancels:
            if self.cancels[cancel_id][0] != cancel:
                raise AgentConflict(cancel_id)
            return copy.deepcopy(self.cancels[cancel_id][1])
        status = self.shadows[robot_id].statuses.get(attempt_id)
        result = "canceling" if status is None or status["state"] in LIVE_ATTEMPT_STATES else "already_terminal"
        answer = self._answer(f"POST /v1/attempts/{attempt_id}/cancel") or {"schema": "hive.cancel_answer/v1", "result": result}
        answer |= {"cancel_id": cancel_id, "attempt_id": attempt_id}
        self.cancels[cancel_id] = (copy.deepcopy(cancel), answer)
        return copy.deepcopy(answer)

    async def answer(self, robot_id: str, answer: dict) -> None:
        self.note("answer", answer["attempt_id"], pages.check(answer, "hive.answer/v1"), robot_id)
        if self.answers.setdefault(answer["answer_id"], copy.deepcopy(answer)) != answer:
            raise AgentConflict(answer["answer_id"])

    async def put_grant(self, robot_id: str, grant: dict) -> None:
        self.note("grant", grant["grant_id"], pages.check(grant, "hive.grant/v1"))
        self.shadows[robot_id].granted(grant["grant_id"])

    async def revoke(self, robot_id: str, grant_id: str) -> None:
        self.note("revoke", grant_id, None, robot_id)
        self.shadows[robot_id].gave_back(grant_id)

    async def put_session(self, robot_id: str, session: dict) -> None:
        self.note("session", f"{robot_id} {session['mission_epoch']} {str(session['suspended']).lower()}",
                  pages.check(session, "hive.session/v1"))


class ScriptWorld(FakeWorld):
    """WorldPort: answers with the script's own answer where it has one, else from what the script has published by then.

    `made_up` lists the calls that the script does not answer.
    """

    def __init__(self, lines: list[Line], clock: FakeClock, missions_dir: Path, note: Note = _quiet) -> None:
        super().__init__(clock=clock)
        self._recorded, self.missions_dir, self.note = _Recorded(lines, clock), missions_dir, note
        self.lines = lines
        self.observations: dict[str, dict] = {}
        self.objects: dict[str, dict] = {}  # name -> WorldObject, as an answer of the script gave it
        self.poses: dict[str, dict] = {}  # robot -> RobotPose
        self.places: dict[str, dict] = {}  # robot -> the place that its frame keeper publishes
        self.arrivals = _arrivals(lines)
        self.last_match: dict = {}
        self.zones = [name for name in ZONES if name not in LATER]
        self.made_up: list[tuple[float, str]] = []

    # What the script publishes

    def hear(self, line: Line) -> list[ev.Event]:
        """Keeps a line of shared perception and gives the events that the Executive gets from it."""
        body = line.body
        if is_call(line):
            self._keep(service(line), body["request"], body["answer"])
            return []
        match service(line):
            case "observations" | "observe":
                self.observations[body["observation_id"]] = body
                if body.get("value") == PAD:
                    self._make(PAD)
                found: list[ev.Event] = [ev.WorldObservation(copy.deepcopy(body))]
                if body["kind"] == "pose" and body.get("subject") == body.get("observer") and "pose" in body:
                    self.poses[body["subject"]] = pose = _robot_pose(body)
                    self.places[body["subject"]] = body["pose"]
                    found.append(ev.RobotPose(copy.deepcopy(pose)))
                return found
            case "robot_poses":
                self.poses[body["robot_id"]], self.places[body["robot_id"]] = body, body["pose"]
                return [ev.RobotPose(copy.deepcopy(body))]
            case "changes":
                return [*self._drives_off(body), ev.WorldChange(copy.deepcopy(body))]
            case "views":
                return [ev.WorldView(copy.deepcopy(body))]
        return []

    def _keep(self, service_: str, request: dict, answer: dict) -> None:
        if service_ == "query":
            for found in answer.get("objects", []):
                if found.get("pose"):
                    self.objects[found["name"]] = found
        elif service_ == "match" and answer.get("match"):
            self.last_match = answer["match"]
        elif service_ == "coverage" and request["zone"] == AREA:
            self._make(AREA)  # the first answer about it comes when the lap has made it

    def _make(self, zone: str) -> None:
        if zone not in self.zones:
            self.zones.append(zone)

    def _drives_off(self, change: dict) -> list[ev.Event]:
        """The area around the parked rover goes when it drives its lap. The script leaves that out; its first change comes in the lap."""
        if PARKED not in self.zones:
            return []
        self.zones.remove(PARKED)
        gone = {"seq": change["seq"] - 1, "store_version": change["store_version"] - 1, "kind": "retracted", "thing": "entity", "name": PARKED}
        return [ev.WorldChange(copy.deepcopy(change) | gone)]

    # What the Executive asks

    async def call(self, service_: str, request: dict) -> dict:
        self.note("world", question(service_, request), request)
        wanted = question(service_, request)
        line = self._recorded.next(lambda ln: kind(ln) == "world" and is_call(ln) and ln.from_.startswith("executive.")
                                   and service(ln) == service_ and question(service_, ln.body["request"]) == wanted)
        if line:
            given = copy.deepcopy(line.body["answer"])
            if service_ == "run_filter":  # the script writes "see the next line": the looks follow the call
                rest = self.lines[self.lines.index(line) + 1:]
                count = next((i for i, ln in enumerate(rest) if not ln.carrier.endswith("/observe")), len(rest))
                given["observations"] = [copy.deepcopy(ln.body) for ln in rest[:count]]
            self._keep(service_, request, given)
        else:
            given = self._from_store(service_, request)
            self.made_up.append((self._recorded.t(), wanted))
        self.answers[service_] = lambda _: self._local(service_, request, given)
        return await super().call(service_, request)

    def _local(self, service_: str, request: dict, given: dict) -> dict:
        """The place that only this run has: the folder of the mission."""
        if service_ == "open_mission":
            return given | {"folder": str(self._folder(request["mission_id"]))}
        return given

    def _folder(self, mission_id: str) -> Path:
        folder = self.missions_dir / mission_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def saved(self, contents: dict) -> None:
        """Shared perception has closed the mission's files: their list lies in the folder (line `file contents.json`)."""
        (self._folder(contents["mission_id"]) / "contents.json").write_text(json.dumps(contents), "utf-8")

    def stands(self, robot_id: str) -> list[ev.Event]:
        """Where a robot stands when its attempt is over: the frame keeper's topic, which the script shows once (line 29).

        The script names that place only as the start of the path that its Executive writes next for the robot.
        """
        now = self._recorded.t()
        for line in (ln for ln in self.lines if ln.t >= now):
            if line.schema == "hive.goal/v1" and line.body["robot_id"] == robot_id:
                break
            paths = line.body["request"]["plans"] if kind(line) == "world" and is_call(line) and service(line) == "write_plan" else []
            for path in paths:
                if (path["kind"], path["state"], path["robot_id"]) == ("path", "active", robot_id):
                    self.made_up.append((now, f"robot_poses {robot_id}"))
                    self.places[robot_id] = path["poses"][0]
                    return self.keeper([robot_id])
        return []

    def keeper(self, robot_ids: list[str]) -> list[ev.Event]:
        """The frame keeper's topic between the lines: each robot's place again, with the time of now.

        Such a pose names no log entry (RobotPose.msg), so no proof can rest on it: a proof asks the store, which holds only
        the script's own observations.
        """
        at, seen_at = self.clock.now(), {}
        for arrival in [a for a in self.arrivals if a[0] <= at and a[1] in robot_ids]:
            self.arrivals.remove(arrival)
            seen_at[arrival[1]], _, self.places[arrival[1]] = arrival
        return [ev.RobotPose({"robot_id": robot_id, "pose": copy.deepcopy(self.places[robot_id]), "state": "good",
                              "captured_at": seen_at.get(robot_id, at), "corrected_at": seen_at.get(robot_id, at), "frame_version": 1,
                              "observation_id": ""})
                for robot_id in robot_ids if robot_id in self.places]

    def _placed(self, robot_id: str) -> dict:
        """The store's newest place of a robot.

        After a Resume the script's Executive counts on the place of every robot, and the script shows only some of them: the
        frame keeper's topic is "shown once" (line 29). Until the script's row fresh_look, a robot whose place the script does
        not show in that time has its old place with the time of now and no log entry.
        """
        pose, now = copy.deepcopy(self.poses[robot_id]), self._recorded.t()
        resumed = max((ln.t for ln in self.lines if ln.carrier.endswith("/mission/resume") and ln.t <= now), default=None)
        looked = next((ln.t for ln in self.lines if resumed is not None and ln.t >= resumed and _is_row(ln, "fresh_look")), None)
        if looked is None or now > looked + AHEAD_S or pose["captured_at"] > self.clock.zero + resumed:
            return pose
        if any(resumed < ln.t <= looked and _own_place(ln) == robot_id for ln in self.lines):
            return pose  # the script shows the new place a moment later: the Executive waits for it
        return pose | {"captured_at": self.clock.now(), "corrected_at": self.clock.now(), "observation_id": ""}

    def _from_store(self, service_: str, request: dict) -> dict:
        match service_:
            case "query":
                return self._query(request)
            case "coverage":
                return self._coverage(request)
            case "propose_pose":
                return self._propose(request)
            case "match":
                return {"match": copy.deepcopy(self.last_match)}
            case "since":
                return {"changes": [], "more": False}
        return {}

    def _query(self, request: dict) -> dict:
        name, heard = request["name"], list(self.observations.values())
        match request["question"]:
            case "get_zone":
                return {"zones": [_zone(n) for n in self.zones if name in ("", n)]}
            case "get_robot_pose":
                return {"robots": [self._placed(name)] if name in self.poses else []}
            case "get_relations":
                seen = [o for o in heard if o["kind"] == "relation" and o["subject"] == name
                        and request["relation"] in ("", o["relation"]) and request["other"] in ("", o["other"])]
                newest = {(o["relation"], o["other"]): o for o in sorted(seen, key=lambda o: o["captured_at"])}
                beliefs = [self._belief(o) for o in newest.values()]
                return {"find_status": "found" if beliefs else "not_seen",
                        "objects": [self._object(name) | {"beliefs": beliefs}] if beliefs else []}
            case "find_object":
                names = [name] if name else sorted(n for n, o in self.objects.items() if o["object_class"] == request["object_class"])
                found = [self._object(n) for n in names if n in self.objects]
                status = "found" if len(found) == 1 else "ambiguous" if found else "not_seen"
                return {"find_status": status, "objects": found}
        return {}

    def _object(self, name: str) -> dict:
        """A thing as the script answered it last, with the place, the time and the source of its newest sighting."""
        found = copy.deepcopy(self.objects.get(name) or {"name": name})
        seen = [o for o in self.observations.values() if o["kind"] == "detection" and o.get("subject") == name and "pose" in o]
        if seen:
            newest = max(seen, key=lambda o: o["captured_at"])
            found["pose"] = found.get("pose", {}) | newest["pose"]
            for belief in found.get("beliefs", []):
                if (belief["property"], belief["value"]) == (newest["property"], newest["value"]) and belief["captured_at"] < newest["captured_at"]:
                    belief |= {"captured_at": newest["captured_at"], "seen_by": [newest["observer"]],
                               "observation_ids": [newest["observation_id"], *belief["observation_ids"]]}
                    found["lidar_points"] = newest["evidence"].get("lidar_points", 0)
        for belief in found.get("beliefs", []):
            belief["age_s"] = max(0.0, self.clock.now() - belief["captured_at"])
        return found

    def _belief(self, seen: dict) -> dict:
        relation = seen["kind"] == "relation"
        return {"subject": seen["subject"], "property": "" if relation else seen["property"], "relation": seen.get("relation", ""),
                "value": seen["other"] if relation else seen["value"], "state": "observed", "confidence": 0.95,
                "captured_at": seen["captured_at"], "age_s": max(0.0, self.clock.now() - seen["captured_at"]),
                "seen_by": [seen["observer"]], "observation_ids": [seen["observation_id"]], "derived_by": ""}

    def _coverage(self, request: dict) -> dict:
        boxes = sorted(name for name, found in self.objects.items() if found["object_class"] == "box")
        if request["zone"] == "search_area":
            return {"seen_share": SEEN_SHARE, "inside": boxes, "nearest_m": AREA_WALL_M, "unseen": [], "is_clear": False}
        return {"seen_share": 1.0, "inside": [], "nearest_m": BOX_FREE_M, "is_clear": True}

    def _propose(self, request: dict) -> dict:
        """The script leaves a question for a place out now and then. The goal that follows shows which place was given."""
        now, robot_id = self._recorded.t(), request["robot_id"]
        goal = next((ln.body for ln in self.lines if ln.schema == "hive.goal/v1" and ln.t >= now - BEHIND_S
                     and ln.body["robot_id"] == robot_id), None)
        if goal is None or "pose_goal" not in goal:
            return {}
        wanted = goal["pose_goal"]
        return {"places": [{"robot_id": robot_id, "stream": request["stream"], "pose": wanted["pose"],
                            "tolerance_m": wanted["tolerance_m"], "tolerance_yaw_rad": wanted["tolerance_yaw_rad"], "expected": [],
                            "clearance_m": request["min_clearance_m"], "path_length_m": 0.0, "zones_checked": [], "reason": ""}]}


def _robot_pose(seen: dict) -> dict:
    """The RobotPose that shared perception publishes for a robot's own sighting of its place."""
    return {"robot_id": seen["subject"], "pose": seen["pose"], "state": "good", "captured_at": seen["captured_at"],
            "corrected_at": seen["captured_at"], "frame_version": 1, "observation_id": seen["observation_id"]}


def _arrivals(lines: list[Line]) -> list[tuple[float, str, dict]]:
    """When and where a robot comes to stand for a look. The script shows its place only once it stands there, together with the
    look; the time of the arrival is the anchor of the check `at` in the Executive's proof."""
    seen = {ln.body["observation_id"]: ln.body for ln in lines if ln.schema == "hive.observation/v1"}
    checks = [(ln.body["robot_id"], made) for ln in lines if _is_row(ln, "proof") for made in ln.body["message"]["checks"]]
    return [(made["anchor_at"], robot_id, seen[made["evidence"][0]["observation_id"]]["pose"]) for robot_id, made in checks
            if made["check"]["pred"] == "at" and made["check"]["prover"] == "executive" and made["evidence"]]


def _own_place(line: Line) -> str | None:
    """The robot whose frame keeper reports its own place in this line."""
    body = line.body
    own = line.schema == "hive.observation/v1" and body["kind"] == "pose" and body["subject"] == body["observer"]
    return body["subject"] if own else None


def _is_row(line: Line, event: str) -> bool:
    return line.schema == "hive.log_event/v1" and line.body["event"] == event


def _zone(name: str) -> dict:
    zone_type, source, robot_id, corners = ZONES[name]
    return {"name": name, "zone_type": zone_type, "source": source, "margin_id": "", "robot_id": robot_id,
            "corners": [{"x": x, "y": y, "z": 0.0} for x, y in corners], "z_min_m": 0.0, "z_max_m": 0.0}
