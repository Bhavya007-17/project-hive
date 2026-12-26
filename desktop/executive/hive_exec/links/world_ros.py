"""Shared perception over ROS 2. The names, types and queues are in contracts/perception/topics.json.

The only module that imports rclpy, and only when it is used: ROS 2 exists only on the desktop.
"""

import asyncio
import contextlib
import json
import logging
import math
import re
import threading
import time
from collections.abc import Callable
from importlib import import_module
from typing import Any

from hive_common import pages

from .. import events, rules
from ..errors import WorldDown
from ..ports import Put

log = logging.getLogger(__name__)

NODE = "hive_executive"
DOMAIN = 42  # the Hive bus, "bus" in topics.json
WORLD = "/hive/world/"
ROWS = "/hive/executive/events"  # contracts/executive/topics.json
ROWS_DEPTH = 1000  # the same
SNAPSHOT = "/hive_rec_snapshot/snapshot"

# The services that the Executive calls, by "called_by" in topics.json.
SERVICES = ("query", "get_view", "can_see", "since", "watch", "propose_pose", "coverage", "write_plan", "match",
            "open_mission", "close_mission", "run_filter")
# Topic: package, message type, how many messages the queue keeps.
TOPICS = {"changes": ("hive_interfaces", "Change", 100), "robot_poses": ("hive_interfaces", "RobotPose", 10),
          "observations": ("std_msgs", "String", 100), "views": ("hive_interfaces", "View", 20)}

NO_PLACE_AGAIN_S = 60.0  # one line a minute for each robot or box without a place, however often its record comes; chosen
READY_LOOK_S = 0.02  # how often a call looks whether its service has appeared; chosen, a guess

_JSON_FIELDS = {"observations": "hive.observation/v1", "match": "hive.match/v1"}  # text fields that hold pages
_SEQUENCE = re.compile(r"sequence<(.+?)(?:, \d+)?>")
_NOT_KNOWN = math.nan  # PoseInHive.msg: "NaN means not known"


# --- messages and dicts ---

def _class(type_: str, kind: str = "msg") -> type:
    package, name = type_.split("/")
    return getattr(import_module(f"{package}.{kind}"), name)


def _srv(service: str) -> type:
    return _class("hive_interfaces/" + "".join(word.capitalize() for word in service.split("_")), "srv")


def _ros_time(seconds: float) -> Any:
    # A float holds today's time to about a quarter of a microsecond, so digits below that would be noise.
    sec, micros = divmod(round(seconds * 1e6), 1_000_000)
    return _class("builtin_interfaces/Time")(sec=sec, nanosec=micros * 1000)


def _fill(message: Any, fields: dict, *, whole: bool) -> Any:
    """Writes a dict into a message. `whole`: every field must be given, as in the .srv file."""
    types = message.get_fields_and_field_types()
    if extra := set(fields) - set(types):
        raise ValueError(f"{type(message).__name__} has no field {sorted(extra)}.")
    if whole and (missing := set(types) - set(fields)):
        raise ValueError(f"{type(message).__name__} needs the field {sorted(missing)}.")
    if "sigma_x_m" in types:  # PoseInHive: what the dict leaves out is not known, and 0 would say "exact"
        fields = {name: _NOT_KNOWN for name, type_ in types.items() if type_ == "double"} | fields
    for name, value in fields.items():
        if name in _JSON_FIELDS:
            value = [_to_text(page) for page in value] if types[name] == "sequence<string>" else _to_text(value)
        setattr(message, name, _to_value(types[name], value))
    return message


def _to_text(page: dict) -> str:
    return json.dumps(page, ensure_ascii=False) if page else ""


def _to_value(type_: str, value: Any) -> Any:
    if inner := _SEQUENCE.fullmatch(type_):
        return [_to_value(inner[1], each) for each in value]
    if type_ == "builtin_interfaces/Time":
        return _ros_time(value)
    if "/" in type_:
        return _fill(_class(type_)(), value, whole=False)
    if type_ in ("float", "double"):
        return float(value)
    return value


def to_ros(service: str, request: dict) -> Any:
    """The request message of a service. ValueError for a field too many or too few; a nested part may leave fields out."""
    return _fill(_srv(service).Request(), request, whole=True)


def from_ros(message: Any) -> dict:
    """A message as a dict, field by field: a time becomes seconds, a JSON text becomes what it says. A number of a pose
    that is not known is left out, as in hive.pose/v1; in other places it stays NaN. ValueError for a bad JSON text.

    An endless number of a pose is left out as well: it says as little as NaN about where the thing is."""
    types = message.get_fields_and_field_types()
    found = {name: _from_value(name, type_, getattr(message, name)) for name, type_ in types.items()}
    if "sigma_x_m" in types:
        found = {name: value for name, value in found.items() if not isinstance(value, float) or math.isfinite(value)}
    return found


def _from_text(text: str) -> Any:
    """What a JSON text says. ValueError also for NaN, Infinity and a number too large to be one: Python reads them,
    the pages let them pass as numbers, and a time or a share that is no number would then be compared as if it were one."""
    found = json.loads(text)
    json.dumps(found, allow_nan=False)
    return found


def _from_value(name: str, type_: str, value: Any) -> Any:
    if name in _JSON_FIELDS:
        return [_from_text(text) for text in value] if type_ == "sequence<string>" else _from_text(value or "{}")
    if inner := _SEQUENCE.fullmatch(type_):
        return [_from_value("", inner[1], each) for each in value]
    if type_ == "builtin_interfaces/Time":
        return round(value.sec + value.nanosec / 1e9, 6)
    if "/" in type_:
        return from_ros(value)
    if type_ == "float":
        # float32 reads back as 0.8999999761581421; seven digits give the 0.9 that the sender meant, so limits hold.
        return float(f"{value:.7g}")
    return value


def _check_pages(answer: dict) -> None:
    for name, page_name in _JSON_FIELDS.items():
        found = answer.get(name) or []
        for page in found if isinstance(found, list) else [found]:
            pages.check(page, page_name)


_PLACED = ("robots", "objects", "looks", "places", "could_look")  # fields of the answers whose entries have a pose


def _has_place(record: dict) -> bool:
    """A pose without x or y is no pose. Nothing in the Executive has to look for that again."""
    return "x_m" in record["pose"] and "y_m" in record["pose"]


# --- the port ---

class RosWorld:
    """Node `hive_executive` on the Hive bus. ROS 2 runs in a thread of its own; events reach `put` in the event loop."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._no_place: dict[str, float] = {}  # robot or box -> steady time of the last line about it

    async def start(self, put: Put) -> None:
        import rclpy
        from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
        from rclpy.qos import DurabilityPolicy, QoSProfile
        from rclpy.signals import SignalHandlerOptions

        self._loop = asyncio.get_running_loop()
        self._put = put
        self._context = rclpy.Context()
        # The web server of the Executive handles the signals, not ROS 2.
        rclpy.init(context=self._context, domain_id=DOMAIN, signal_handler_options=SignalHandlerOptions.NO)
        self._node = rclpy.create_node(NODE, context=self._context)
        self._clients = {name: self._node.create_client(_srv(name), WORLD + name) for name in SERVICES}
        self._snapshot = self._node.create_client(_class("rosbag2_interfaces/Snapshot", "srv"), SNAPSHOT)
        self._rows = self._node.create_publisher(
            _class("std_msgs/String"), ROWS, QoSProfile(depth=ROWS_DEPTH, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        makers: dict[str, Callable[[Any], events.Event | None]] = {
            "changes": lambda message: events.WorldChange(from_ros(message)),
            "robot_poses": lambda message: events.RobotPose(pose) if self._placed([pose := from_ros(message)]) else None,
            "observations": lambda message: events.WorldObservation(
                pages.check(_from_text(message.data), "hive.observation/v1")),
            "views": lambda message: events.WorldView(from_ros(message)),
        }
        for name, (package, type_, depth) in TOPICS.items():
            self._node.create_subscription(_class(f"{package}/{type_}"), WORLD + name, self._reader(name, makers[name]),
                                           QoSProfile(depth=depth))  # reliable is the default of rclpy
        self._executor = SingleThreadedExecutor(context=self._context)
        self._executor.add_node(self._node)

        def spin() -> None:
            with contextlib.suppress(ExternalShutdownException):  # how rclpy says that stop() was called
                self._executor.spin()

        self._thread = threading.Thread(target=spin, name=NODE, daemon=True)
        self._thread.start()

    def _placed(self, records: list[dict]) -> list[dict]:
        """The records that say where their thing is. The others are dropped here, before anything counts on their place."""
        for record in records:
            if not _has_place(record):
                name, now = record.get("robot_id") or record.get("name", ""), time.monotonic()
                if now - self._no_place.get(name, -math.inf) >= NO_PLACE_AGAIN_S:
                    self._no_place[name] = now
                    log.warning("Dropped a place of %s without x or y.", name)
        return [record for record in records if _has_place(record)]

    def _reader(self, topic: str, make: Callable[[Any], events.Event | None]) -> Callable[[Any], None]:
        def read(message: Any) -> None:  # runs in the thread of ROS 2
            try:
                event = make(message)
            except ValueError as error:
                log.warning("Dropped a bad message on %s%s: %s", WORLD, topic, error)
                return
            if event is not None:
                self._loop.call_soon_threadsafe(self._put, event)
        return read

    async def stop(self) -> None:
        if self._thread:
            await asyncio.to_thread(self._close)
            self._thread = None

    def _close(self) -> None:
        # The thread must have left its loop before the node and the executor lose what it works on.
        self._context.shutdown()
        self._thread.join()
        self._node.destroy_node()
        self._executor.shutdown()

    async def call(self, service: str, request: dict) -> dict:
        client, message = self._clients[service], to_ros(service, request)
        limit = rules.CLOSE_TIMEOUT_S if service == "close_mission" else rules.WORLD_TIMEOUT_S
        try:
            async with asyncio.timeout(limit):
                while not client.service_is_ready():  # a request that is sent before that is lost
                    await asyncio.sleep(READY_LOOK_S)
                reply = await self._send(client, message)
        except TimeoutError as error:
            raise WorldDown(f"Shared perception did not answer {service} within {limit:g} s.") from error
        try:
            answer = from_ros(reply)
            _check_pages(answer)
        except ValueError as error:
            log.warning("Dropped a bad answer to %s%s: %s", WORLD, service, error)
            raise WorldDown(f"Shared perception sent a bad answer to {service}: {error}") from error
        if request.get("question") == "get_relations":
            return answer  # it asks how things relate; "the gripper holds it" counts also while the place is not known
        return answer | {name: self._placed(answer[name]) for name in _PLACED if name in answer}

    async def _send(self, client: Any, message: Any) -> Any:
        answered = self._loop.create_future()

        def settle(sent: Any) -> None:
            if answered.done():  # the caller has given up
                return
            if sent.exception():
                answered.set_exception(sent.exception())
            else:
                answered.set_result(sent.result())

        sent = client.call_async(message)
        sent.add_done_callback(lambda done: self._loop.call_soon_threadsafe(settle, done))
        try:
            return await answered
        finally:
            client.remove_pending_request(sent)

    def publish_row(self, row: dict) -> None:
        text = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        self._rows.publish(_class("std_msgs/String")(data=text))

    def snapshot(self) -> None:
        if not self._snapshot.service_is_ready():
            log.warning("The last minute of raw data was not saved: %s is not there.", SNAPSHOT)
            return
        sent = self._snapshot.call_async(_class("rosbag2_interfaces/Snapshot", "srv").Request())
        # The recorder may write for as long as at the end of a mission.
        self._loop.call_later(rules.CLOSE_TIMEOUT_S, self._judge_snapshot, sent)

    def _judge_snapshot(self, sent: Any) -> None:
        if not sent.done():
            self._snapshot.remove_pending_request(sent)
            log.warning("%s did not answer. The last minute of raw data may be lost.", SNAPSHOT)
        elif sent.exception() or not sent.result().success:
            log.warning("The recorder could not save the last minute of raw data.")
