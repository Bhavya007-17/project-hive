"""The agents and gateways of the pretend world: they take a goal of the Executive, try it, and report what happened.

A test helper, no second robot software: no model thinks here. An agent reads its goal (skills allowed, targets, checks) and
does what makes the checks true, as far as the world lets it. It knows no mission and no order of tasks. It never names a cure:
a hand-up holds what was tried and what is known, nothing else. Nothing here shows how a real robot behaves.

One `yield` of a work step is one second of the world.
"""

import copy
import math
from collections.abc import Iterator

from hive_common import pages

from .. import events as ev
from ..errors import AgentConflict, AgentUnreachable
from ..types import LIVE_ATTEMPT_STATES
from . import build
from .fakes import _Fake
from .pretend_world import AREA, BOX_M, CLOSE_M, DECK, DRONE, GAP_M, GRIPPER, LIDAR_M, MULE, ROVER, ZONES, Body, Box, PretendWorld, limit
from .shadow import PAD

GRIP_S = PLACE_S = 8  # guess: how long the arm works
SETTLE_S = 3  # a look counts from one second after the robot stands (hive_exec.predicates); the sensors look at the second one
FLY_M = 2.0  # contracts/mission/mission.jsonl, height of the search
OPEN_M, CLOSED_M = 0.141, 0.056  # limit gripper.width of the rover's package
NO_USE = ("PRECONDITION_MISSING", "LIMIT_WOULD_BE_EXCEEDED")  # another try by the same robot meets the same facts
Work = Iterator[None]


def start(margin: str) -> float:
    return pages.entry("executive:margin", margin)["start"]


class Miss(Exception):
    """One try went wrong: what was done, the reason code, and the facts that the robot has now."""

    def __init__(self, skill: str, reason: str, words: str, *known: str) -> None:
        super().__init__(words)
        self.skill, self.reason, self.words, self.known = skill, reason, words, known


class Robot:
    """The agent and the gateway of one robot."""

    def __init__(self, body: Body, world: PretendWorld) -> None:
        self.body, self.world, self.package = body, world, world.packages[body.robot_id]
        self.robot_id = body.robot_id
        self.mission_epoch = 0
        self.goals: dict[str, dict] = {}
        self.statuses: dict[str, dict] = {}
        self.proofs: dict[str, dict] = {}
        self.cancels: dict[str, dict] = {}
        self.leases: dict[str, float] = {}  # rights by id, with their end; a right to the deck has none
        self.live: str | None = None
        self.work: Work | None = None
        self.step = ""
        self.over_s: int | None = None  # seconds since the attempt ended whose right to move goes back now
        self.idle_s = 0  # seconds that a drone has hung in the air and could not work
        self.events: list[ev.Event] = []
        self.feed: dict = {"latched": False, "latch_epoch": 1, "stop_state": "none"}
        self.gripped: str | None = None  # the box that the jaws took and have not set down
        self.drove = False  # since then
        self.stuck = False  # it stands where the last way ended
        # What a test can switch on
        self.silent = False
        self.blocked = 0  # so many of the next drives or flights find no way through: the first ends halfway, the others there
        self.slips = 0  # so many of the next grips close empty
        self.pilot_ready = True

    # What the Executive sends

    def refusal(self, goal: dict) -> tuple[str, str] | None:
        """Reason and words when the goal cannot be taken: list executive:reason_code."""
        own = {skill["skill"] for skill in self.package["skills"]}
        if self.live:
            return "busy", f"I am still working on {self.live}."
        if goal["versions"]["package_hash"] != self.package["package_hash"]:
            return "package_mismatch", "The goal was made for another package."
        if goal["mission_epoch"] < self.mission_epoch:
            return "stale_session", "The goal is from an earlier session."
        if lacks := sorted(set(goal["skills_allowed"]) - own):
            return "SKILL_NOT_GRANTED", f"I do not have {', '.join(lacks)}."
        if unknown := [c["pred"] for c in _own(goal, "success") if not hasattr(self, f"_see_{c['pred']}")]:
            return "no_provable_check", f"I cannot prove {', '.join(unknown)}."
        return None

    def take(self, goal: dict) -> dict:
        attempt_id = goal["attempt_id"]
        if attempt_id in self.goals:
            if self.goals[attempt_id] != goal:
                raise AgentConflict(attempt_id)
            return copy.deepcopy(self.statuses[attempt_id])
        no = self.refusal(goal)
        self.goals[attempt_id] = copy.deepcopy(goal)
        if no:
            return self._status(attempt_id, "rejected", reason=no[0], words=no[1])
        self.live, self.work, self.over_s = attempt_id, self._work(goal), None
        return self._status(attempt_id, "submitted")

    def _status(self, attempt_id: str, state: str, **over: object) -> dict:
        page = build.status(attempt_id, state, robot_id=self.robot_id, at=self.world.clock.now(), **over)
        self.statuses[attempt_id] = pages.check(page, "hive.status/v1")
        return copy.deepcopy(page)

    def tell(self, attempt_id: str, state: str, **over: object) -> None:
        self.events.append(ev.AgentStatus(self.robot_id, self._status(attempt_id, state, **over)))
        if state not in LIVE_ATTEMPT_STATES:
            self.live = self.work = None
            self.step, self.over_s = "", 0

    def cancel(self, page: dict) -> dict:
        if page["cancel_id"] not in self.cancels:
            live = self.live == page["attempt_id"]
            self.cancels[page["cancel_id"]] = {"schema": "hive.cancel_answer/v1", "cancel_id": page["cancel_id"], "attempt_id": page["attempt_id"],
                                               "result": "canceling" if live else "already_terminal"}
            if live:
                self.tell(page["attempt_id"], "canceled")
        return copy.deepcopy(self.cancels[page["cancel_id"]])

    def grant(self, page: dict) -> None:
        self.leases[page["grant_id"]] = page.get("expires_mono_s", math.inf)

    def revoke(self, grant_id: str) -> None:
        """The right to move stays listed until the robot stands: a revoke during work ends with the attempt."""
        if not (self.live and _resource(grant_id) == "motion"):
            self.leases.pop(grant_id, None)

    # One second

    def second(self) -> None:
        now = self.world.clock.mono()
        rights = {_resource(grant_id) for grant_id, end in self.leases.items() if end >= now}
        if not self.feed["latched"] and self.live and rights >= set(self.goals[self.live].get("needs", ())):
            self.idle_s = 0
            next(self.work, None)
        elif self.body.flying:
            self.idle_s += 1
            if self.idle_s > limit(self.package, "flight.hover_time"):
                self.world.tell(f"{self.robot_id} has hung in the air for too long and lands where it is.")
                self.body.z_m, self.body.flying, self.idle_s = 0.0, False, 0

    def report(self) -> list[ev.Event]:
        """The feed of the gateway and the heartbeat of the agent, after the news of this second."""
        if self.over_s is not None:
            self.over_s += 1
            if self.over_s > 1:
                self.leases = {g: end for g, end in self.leases.items() if _resource(g) != "motion"}
                self.over_s = None
        news, self.events = self.events, []
        if self.silent:
            return [ev.GatewayState(self.robot_id, self.gateway())]
        return [ev.GatewayState(self.robot_id, self.gateway()), *news, ev.AgentBeat(self.robot_id, self.heartbeat())]

    def heartbeat(self) -> dict:
        about = {"attempt_id": self.live, "step": self.step or "Waiting for the right to move"} if self.live else {}
        if self.body.flying:
            about["hover_left_s"] = max(0.0, limit(self.package, "flight.hover_time") - self.idle_s)
        return pages.check(build.heartbeat(self.robot_id, at=self.world.clock.now(), holding_still=self.body.speed_mps == 0,
                                           grants_held=list(self.leases), **about))

    def hello(self) -> dict:
        beat = self.heartbeat()
        live = [copy.deepcopy(self.statuses[self.live])] if self.live else []
        return pages.check(build.example("executive", "hello--reconnected") | {
            "robot_id": self.robot_id, "runtime_epoch": beat["runtime_epoch"], "started_at": self.world.clock.zero,
            "package_hash": self.package["package_hash"], "last_seq": 0, "live": live, "grants_held": list(self.leases)})

    def gateway(self) -> dict:
        now, body = self.world.clock.now(), self.body
        page = build.gateway(self.robot_id, sent_at=now, measured={"v_mps": round(body.speed_mps, 3), "w_radps": round(body.turn_radps, 3)})
        page = {key: value for key, value in page.items() if key not in ("cause", "stop_id", "rearmed_by")} | self.feed
        if "gripper" in page:
            page["gripper"] = {"gap_m": BOX_M if self.world.held() else OPEN_M, "stalled": self.world.held() is not None, "seen_at": now}
        if "drone" in page:
            page["drone"] |= {"landed_state": "in_air" if body.flying else "on_ground", "armed": body.flying, "height_m": round(body.z_m, 2),
                              "preflight_ok": self.pilot_ready, "preflight_blocked": [] if self.pilot_ready else ["pilot_radio"]}
        return pages.check(page)

    def stop(self, cause: str) -> None:
        self.feed = {"latched": True, "cause": cause, "latch_epoch": self.feed["latch_epoch"] + 1,
                     "stop_state": "holding" if self.body.flying else "confirmed"}

    def rearm(self, by: str) -> None:
        self.feed = {"latched": False, "latch_epoch": self.feed["latch_epoch"] + 1, "stop_state": "none", "rearmed_by": by}

    # Working on a goal

    def _work(self, goal: dict) -> Work:
        """Tries, looks whether the checks hold, tries again, and hands up after the numbers of the list."""
        attempt_id, tried = goal["attempt_id"], []
        self.tell(attempt_id, "working")
        yield
        while True:
            try:
                yield from self._try(goal)
            except Miss as miss:
                tried.append({"approach": self._approach(miss, len(tried)), "reason": miss.reason, "observation_ids": [self._own_place()]})
                self.world.tell(f"{self.robot_id}: {miss.words}")
                if not self._again(goal, miss, len(tried) + len(goal.get("tried", ()))):
                    self.tell(attempt_id, "failed", reason=miss.reason, hand_up={
                        "kind": "failed", "words": miss.words, "tried": tried, "known": list(miss.known), "irreversible_next": False})
                    return
                yield
                continue
            if goal["kind"] == "task":
                self.proofs[attempt_id] = pages.check(self._proof(goal))
                self.events.append(ev.AgentProof(self.robot_id, copy.deepcopy(self.proofs[attempt_id])))
            self.tell(attempt_id, "completed")
            return

    def _ways(self, miss: Miss) -> list[str]:
        """The other ways that the package names for this skill after this reason."""
        ways = next((skill["retry_ways"] for skill in self.package["skills"] if skill["skill"] == miss.skill), [])
        return [way["way"] for way in ways if miss.reason in way.get("after", (miss.reason,))]

    def _approach(self, miss: Miss, spent: int) -> str:
        other = spent - int(start("M-retry-signature"))
        way = self._ways(miss)[other] if 0 <= other < len(self._ways(miss)) else "the usual way"
        return f"{miss.skill}, {way.replace('_', ' ')}"

    def _again(self, goal: dict, miss: Miss, spent: int) -> bool:
        """The same way M-retry-signature times, then another one, M-retry-family tries in all."""
        if miss.reason in NO_USE or miss.reason == "OBJECT_LOST" and "pick" not in goal["skills_allowed"]:
            return False
        return spent < start("M-retry-signature") + min(len(self._ways(miss)), start("M-retry-family") - start("M-retry-signature"))

    def _try(self, goal: dict) -> Work:
        """Does what makes the checks true: what the jaws need first, then the way, then what is done there."""
        checks = {c["pred"]: c["args"] for c in goal.get("success", ()) if not c.get("negate")}
        may, targets = goal["skills_allowed"], goal.get("targets", {})
        box = next((self.world.boxes[name] for name in targets.get("objects", ()) if name in self.world.boxes), None)
        self.anchor = self.world.clock.now()
        self.seen: list[str] = []
        self.hover: str | None = None
        if "take_off" in may and not self.body.flying:
            yield from self._take_off()
        if "held_by" in checks and box and self.world.held() is None:
            self._still_there("hold")
            yield from self._pick(box, may)
        if place := self._place_of(goal, checks):
            yield from self._go(*place)
            self._still_there()
        if "held_by" in checks and box:
            yield
            yield
            self.seen = [self.world.look_at_jaws(box)["observation_id"]]
        if "docked" in checks:
            yield from self._close_in()
        if "on" in checks and box:
            yield from self._place(box)
        if "mapped" in checks:
            yield from self._lap()
        if "located" in checks or "color" in checks:
            yield from self._search(targets.get("find", {}))
        if "landed" in checks:
            yield from self._land()
        yield from self._settle()

    def _place_of(self, goal: dict, checks: dict) -> tuple[float, float, float, float] | None:
        """The place that the goal names, or the middle of the zone that a check names."""
        if "pose_goal" in goal:
            pose = goal["pose_goal"]["pose"]
            return pose["x_m"], pose["y_m"], pose.get("z_m", 0.0), pose["yaw_rad"]
        zone = checks.get("at", ("", ""))[1]
        if zone not in ZONES:
            return None
        corners = ZONES[zone][3]
        return (corners[0][0] + corners[2][0]) / 2, (corners[0][1] + corners[2][1]) / 2, 0.0, self.body.yaw_rad

    def _still_there(self, skill: str = "navigate_to") -> None:
        """A box that the jaws took and that is not in them any more is lost: what happened, and nothing about why or what next."""
        if self.gripped and self.world.held() is None:
            box, self.gripped = self.gripped, None
            raise Miss(skill, "OBJECT_LOST", f"{box} is no longer in my jaws.", f"I had gripped {box}.",
                       "I drove after that." if self.drove else "I have not driven since.", "My jaws are empty now.",
                       f"I stand at {self.body.x_m:.2f}, {self.body.y_m:.2f}.")

    # Moving

    def _go(self, x: float, y: float, z: float, yaw: float, speed: float | None = None) -> Work:
        """Turns, goes in a straight line, turns: the floor of this world has no corners, except around a held box."""
        body, skill = self.body, "fly_to" if self.body.flying else "navigate_to"
        speed = speed or limit(self.package, "flight.speed" if body.flying else "base.speed")
        self.step = f"Going to {x:.2f}, {y:.2f}"
        far = math.dist(body.pose()[:3], (x, y, z))
        ends = [(x, y, z)]
        if self.blocked and far > 0.1:
            self.blocked -= 1
            ends = [body.pose()[:3] if self.stuck else tuple((a + b) / 2 for a, b in zip(body.pose()[:3], (x, y, z), strict=True))]
        self.stuck = ends != [(x, y, z)]
        for to_x, to_y, to_z in ends if self.stuck else [*self._around_the_box(x, y), *ends]:
            if not body.flying and far > 0.01:
                yield from self._turn(math.atan2(to_y - body.y_m, to_x - body.x_m))
            yield from self._straight(to_x, to_y, to_z, speed)
        if self.stuck:
            raise Miss(skill, "PATH_BLOCKED", f"Something stands on my way to {x:.2f}, {y:.2f}.",
                       f"I stand at {body.x_m:.2f}, {body.y_m:.2f}.", "The way in front of me is not free.")
        yield from self._turn(yaw)
        self.anchor = self.world.clock.now()

    def _around_the_box(self, x: float, y: float) -> list[tuple[float, float, float]]:
        """The corner on the way of the mule from behind a rover to the place in front of the box that it holds."""
        rover = self.world.bodies[ROVER]
        ahead, left = rover.local(self.body.x_m, self.body.y_m)
        front, side = rover.local(x, y)
        if self.robot_id != MULE or not self.world.held() or front <= abs(side) or ahead >= front:
            return []
        side, to = math.copysign(front, left), rover.yaw_rad
        return [(rover.x_m + front * math.cos(to) - side * math.sin(to), rover.y_m + front * math.sin(to) + side * math.cos(to), 0.0)]

    def _turn(self, yaw: float) -> Work:
        rate = 1.0 if self.body.flying else limit(self.package, "base.turn_rate")  # guess for the drone: its package has no turn rate
        while abs(left := math.remainder(yaw - self.body.yaw_rad, math.tau)) > 0.001:
            self._move(self.body.x_m, self.body.y_m, self.body.yaw_rad + max(-rate, min(rate, left)), self.body.z_m)
            yield

    def _straight(self, x: float, y: float, z: float, speed: float) -> Work:
        while (left := math.dist(self.body.pose()[:3], (x, y, z))) > 0.001:
            share = min(1.0, speed / left)
            at = [a + (b - a) * share for a, b in zip(self.body.pose()[:3], (x, y, z), strict=True)]
            self._move(at[0], at[1], self.body.yaw_rad, at[2])
            yield

    def _move(self, x: float, y: float, yaw: float, z: float) -> None:
        self.world.move(self.robot_id, x, y, math.remainder(yaw, math.tau), z)
        self.drove = True

    def _settle(self) -> Work:
        """Stands until the sensors have looked once from here."""
        self.step = "Looking"
        for _ in range(SETTLE_S):
            yield

    def _lap(self) -> Work:
        """Drives through the area until all of it has been seen."""
        low, _, high, _ = ZONES[AREA][3]
        edge = LIDAR_M / 2
        for x, y in ((high[0] - edge, low[1] + edge), (high[0] - edge, high[1] - edge), (low[0] + edge, high[1] - edge), (low[0] + edge, low[1] + edge)):
            yield from self._go(x, y, 0.0, self.body.yaw_rad)
            self._still_there()

    def _close_in(self) -> Work:
        """The last piece of a dock: straight ahead until the gap is right."""
        self.step = "Closing the gap"
        if self.world.gap() > CLOSE_M + 3 * GAP_M:
            raise Miss("dock_to", "PRECONDITION_MISSING", f"{ROVER} is not in front of me.", f"The gap is {self.world.gap():.2f} m.")
        x, y = self.body.ahead(self.world.gap() - GAP_M)
        yield from self._straight(x, y, 0.0, limit(self.package, "dock.speed"))
        self.anchor = self.world.clock.now()

    # The arm

    def _pick(self, box: Box, may: list[str]) -> Work:
        self.step = f"Gripping {box.name}"
        if not self.world.box_in_reach(box) and "navigate_to" in may:
            if not (places := self.world._reach(box.name, 0.0)):
                raise Miss("pick", "OBJECT_NOT_FOUND", f"I do not know where {box.name} is.")
            spot = places[0]["pose"]
            yield from self._go(spot["x_m"], spot["y_m"], 0.0, spot["yaw_rad"])
            yield from self._settle()
        if "pick" not in may:
            raise Miss("pick", "PRECONDITION_MISSING", f"{box.name} is not in my jaws, and this goal does not let me grip.", "My jaws are empty.")
        if not self.world.box_in_reach(box):
            raise Miss("pick", "OBJECT_NOT_FOUND", f"{box.name} is not where it was.", "My jaws are empty.",
                       f"I stand at {self.body.x_m:.2f}, {self.body.y_m:.2f}.")
        for _ in range(GRIP_S):
            yield
        if self.slips:
            self.slips -= 1
            raise Miss("pick", "GRASP_FAILED", f"The gripper closed empty at {box.name}.", f"{box.name} is still in its place.", "My jaws are empty.")
        box.where, self.anchor = GRIPPER, self.world.clock.now()
        self.gripped, self.drove = box.name, False
        self.world.tell(f"{ROVER} holds {box.name}.")
        yield
        self.world.look_at_jaws(box)

    def _place(self, box: Box) -> Work:
        self.step = f"Setting {box.name} on the deck"
        self._still_there("place")
        if self.world.held() is not box:
            raise Miss("place", "PRECONDITION_MISSING", f"{box.name} is not in my jaws.", "My jaws are empty.")
        if not self.world.deck_in_reach():
            raise Miss("place", "LIMIT_WOULD_BE_EXCEEDED", "The deck is out of the reach of my arm.", f"{box.name} is in my jaws.",
                       f"My arm reaches {limit(self.package, 'arm.reach')} m.")
        if self.world.loaded():
            raise Miss("place", "PRECONDITION_MISSING", "Something lies on the deck already.", f"{box.name} is in my jaws.")
        for _ in range(PLACE_S):
            yield
        box.where, self.anchor, self.gripped = DECK, self.world.clock.now(), None
        self.world.tell(f"{ROVER} sets {box.name} on the deck of {MULE}.")
        yield
        yield
        self.world.look_at_deck()

    # Flying

    def _take_off(self) -> Work:
        if not self.pilot_ready:
            raise Miss("take_off", "PRECONDITION_MISSING", "The check before the flight did not pass: pilot_radio.", "I stand on the floor.")
        self.step, self.body.flying = "Taking off", True
        yield from self._straight(self.body.x_m, self.body.y_m, FLY_M, limit(self.package, "flight.vertical_speed"))
        self.anchor = self.world.clock.now()

    def _search(self, find: dict) -> Work:
        """Looks from place to place until the thing is in a picture, then hangs where it sees it best."""
        low, _, high, _ = ZONES[AREA][3]
        views = [(x, y, side * math.pi / 2) for x in (low[0] + 2, (low[0] + high[0]) / 2, high[0] - 2)
                 for y in (low[1] + 1.5, high[1] - 1.5) for side in range(4)]
        for number, (x, y, yaw) in enumerate(views, 1):
            yield from self._go(x, y, FLY_M, yaw)
            yield from self._settle()
            if self._sees(find):
                break
        else:
            raise Miss("search_area", "OBJECT_NOT_FOUND", f"I saw no {find.get('color', '')} {find.get('class', 'thing')} from {number} places.",
                       f"Boxes that are known in the area: {len(self.world.known)}.")
        seen = self._sees(find)["pose"]
        near = min(self.world.known, key=lambda n: math.dist((self.world.known[n]["pose"]["x_m"], self.world.known[n]["pose"]["y_m"]),
                                                            (seen["x_m"], seen["y_m"])), default=None)
        if near and (places := self.world.hover([near], int(start("M-px-min")))):
            pose = places[0]["pose"]
            yield from self._go(pose["x_m"], pose["y_m"], pose["z_m"], pose["yaw_rad"])

    def _sees(self, find: dict) -> dict | None:
        """The newest red thing in a picture since the drone hangs here."""
        return self._newest(kind="attribute", observer=DRONE, value=find.get("color", "red"))

    def _land(self) -> Work:
        if self.body.flying:
            corners = ZONES[PAD][3]
            x, y = (corners[0][0] + corners[2][0]) / 2, (corners[0][1] + corners[2][1]) / 2
            yield from self._go(x, y, self.body.z_m, 0.0)
            yield from self._straight(x, y, 0.0, limit(self.package, "flight.vertical_speed"))
            self.body.flying = False
        self.anchor = self.world.clock.now()

    # Proving

    def _own_place(self) -> str:
        return self.world.place(self.robot_id)["observation_id"]

    def _newest(self, **wanted: object) -> dict | None:
        """The newest observation since the last anchor whose fields are these."""
        return next((o for o in reversed(self.world.observations.values())
                     if o["captured_at"] >= self.anchor + 1 and all(o.get(key) == value for key, value in wanted.items())), None)

    def _proof(self, goal: dict) -> dict:
        checks = []
        for check in _own(goal, "success"):
            holds, evidence, numbers = getattr(self, f"_see_{check['pred']}")(check["args"], check.get("negate", False))
            evidence = [e for e in evidence if e]
            verdict = "unproven" if not evidence else "proved" if holds else "failed"
            words = {} if verdict == "proved" else {"words": f"{check['pred']} does not hold for {check['args'][0]}."}
            checks.append({"check": check, "verdict": verdict, "anchor_at": self.anchor, "evidence": evidence} | numbers | words)
        verdicts = {entry["verdict"] for entry in checks}
        verdict = "failed" if "failed" in verdicts else "unproven" if "unproven" in verdicts else "proved"
        return {"schema": "hive.proof/v1", "attempt_id": goal["attempt_id"], "robot_id": self.robot_id, "verdict": verdict, "checks": checks}

    def _read(self, field: str, sensor: str) -> dict:
        return {"state_read": field, "robot_id": self.robot_id, "sensor": sensor, "captured_at": self.world.clock.now()}

    def _look(self, seen: dict | None) -> dict | None:
        if seen is None:
            return None
        picture = {"has_picture": True} if "picture_id" in seen.get("evidence", {}) else {}
        return {"observation_id": seen["observation_id"], "robot_id": seen["observer"], "sensor": seen["stream"], "captured_at": seen["captured_at"]} | picture

    def _see_still(self, args: list, negate: bool) -> tuple:
        speed = self.body.speed_mps
        return speed <= 0.005, [self._read("measured.v_mps", "odometry")], {"value": speed, "limit": 0.005, "unit": "m/s"}

    def _see_mapped(self, args: list, negate: bool) -> tuple:
        share, least = self.world.share(args[0]), start("M-coverage")
        seen = {"world_answer": f"coverage@{len(self.world.observations)}", "robot_id": ROVER, "sensor": "lidar", "captured_at": self.world.clock.now()}
        return share >= least, [seen], {"value": round(share, 2), "limit": least, "unit": "share"}

    def _see_at(self, args: list, negate: bool) -> tuple:
        goal = self.goals[self.live]
        x, y, z, _ = self._place_of(goal, {"at": args})
        far = math.dist(self.body.pose()[:3], (x, y, z))
        return far <= start("M-at-tol"), [self._look(self.world.place(self.robot_id))], {"value": round(far, 2), "limit": start("M-at-tol"), "unit": "m"}

    def _see_landed(self, args: list, negate: bool) -> tuple:
        corners = ZONES[args[1]][3]
        far = math.dist((self.body.x_m, self.body.y_m), ((corners[0][0] + corners[2][0]) / 2, (corners[0][1] + corners[2][1]) / 2))
        seen = [self._read("drone.landed_state", "landed_state"), self._look(self.world.place(self.robot_id))]
        return not self.body.flying and far <= 0.5, seen, {"value": round(far, 2), "limit": 0.5, "unit": "m"}

    def _see_refound(self, args: list, negate: bool) -> tuple:
        seen = self._newest(kind="detection", observer=self.robot_id, subject=args[0])
        return True, [self._look(seen)], {}

    def _see_docked(self, args: list, negate: bool) -> tuple:
        rover, gap = self.world.bodies[ROVER], self.world.gap()
        seen = self.world.observe("pose", MULE, "scan", "scan_outlines", subject=f"{ROVER}/base", trigger="on_demand",
                                  pose=self.world.in_hive(rover.x_m, rover.y_m, 0.0, rover.yaw_rad, 0.005))
        low, high = start("M-deck-gap")
        return low <= gap <= high, [self._look(seen)], {"value": round(gap, 3), "limit": high, "unit": "m"}

    def _see_held_by(self, args: list, negate: bool) -> tuple:
        box = self.world.held()
        gap = BOX_M if box else OPEN_M
        seen = self.world.observations.get(self.seen[0]) if self.seen else None
        holds = (box is None) if negate else box is not None and box.name == args[0]
        looks = [self._read("gripper.gap_m", "gripper"), *([] if negate else [self._look(seen)])]
        return holds, looks, {"value": gap, "limit": 0.128, "unit": "m"}

    def _see_empty(self, args: list, negate: bool) -> tuple:
        return True, [self._look(self._newest(kind="absence", observer=self.robot_id, subject=args[0].split(".last_spot")[0]))], {}

    def _see_located(self, args: list, negate: bool) -> tuple:
        seen = self._newest(kind="attribute", observer=DRONE)
        return True, [self._look(seen)], {"value": seen["pose"]["sigma_x_m"] if seen else 0.0, "limit": start("M-sigma-object"), "unit": "m"}

    def _see_color(self, args: list, negate: bool) -> tuple:
        seen = self._newest(kind="attribute", observer=DRONE, value=args[1])
        return True, [self._look(seen)], {"value": seen["score"] if seen else 0.0, "limit": 0.9, "unit": "score"}

    def _see_class(self, args: list, negate: bool) -> tuple:
        return True, [self._look(self._newest(kind="detection", observer=DRONE, value=args[1]))], {}


def _own(goal: dict, part: str) -> list[dict]:
    """The checks that the agent has to prove itself."""
    return [check for check in goal.get(part, ()) if check["prover"] == "self"]


def _resource(grant_id: str) -> str:
    return grant_id.rsplit("-", 1)[0]


class PretendAgents(_Fake):
    """AgentsPort: hands each message to the agent of its robot, after a look at its format."""

    def __init__(self, robots: dict[str, Robot]) -> None:
        super().__init__()
        self.robots = robots

    async def start(self, robot_ids: list[str], put) -> None:
        self.put = put

    async def stop(self) -> None:
        self.put = None

    def _robot(self, robot_id: str) -> Robot:
        if self.robots[robot_id].silent:
            raise AgentUnreachable(f"{robot_id} does not answer.")
        return self.robots[robot_id]

    async def put_attempt(self, robot_id: str, goal: dict) -> dict:
        self._note("put_attempt", robot_id, pages.check(goal, "hive.goal/v1"))
        return self._robot(robot_id).take(goal)

    async def get_attempt(self, robot_id: str, attempt_id: str) -> tuple[dict | None, dict | None]:
        robot = self._robot(robot_id)
        return copy.deepcopy((robot.statuses.get(attempt_id), robot.proofs.get(attempt_id)))

    async def live_attempts(self, robot_id: str, mission_id: str) -> list[dict]:
        robot = self._robot(robot_id)
        return [copy.deepcopy(robot.statuses[robot.live])] if robot.live else []

    async def cancel(self, robot_id: str, cancel: dict) -> dict:
        self._note("cancel", robot_id, pages.check(cancel, "hive.cancel/v1"))
        return self._robot(robot_id).cancel(cancel)

    async def answer(self, robot_id: str, answer: dict) -> None:
        self._note("answer", robot_id, pages.check(answer, "hive.answer/v1"))
        self._robot(robot_id)

    async def put_grant(self, robot_id: str, grant: dict) -> None:
        self._note("put_grant", robot_id, pages.check(grant, "hive.grant/v1"))
        self._robot(robot_id).grant(grant)

    async def revoke(self, robot_id: str, grant_id: str) -> None:
        self._note("revoke", robot_id, grant_id)
        self._robot(robot_id).revoke(grant_id)

    async def put_session(self, robot_id: str, session: dict) -> None:
        self._note("put_session", robot_id, pages.check(session, "hive.session/v1"))
        self._robot(robot_id).mission_epoch = session["mission_epoch"]
