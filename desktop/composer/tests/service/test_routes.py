"""Every route over HTTP, on a real server with a made-up reader."""

import asyncio
import contextlib
import hashlib
import json
import os
import socket
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from hive_common import pages
from hive_composer.service import events as stream
from hive_composer.service import files as uploads
from hive_composer.service.app import create_app
from hive_composer.service.events import Events
from hive_composer.service.files import Files
from hive_composer.service.main import server_config
from hive_composer.service.refused import BadMessage
from hive_composer.service.runs import Runs
from hive_composer.service.store import APPROVAL, COMMAND, RUN, Store

from . import made

APP = {"origin": "http://localhost:8780"}
ROUTES = json.loads((made.CONTRACTS / "onboarding/routes.json").read_text("utf-8"))
HASH = "sha256:" + "0" * 64
FINAL = made.example("final_decision--mule-and-its-partner")


class Service:
    def __init__(self, folder: Path, http: httpx.AsyncClient, store: Store, runs: Runs) -> None:
        self.folder, self.http, self.store, self.runs, self.gives = folder, http, store, runs, []
        self.filter = lambda message: None  # test_typed.py has the real one

    async def read(self, order):
        found = self.gives.pop(0) if self.gives else made.built(order)
        return found(order) if callable(found) else found

    async def get(self, path: str, page: str | None = None, status: int = 200):
        answer = await self.http.get(f"/api/composer{path}")
        assert answer.status_code == status, answer.text
        for one in answer.json() if isinstance(answer.json(), list) else [answer.json()]:
            pages.check(one, page)
        return answer.json()

    async def post(self, path: str, body: dict, code: str = ""):
        """The run that comes back. With `code` the refusal that is expected."""
        answer = await self.http.post(f"/api/composer{path}", json=body, headers=APP)
        assert answer.status_code == (409 if code else 200), answer.text
        pages.check(answer.json(), "hive.composer_refusal/v1" if code else "hive.onboarding_run/v1")
        assert not code or answer.json()["code"] == code
        return answer.json()

    async def put(self, content: bytes, name: str = "") -> httpx.Response:
        name = name or "sha256:" + hashlib.sha256(content).hexdigest()
        return await self.http.put(f"/api/composer/files/{name}", content=content, headers=APP)

    async def until(self, state: str, run_id: str = "c1") -> dict:
        async with asyncio.timeout(10):
            while (run := await self.get(f"/runs/{run_id}"))["state"] != state:
                await asyncio.sleep(0.01)
        return run

    async def reviewing(self) -> dict:
        await self.post("/runs", made.intake())
        await self.until("reviewing")
        return await self.get("/runs/c1/bundle")


@pytest.fixture
async def service(tmp_path):
    store, files = Store(tmp_path, made.Clock()), Files(tmp_path / "uploads")
    events = Events(store)
    runs = Runs(store, lambda order: found.read(order), made.Clock(), files, events.changed)
    with socket.create_server(("127.0.0.1", 0)) as port:
        number = port.getsockname()[1]
        server = uvicorn.Server(server_config(create_app(store, runs, files, events, number, lambda message: found.filter(message)), number))
        server.capture_signals = contextlib.nullcontext
        serving = asyncio.create_task(server.serve(sockets=[port]))
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{number}") as http:
            found = Service(tmp_path, http, store, runs)
            yield found
        server.should_exit = True
        await serving
        await runs.stop()
        store.close()


# The routes


async def test_the_routes_are_those_of_the_format_and_no_other(tmp_path):
    store = Store(tmp_path)
    app = create_app(store, None, Files(tmp_path / "uploads"), Events(store), 8789, None)
    there = {(method, route.path) for route in app.routes for method in route.methods}
    assert there == {(route["method"], route["path"]) for route in ROUTES if route["program"].startswith("Composer")}
    store.close()


async def test_a_typed_secret_reaches_no_run_no_command_and_no_decision(service):
    bundle = await service.reviewing()
    before = service.store.newest(RUN)

    def refuse(message):
        raise BadMessage(["$.by: this looks like a password"])
    service.filter = refuse
    for path, body in (("/runs", made.intake("rover-02")), ("/runs/c1/commands", made.command("close")),
                       ("/runs/c1/review", made.decision("approve", bundle))):
        answer = await service.http.post(f"/api/composer{path}", json=body, headers=APP)
        assert (answer.status_code, answer.json()) == (422, {"detail": "$.by: this looks like a password"})
    assert service.store.newest(RUN) == before and not service.store.lines(APPROVAL) and not service.store.lines(COMMAND)


async def test_from_the_upload_to_the_first_click(service):
    content = b"MAV_SYS_ID\t1\t1\n"
    assert (await service.put(content)).status_code == 204 == (await service.put(content)).status_code
    upload = {"kind": "param_file", "path": "drone.params", "content_hash": "sha256:" + hashlib.sha256(content).hexdigest()}
    service.gives = [made.SETUPS]
    run = await service.post("/runs", made.intake(inputs=[*made.intake()["inputs"], upload], not_provided=[]))
    assert (run["run_id"], run["state"]) == ("c1", "reading")
    await service.until("picking_setup")
    await service.post("/runs/c1/commands", made.command("pick_setup", setup_id="with_arm"))
    await service.until("reviewing")
    bundle = await service.get("/runs/c1/bundle", "hive.review_bundle/v1")
    plan = await service.get("/runs/c1/plan", "hive.test_plan/v1")
    package = await service.get("/robots/rover-01/versions/1/package.json", "hive.package/v1")
    graph = await service.get("/robots/rover-01/versions/1/expected-graph.json", "hive.expected_graph/v1")
    assert [bundle[f"{name}_hash"] for name in ("package", "graph", "plan")] == [
        made.hash_of(message, f"{name}_hash") for name, message in (("package", package), ("graph", graph), ("plan", plan))]

    ready = await service.post("/runs/c1/review", made.decision("approve", bundle))
    assert ready["state"] == "ready"
    [robot] = await service.get("/robots", "hive.robot_record/v1")
    assert robot == await service.get("/robots/rover-01") and (robot["state"], robot["version"]) == ("reviewed", 1)
    assert (await service.get("/robots/rover-01/gaps", "hive.gap_report/v1"))["gaps"] == package["gaps"]
    [approval] = await service.get("/approvals", "hive.robot_approval/v1")
    assert (approval["kind"], approval["bundle_hash"]) == ("review", bundle["bundle_hash"])


async def test_the_newest_run_comes_first(service):
    for number in range(11):
        await service.post("/runs", made.intake(f"rover-{number + 1:02}"))
    assert [run["run_id"] for run in await service.get("/runs")] == [f"c{number}" for number in range(11, 0, -1)]


@pytest.mark.parametrize("path", ["/robots/rover-02", "/robots/rover-01/gaps", "/robots/rover-01/drift", "/runs/c2", "/runs/c2/bundle",
                                  "/runs/c2/plan", "/runs/c2/results", "/robots/rover-01/versions/2/package.json",
                                  "/robots/rover-01/versions/1/calibration.json", "/robots/rover-01/versions/1/bundle.json",
                                  "/robots/rover-01/versions/..%2f1/package.json", "/robots/rover-02/gaps", "/robots/rover-02/drift"])
async def test_what_is_not_there_is_404_with_the_refusal(service, path):
    await service.reviewing()
    if "%2f" in path:
        assert (await service.http.get(f"/api/composer{path}")).status_code == 404
    else:
        assert (await service.get(path, "hive.composer_refusal/v1", 404))["code"] == "unknown_id"


# What is refused


WRITES = {"/runs": made.intake(), "/runs/c1/commands": made.command("close"),
          "/runs/c1/review": {"schema": "hive.review_decision/v1", "bundle_hash": HASH, "plan_hash": HASH, "verdict": "approve",
                              "by": "Maya"},
          "/runs/c1/tests/streams": {"schema": "hive.test_command/v1", "command": "start", "by": "Maya", "watcher": "Sam"},
          "/runs/c1/approval": FINAL}


def test_every_writing_route_is_tried():
    paths = {route["path"] for route in ROUTES if route["program"].startswith("Composer") and route["method"] == "POST"}
    assert {path.replace("c1", "{run_id}").replace("streams", "{test_id}") for path in WRITES} == {
        path.removeprefix("/api/composer") for path in paths}


@pytest.mark.parametrize("path", WRITES)
async def test_a_bad_message_is_refused_with_its_first_error(service, path):
    if path != "/runs":
        await service.reviewing()
    before = await service.get("/runs")
    extra = WRITES[path] | {"by": "Maya", "key": "sk-hunter2"}
    missing = {key: value for key, value in WRITES[path].items() if key != "by"}
    for body, says in ((json.dumps(extra), "$: it has a field that this page does not know"), ("[1, 2]", "$: "), ("{", "$: the body"),
                       (json.dumps(missing), "$: 'by' is a required property"), ('{"a": NaN}', "$: the body"), ("", "$: the body"),
                       (json.dumps(WRITES[path] | {"by": {"hunter2": 1}}), "$.by: ")):
        answer = await service.http.post(f"/api/composer{path}", content=body, headers=APP | {"content-type": "application/json"})
        assert answer.status_code == 422 and answer.json()["detail"].startswith(says), (body, answer.text)
        assert "hunter2" not in answer.text
    assert before == await service.get("/runs")


async def test_what_belongs_to_onboarding_is_refused_and_leaves_nothing(service):
    bundle = await service.reviewing()
    tests = [one["test_id"] for one in (await service.get("/runs/c1/plan"))["tests"]]
    for state in ("reviewing", "ready"):
        for test_id in tests:
            says = (await service.post(f"/runs/c1/tests/{test_id}", WRITES["/runs/c1/tests/streams"], "wrong_state"))["says"]
            assert "not built yet" in says
        assert "not built yet" in (await service.post("/runs/c1/approval", FINAL, "wrong_state"))["says"]
        await service.post("/runs/c1/tests/moonwalk", WRITES["/runs/c1/tests/streams"], "unknown_id")
        assert await service.get("/runs/c1/results") == [] and (await service.get("/runs/c1"))["state"] == state
        if state == "reviewing":
            await service.post("/runs/c1/review", made.decision("approve", bundle))
    assert [one["kind"] for one in await service.get("/approvals")] == ["review"]


async def test_a_package_of_drafts_never_reaches_a_person(service):
    service.gives = [lambda order: made.built(order, drafts=True)]
    await service.post("/runs", made.intake())
    assert "no person has approved" in (await service.until("failed"))["says"]
    for path in ("/runs/c1/bundle", "/runs/c1/plan", "/robots/rover-01/versions/1/package.json"):
        await service.get(path, "hive.composer_refusal/v1", 404)
    await service.post("/runs/c1/review", WRITES["/runs/c1/review"], "wrong_state")


async def test_every_refusal_of_the_runs_comes_with_its_code(service):
    bundle = await service.reviewing()
    await service.post("/runs", made.intake(), "run_open")
    await service.post("/runs/c1/review", WRITES["/runs/c1/review"], "stale_hash")
    margin = {"limit_id": "base.speed", "value": 9, "unit": "m/s", "says": "Faster."}
    await service.post("/runs/c1/review", made.decision("change", bundle, margins=[margin]), "margin_loosens")
    await service.post("/runs/c2/commands", made.command("close"), "unknown_id")


# Uploads


async def test_a_file_that_is_not_what_its_address_says_is_not_kept(service, monkeypatch):
    monkeypatch.setattr(uploads, "MAX_MB", 1)
    for content, name in ((b"other", HASH), (b"x" * (2**20 + 1), ""), (b"x", "x"), (b"x", HASH.upper())):
        answer = await service.put(content, name)
        assert (answer.status_code, answer.json()["code"]) == (409, "bad_file"), name
        pages.check(answer.json())
    assert (await service.put(b"x", "sha256:..%2f..%2fcomposer.sqlite")).status_code == 404
    assert (await service.put(b"")).status_code == 204
    assert [path.name for path in (service.folder / "uploads").iterdir()] == [hashlib.sha256(b"").hexdigest()]


async def test_an_upload_that_breaks_off_leaves_nothing(service):
    port = service.http.base_url.port
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"PUT /api/composer/files/{HASH} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: {APP['origin']}\r\n"
                 "Content-Length: 1000\r\n\r\nhalf".encode())
    await writer.drain()
    async with asyncio.timeout(5):
        while not list((service.folder / "uploads").iterdir()):
            await asyncio.sleep(0.01)
        writer.close()
        while list((service.folder / "uploads").iterdir()):
            await asyncio.sleep(0.01)


def test_what_a_crash_left_of_an_upload_is_removed_at_the_start(tmp_path):
    (tmp_path / "0.part").write_bytes(b"half")
    (tmp_path / ("a" * 64)).write_bytes(b"whole")
    files = Files(tmp_path)
    assert files.has("sha256:" + "a" * 64) and not files.has("sha256:" + "b" * 64) and not files.has("0.part")
    assert [path.name for path in tmp_path.iterdir()] == ["a" * 64]


def test_an_upload_that_nobody_used_gets_old(tmp_path):
    for letter, age_s in (("a", 90000), ("b", 80000)):
        (tmp_path / (letter * 64)).write_bytes(b"x")
        os.utime(tmp_path / (letter * 64), (time.time() - age_s,) * 2)
    files = Files(tmp_path)
    assert files.old() == {"sha256:" + "a" * 64}
    files.forget("sha256:" + "a" * 64)
    assert [path.name for path in tmp_path.iterdir()] == ["b" * 64]


async def test_a_full_disk_is_said(service, monkeypatch):
    def full(self, target):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "replace", full)
    answer = await service.put(b"x")
    assert answer.status_code == 507 and "disk" in answer.json()["detail"]


# The guard


async def test_only_the_own_address_and_the_own_app_get_in(service):
    port = service.http.base_url.port
    for host in ("evil.example", "127.0.0.1", f"127.0.0.1:{port}.evil.example"):
        assert (await service.http.get("/api/composer/runs", headers={"host": host})).status_code == 421
    for host in (f"localhost:{port}", "localhost:8780", "127.0.0.1:8780"):
        assert (await service.http.get("/api/composer/runs", headers={"host": host})).status_code == 200
    body = {"json": made.intake()}
    for headers in ({}, {"origin": "null"}, {"origin": "https://evil.example"}, {"origin": APP["origin"] + ".evil.example"},
                    {"sec-fetch-site": "cross-site"}, {"sec-fetch-site": "same-site"}):
        assert (await service.http.post("/api/composer/runs", headers=headers, **body)).status_code == 403
        assert (await service.http.put(f"/api/composer/files/{HASH}", headers=headers, content=b"x")).status_code == 403
        if headers:
            assert (await service.http.get("/api/composer/runs", headers=headers)).status_code == 403
    assert await service.get("/runs") == []


async def test_only_json_of_a_fair_size_is_read(service):
    headers = APP | {"content-type": "text/plain"}
    assert (await service.http.post("/api/composer/runs", headers=headers, content=b"{}")).status_code == 415
    headers = APP | {"content-type": "application/json"}
    assert (await service.http.post("/api/composer/runs", headers=headers, content=b" " * 262145)).status_code == 413

    async def pieces():
        for _ in range(300):
            yield b" " * 1024
    assert (await service.http.post("/api/composer/runs", headers=headers, content=pieces())).status_code == 413
    assert (await service.http.delete("/api/composer/runs/c1", headers=APP)).status_code == 405


# The stream


async def heard(service, count: int) -> list[tuple[str, dict]]:
    """The next `count` events of a new stream."""
    found, name = [], ""
    async with asyncio.timeout(10), service.http.stream("GET", "/api/composer/events") as answer:
        assert answer.headers["content-type"].startswith("text/event-stream")
        async for line in answer.aiter_lines():
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                found.append((name, pages.check(pages.read(line.removeprefix("data: ")))))
            if len(found) == count:
                return found


async def test_a_new_reader_gets_every_robot_and_every_open_run_once(service):
    await service.reviewing()
    await service.post("/runs/c1/commands", made.command("close"))
    await service.post("/runs", made.intake("mule-01"))
    await service.until("reviewing", "c2")
    found = await heard(service, 3)
    assert sorted((name, message.get("run_id", ""), message["robot_id"]) for name, message in found) == [
        ("robot", "", "rover-01"), ("robot", "c2", "mule-01"), ("run", "c2", "mule-01")]


async def test_a_reader_hears_of_every_change(service):
    listening = asyncio.create_task(heard(service, 3))
    await asyncio.sleep(0.2)
    await service.reviewing()
    found = await listening
    assert {name for name, _ in found} == {"robot", "run"}
    assert found[-1][1]["state"] in ("reading", "reviewing")


async def test_a_quiet_stream_shows_that_it_lives(service, monkeypatch):
    monkeypatch.setattr(stream, "PING_S", 0.05)
    async with asyncio.timeout(5), service.http.stream("GET", "/api/composer/events") as answer:
        pings = 0
        async for line in answer.aiter_lines():
            pings += line == ": ping"
            if pings == 3:
                break
