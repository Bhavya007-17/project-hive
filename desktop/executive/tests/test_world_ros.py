import array
import ast
import asyncio
import json
import math
import struct
import sys
import threading
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

import hive_exec
from hive_common import pages
from hive_exec import events, rules, worldq
from hive_exec.errors import WorldDown
from hive_exec.links import world_ros
from hive_exec.links.world_ros import RosWorld, from_ros, to_ros
from hive_exec.testing import build

PERCEPTION = pages.FOLDER / "perception"
TOPICS = {entry["name"]: entry for entry in json.loads((PERCEPTION / "topics.json").read_text("utf-8"))}
MISSION = [json.loads(line) for line in (pages.FOLDER / "mission/mission.jsonl").read_text("utf-8").splitlines()]
SERVICES = {"query": "Query", "get_view": "GetView", "can_see": "CanSee", "free_spot": "FreeSpot", "since": "Since",
            "watch": "Watch", "propose_pose": "ProposePose", "coverage": "Coverage", "write_plan": "WritePlan",
            "match": "Match", "open_mission": "OpenMission", "close_mission": "CloseMission", "observe": "Observe",
            "run_filter": "RunFilter"}


# --- stand-ins for the classes that ROS 2 makes from the .msg and .srv files ---

ROS_NAMES = {"float32": "float", "float64": "double", "bool": "boolean", "Time": "builtin_interfaces/Time"}
PYTHON = {"float": float, "double": float, "boolean": bool, "string": str}


def ros_type(written: str) -> str:
    """A type as a .msg file writes it, in the words of get_fields_and_field_types()."""
    if written.endswith("[]"):
        return f"sequence<{ros_type(written[:-2])}>"
    name = ROS_NAMES.get(written, written)
    return f"hive_interfaces/{name}" if name[0].isupper() else name


def zero(type_: str):
    if type_.startswith("sequence<"):
        return []
    if "/" in type_:
        package, name = type_.split("/")
        return getattr(sys.modules[f"{package}.msg"], name)()
    return PYTHON.get(type_, int)()


class Message:
    """Takes only the exact Python type for each field, as the real classes do, and keeps a float32 as short as it is."""

    types: dict[str, str] = {}

    def __init__(self, **fields) -> None:
        for name, type_ in self.types.items():
            setattr(self, name, fields.get(name, zero(type_)))

    @classmethod
    def get_fields_and_field_types(cls) -> dict[str, str]:
        return dict(cls.types)

    def __setattr__(self, name: str, value) -> None:
        type_ = self.types[name]
        if type_.startswith("sequence<"):
            inner = type_[9:-1]
            assert isinstance(value, list) and all(type(each) is type(zero(inner)) for each in value), (name, value)
            value = array.array("I", value) if inner == "uint32" else value
        else:
            assert type(value) is type(zero(type_)), (name, value)
            value = struct.unpack("f", struct.pack("f", value))[0] if type_ == "float" else value
        object.__setattr__(self, name, value)


def message_class(name: str, text: str) -> type[Message]:
    lines = (line.split("#")[0].split() for line in text.splitlines())
    return type(name, (Message,), {"types": {line[1]: ros_type(line[0]) for line in lines if line}})


@pytest.fixture
def ros_classes(monkeypatch):
    """hive_interfaces from the files in contracts/, and the few messages of ROS 2 that they use."""
    def module(name: str, classes: dict) -> None:
        made = ModuleType(name)
        vars(made).update(classes)
        monkeypatch.setitem(sys.modules, name, made)

    def service(path: Path) -> SimpleNamespace:
        request, response = path.read_text("utf-8").split("\n---\n")
        return SimpleNamespace(Request=message_class(f"{path.stem}_Request", request),
                               Response=message_class(f"{path.stem}_Response", response))

    module("builtin_interfaces.msg", {"Time": message_class("Time", "int32 sec\nuint32 nanosec")})
    module("std_msgs.msg", {"String": message_class("String", "string data")})
    module("geometry_msgs.msg", {
        "Point32": message_class("Point32", "float32 x\nfloat32 y\nfloat32 z"),
        "Point": message_class("Point", "float64 x\nfloat64 y\nfloat64 z"),
        "Quaternion": message_class("Quaternion", "float64 x\nfloat64 y\nfloat64 z\nfloat64 w"),
        "Pose": message_class("Pose", "geometry_msgs/Point position\ngeometry_msgs/Quaternion orientation")})
    module("rosbag2_interfaces.srv", {"Snapshot": SimpleNamespace(
        Request=message_class("Snapshot_Request", ""), Response=message_class("Snapshot_Response", "bool success"))})
    module("hive_interfaces.msg", {p.stem: message_class(p.stem, p.read_text("utf-8")) for p in PERCEPTION.glob("msg/*.msg")})
    module("hive_interfaces.srv", {p.stem: service(p) for p in PERCEPTION.glob("srv/*.srv")})


def sample(cls: type[Message], count: list[int]) -> dict:
    """A dict with another value in every field, so that two fields that change places would show."""
    def value(name: str, type_: str):
        if type_.startswith("sequence<"):
            return [value(name, type_[9:-1]) for _ in range(2)]
        count[0] += 1
        n = count[0]
        if name == "observations":
            return {"observation_id": f"o{n}"}
        if name == "match":
            return {"match_id": f"o{n}"}
        if type_ == "builtin_interfaces/Time":
            return 1798113660.3 + n
        if "/" in type_:
            return sample(type(zero(type_)), count)
        return {"string": f"text {n}", "boolean": True, "float": n + 0.3, "double": n + 0.7}.get(type_, n)

    return {name: value(name, type_) for name, type_ in cls.types.items()}


# --- the conversion ---

def test_the_table_of_this_test_has_every_service():
    assert sorted(SERVICES.values()) == sorted(p.stem for p in PERCEPTION.glob("srv/*.srv"))


@pytest.mark.parametrize("service", SERVICES)
def test_every_service_keeps_every_field_both_ways(ros_classes, service):
    made = getattr(sys.modules["hive_interfaces.srv"], SERVICES[service])
    request = sample(made.Request, [0])
    message = to_ros(service, request)
    assert type(message) is made.Request
    assert from_ros(message) == request
    answer = sample(made.Response, [100])
    assert from_ros(world_ros._fill(made.Response(), answer, whole=True)) == answer


@pytest.mark.parametrize("service", SERVICES)
def test_an_empty_answer_reads_as_empty_values(ros_classes, service):
    found = from_ros(getattr(sys.modules["hive_interfaces.srv"], SERVICES[service]).Response())
    assert found["answer"]["code"] == "" and found["answer"]["answered_at"] == 0.0
    assert not any(value for name, value in found.items() if name not in ("answer", "place"))


def test_every_world_call_of_the_mission_script_can_be_sent(ros_classes):
    calls = [(row["carrier"].rsplit("/", 1)[1], row["body"]) for row in MISSION
             if row.get("schema", "").startswith("hive_interfaces/srv/")]
    assert len(calls) > 20
    for service, body in calls:
        back = from_ros(to_ros(service, body["request"]))
        assert back | {k: v for k, v in body["request"].items() if k != "targets"} == back, service


def test_a_message_from_the_robots_side_reads_as_in_the_mission_script(ros_classes):
    body = next(row["body"] for row in MISSION if row["carrier"] == "/hive/world/robot_poses")
    message = world_ros._fill(sys.modules["hive_interfaces.msg"].RobotPose(), body, whole=False)
    assert math.isnan(message.pose.sigma_z_m)  # the script leaves it out: nobody measured it
    assert from_ros(message) == body


def test_a_time_is_seconds_and_nanoseconds(ros_classes):
    request = {"zone": "search_area", "corners": [{"x": 1, "y": 2}], "grow_m": 0, "except_names": (), "seen_after": 1798113660.3}
    message = to_ros("coverage", request)
    assert (message.seen_after.sec, message.seen_after.nanosec) == (1798113660, 300_000_000)
    assert (message.corners[0].x, message.corners[0].z) == (1.0, 0.0)
    assert from_ros(message)["seen_after"] == 1798113660.3
    assert to_ros("coverage", request | {"seen_after": 5.9999999}).seen_after.sec == 6


def test_a_float32_reads_as_the_number_that_was_sent(ros_classes):
    belief = sys.modules["hive_interfaces.msg"].Belief(confidence=0.9, age_s=12.4)
    assert belief.confidence < rules.RELATION_CONFIDENCE  # what the bus carries
    assert from_ros(belief)["confidence"] == rules.RELATION_CONFIDENCE
    assert from_ros(belief)["age_s"] == 12.4


def test_not_known_is_left_out_of_a_pose_and_stays_nan_elsewhere(ros_classes):
    messages = sys.modules["hive_interfaces.msg"]
    pose = messages.PoseInHive(map_session="m12.s1", x_m=1.0, y_m=2.0, yaw_rad=math.nan, sigma_z_m=math.nan)
    found = from_ros(messages.WorldObject(name="box_17", pose=pose, length_m=math.nan))
    assert set(found["pose"]) == {"map_session", "x_m", "y_m", "z_m", "sigma_x_m", "sigma_y_m", "sigma_yaw_rad"}
    assert pages.check(found["pose"], "hive.pose/v1")
    assert math.isnan(found["length_m"])


@pytest.mark.parametrize("endless", [math.inf, -math.inf])
def test_an_endless_number_of_a_pose_is_left_out_like_one_that_is_not_known(ros_classes, endless):
    messages = sys.modules["hive_interfaces.msg"]
    found = from_ros(messages.PoseInHive(map_session="m12.s1", x_m=endless, y_m=2.0, yaw_rad=endless, sigma_x_m=endless))
    assert set(found) == {"map_session", "y_m", "z_m", "sigma_y_m", "sigma_z_m", "sigma_yaw_rad"}
    assert not world_ros._has_place({"pose": found})


@pytest.mark.parametrize("change", [{"mission": "m12"}, {"robot_ids": None}])
def test_a_field_too_many_or_too_few_is_refused(ros_classes, change):
    request = {k: v for k, v in ({"mission_id": "m12", "robot_ids": []} | change).items() if v is not None}
    with pytest.raises(ValueError, match="mission|robot_ids"):
        to_ros("open_mission", request)


def test_a_wrong_field_in_a_nested_part_is_refused(ros_classes):
    with pytest.raises(ValueError, match="nme"):
        to_ros("can_see", {"robot_id": "", "stream": "", "arm_pose": "", "robot_poses": [], "targets": [{"nme": "box_17"}]})


# --- names, types and queues against the shared pages ---

def test_services_and_topics_are_those_of_the_shared_pages():
    called = {name.rsplit("/", 1)[1] for name, entry in TOPICS.items()
              if name.startswith("/hive/world/") and entry["kind"] == "service"
              and any(by.startswith(("the Executive", "every reader of /hive/world/changes")) for by in entry["called_by"])}
    assert set(world_ros.SERVICES) == called
    for name, (package, type_, depth) in world_ros.TOPICS.items():
        entry = TOPICS[f"/hive/world/{name}"]
        assert entry["type"] == f"{package}/msg/{type_}"
        assert entry["qos"] == f"reliable, keep last {depth}"
        assert entry["bus"] == str(world_ros.DOMAIN)
    rows, = json.loads((pages.FOLDER / "executive/topics.json").read_text("utf-8"))
    assert (rows["name"], rows["qos"]) == (world_ros.ROWS, f"reliable, transient local, depth {world_ros.ROWS_DEPTH}")
    assert TOPICS[world_ros.SNAPSHOT]["type"] == "rosbag2_interfaces/srv/Snapshot"


def test_only_this_module_imports_ros():
    root = Path(hive_exec.__file__).parent
    found = set()
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if any(name.split(".")[0] in ("rclpy", "hive_interfaces") for name in names):
                found.add(path.relative_to(root).as_posix())
    assert found == {"links/world_ros.py"}


# --- the port on a stand-in for rclpy ---

class StandInFuture:
    def __init__(self) -> None:
        self.value, self.error, self.callbacks = None, None, []
        self.finished = False
        self.lock = threading.Lock()

    def done(self) -> bool:
        return self.finished

    def result(self):
        return self.value

    def exception(self):
        return self.error

    def add_done_callback(self, callback) -> None:
        with self.lock:
            self.callbacks.append(callback)
            late = self.finished
        if late:
            callback(self)

    def finish(self, value=None, error=None) -> None:
        with self.lock:
            self.value, self.error, self.finished = value, error, True
            waiting = list(self.callbacks)
        for callback in waiting:
            callback(self)


class StandInClient:
    """Answers with `reply`, from another thread as rclpy does; without one it stays silent."""

    def __init__(self) -> None:
        self.ready, self.reply, self.sent, self.pending = True, None, [], []

    def service_is_ready(self) -> bool:
        return self.ready

    def call_async(self, message) -> StandInFuture:
        future = StandInFuture()
        self.sent.append(message)
        self.pending.append(future)
        if self.reply is not None:
            threading.Timer(0, future.finish, [self.reply]).start()
        return future

    def remove_pending_request(self, future) -> None:
        if future in self.pending:
            self.pending.remove(future)


class StandInNode:
    def __init__(self) -> None:
        self.clients, self.readers, self.queues, self.published, self.destroyed = {}, {}, {}, [], False

    def create_client(self, _type, name):
        return self.clients.setdefault(name, StandInClient())

    def create_publisher(self, _type, name, qos):
        self.queues[name] = qos
        return SimpleNamespace(publish=self.published.append)

    def create_subscription(self, _type, name, callback, qos):
        self.queues[name] = qos
        self.readers[name] = callback

    def destroy_node(self) -> None:
        self.destroyed = True


@pytest.fixture
def rclpy(monkeypatch, ros_classes):
    """The part of rclpy that RosWorld uses. `node` is the node it made."""
    made = ModuleType("rclpy")

    class Context:
        def __init__(self) -> None:
            self.over = threading.Event()

        def shutdown(self) -> None:
            self.over.set()

    def create_node(name, context):
        made.node, made.name = StandInNode(), name
        return made.node

    made.Context, made.create_node = Context, create_node
    made.init = lambda **options: setattr(made, "options", options)
    class ExternalShutdownException(Exception):
        pass

    class Executor:
        def __init__(self, context) -> None:
            self.context = context

        def add_node(self, node) -> None:
            pass

        def spin(self) -> None:
            self.context.over.wait()
            time.sleep(0.02)  # the thread needs a moment to leave its loop, as the real one does
            raise ExternalShutdownException

        def shutdown(self) -> None:
            pass

    for name, content in {
        "rclpy": {}, "rclpy.executors": {"SingleThreadedExecutor": Executor, "ExternalShutdownException": ExternalShutdownException},
        "rclpy.qos": {"QoSProfile": lambda **options: options,
                      "DurabilityPolicy": SimpleNamespace(TRANSIENT_LOCAL="transient local")},
        "rclpy.signals": {"SignalHandlerOptions": SimpleNamespace(NO="no")},
    }.items():
        module = made if name == "rclpy" else ModuleType(name)
        vars(module).update(content)
        monkeypatch.setitem(sys.modules, name, module)
    return made


@pytest.fixture
async def world(rclpy):
    world = RosWorld()
    world.got = []
    await world.start(world.got.append)
    yield world
    await world.stop()


def head(**over) -> dict:
    return {"code": "ok", "mission_id": "m12", "map_session": "m12.s1"} | over


def reply(service: str, **fields):
    return world_ros._fill(getattr(sys.modules["hive_interfaces.srv"], SERVICES[service]).Response(), fields, whole=False)


async def test_the_node_sits_on_the_hive_bus_and_leaves_the_signals_alone(rclpy, world):
    assert rclpy.name == "hive_executive"
    assert (rclpy.options["domain_id"], rclpy.options["signal_handler_options"]) == (42, "no")
    assert rclpy.node.queues["/hive/executive/events"] == {"depth": 1000, "durability": "transient local"}
    assert rclpy.node.queues["/hive/world/changes"] == {"depth": 100}


async def test_a_call_comes_back_as_a_dict(rclpy, world):
    client = rclpy.node.clients["/hive/world/query"]
    client.reply = reply("query", answer=head(), robots=[{"robot_id": "rover-01", "state": "good", "captured_at": 1798113779.0}])
    pose = await worldq.robot_pose(world, "rover-01", 3)
    assert (pose["state"], pose["captured_at"]) == ("good", 1798113779.0)
    assert (client.sent[0].question, client.sent[0].max_age_s) == ("get_robot_pose", 3.0)
    assert client.pending == []


async def test_a_match_is_read_and_checked(rclpy, world, caplog):
    match = next(row["body"]["answer"]["match"] for row in MISSION if row["carrier"] == "/hive/world/match")
    client = rclpy.node.clients["/hive/world/match"]
    client.reply = reply("match", answer=head(), match=match)
    assert (await worldq.match(world, "read"))["match"] == match
    client.reply = reply("match", answer=head())
    assert (await worldq.match(world, "read"))["match"] == {}
    client.reply = reply("match", answer=head(), match=match | {"result": "perhaps"})
    with pytest.raises(WorldDown, match="perhaps"):
        await worldq.match(world, "read")
    assert "bad answer" in caplog.text


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity", "1e999"])
async def test_a_page_with_a_number_that_is_none_is_a_bad_answer_and_a_dropped_message(rclpy, world, caplog, number):
    match = next(row["body"]["answer"]["match"] for row in MISSION if row["carrier"] == "/hive/world/match")
    text = json.dumps(match | {"captured_at": 0.5}).replace("0.5", number)
    client = rclpy.node.clients["/hive/world/match"]
    client.reply = sys.modules["hive_interfaces.srv"].Match.Response(match=text)
    with pytest.raises(WorldDown, match="bad answer"):
        await worldq.match(world, "read")
    observation = build.example("perception", sorted((PERCEPTION / "examples").glob("observation--*.json"))[0].stem)
    for stamp in (number, "0.5"):
        text = json.dumps(observation | {"captured_at": 0.5}).replace("0.5", stamp)
        rclpy.node.readers["/hive/world/observations"](sys.modules["std_msgs.msg"].String(data=text))
    await until(lambda: len(world.got) == 1)
    assert world.got == [events.WorldObservation(observation | {"captured_at": 0.5})]


def nowhere():
    return {"map_session": "m12.s1", "y_m": 2.0}  # _fill writes NaN for what is left out


async def test_a_robot_pose_without_a_place_never_enters_and_is_logged_once_a_minute(rclpy, world, monkeypatch, caplog):
    now = [100.0]
    monkeypatch.setattr(world_ros, "time", SimpleNamespace(monotonic=lambda: now[0]))
    read, make = rclpy.node.readers["/hive/world/robot_poses"], sys.modules["hive_interfaces.msg"].RobotPose
    for robot_id, seconds in (("rover-01", 0), ("rover-01", 1), ("mule-01", 1), ("rover-01", 59)):
        now[0] = 100.0 + seconds
        read(world_ros._fill(make(), {"robot_id": robot_id, "pose": nowhere()}, whole=False))
    assert [r.getMessage() for r in caplog.records] == [f"Dropped a place of {r} without x or y." for r in ("rover-01", "mule-01")]
    now[0] = 160.0
    read(world_ros._fill(make(), {"robot_id": "rover-01", "pose": nowhere()}, whole=False))
    assert len(caplog.records) == 3
    read(world_ros._fill(make(), {"robot_id": "rover-01", "pose": nowhere() | {"x_m": 1.0}}, whole=False))
    await until(lambda: world.got)
    await asyncio.sleep(0)
    assert [event.pose["pose"]["x_m"] for event in world.got] == [1.0]


async def test_an_answer_holds_only_records_with_a_place(rclpy, world):
    query, propose = rclpy.node.clients["/hive/world/query"], rclpy.node.clients["/hive/world/propose_pose"]
    here = {"map_session": "m12.s1", "x_m": 1.0, "y_m": 2.0}
    query.reply = reply("query", answer=head(), robots=[{"robot_id": "rover-01", "pose": nowhere()}],
                        objects=[{"name": "box_16", "pose": nowhere()}, {"name": "box_17", "pose": here}])
    assert await worldq.robot_pose(world, "rover-01", 3) is None
    assert [box["name"] for box in (await worldq.find_boxes(world, 600))[1]] == ["box_17"]
    propose.reply = reply("propose_pose", answer=head(), places=[{"robot_id": "rover-01", "pose": nowhere()}])
    assert (await worldq.propose(world, "rover-01", "reach", ["box_17"]))["places"] == []


async def test_what_is_known_of_a_thing_without_a_place_still_counts(rclpy, world):
    held = {"subject": "box_17", "relation": "held_by", "value": "rover-01/gripper", "confidence": 1.0}
    rclpy.node.clients["/hive/world/query"].reply = reply(
        "query", answer=head(), objects=[{"name": "box_17", "pose": nowhere(), "beliefs": [held]}])
    [belief] = await worldq.relations(world, "box_17", 300)
    assert belief["value"] == "rover-01/gripper"


@pytest.mark.parametrize("ready", [True, False])
async def test_no_answer_in_time_is_world_down_and_leaves_nothing_behind(rclpy, world, monkeypatch, ready):
    monkeypatch.setattr(rules, "WORLD_TIMEOUT_S", 0.01)
    client = rclpy.node.clients["/hive/world/query"]
    client.ready = ready
    with pytest.raises(WorldDown, match="did not answer query within 0.01 s"):
        await worldq.find_boxes(world, 600)
    assert client.pending == [] and len(client.sent) == ready


async def test_an_answer_from_the_thread_of_ros_wakes_the_caller_at_once(rclpy, world, monkeypatch):
    monkeypatch.setattr(rules, "WORLD_TIMEOUT_S", 2.0)
    client = rclpy.node.clients["/hive/world/query"]
    call = asyncio.create_task(worldq.robot_pose(world, "rover-01", 3))
    await until(lambda: client.pending)
    answer = reply("query", answer=head(), robots=[{"robot_id": "rover-01"}])
    threading.Timer(0.05, client.pending[0].finish, [answer]).start()  # the loop has nothing else to do by then
    began = time.monotonic()
    await call
    assert time.monotonic() - began < 1.0  # and not only when the time limit wakes the loop


async def test_an_answer_after_the_time_limit_is_dropped_without_a_word(rclpy, world, monkeypatch, caplog):
    monkeypatch.setattr(rules, "WORLD_TIMEOUT_S", 0.01)
    client, late = rclpy.node.clients["/hive/world/query"], []
    monkeypatch.setattr(client, "remove_pending_request", late.append)
    with pytest.raises(WorldDown):
        await worldq.find_boxes(world, 600)
    late[0].finish(reply("query", answer=head()))
    await asyncio.sleep(0.02)
    assert caplog.records == []


async def test_only_close_mission_may_take_longer(rclpy, world, monkeypatch):
    monkeypatch.setattr(rules, "WORLD_TIMEOUT_S", 0.001)
    client = rclpy.node.clients["/hive/world/close_mission"]
    call = asyncio.create_task(world.call("close_mission", {"mission_id": "m12"}))
    await asyncio.sleep(0.03)
    client.pending[0].finish(reply("close_mission", answer=head(), contents_file="/var/hive/missions/m12/contents.json"))
    assert (await call)["contents_file"].endswith("contents.json")


async def until(check, limit_s: float = 5.0) -> None:
    async with asyncio.timeout(limit_s):
        while not check():
            await asyncio.sleep(0.001)


async def test_topics_become_events_in_the_loop_and_a_bad_one_is_dropped(rclpy, world, caplog):
    messages, node = sys.modules["hive_interfaces.msg"], rclpy.node
    observation = build.example("perception", sorted((PERCEPTION / "examples").glob("observation--*.json"))[0].stem)
    text = sys.modules["std_msgs.msg"].String

    def send() -> None:
        for bad in ("no json", "5", "[]", "null"):
            node.readers["/hive/world/observations"](text(data=bad))
        node.readers["/hive/world/observations"](text(data=json.dumps(observation | {"kind": "rumor"})))
        node.readers["/hive/world/observations"](text(data=json.dumps(observation)))
        node.readers["/hive/world/changes"](messages.Change(seq=96, kind="created", thing="entity", name="box_17"))
        node.readers["/hive/world/robot_poses"](messages.RobotPose(robot_id="rover-01"))
        node.readers["/hive/world/views"](messages.View(picture_id="p1", file="pictures/p1.jpg"))

    threads = set()
    world._put = lambda event: (threads.add(threading.current_thread()), world.got.append(event))
    sender = threading.Thread(target=send)
    sender.start()
    await until(lambda: len(world.got) == 4)
    sender.join()
    seen, change, pose, view = world.got
    assert seen == events.WorldObservation(observation)
    assert isinstance(change, events.WorldChange) and (change.change["seq"], change.change["name"]) == (96, "box_17")
    assert isinstance(pose, events.RobotPose) and pose.pose["robot_id"] == "rover-01"
    assert isinstance(view, events.WorldView) and view.view["file"] == "pictures/p1.jpg"
    assert threads == {threading.current_thread()}
    assert len(caplog.records) == 5


async def test_a_row_goes_out_as_json(rclpy, world):
    row = build.row(1, "executive_started")
    world.publish_row(row)
    assert json.loads(rclpy.node.published[0].data) == row


async def test_a_snapshot_is_sent_and_not_waited_for(rclpy, world, monkeypatch, caplog):
    monkeypatch.setattr(rules, "CLOSE_TIMEOUT_S", 0.01)
    client = rclpy.node.clients["/hive_rec_snapshot/snapshot"]
    world.snapshot()
    assert len(client.sent) == 1 and caplog.records == []  # back at once, without an answer
    await until(lambda: caplog.records)
    assert "did not answer" in caplog.text and client.pending == []


async def test_a_snapshot_without_a_recorder_or_without_success_is_one_line_in_the_log(rclpy, world, monkeypatch, caplog):
    monkeypatch.setattr(rules, "CLOSE_TIMEOUT_S", 0.001)
    client = rclpy.node.clients["/hive_rec_snapshot/snapshot"]
    client.ready = False
    world.snapshot()
    assert client.sent == [] and len(caplog.records) == 1
    client.ready = True
    for success, lines in ((True, 1), (False, 2)):
        world.snapshot()
        client.pending[-1].finish(sys.modules["rosbag2_interfaces.srv"].Snapshot.Response(success=success))
        await asyncio.sleep(0.02)
        assert len(caplog.records) == lines


@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
async def test_stop_ends_the_thread_and_the_node(rclpy):
    world = RosWorld()
    await world.stop()  # before a start: nothing to do
    await world.start(lambda event: None)
    thread = world._thread
    await world.stop()
    assert not thread.is_alive() and rclpy.node.destroyed


# --- real ROS 2 ---

@pytest.fixture
def perception(monkeypatch):
    """A small node on the Hive bus that plays shared perception and the recorder."""
    monkeypatch.setenv("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST")
    import rclpy
    from hive_interfaces import msg, srv
    from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
    from rclpy.qos import DurabilityPolicy, QoSProfile
    from rosbag2_interfaces.srv import Snapshot
    from std_msgs.msg import String

    context = rclpy.Context()
    rclpy.init(context=context, domain_id=world_ros.DOMAIN)
    node = rclpy.create_node("perception_for_test", context=context)
    side = SimpleNamespace(node=node, msg=msg, String=String, asked=[], rows=[], snapshots=[])

    def serve(kind, name, answer) -> None:
        node.create_service(kind, name, answer)

    def query(request, answer):
        side.asked.append(request)
        answer.answer.code, answer.answer.map_session = "ok", "m12.s1"
        answer.answer.answered_at.sec, answer.answer.answered_at.nanosec = 1798113779, 200_000_000
        pose = msg.PoseInHive(map_session="m12.s1", x_m=1.5, y_m=-0.25, sigma_x_m=0.03, sigma_z_m=math.nan)
        belief = msg.Belief(subject=request.name, relation="on", confidence=0.9, observation_ids=["o1", "o2"])
        answer.robots = [msg.RobotPose(robot_id=request.name, pose=pose, state="good", frame_version=1)]
        answer.objects = [msg.WorldObject(name=request.name, pose=pose, beliefs=[belief])]
        answer.looks = [msg.PlaceOption(expected=[35, 17])]
        return answer

    def write_plan(request, answer):
        side.asked.append(request)
        answer.answer.code = "ok"
        return answer

    def match(_request, answer):
        answer.match = json.dumps(next(row["body"]["answer"]["match"] for row in MISSION if row["carrier"] == "/hive/world/match"))
        return answer

    serve(srv.Query, "/hive/world/query", query)
    serve(srv.WritePlan, "/hive/world/write_plan", write_plan)
    serve(srv.Match, "/hive/world/match", match)
    serve(Snapshot, world_ros.SNAPSHOT, lambda request, answer: side.snapshots.append(request) or Snapshot.Response(success=True))
    side.out = {
        "changes": node.create_publisher(msg.Change, "/hive/world/changes", 100),
        "robot_poses": node.create_publisher(msg.RobotPose, "/hive/world/robot_poses", 10),
        "observations": node.create_publisher(String, "/hive/world/observations", 100),
        "views": node.create_publisher(msg.View, "/hive/world/views", 20),
    }
    executor = SingleThreadedExecutor(context=context)
    executor.add_node(node)

    def spin() -> None:
        try:
            executor.spin()
        except ExternalShutdownException:
            pass

    side.listen = lambda: node.create_subscription(
        String, world_ros.ROWS, lambda m: side.rows.append(m.data), QoSProfile(depth=1000, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    thread = threading.Thread(target=spin, daemon=True)
    thread.start()
    yield side
    context.shutdown()
    thread.join(5)
    node.destroy_node()


@pytest.mark.ros
@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
async def test_a_real_call_to_a_small_service_node(perception, monkeypatch):
    monkeypatch.setattr(rules, "WORLD_TIMEOUT_S", 5.0)  # the first call also waits until the two nodes have found each other
    world, got = RosWorld(), []
    await world.start(got.append)
    try:
        pose = await worldq.robot_pose(world, "rover-01", 3)
        assert pose["pose"] == {"map_session": "m12.s1", "x_m": 1.5, "y_m": -0.25, "z_m": 0.0, "yaw_rad": 0.0,
                                "sigma_x_m": 0.03, "sigma_y_m": 0.0, "sigma_yaw_rad": 0.0}
        head, _ = await worldq.find_boxes(world, 600)
        assert (head["code"], head["answered_at"]) == ("ok", 1798113779.2)
        belief, = await worldq.relations(world, "box_17", 300, "on")
        assert (belief["confidence"], belief["observation_ids"]) == (0.9, ["o1", "o2"])
        plan = next(row["body"]["request"]["plans"] for row in MISSION if row["carrier"] == "/hive/world/write_plan")
        assert (await worldq.write_plans(world, plan))["answer"]["code"] == "ok"
        assert perception.asked[-1].plans[0].poses[1].x_m == plan[0]["poses"][1]["x_m"]
        assert (await worldq.match(world, "read"))["match"]["schema"] == "hive.match/v1"

        for publisher in perception.out.values():
            await until(lambda publisher=publisher: publisher.get_subscription_count())
        observation = build.example("perception", sorted((PERCEPTION / "examples").glob("observation--*.json"))[0].stem)
        perception.out["changes"].publish(perception.msg.Change(seq=1, thing="mission", name="m12"))
        perception.out["robot_poses"].publish(perception.msg.RobotPose(robot_id="mule-01"))
        perception.out["observations"].publish(perception.String(data=json.dumps(observation)))
        perception.out["views"].publish(perception.msg.View(picture_id="p1"))
        await until(lambda: len(got) == 4)
        assert {type(event) for event in got} == {events.WorldChange, events.RobotPose, events.WorldObservation, events.WorldView}
        assert events.WorldObservation(observation) in got

        world.publish_row(build.row(1, "executive_started"))
        perception.listen()  # a recorder that comes late still gets the row
        await until(lambda: perception.rows)
        assert json.loads(perception.rows[0]) == build.row(1, "executive_started")

        await until(world._snapshot.service_is_ready)
        began = time.monotonic()
        world.snapshot()
        assert time.monotonic() - began < 0.1
        await until(lambda: perception.snapshots)
    finally:
        await world.stop()


@pytest.mark.ros
@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
async def test_a_service_that_is_not_there_is_world_down(perception, monkeypatch):
    monkeypatch.setattr(rules, "WORLD_TIMEOUT_S", 0.1)
    world = RosWorld()
    await world.start(lambda event: None)
    try:
        with pytest.raises(WorldDown):
            await worldq.coverage(world, "search_area")
    finally:
        await world.stop()


@pytest.mark.ros
def test_every_real_service_class_takes_the_requests_of_the_mission_script():
    for row in MISSION:
        if row.get("schema", "").startswith("hive_interfaces/srv/"):
            to_ros(row["carrier"].rsplit("/", 1)[1], row["body"]["request"])
