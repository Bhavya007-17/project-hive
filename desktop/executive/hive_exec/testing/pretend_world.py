"""A small pretend world for tests of the Executive: places, distances, and what the sensors would report.

This is a test helper and no second robot software. It knows no mission, no plan and no order of steps: it answers any
question from where things stand. A run in it shows how the Executive thinks and reacts. It shows nothing about real
robots: robots never collide and drive straight lines, sensors never err, a box keeps its name when it moves, and shared
perception is only as much of itself as the Executive asks for.

Sizes and speeds come from contracts/ (the packages, the recorded mission) or carry the word "guess" here.
One fact is a rule of the project and no measurement: a box in the jaws falls to the floor when the rover drives.
"""

import copy
import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from functools import partial
from itertools import combinations
from pathlib import Path

from hive_common import pages

from .. import events as ev
from ..clock import FakeClock
from . import build
from .fakes import SERVICES, FakeWorld
from .shadow import AREA, AREA_WALL_M, PARKED, ZONES, _zone

ROVER, MULE, DRONE = "rover-01", "mule-01", "drone-01"
GRIPPER, DECK = f"{ROVER}/gripper", f"{MULE}/deck"
HALF = {ROVER: (0.20, 0.125), MULE: (0.23, 0.23), DRONE: (0.3334, 0.3334)}  # half length and half width in m: player.FOOTPRINTS, package
BOX_M = 0.127  # contracts/perception/examples, size of a box
STAND_M = 0.49  # contracts/mission/mission.jsonl line 188: from the middle of the rover to the box that it can pick
ARM_AHEAD_M = 0.12  # the same line: the box lies 0.37 m from the arm's base
CLOSE_M = 0.25  # the mule stops this far before its spot and closes the gap itself (hive_exec.rules.DOCK_CLOSE_M)
GAP_M = 0.07  # contracts/mission/mission.jsonl line 217: the gap that a dock ends with
CAMERA_DOWN_RAD = 0.524  # the same file, sensor_pose of the drone's pictures: the front camera looks 30 degrees down
LIDAR_M = 4.0  # guess: how far a LiDAR sees a box on the floor
LIDAR_POINTS = 60  # guess: more than M-pts-min
SIDE_RAD = 0.8  # guess: with `side_reach` off the arm reaches only what lies less than this off the front
CELL_M = 0.5  # guess: how finely the world notes what was looked at
MOVED_M = 0.05  # guess: a box that lies this far from its known place has moved
DECK_SEEN_M = 0.3  # guess: the wrist camera sees the deck when the mule stands this close to the rover
LOOK_EVERY_S = 5  # guess: a robot that stands still reports what it sees after 2 s and then every 5 s


@dataclass
class Body:
    """Where a robot is and how it moves. A robot that is not placed is not on the floor yet: a person still has it."""

    robot_id: str
    x_m: float = 0.0
    y_m: float = 0.0
    yaw_rad: float = 0.0
    z_m: float = 0.0
    placed: bool = True
    flying: bool = False
    speed_mps: float = 0.0
    turn_radps: float = 0.0
    still_s: int = 60
    before: tuple[float, float, float, float] | None = None

    def pose(self) -> tuple[float, float, float, float]:
        return self.x_m, self.y_m, self.z_m, self.yaw_rad

    def ahead(self, distance_m: float) -> tuple[float, float]:
        return self.x_m + distance_m * math.cos(self.yaw_rad), self.y_m + distance_m * math.sin(self.yaw_rad)

    def local(self, x: float, y: float) -> tuple[float, float]:
        """A place as this robot sees it: how far ahead and how far to the left."""
        dx, dy = x - self.x_m, y - self.y_m
        return (dx * math.cos(self.yaw_rad) + dy * math.sin(self.yaw_rad), dy * math.cos(self.yaw_rad) - dx * math.sin(self.yaw_rad))


@dataclass
class Box:
    name: str
    x_m: float
    y_m: float
    color: str = "brown"
    where: str = "floor"  # floor, or the part that has it: rover-01/gripper, mule-01/deck


def limit(package: dict, limit_id: str) -> float:
    return next(entry["max"] for entry in package["limits"] if entry["id"] == limit_id)


class PretendWorld(FakeWorld):
    """WorldPort: the places of robots and boxes, and shared perception as far as the sensors have seen them."""

    def __init__(self, clock: FakeClock, missions_dir: Path, packages: dict[str, dict], boxes: Iterable[Box], *,
                 side_reach: bool = True) -> None:
        super().__init__(clock=clock)
        self.missions_dir, self.packages, self.side_reach = missions_dir, packages, side_reach
        self.sides = ("left", "right", "front")  # where shared perception offers the mule a place at the rover, the first one first
        self.boxes = {box.name: box for box in boxes}
        self.bodies = {ROVER: Body(ROVER), MULE: Body(MULE, y_m=-1.0, placed=False), DRONE: Body(DRONE, y_m=2.5)}
        self.story: list[tuple[float, str]] = []  # what really happened, for a person who reads the run
        self.observations: dict[str, dict] = {}
        self.known: dict[str, dict] = {}  # box on the floor -> its newest LiDAR sighting
        self.beliefs: dict[tuple[str, str], dict] = {}  # (box, color|held_by|on|in) -> newest sighting
        self.bound: set[str] = set()  # boxes that a match has tied to their color
        self.matches: list[dict] = []
        self.lidar: dict[tuple[int, int], float] = {}  # cell -> when it was last looked at
        self.camera: dict[tuple[int, int], float] = {}
        self.zones = [name for name in ZONES if name != AREA]  # the area is made by the mapping lap
        self.places: dict[str, dict] = {}  # robot -> newest observation of its own place
        self._pictures = 0
        self.answers = {service: partial(self._reply, service) for service in SERVICES}

    # What really happens

    def tell(self, words: str) -> None:
        self.story.append((round(self.clock.t, 1), words))

    def held(self) -> Box | None:
        return next((box for box in self.boxes.values() if box.where == GRIPPER), None)

    def loaded(self) -> Box | None:
        return next((box for box in self.boxes.values() if box.where == DECK), None)

    def spot(self, box: Box) -> tuple[float, float, float]:
        """Where a box is now: on the floor, or carried along by the robot that has it."""
        if box.where == GRIPPER:
            return (*self.bodies[ROVER].ahead(STAND_M), 0.3)
        if box.where == DECK:
            return self.bodies[MULE].x_m, self.bodies[MULE].y_m, 0.3
        return box.x_m, box.y_m, BOX_M / 2

    def move(self, robot_id: str, x_m: float, y_m: float, yaw_rad: float, z_m: float = 0.0) -> None:
        """Puts a robot at its place of this second. The rule of the project: a box in the jaws of a rover that drives falls."""
        body = self.bodies[robot_id]
        moved = body.pose() != (x_m, y_m, z_m, yaw_rad)
        body.x_m, body.y_m, body.yaw_rad, body.z_m = x_m, y_m, yaw_rad, z_m
        if robot_id == ROVER and moved:
            if PARKED in self.zones:
                self.zones.remove(PARKED)
            if box := self.held():
                self.drop(box)

    def drop(self, box: Box) -> None:
        box.x_m, box.y_m, _ = self.spot(box)
        box.where = "floor"
        self.tell(f"{box.name} falls out of the jaws and lies at {box.x_m:.2f}, {box.y_m:.2f}.")

    def gap(self) -> float:
        """From the nose of the mule to the outline of the rover."""
        ahead, left = self.bodies[ROVER].local(*self.bodies[MULE].ahead(HALF[MULE][0]))
        return math.hypot(max(0.0, abs(ahead) - HALF[ROVER][0]), max(0.0, abs(left) - HALF[ROVER][1]))

    def under_the_box(self) -> bool:
        """Whether a part of the mule is under the box that the rover holds."""
        box, mule = self.held(), self.bodies[MULE]
        if not box or not mule.placed:
            return False
        held, half = Body("", *self.spot(box)[:2], self.bodies[ROVER].yaw_rad), (BOX_M / 2, BOX_M / 2)
        return _corner_in(held, half, mule, HALF[MULE]) or _corner_in(mule, HALF[MULE], held, half)

    def deck_in_reach(self) -> bool:
        """Whether the arm can set a box on the deck: the nearest spot on the load surface that holds a whole box."""
        rover, mule = self.bodies[ROVER], self.bodies[MULE]
        if not mule.placed:
            return False
        corners = next(fact["value"] for fact in self.packages[MULE]["facts"] if fact["id"] == "deck.load_surface")
        inset = BOX_M / 2
        backs = [HALF[MULE][0] + x for x, _ in corners]  # the surface begins at the open front edge, the mule's nose
        sides = [y for _, y in corners]
        arm = mule.local(*rover.ahead(ARM_AHEAD_M))
        x = min(max(arm[0], min(backs) + inset), max(backs) - inset)
        y = min(max(arm[1], min(sides) + inset), max(sides) - inset)
        if math.dist(arm, (x, y)) > limit(self.packages[ROVER], "arm.reach"):
            return False
        to = mule.yaw_rad
        there = rover.local(mule.x_m + x * math.cos(to) - y * math.sin(to), mule.y_m + x * math.sin(to) + y * math.cos(to))
        return self.side_reach or abs(math.atan2(there[1], there[0] - ARM_AHEAD_M)) <= SIDE_RAD

    def box_in_reach(self, box: Box) -> bool:
        ahead, left = self.bodies[ROVER].local(box.x_m, box.y_m)
        reach = limit(self.packages[ROVER], "arm.reach")
        return box.where == "floor" and ahead > ARM_AHEAD_M and math.hypot(ahead - ARM_AHEAD_M, left) <= reach

    def at_home(self, name: str) -> bool:
        """The world's own word on the mission: the box is on the mule's deck, and the mule stands in home base."""
        box, corners = self.boxes[name], ZONES["home_base"][3]
        x, y, _ = self.spot(box)
        inside = corners[0][0] <= x <= corners[2][0] and corners[0][1] <= y <= corners[2][1]
        return box.where == DECK and inside

    # What the sensors report

    def second(self) -> None:
        """One second has passed: every robot that is on the floor or in the air is placed, and its sensors look."""
        for body in self.bodies.values():
            now = body.pose()
            before = body.before or now
            body.speed_mps = math.dist(now[:3], before[:3])
            body.turn_radps = abs(math.remainder(now[3] - before[3], math.tau))
            body.still_s = 0 if now != before else body.still_s + 1
            body.before = now
        for body in self.bodies.values():
            if not body.placed:
                continue
            self.put(ev.RobotPose(self._robot_pose(body, "")))
            if body.robot_id == ROVER:
                self._scan(body)
            if body.still_s % LOOK_EVERY_S == 2:
                self.place(body.robot_id)
                if body.flying:
                    self.look_down(body)

    def observe(self, kind: str, observer: str, stream: str, filter_id: str, **over: object) -> dict:
        page = {"schema": "hive.observation/v1", "observation_id": f"o{len(self.observations) + 1}", "kind": kind, "observer": observer,
                "stream": stream, "filter": {"filter_id": filter_id, "version": "1.0"}, "trigger": "continuous",
                "captured_at": self.clock.now(), "stored_at": self.clock.now()} | over
        self.observations[page["observation_id"]] = pages.check(page)
        self.put(ev.WorldObservation(copy.deepcopy(page)))
        return page

    def picture(self) -> str:
        self._pictures += 1
        return f"p{self._pictures}"

    def in_hive(self, x: float, y: float, z: float = 0.0, yaw: float | None = None, sigma: float = 0.02) -> dict:
        """A place in the common frame, hive.pose/v1."""
        half_turn = 3.141  # the formats allow no angle above 3.1416
        turned = {} if yaw is None else {"yaw_rad": max(-half_turn, min(half_turn, round(math.remainder(yaw, math.tau), 3))), "sigma_yaw_rad": 0.02 if sigma else 0.0}
        return {"map_session": self.map_session, "x_m": round(x, 3), "y_m": round(y, 3), "z_m": round(z, 3),
                "sigma_x_m": sigma, "sigma_y_m": sigma} | turned

    def _robot_pose(self, body: Body, observation_id: str) -> dict:
        now = self.clock.now()
        return {"robot_id": body.robot_id, "pose": self.in_hive(body.x_m, body.y_m, body.z_m, body.yaw_rad), "state": "good",
                "captured_at": now, "corrected_at": now, "frame_version": 1, "observation_id": observation_id}

    def place(self, robot_id: str) -> dict:
        """The frame keeper's sighting of a robot in this second."""
        seen = self.places.get(robot_id)
        if seen is None or seen["captured_at"] < self.clock.now():
            body, stream = self.bodies[robot_id], {ROVER: "lidar", MULE: "scan", DRONE: "depth"}[robot_id]
            seen = self.observe("pose", robot_id, stream, "frame_keeper", subject=robot_id,
                                pose=self.in_hive(body.x_m, body.y_m, body.z_m, body.yaw_rad))
            self.places[robot_id] = seen
        return seen

    def _mark(self, seen: dict[tuple[int, int], float], sees) -> None:
        corners = ZONES[AREA][3]
        for i in range(math.floor(corners[0][0] / CELL_M) - 1, math.ceil(corners[2][0] / CELL_M) + 1):
            for j in range(math.floor(corners[0][1] / CELL_M) - 1, math.ceil(corners[2][1] / CELL_M) + 1):
                if sees((i + 0.5) * CELL_M, (j + 0.5) * CELL_M):
                    seen[i, j] = self.clock.now()

    def _scan(self, rover: Body) -> None:
        """The rover's LiDAR: boxes on the floor, places that are empty now, and the mule."""
        def near(x: float, y: float) -> bool:
            return math.dist((x, y), (rover.x_m, rover.y_m)) <= LIDAR_M

        self._mark(self.lidar, near)
        if AREA not in self.zones and self.share(AREA) >= pages.entry("executive:margin", "M-coverage")["start"]:
            self.zones.append(AREA)
        rested = rover.still_s % LOOK_EVERY_S == 2
        for box in self.boxes.values():
            old = self.known.get(box.name)
            spot = (old["pose"]["x_m"], old["pose"]["y_m"]) if old else None
            here = box.where == "floor" and (spot is None or math.dist(spot, (box.x_m, box.y_m)) <= MOVED_M)
            if spot and not here and rested and near(*spot):
                self._gone(box.name, *spot)
                old = None
            if box.where == "floor" and near(box.x_m, box.y_m) and (rested or old is None):
                self.known[box.name] = self.observe(
                    "detection", ROVER, "lidar", "box_groups", subject=box.name, track=f"box_groups:{list(self.boxes).index(box.name) + 1}",
                    property="class", value="box", pose=self.in_hive(box.x_m, box.y_m, BOX_M / 2, 0.0, 0.01),
                    size={"length_m": BOX_M, "width_m": BOX_M, "height_m": BOX_M},
                    evidence={"lidar_points": LIDAR_POINTS, "cloud_file": "clouds/pretend.pcd"})
                for relation in ("held_by", "on"):
                    self.beliefs.pop((box.name, relation), None)
        mule = self.bodies[MULE]
        if rested and mule.placed and mule.still_s >= 2 and near(mule.x_m, mule.y_m):
            self.observe("pose", ROVER, "lidar", "robot_outlines", subject=MULE, pose=self.in_hive(mule.x_m, mule.y_m, 0.0, mule.yaw_rad))
            if self.gap() <= DECK_SEEN_M:
                self.look_at_deck()
            if box := self.loaded():
                self.relate(box, "on", DECK, ROVER, stream="lidar", filter_id="relations_lidar", calibration_id="rover_deck_lidar_01",
                            evidence={"lidar_points": LIDAR_POINTS, "cloud_file": "clouds/pretend.pcd"})

    def look_at_deck(self) -> None:
        """The wrist camera of the rover shows what lies on the deck of the mule that stands at it."""
        frame = {"observer": ROVER, "stream": "wrist_camera", "evidence": {"picture_id": self.picture()}}
        if box := self.loaded():
            self.relate(box, "on", DECK, filter_id="relations", calibration_id="wrist_deck_01", **frame)
            return
        mule = self.bodies[MULE]
        self.observe("absence", filter_id="deck_view", subject=DECK, calibration_id="wrist_surface_01",
                     looked_at={"corners": _around(mule.x_m, mule.y_m, 0.15), "recall": 0.95}, **frame)

    def look_at_jaws(self, box: Box) -> dict:
        """The wrist camera shows the box in the jaws, and the LiDAR that the place where it stood is empty."""
        self._gone(box.name, box.x_m, box.y_m)
        return self.relate(box, "held_by", GRIPPER, ROVER, stream="wrist_camera", filter_id="relations", calibration_id="wrist_held_01",
                           evidence={"picture_id": self.picture()})

    def _gone(self, name: str, x: float, y: float) -> None:
        self.observe("absence", ROVER, "lidar", "box_groups", subject=name, evidence={"cloud_file": "clouds/pretend.pcd"},
                     looked_at={"corners": _around(x, y, 0.2), "recall": 0.95})
        self.known.pop(name, None)

    def relate(self, box: Box, relation: str, other: str, observer: str, **over: object) -> dict:
        seen = self.observe("relation", observer, subject=box.name, relation=relation, other=other, **over)
        self.beliefs[box.name, relation] = seen
        if relation in ("on", "held_by"):
            self.beliefs.pop((box.name, "on" if relation == "held_by" else "held_by"), None)
        return seen

    def pixels(self, pose: tuple[float, float, float, float], x: float, y: float, z: float, size_m: float) -> int:
        """How wide a thing would be in a picture of the drone's color stream from that place; 0 when it is outside."""
        card = next(stream for stream in self.packages[DRONE]["streams"] if stream["id"] == "color")
        ahead, left = Body(DRONE, pose[0], pose[1], pose[3]).local(x, y)
        down = pose[2] - z
        depth = ahead * math.cos(CAMERA_DOWN_RAD) + down * math.sin(CAMERA_DOWN_RAD)
        up = ahead * math.sin(CAMERA_DOWN_RAD) - down * math.cos(CAMERA_DOWN_RAD)
        if depth <= 0 or abs(left) > depth * math.tan(card["fov_h_rad"] / 2) or abs(up) > depth * math.tan(card["fov_v_rad"] / 2):
            return 0
        return int(card["width_px"] / 2 / math.tan(card["fov_h_rad"] / 2) * size_m / depth)

    def look_down(self, drone: Body) -> None:
        """One picture of the drone: red things, and what lies on the deck. Red is the one color that has a filter."""
        view, evidence = drone.pose(), {"picture_id": self.picture()}
        self._mark(self.camera, lambda x, y: self.pixels(view, x, y, 0.0, BOX_M) >= 1)
        frame = {"observer": DRONE, "stream": "color", "sensor_pose": _sensor_pose(self.map_session, view)}
        least = pages.entry("executive:margin", "M-px-min")["start"]
        seen = {box.name: wide for box in self.boxes.values() if (wide := self.pixels(view, *self.spot(box), BOX_M)) >= least}
        for name, wide in seen.items():
            box = self.boxes[name]
            x, y, z = self.spot(box)
            tied = name in self.bound
            self.observe("detection", filter_id="depth_pieces", **(frame | {"stream": "depth"}), **({"subject": name} if name in self.known else {}),
                         track=f"depth_pieces:{list(self.boxes).index(name) + 1}", property="class", value="box",
                         pose=self.in_hive(x, y, z), size={"length_m": BOX_M, "width_m": BOX_M, "height_m": BOX_M}, evidence=evidence)
            if box.color == "red":
                red = self.observe("attribute", filter_id="red_patch", **frame, **({"subject": name} if tied else {}), track="red_patch:1",
                                   property="color", value="red", pose=self.in_hive(x, y, z), score=0.95, calibration_id="red_drone_01",
                                   evidence=evidence | {"pixel_box": [100, 100, wide, wide]})
                if tied:
                    self.beliefs[name, "color"] = red
                if box.where == "floor":
                    self._tie(box, red, seen)
            for zone in (n for n in self.zones if n == "home_base" and _inside(n, x, y)):
                self.relate(box, "in", zone, filter_id="relations_depth", calibration_id="drone_deck_01", evidence=evidence, **frame)
            if box.where == DECK:
                self.relate(box, "on", DECK, filter_id="relations_depth", calibration_id="drone_deck_01", evidence=evidence, **frame)
        mule = self.bodies[MULE]
        if self.loaded() is None and mule.placed and self.pixels(view, mule.x_m, mule.y_m, 0.3, BOX_M) >= least:
            self.observe("absence", filter_id="relations_depth", subject=DECK, calibration_id="drone_deck_01", evidence=evidence,
                         looked_at={"corners": _around(mule.x_m, mule.y_m, 0.2), "recall": 0.95}, **frame)

    def _tie(self, box: Box, red: dict, in_picture: dict[str, int]) -> None:
        """Ties the red thing to the nearest box that the LiDAR knows, by the two gates of the lists."""
        start = {name: pages.entry("executive:margin", name)["start"] for name in ("M-gate-bind", "M-gate-bind-ratio", "M-gate-bind-extra")}
        apart = sorted((math.dist((seen["pose"]["x_m"], seen["pose"]["y_m"]), (box.x_m, box.y_m)), name) for name, seen in self.known.items())
        match = {"schema": "hive.match/v1", "match_id": red["observation_id"], "method": "red_spot", "map_session": self.map_session,
                 "color_seen_by": DRONE, "shape_seen_by": ROVER, "red_observation_id": red["observation_id"],
                 "picture_id": red["evidence"]["picture_id"], "captured_at": red["captured_at"], "layout": "waiting",
                 "boxes_in_picture": len(in_picture)}
        if len(in_picture) > 1:
            gaps = [math.dist(self.spot(self.boxes[a]), self.spot(self.boxes[b])) for a, b in combinations(in_picture, 2)]
            match |= {"smallest_gap_m": round(min(gaps), 2), "sigma_gap_m": 0.02}
        if not apart or apart[0][0] > start["M-gate-bind"]:
            self.matches.append(pages.check(match | {"result": "not_visible_to_rover"}))
            return
        first, name = apart[0]
        second = apart[1][0] if len(apart) > 1 else AREA_WALL_M
        clear = second >= first * start["M-gate-bind-ratio"] + start["M-gate-bind-extra"]
        match["nearest"] = {"object": name, "distance_m": round(first, 2), "second_distance_m": round(second, 2), "passed": clear}
        match |= {"result": "bound", "object": name} if clear else {"result": "ambiguous"}
        self.matches.append(pages.check(match))

    # What the Executive and the agents ask

    def _reply(self, service: str, request: dict) -> dict:
        given = getattr(self, f"_{service}", lambda _: {})(request)
        code = given.pop("code", None)
        return given | {"answer": {"store_version": len(self.observations)} | ({"code": code} if code else {})}

    def _open_mission(self, request: dict) -> dict:
        self.mission_id = request["mission_id"]
        return {"folder": str(self._folder())}

    def _close_mission(self, request: dict) -> dict:
        contents = build.example("perception", "mission_folder--red_box_done") | {"mission_id": self.mission_id}
        path = self._folder() / "contents.json"
        path.write_text(json.dumps(contents), "utf-8")
        return {"contents_file": str(path)}

    def _folder(self) -> Path:
        folder = self.missions_dir / self.mission_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _query(self, request: dict) -> dict:
        name = request["name"]
        match request["question"]:
            case "get_zone":
                return {"zones": [_zone(n) for n in self.zones if name in ("", n)]}
            case "get_robot_pose":
                body = self.bodies.get(name)
                return {"robots": [self._robot_pose(body, self.place(name)["observation_id"])] if body and body.placed else []}
            case "get_relations":
                found = [self._object(name)] if name in self.boxes else []
                for thing in found:
                    thing["beliefs"] = [b for b in thing["beliefs"] if request["relation"] in ("", b["relation"])
                                        and request["other"] in ("", b["value"])]
                found = [thing for thing in found if thing["beliefs"]]
            case "find_object":
                oldest = self.clock.now() - (request["max_age_s"] or math.inf)
                fits = [n for n in self.boxes if name in ("", n) and n in self.known and self.known[n]["captured_at"] >= oldest]
                found = [self._object(n) for n in sorted(fits)
                         if not request["color"] or self.beliefs.get((n, "color"), {}).get("value") == request["color"]]
            case _:
                return {}
        return {"objects": found, "find_status": "found" if len(found) == 1 else "ambiguous" if found else "not_seen"}

    def _object(self, name: str) -> dict:
        """A hive WorldObject: what the sensors have said about this box so far."""
        seen = self.known.get(name)
        beliefs = [(b, b.get("property", ""), b.get("relation", ""), b.get("other") or b.get("value")) for b in
                   [*([seen] if seen else []), *(belief for (of, _), belief in self.beliefs.items() if of == name)]]
        last = max((b for b, *_ in beliefs), key=lambda b: b["captured_at"], default=None)
        pose = seen["pose"] if seen else last["pose"] if last and "pose" in last else {}
        return {"name": name, "object_class": "box", "pose": copy.deepcopy(pose), "length_m": BOX_M, "width_m": BOX_M, "height_m": BOX_M,
                "lidar_points": seen["evidence"]["lidar_points"] if seen else 0, "unmet": [], "picture_id": "",
                "beliefs": [{"subject": name, "property": prop, "relation": relation, "value": value, "state": "observed", "confidence": 0.95,
                             "captured_at": b["captured_at"], "age_s": self.clock.now() - b["captured_at"], "derived_by": "",
                             "seen_by": [o["observer"] for o in looks], "observation_ids": [o["observation_id"] for o in looks]}
                            for b, prop, relation, value in beliefs for looks in [self._support(b)]]}

    def _support(self, belief: dict) -> list[dict]:
        """The newest look of every robot that says the same, newest first: a belief names all that it rests on."""
        said = ("subject", "property", "value", "relation", "other")
        looks = {o["observer"]: o for o in self.observations.values() if all(o.get(key) == belief.get(key) for key in said)}
        return sorted(looks.values(), key=lambda o: int(o["observation_id"][1:]), reverse=True)

    def share(self, zone: str, seen_after: float = 0.0) -> float:
        corners = ZONES[zone][3]
        return self._looked(corners[0], corners[2], seen_after)[0]

    def _looked(self, low: tuple[float, float], high: tuple[float, float], seen_after: float) -> tuple[float, float, list[tuple[float, float]]]:
        """The share of an area that was looked at since then, the oldest of these looks, and the places without one."""
        spots = [(x, y) for x in _steps(low[0], high[0]) for y in _steps(low[1], high[1])]
        looks = {spot: max(cells.get((math.floor(spot[0] / CELL_M), math.floor(spot[1] / CELL_M)), 0.0) for cells in (self.lidar, self.camera))
                 for spot in spots}
        seen = [at for at in looks.values() if at > 0 and at >= seen_after]
        return len(seen) / len(spots), min(seen, default=0.0), [spot for spot, at in looks.items() if at <= 0 or at < seen_after]

    def _coverage(self, request: dict) -> dict:
        if request["zone"] and request["zone"] not in ZONES:
            return {"code": "unknown_name"}
        corners = ZONES[request["zone"]][3] if request["zone"] else [(p["x"], p["y"]) for p in request["corners"]]
        grow = request["grow_m"]
        low = min(x for x, _ in corners) - grow, min(y for _, y in corners) - grow
        high = max(x for x, _ in corners) + grow, max(y for _, y in corners) + grow
        share, oldest, unseen = self._looked(low, high, request["seen_after"])
        things = {name: (seen["pose"]["x_m"], seen["pose"]["y_m"]) for name, seen in self.known.items()}
        things |= {body.robot_id: (body.x_m, body.y_m) for body in self.bodies.values() if body.placed and not body.flying}
        inside, outside = [], [AREA_WALL_M]
        for name, (x, y) in things.items():
            if name in request["except_names"]:
                continue
            apart = math.hypot(max(low[0] - x, 0.0, x - high[0]), max(low[1] - y, 0.0, y - high[1]))
            if apart == 0:
                inside.append(name)
            else:
                outside.append(apart)
        return {"seen_share": share, "seen_in_color_share": 0.0, "unseen": [{"x": x, "y": y, "z": 0.0} for x, y in unseen[:5]],
                "is_clear": share == 1.0 and not inside, "inside": sorted(inside), "nearest_m": min(outside), "oldest_look_at": oldest}

    def _match_read(self) -> dict:
        if not self.matches:
            return {"match": {}}
        newest = self.matches[-1]
        looks = [] if newest["result"] == "bound" else self.hover([ROVER, *self.known], 1)
        return {"match": copy.deepcopy(newest), "looks": looks}

    def _match_settle(self, request: dict) -> dict:
        match = next((m for m in self.matches if m["match_id"] == request["match_id"]), None)
        if match is None:
            return {"code": "unknown_name"}
        if request["action"] == "refuse":
            match["layout"] = "failed"
            return {"match": copy.deepcopy(match)}
        if request["action"] == "confirm":
            match |= {"method": "point_and_confirm", "result": "bound", "object": request["object_name"]}
        match["layout"] = "passed"
        red = self.observations[match["red_observation_id"]]
        self.bound.add(match["object"])
        own = ("schema", "observation_id", "kind", "observer", "stream", "filter", "stored_at")
        over = {key: value for key, value in red.items() if key not in own} | {"subject": match["object"]}
        self.beliefs[match["object"], "color"] = self.observe("attribute", DRONE, "color", "red_patch", **over)
        return {"match": copy.deepcopy(match)}

    def _match(self, request: dict) -> dict:
        return self._match_read() if request["action"] == "read" else self._match_settle(request)

    def _run_filter(self, request: dict) -> dict:
        """What the wrist camera of the rover shows now: the box in the jaws, the deck beside it, or the box in front of it."""
        before = len(self.observations)
        held = self.held()
        if request["filter_id"] == "deck_view" and self.gap() <= DECK_SEEN_M:
            self.look_at_deck()
        elif request["filter_id"] == "relations" and held:
            self.look_at_jaws(held)
        elif request["filter_id"] == "wrist_box" and (box := held or next((b for b in self.boxes.values() if self.box_in_reach(b)), None)):
            self.observe("detection", ROVER, "wrist_camera", "wrist_box", subject=box.name, track="wrist_box:1", property="class", value="box",
                         pose=self.in_hive(*self.spot(box)), evidence={"picture_id": self.picture()})
        found = [o for o in list(self.observations.values())[before:] if o["filter"]["filter_id"] in (request["filter_id"], "relations")]
        return {"observations": copy.deepcopy(found)}

    def _propose_pose(self, request: dict) -> dict:
        names = [target["name"] for target in request["targets"]]
        match request["purpose"]:
            case "reach":
                places = self._reach(names[0], request["min_clearance_m"])
            case "beside":
                places = self._beside(names[0])
            case "hover_view":
                places = self.hover(names, request["min_expected"], request["min_clearance_m"])
            case _:
                places = []
        places = places[:request["max_count"]]
        return {"places": places, "code": "ok" if places else "no_pose"}

    def _option(self, robot_id: str, x: float, y: float, z: float, yaw: float, tolerance: float, expected: list[int], reason: str) -> dict:
        body = self.bodies[robot_id]
        return {"robot_id": robot_id, "stream": "color" if expected else "", "pose": self.in_hive(x, y, z, yaw, 0.0), "tolerance_m": tolerance,
                "tolerance_yaw_rad": 0.1, "expected": expected, "clearance_m": 0.3, "path_length_m": round(math.dist((x, y), (body.x_m, body.y_m)), 2),
                "zones_checked": [], "reason": reason}

    def _free(self, x: float, y: float, half_m: float, but: Iterable[str]) -> bool:
        """No known box and no robot stands where a robot of this size would stand."""
        things = {name: (seen["pose"]["x_m"], seen["pose"]["y_m"], BOX_M / 2) for name, seen in self.known.items()}
        things |= {b.robot_id: (b.x_m, b.y_m, max(HALF[b.robot_id])) for b in self.bodies.values() if b.placed and not b.flying}
        return all(math.dist((x, y), place[:2]) > half_m + place[2] for name, place in things.items() if name not in but)

    def _reach(self, name: str, clearance_m: float) -> list[dict]:
        """Where the rover can stand to pick a box: around it, the nearest place first."""
        if name not in self.known:
            return []
        rover, seen = self.bodies[ROVER], self.known[name]["pose"]
        found = []
        for step in range(12):
            yaw = step * math.tau / 12
            x, y = seen["x_m"] - STAND_M * math.cos(yaw), seen["y_m"] - STAND_M * math.sin(yaw)
            if self._free(x, y, HALF[ROVER][0] + clearance_m, (name, ROVER)):
                found.append(self._option(ROVER, x, y, 0.0, yaw, 0.03, [], f"{name} lies {STAND_M - ARM_AHEAD_M:.2f} m from the arm's base."))
        return sorted(found, key=lambda place: math.dist((place["pose"]["x_m"], place["pose"]["y_m"]), (rover.x_m, rover.y_m)))

    def _beside(self, name: str) -> list[dict]:
        """Where the mule can stop before it closes the gap to a robot, nose first, on the sides that this world offers. In front of a
        rover that holds a box it stops earlier: it turns there on the spot, and only its slow approach may bring it under the box."""
        robot = self.bodies[name.split("/")[0]]
        length, width = HALF[robot.robot_id]
        found = []
        for side in self.sides:
            turned, half = {"left": (math.pi / 2, width), "right": (-math.pi / 2, width), "front": (0.0, length)}[side]
            way = robot.yaw_rad + turned
            apart = half + GAP_M + HALF[MULE][0]
            spot = robot.x_m + apart * math.cos(way), robot.y_m + apart * math.sin(way)
            if self._free(*spot, HALF[MULE][0], (MULE, robot.robot_id)):
                stop = apart + CLOSE_M
                if side == "front" and self.held():
                    stop = max(stop, STAND_M + BOX_M / 2 + math.hypot(*HALF[MULE]))
                x, y = robot.x_m + stop * math.cos(way), robot.y_m + stop * math.sin(way)
                found.append(self._option(MULE, x, y, 0.0, way + math.pi, 0.05, [], f"Nose first, on the {side} of {robot.robot_id}."))
        return found

    def _thing(self, name: str) -> tuple[float, float, float, float] | None:
        """Place and size of something that has to be in a picture, as far as it is known."""
        if name.split("/")[0] in self.bodies:
            body = self.bodies[name.split("/")[0]]
            return (body.x_m, body.y_m, 0.2, 2 * min(HALF[body.robot_id])) if body.placed else None
        if name in ZONES:
            corners = ZONES[name][3]
            return (*((corners[0][axis] + corners[2][axis]) / 2 for axis in (0, 1)), 0.0, corners[2][0] - corners[0][0])
        if name in self.known:
            return self.known[name]["pose"]["x_m"], self.known[name]["pose"]["y_m"], BOX_M / 2, BOX_M
        box = self.boxes.get(name)
        return (*self.spot(box), BOX_M) if box and box.where == DECK else None

    def hover(self, names: list[str], least: int, clearance_m: float = 0.0) -> list[dict]:
        """The place in the air from which the smallest of these things is largest in one picture. Empty when none shows all."""
        things = [self._thing(name) for name in names]
        if None in things or not things:
            return []
        middle = [sum(thing[axis] for thing in things) / len(things) for axis in (0, 1)]
        best, found = max(least, 1) - 1, []
        for height in (1.6, 2.2, 2.8):  # the heights of the recorded mission lie between 1.7 and 2.2 m
            for step in range(12):
                for back in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5):
                    yaw = step * math.tau / 12
                    x, y = middle[0] - back * math.cos(yaw), middle[1] - back * math.sin(yaw)
                    if any(math.dist((x, y), thing[:2]) < clearance_m for thing in things):
                        continue
                    expected = [self.pixels((x, y, height, yaw), *thing) for thing in things]
                    if min(expected) > best:
                        best = min(expected)
                        found = [self._option(DRONE, x, y, height, yaw, 0.2, expected, "Everything asked for is in one picture.")]
        return found


def _around(x: float, y: float, half_m: float) -> list[list[float]]:
    return [[round(x + dx * half_m, 3), round(y + dy * half_m, 3)] for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _corner_in(one: Body, its: tuple[float, float], other: Body, half: tuple[float, float]) -> bool:
    """Whether a corner of one outline lies more than a millimeter inside the other one."""
    to, corners = one.yaw_rad, [(x, y) for x in (-its[0], its[0]) for y in (-its[1], its[1])]
    seen = [other.local(one.x_m + x * math.cos(to) - y * math.sin(to), one.y_m + x * math.sin(to) + y * math.cos(to)) for x, y in corners]
    return any(abs(ahead) < half[0] - 0.001 and abs(left) < half[1] - 0.001 for ahead, left in seen)


def _inside(zone: str, x: float, y: float) -> bool:
    corners = ZONES[zone][3]
    return corners[0][0] <= x <= corners[2][0] and corners[0][1] <= y <= corners[2][1]


def _steps(low: float, high: float) -> list[float]:
    count = max(1, math.ceil((high - low) / CELL_M))
    return [low + (i + 0.5) * (high - low) / count for i in range(count)]


def _sensor_pose(map_session: str, pose: tuple[float, float, float, float]) -> dict:
    turn, tilt = pose[3] / 2, CAMERA_DOWN_RAD / 2
    return {"map_session": map_session, "frame_version": 1, "x_m": round(pose[0], 3), "y_m": round(pose[1], 3), "z_m": round(pose[2], 3),
            "qx": round(-math.sin(tilt) * math.sin(turn), 3), "qy": round(math.sin(tilt) * math.cos(turn), 3),
            "qz": round(math.cos(tilt) * math.sin(turn), 3), "qw": round(math.cos(tilt) * math.cos(turn), 3)}
