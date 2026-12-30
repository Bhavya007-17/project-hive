"""The start: what must be there, the first margins file, the address, the signs of life for systemd, the unit file."""

import asyncio
import errno
import json
import math
import re
import socket
import sys
import types
from pathlib import Path

import httpx
import pytest
import uvicorn

from hive_common import pages
from hive_exec import main, margins, rules
from hive_exec.clock import FakeClock
from hive_exec.errors import AgentUnreachable, NotStarted
from hive_exec.events import AppStreams, ModelChecked
from hive_exec.http.app import create_app
from hive_exec.http.stream import Presence
from hive_exec.ids import RealIds
from hive_exec.settings import Settings
from hive_exec.testing import build, fakes

UNIT = Path(main.__file__).parents[1] / "systemd" / "hive-executive.service"


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A folder in which everything is there, also the names of the ROS 2 libraries."""
    (tmp_path / "missions").mkdir()
    (tmp_path / "margins.json").write_text(json.dumps(build.margins()), "utf-8")
    monkeypatch.setenv("HIVE_MISSIONS", str(tmp_path / "missions"))
    monkeypatch.setenv("HIVE_MARGINS", str(tmp_path / "margins.json"))
    monkeypatch.setenv("HIVE_SLOTS", str(tmp_path / "slots.json"))
    with socket.create_server(("127.0.0.1", 0)) as free:  # an Executive may run on this computer while the tests run
        monkeypatch.setenv("HIVE_EXEC_PORT", str(free.getsockname()[1]))
    monkeypatch.setenv("HOME", str(tmp_path))  # no settings file of this computer counts
    for name in ("CREDENTIALS_DIRECTORY", "NOTIFY_SOCKET"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("hive_exec.settings.import_module", lambda name: object())
    return tmp_path


def refused(capsys, *argv: str) -> str:
    """The one sentence of a start that was refused."""
    assert main.main(list(argv)) == 78
    said = capsys.readouterr()
    assert said.out == ""
    assert said.err.count("\n") == 1 and said.err.strip().endswith((".", '"<name>"'))
    return said.err


def no_contracts(home, monkeypatch):
    monkeypatch.setattr(pages, "FOLDER", home / "nowhere")


def no_ros(home, monkeypatch):
    def load(name):
        raise ModuleNotFoundError(f"No module named {name!r}")

    monkeypatch.setattr("hive_exec.settings.import_module", load)


def one_margin_less(home, monkeypatch):
    page = build.margins()
    page["values"] = [v for v in page["values"] if v["margin"] != "M-still"]
    (home / "margins.json").write_text(json.dumps(page), "utf-8")


@pytest.mark.parametrize("take_away, says", [
    (no_contracts, "contracts folder"),
    (lambda home, _: (home / "margins.json").unlink(), "no margins file"),
    (lambda home, _: (home / "margins.json").write_text("{", "utf-8"), "is not JSON"),
    (one_margin_less, "M-still"),
    (lambda home, _: (home / "missions").rmdir(), "missions folder"),
    (no_ros, "rclpy"),
    (lambda _, monkeypatch: monkeypatch.setenv("HIVE_EXEC_PORT", "x"), "HIVE_EXEC_PORT"),
])
def test_each_missing_thing_stops_the_start_with_78_and_one_sentence(home, monkeypatch, capsys, take_away, says):
    take_away(home, monkeypatch)
    assert says in refused(capsys)


def test_the_sentence_about_a_missing_margins_file_names_the_command(home, capsys):
    (home / "margins.json").unlink()
    said = refused(capsys)
    assert str(home / "margins.json") in said
    assert 'python -m hive_exec.main --write-margins "<name>"' in said


def test_write_margins_makes_a_file_with_which_the_service_starts(home, monkeypatch, capsys):
    file = home / "margins.json"
    file.unlink()
    monkeypatch.setattr(main, "RealClock", lambda: FakeClock(t=5))
    assert main.main(["--write-margins", " Sam "]) == 0
    assert "Sam" in capsys.readouterr().out
    page = pages.check(json.loads(file.read_text("utf-8")), "hive.margins/v1")
    assert (page["signed_by"], page["signed_at"]) == ("Sam", FakeClock(t=5).now())
    starts = {m: pages.entry("executive:margin", m)["start"] for m in pages.values("executive:margin")}
    assert {v["margin"]: v["value"] for v in page["values"]} == starts
    assert margins.load(file).number("M-age-relation") == starts["M-age-relation"]
    main.check(Settings.from_env())


def test_write_margins_never_replaces_a_file(home, capsys):
    before = (home / "margins.json").read_bytes()
    assert "already" in refused(capsys, "--write-margins", "Sam")
    assert (home / "margins.json").read_bytes() == before


@pytest.mark.parametrize("name", ["", "   ", "x" * 61])
def test_write_margins_needs_a_name(home, capsys, name):
    (home / "margins.json").unlink()
    assert "1 to 60 characters" in refused(capsys, "--write-margins", name)
    assert not (home / "margins.json").exists()


def test_write_margins_says_when_the_folder_or_the_contracts_are_missing(home, monkeypatch, capsys):
    monkeypatch.setenv("HIVE_MARGINS", str(home / "nowhere" / "margins.json"))
    assert "cannot be written" in refused(capsys, "--write-margins", "Sam")
    no_contracts(home, monkeypatch)
    assert "contracts folder" in refused(capsys, "--write-margins", "Sam")


def test_write_margins_leaves_out_what_is_not_set_and_says_which_needed_one_has_no_start_value(home, monkeypatch, capsys):
    file = home / "margins.json"
    file.unlink()
    real = pages.entry

    def entry(name: str, value: str) -> dict:
        found = real(name, value)
        return found | {"start": "not set"} if value == "M-still" else found

    monkeypatch.setattr(pages, "entry", entry)
    said = refused(capsys, "--write-margins", "Sam")
    assert "M-still" in said and "start value" in said
    assert not file.exists()
    monkeypatch.setattr(margins, "NEEDED", tuple(m for m in margins.NEEDED if m != "M-still"))
    assert main.main(["--write-margins", "Sam"]) == 0
    page = pages.check(json.loads(file.read_text("utf-8")), "hive.margins/v1")
    assert "M-still" not in [v["margin"] for v in page["values"]]


def test_a_full_disk_leaves_no_part_of_a_margins_file(home, monkeypatch, capsys):
    (home / "margins.json").unlink()

    def full(_) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(main.os, "fsync", full)
    assert "cannot be written: No space left" in refused(capsys, "--write-margins", "Sam")
    assert list(home.glob("margins*")) == []
    monkeypatch.undo()
    monkeypatch.setenv("HIVE_MARGINS", str(home / "margins.json"))
    assert main.main(["--write-margins", "Sam"]) == 0  # and the next try is not in the way of itself
    assert [file.name for file in home.glob("margins*")] == ["margins.json"]


def test_write_margins_writes_nothing_that_is_not_a_valid_page(home, monkeypatch, capsys):
    (home / "margins.json").unlink()
    monkeypatch.setattr(main, "RealClock", lambda: FakeClock(zero=0.0))  # a clock that was never set
    assert main.main(["--write-margins", "Sam"]) == 78
    assert "not a valid hive.margins/v1" in capsys.readouterr().err
    assert not (home / "margins.json").exists()


def test_the_source_of_a_start_value_fits_the_page():
    long = main._source({"value": "M-slow", "start": 90, "why": "x" * 500})
    assert len(long) == 200 and long.startswith("Start value of the list executive:margin. Source: x")
    assert main._source({"start_label": "guessed", "start_src": "a.md:1", "src": "b.md:2"}).endswith(", guessed. Source: a.md:1")


class Engine:
    """The outside of the engine: what main.py and the routes touch."""

    def __init__(self, *args, **ports) -> None:
        self.args, self.ports = args, ports
        self.ctx = build.make_ctx()
        self.ready = False
        self.last_step_mono = math.inf  # a step has just ended, at any time
        self.did: list = []

    async def start(self) -> None:
        self.did.append("start")
        self.ready = True

    async def stop(self) -> None:
        self.did.append("stop")

    def put(self, event) -> None:
        self.did.append(event)

    async def rows_after(self, after):
        yield build.row(1, "operator_message")
        await asyncio.Event().wait()


class Slots:
    def __init__(self, path, keys, client_for, clock, on_checked) -> None:
        self.path, self.keys, self.client_for, self.on_checked = path, keys, client_for, on_checked
        self.tested = 0

    def planner_ok(self) -> str | None:
        return None

    async def check_keys(self) -> None:
        self.tested += 1

    async def check_planner(self) -> str | None:
        return None

    def robot_ok(self, robot_id) -> str | None:
        return None

    async def check_robots(self, robot_ids) -> str | None:
        return None


class Client:
    def __init__(self, caller, slots, keys, **limits) -> None:
        self.made_with, self.limits = (caller, slots, keys), limits

    def with_slots(self, slots) -> tuple:
        return self, slots


@pytest.fixture
def parts(monkeypatch):
    """Stand-ins for the modules that build() imports, so that this test needs no ROS 2 and opens no connection."""
    made: dict = {}

    def stand_in(module: str, name: str, make) -> None:
        def maker(*args, **kwargs):
            made[name] = make(*args, **kwargs)
            made[f"{name} args"] = args
            return made[name]

        fake = types.ModuleType(module)
        setattr(fake, name, maker)
        monkeypatch.setitem(sys.modules, module, fake)

    stand_in("hive_exec.engine", "Engine", Engine)
    stand_in("hive_exec.slots", "SlotStore", Slots)
    stand_in("hive_common.models", "ModelClient", Client)
    stand_in("hive_exec.links.agents", "HttpAgents", lambda urls: fakes.FakeAgents())
    stand_in("hive_exec.links.gateways", "HttpGateways", lambda urls: fakes.FakeGateways())
    stand_in("hive_exec.links.composer", "HttpComposer", lambda url: fakes.FakeComposer())
    stand_in("hive_exec.links.world_ros", "RosWorld", fakes.FakeWorld)
    return made


def test_build_joins_the_parts(home, monkeypatch, parts):
    pytest.importorskip("hive_common.model_slots")
    (home / "arc").write_text("ARC_KEY=sk-very-secret-1234\n", "utf-8")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(home))
    main.build(Settings.from_env())
    engine, slots = parts["Engine"], parts["SlotStore"]
    assert parts["HttpAgents args"][0]["mule-01"] == "http://127.0.0.1:8802"
    assert parts["HttpGateways args"][0]["drone-01"] == "http://127.0.0.1:8813"
    assert parts["HttpComposer args"] == ("http://127.0.0.1:8789",)
    assert set(engine.ports) == {"agents", "gateways", "composer", "world", "models", "slots", "planner_ok", "planner_check",
                                 "robot_ok", "robots_check"}
    assert engine.ports["planner_ok"] == slots.planner_ok
    assert engine.ports["planner_check"] == slots.check_planner
    assert (engine.ports["robot_ok"], engine.ports["robots_check"]) == (slots.robot_ok, slots.check_robots)
    settings, loaded, clock, ids = engine.args
    assert settings == Settings.from_env()
    assert isinstance(loaded, margins.Margins) and isinstance(ids, RealIds)
    reader = engine.ports["slots"]
    assert (type(reader).__name__, reader.path) == ("SlotReader", home / "slots.json")
    assert parts["SlotStore args"] == (home / "slots.json", slots.keys, slots.client_for, clock)
    assert engine.ports["models"].made_with == ("executive", reader, slots.keys)
    assert engine.ports["models"].limits == {"slow_s": loaded.number("M-slow"), "quiet_s": loaded.number("M-quiet")}
    assert slots.client_for("a choice") == (engine.ports["models"], "a choice")
    assert slots.keys.has(build.slot("decide")["endpoint"])
    slot = build.slot("decide")
    slots.on_checked(slot)
    assert engine.did == [ModelChecked(slot)]


async def test_the_real_links_find_each_robot_under_the_port_of_its_kind():
    links = pytest.importorskip("hive_exec.links")
    agents, gateways = pytest.importorskip("hive_exec.links.agents"), pytest.importorskip("hive_exec.links.gateways")
    called: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        called.append(str(request.url))
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
        await gateways.HttpGateways(links.local_urls(main.possible_robots(), rules.GATEWAY_PORTS), http).stop_robot("drone-01", {"cause": "app_gone"})
        with pytest.raises(AgentUnreachable):
            await agents.HttpAgents(links.local_urls(main.possible_robots(), rules.AGENT_PORTS), http).put_attempt("rover-01", build.goal())
    assert called[0] == "http://127.0.0.1:8813/api/gw/drone-01/stop"
    assert called[1].startswith("http://127.0.0.1:8801/v1/")


def test_a_broken_key_file_stops_the_start_and_is_not_shown(home, monkeypatch, parts, capsys):
    pytest.importorskip("hive_common.model_slots")
    (home / "arc").write_text("two words sk-very-secret-1234\n", "utf-8")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(home))
    said = refused(capsys)
    assert "arc" in said and "secret" not in said


def test_the_server_listens_on_this_computer_only():
    config = main.server_config(create_app(Engine(), None, Presence(lambda event: None)), rules.PORT)
    assert (config.host, config.port, config.workers) == ("127.0.0.1", 8788, 1)
    assert (config.ws, config.proxy_headers, config.server_header, config.access_log) == ("none", False, False, False)


async def test_a_real_server_streams_counts_the_app_and_stops_with_an_open_stream(monkeypatch):
    monkeypatch.setattr(main, "CLOSE_S", 0)
    engine, slots = Engine(), Slots(None, None, None, None, None)
    app = create_app(engine, slots, Presence(engine.put))
    app.router.lifespan_context = lambda _: main.running(engine, slots, FakeClock())
    server = uvicorn.Server(main.server_config(app, 0))
    monkeypatch.setattr(main, "tell_systemd", lambda engine, clock: asyncio.sleep(0))
    serving = asyncio.create_task(server._serve())  # serve() would also take over the signals of the test run
    while not server.started:
        assert not serving.done()
        await asyncio.sleep(0)
    address, port = server.servers[0].sockets[0].getsockname()
    assert address == "127.0.0.1"
    browser = {"host": "localhost:8780", "sec-fetch-site": "same-origin"}
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as http:
        assert (await http.get("/api/exec/health", headers=browser)).status_code == 200
        assert (await http.get("/api/exec/health")).status_code == 421
        async with http.stream("GET", "/api/exec/events", headers=browser) as answer:
            lines = answer.aiter_lines()
            assert [await anext(lines) for _ in range(4)][2:] == ["id: 1", "event: log"]
            assert engine.did == ["start", AppStreams(1)]
            server.should_exit = True
            await asyncio.wait_for(serving, 5)
    assert engine.did[:2] == ["start", AppStreams(1)]
    assert set(engine.did[2:]) == {AppStreams(0), "stop"}  # uvicorn does not wait for a stream that it cancelled
    assert slots.tested == 1


@pytest.mark.parametrize("started, code", [(True, 0), (False, 1)])
def test_the_exit_code_says_whether_the_server_ever_served(home, monkeypatch, started, code):
    class Server:
        def __init__(self, config) -> None:
            self.started = False

        def run(self, sockets) -> None:
            self.started = started

    monkeypatch.setattr(main, "build", lambda settings: create_app(Engine(), None, Presence(lambda event: None)))
    monkeypatch.setattr(main.uvicorn, "Server", Server)
    assert main.main([]) == code


def test_a_second_start_is_refused_before_it_touches_the_logs(home, monkeypatch, capsys):
    built, codes = [], []

    class Server:
        started = True

        def __init__(self, config) -> None: ...

        def run(self, sockets) -> None:
            assert "Another Executive" in refused(capsys)

    def build_app(settings):
        built.append(settings)
        return create_app(Engine(), None, Presence(lambda event: None))

    monkeypatch.setattr(main, "build", build_app)
    monkeypatch.setattr(main.uvicorn, "Server", Server)
    for _ in range(2):  # and the folder is free again after the end
        codes.append(main.main([]))
    assert codes == [0, 0] and len(built) == 2


def test_a_port_that_is_taken_ends_the_start_before_the_engine_writes_and_systemd_tries_again(home, monkeypatch, capsys):
    built = []
    monkeypatch.setattr(main, "build", built.append)
    with socket.create_server(("127.0.0.1", 0)) as other:
        monkeypatch.setenv("HIVE_EXEC_PORT", str(other.getsockname()[1]))
        assert main.main([]) == 1
    assert "cannot be used" in capsys.readouterr().err and built == []


@pytest.mark.parametrize("make", [Path.mkdir, lambda file: file.write_bytes(b"this is no database" * 100)])
def test_a_lock_that_cannot_be_taken_stops_the_start(home, capsys, make):
    make(home / "missions" / "executive.lock")
    assert str(home / "missions") in refused(capsys)


async def test_the_jobs_of_the_start_end_before_the_engine_stops_and_a_broken_one_is_logged(monkeypatch, caplog):
    engine, slots = Engine(), Slots(None, None, None, None, None)
    ended = []

    async def forever(engine, clock) -> None:
        try:
            await asyncio.Event().wait()
        finally:
            ended.append(list(engine.did))

    async def broken() -> list[dict]:
        raise RuntimeError("the key check broke")

    monkeypatch.setattr(main, "tell_systemd", forever)
    slots.check_keys = broken
    async with main.running(engine, slots, FakeClock()):
        for _ in range(5):
            await asyncio.sleep(0)
        assert "the key check broke" in caplog.text
    assert ended == [["start"]]
    assert engine.did == ["start", "stop"]


class Enough(Exception):
    pass


async def test_systemd_hears_ready_once_the_engine_is_ready_and_then_every_three_seconds(monkeypatch):
    engine, clock, heard = Engine(), FakeClock(), []

    def hear(state: str) -> None:
        heard.append((state, round(clock.t, 1)))
        if len(heard) == 4:
            raise Enough

    async def ready_later() -> None:
        while clock.t < 1:
            await asyncio.sleep(0)
        engine.ready = True

    monkeypatch.setattr(main, "sd_notify", hear)
    later = asyncio.create_task(ready_later())
    with pytest.raises(Enough):
        await main.tell_systemd(engine, clock)
    await later
    start = heard[0][1]
    assert start >= 1
    assert heard == [("READY=1", start), ("WATCHDOG=1", start), ("WATCHDOG=1", start + 3), ("WATCHDOG=1", start + 6)]


async def test_systemd_hears_nothing_while_the_engine_finishes_no_step(monkeypatch, caplog):
    engine, clock, heard, looks = Engine(), FakeClock(), [], []
    engine.ready, engine.last_step_mono = True, clock.mono()
    sleep = clock.sleep

    async def one_look(seconds: float) -> None:
        looks.append(clock.t)
        if len(looks) == 4:
            engine.last_step_mono = clock.mono() + seconds  # the step that hung ends just before the next look
        if len(looks) == 5:
            raise Enough
        await sleep(seconds)

    monkeypatch.setattr(clock, "sleep", one_look)
    monkeypatch.setattr(main, "sd_notify", lambda state: heard.append((state, clock.t)))
    with pytest.raises(Enough):
        await main.tell_systemd(engine, clock)
    start = looks[0]
    assert heard == [("READY=1", start), *[("WATCHDOG=1", start + after) for after in (0, 3, 12)]]
    assert caplog.text.count("finished no step") == 2


def test_a_tick_that_is_on_time_and_one_slow_call_do_not_count_as_a_stuck_engine():
    assert rules.TICK_S + max(rules.WORLD_TIMEOUT_S, rules.AGENT_TIMEOUT_S) < main.STEP_LATE_S < 10  # WatchdogSec of the unit


@pytest.mark.parametrize("address, connects_to", [("/run/user/1000/notify", "/run/user/1000/notify"), ("@hive", "\0hive")])
def test_sd_notify_sends_one_datagram_to_the_socket_of_systemd(monkeypatch, address, connects_to):
    sent = []

    class Socket:
        def __init__(self, *kind) -> None: ...

        def __enter__(self):
            return self

        def __exit__(self, *_) -> None: ...

        def connect(self, to) -> None:
            sent.append(to)

        def sendall(self, data) -> None:
            sent.append(data)

    monkeypatch.setattr(main, "socket", types.SimpleNamespace(socket=Socket, AF_UNIX=1, SOCK_DGRAM=2))
    monkeypatch.delenv("NOTIFY_SOCKET", raising=False)
    main.sd_notify("READY=1")
    assert sent == []
    monkeypatch.setenv("NOTIFY_SOCKET", address)
    main.sd_notify("READY=1")
    assert sent == [connects_to, b"READY=1"]


def test_the_unit_file_takes_the_keys_from_systemd_and_holds_none():
    unit = UNIT.read_text("utf-8")
    lines = [line for line in unit.splitlines() if line and not line.startswith("#")]
    loaded = [line.split("=", 1)[1].split(":")[0] for line in lines if line.startswith("LoadCredential=")]
    assert loaded == ["arc", "hokieai"]
    assert "Type=notify" in lines and "WatchdogSec=10" in lines
    assert "RestartPreventExitStatus=78" in lines and "Restart=on-failure" in lines
    # The three values of the Hive bus (site/notes/software/network.md) and nothing else, so no key either.
    assert [line for line in lines if re.match("Set|Environment", line)] == [
        "Environment=RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=42 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST"]
    assert not re.search(r"key\s*=|sk-", unit, re.I)
    assert "python -m hive_exec.main'" in unit


def test_a_start_that_is_refused_raises_the_same_error_for_other_reasons(home):
    (home / "margins.json").write_text("[]", "utf-8")
    with pytest.raises(NotStarted, match="not a valid"):
        main.check(Settings.from_env())
