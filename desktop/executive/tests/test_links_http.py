import asyncio
import json

import httpx
import pytest

from hive_common import pages
from hive_exec import events, rules
from hive_exec.errors import AgentConflict, AgentUnreachable
from hive_exec.links import local_urls
from hive_exec.links.agents import HttpAgents
from hive_exec.links.composer import HttpComposer
from hive_exec.links.gateways import HttpGateways
from hive_exec.testing import build

ROVER, MULE = "rover-01", "mule-01"
ATTEMPT = "m12.r1.t15.a1"


class Net:
    """Answers each request from a table: "METHOD host:port/path?query" -> response, exception, or bytes of a stream
    that then stays open. What is not in the table does not answer, as a program that is not there."""

    def __init__(self) -> None:
        self.table: dict[str, httpx.Response | Exception | bytes] = {}
        self.calls: list[tuple[str, dict | None]] = []
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(self.answer))

    async def answer(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        key = f"{request.method} {url.host}:{url.port}{url.raw_path.decode()}"
        if key not in self.table:
            raise httpx.ConnectError("refused")
        found = self.table[key]
        if isinstance(found, bytes):
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Held(found))
        self.calls.append((key, json.loads(request.content) if request.content else None))
        if isinstance(found, Exception):
            raise found
        return found

    @property
    def last(self) -> tuple[str, dict | None]:
        return self.calls[-1]


class Held(httpx.AsyncByteStream):
    def __init__(self, text: bytes) -> None:
        self.text = text

    async def __aiter__(self):
        yield self.text
        await asyncio.Event().wait()


def stream(*parts: tuple[str, dict | str]) -> bytes:
    texts = (part if isinstance(part, str) else json.dumps(part) for _, part in parts)
    return "".join(f"id: 5f:{n}\nevent: {name}\ndata: {text}\n\n"
                   for n, ((name, _), text) in enumerate(zip(parts, texts, strict=True), 1)).encode()


async def collect(port, start, count: int) -> list[events.Event]:
    """The first `count` events of a port, and a moment more, so that one too many would show."""
    got: list[events.Event] = []
    await start(got.append)
    async with asyncio.timeout(5):
        while len(got) < count:
            await asyncio.sleep(0)
    for _ in range(20):
        await asyncio.sleep(0)
    await port.stop()
    return got


@pytest.fixture
async def net():
    net = Net()
    yield net
    await net.http.aclose()


@pytest.fixture
def agents(net):
    return HttpAgents(local_urls([ROVER, MULE], rules.AGENT_PORTS), net.http)


@pytest.fixture
def gateways(net):
    return HttpGateways(local_urls([ROVER, MULE], rules.GATEWAY_PORTS), net.http)


@pytest.fixture
def composer(net):
    return HttpComposer(rules.COMPOSER_URL, net.http)


def example(name: str, part: str = "executive") -> dict:
    return build.example(part, name)


# --- addresses ---

def test_the_ports_come_from_the_first_part_of_the_robot_id(caplog):
    ids = ["rover-01", "mule-07", "drone-01", "station-01"]
    assert local_urls(ids, rules.AGENT_PORTS) == {
        "rover-01": "http://127.0.0.1:8801", "mule-07": "http://127.0.0.1:8802", "drone-01": "http://127.0.0.1:8803"}
    assert local_urls(["drone-01"], rules.GATEWAY_PORTS) == {"drone-01": "http://127.0.0.1:8813"}
    assert "station-01" in caplog.text


async def test_a_robot_without_an_address_is_unreachable(agents):
    with pytest.raises(AgentUnreachable, match="station-01"):
        await agents.revoke("station-01", "g-1")


async def test_a_robot_without_an_address_gets_no_stream_and_its_stop_is_an_error_in_the_log(net, agents, gateways, caplog):
    net.table["GET 127.0.0.1:8801/v1/events"] = stream()
    got = await collect(agents, lambda put: agents.start(["station-01", ROVER], put), 1)
    assert got == [events.AgentStream(ROVER, True)]
    await gateways.start(["station-01"], got.append)
    await gateways.stop_robot("station-01", example("stop_request--drone-down", "gateway"))
    await gateways.stop()
    assert [r.levelname for r in caplog.records] == ["ERROR"] and net.calls == [] and len(got) == 1


# --- agents: the stream ---

async def test_every_event_of_an_agent_becomes_its_event(net, agents):
    hello, status = example("hello--reconnected"), build.status(ATTEMPT, "working")
    beat, bye = build.heartbeat(ROVER), example("bye--new-package") | {"robot_id": ROVER}
    net.table["GET 127.0.0.1:8801/v1/events"] = stream(
        ("hello", hello), ("status", status), ("proof", build.proof()), ("heartbeat", beat), ("bye", bye))
    got = await collect(agents, lambda put: agents.start([ROVER], put), 6)
    assert got == [events.AgentStream(ROVER, True), events.AgentHello(ROVER, hello), events.AgentStatus(ROVER, status),
                   events.AgentProof(ROVER, build.proof()), events.AgentBeat(ROVER, beat), events.AgentBye(ROVER, bye)]


async def test_a_bad_page_from_a_robot_is_dropped_and_logged(net, agents, caplog):
    good = build.status(ATTEMPT, "working")
    net.table["GET 127.0.0.1:8801/v1/events"] = stream(
        ("status", good | {"state": "nearly done"}), ("status", "no json"), ("status", build.heartbeat(ROVER)),
        ("rumor", good), ("status", good))
    got = await collect(agents, lambda put: agents.start([ROVER], put), 2)
    assert got == [events.AgentStream(ROVER, True), events.AgentStatus(ROVER, good)]
    assert len(caplog.records) == 4 and "nearly done" in caplog.text and "rumor" in caplog.text


STATUS = json.dumps(build.status(ATTEMPT, "working") | {"words": "WORDS", "at": 1798113600})
NOT_PLAIN = ["[" * 100_000, STATUS.replace("WORDS", "\\ud83d"), STATUS.replace("1798113600", "1e999"), STATUS.replace("1798113600", "NaN")]


@pytest.mark.parametrize("text", NOT_PLAIN, ids=range(len(NOT_PLAIN)))
async def test_what_cannot_be_stored_is_dropped_and_the_stream_goes_on(net, agents, composer, text):
    good = build.status(ATTEMPT, "working")
    net.table["GET 127.0.0.1:8801/v1/events"] = stream(("status", text), ("status", good))
    got = await collect(agents, lambda put: agents.start([ROVER], put), 2)
    assert got == [events.AgentStream(ROVER, True), events.AgentStatus(ROVER, good)]
    net.table[f"GET 127.0.0.1:8801/v1/attempts/{ATTEMPT}"] = httpx.Response(200, text=f"[{text}]")
    net.table["GET 127.0.0.1:8789/api/composer/robots/rover-01/versions/3/package.json"] = httpx.Response(200, text=text)
    with pytest.raises(AgentUnreachable):
        await agents.get_attempt(ROVER, ATTEMPT)
    with pytest.raises(OSError, match="Composer"):
        await composer.package(ROVER, 3)


async def test_a_page_of_another_robot_is_dropped(net, agents, gateways, caplog):
    net.table["GET 127.0.0.1:8801/v1/events"] = stream(("heartbeat", build.heartbeat(MULE)), ("heartbeat", build.heartbeat(ROVER)))
    net.table["GET 127.0.0.1:8811/v1/feed"] = stream(("state", build.gateway(MULE)), ("state", build.gateway(ROVER)))
    assert await collect(agents, lambda put: agents.start([ROVER], put), 2) == [
        events.AgentStream(ROVER, True), events.AgentBeat(ROVER, build.heartbeat(ROVER))]
    assert await collect(gateways, lambda put: gateways.start([ROVER], put), 2) == [
        events.GatewayStream(ROVER, True), events.GatewayState(ROVER, build.gateway(ROVER))]
    assert caplog.text.count("of mule-01 from the") == 2


async def test_each_robot_has_its_own_stream_and_a_second_start_opens_no_second_one(net, agents):
    for port in (8801, 8802):
        net.table[f"GET 127.0.0.1:{port}/v1/events"] = stream()

    async def start(put):
        await agents.start([ROVER], put)
        await agents.start([ROVER, MULE], put)

    assert await collect(agents, start, 2) == [events.AgentStream(ROVER, True), events.AgentStream(MULE, True)]


# --- agents: the calls ---

@pytest.mark.parametrize("code", [200, 201])
async def test_put_attempt_sends_the_goal_and_gives_the_status(net, agents, code):
    goal, status = build.goal(), build.status(build.goal()["attempt_id"], "submitted")
    key = f"PUT 127.0.0.1:8801/v1/attempts/{goal['attempt_id']}"
    net.table[key] = httpx.Response(code, json=status)
    assert await agents.put_attempt(ROVER, goal) == status
    assert net.last == (key, goal)


async def test_put_attempt_with_another_goal_is_a_conflict(net, agents):
    goal = build.goal()
    net.table[f"PUT 127.0.0.1:8801/v1/attempts/{goal['attempt_id']}"] = httpx.Response(409)
    with pytest.raises(AgentConflict, match=goal["attempt_id"]):
        await agents.put_attempt(ROVER, goal)


async def test_get_attempt_tells_status_and_proof_apart_by_their_schema(net, agents):
    key, status, proof = f"GET 127.0.0.1:8801/v1/attempts/{ATTEMPT}", build.status(ATTEMPT, "completed"), build.proof(ATTEMPT)
    net.table[key] = httpx.Response(200, json=[proof, status])
    assert await agents.get_attempt(ROVER, ATTEMPT) == (status, proof)
    net.table[key] = httpx.Response(200, json=[status])
    assert await agents.get_attempt(ROVER, ATTEMPT) == (status, None)
    net.table[key] = httpx.Response(404)
    assert await agents.get_attempt(ROVER, ATTEMPT) == (None, None)
    net.table[key] = httpx.Response(200, json=[status | {"state": "lost"}])
    with pytest.raises(AgentUnreachable, match="lost"):
        await agents.get_attempt(ROVER, ATTEMPT)


async def test_live_attempts_asks_for_one_mission_and_refuses_a_list_with_a_bad_status(net, agents):
    key, status = "GET 127.0.0.1:8801/v1/attempts?mission=m12&live=true", build.status(ATTEMPT, "working")
    net.table[key] = httpx.Response(200, json=[status])
    assert await agents.live_attempts(ROVER, "m12") == [status]
    net.table[key] = httpx.Response(200, json=[status, status | {"state": "lost"}])
    with pytest.raises(AgentUnreachable, match="lost"):
        await agents.live_attempts(ROVER, "m12")


async def test_cancel_gives_the_answer_of_the_agent(net, agents):
    cancel, answer = example("cancel--operator-stopped"), example("cancel_answer--stopping")
    key = f"POST 127.0.0.1:8801/v1/attempts/{cancel['attempt_id']}/cancel"
    net.table[key] = httpx.Response(202, json=answer)
    assert await agents.cancel(ROVER, cancel) == answer
    assert net.last == (key, cancel)


async def test_an_answer_about_something_else_is_no_answer(net, agents, composer):
    goal, cancel = build.goal(), example("cancel--operator-stopped")
    mine, path = build.status(goal["attempt_id"], "submitted"), f"127.0.0.1:8801/v1/attempts/{goal['attempt_id']}"
    for wrong in (mine | {"attempt_id": "m12.r1.t99.a1"}, mine | {"robot_id": MULE}):
        net.table[f"PUT {path}"], net.table[f"GET {path}"] = httpx.Response(201, json=wrong), httpx.Response(200, json=[wrong])
        with pytest.raises(AgentUnreachable, match="something else"):
            await agents.put_attempt(ROVER, goal)
        with pytest.raises(AgentUnreachable, match="something else"):
            await agents.get_attempt(ROVER, goal["attempt_id"])
    net.table["GET 127.0.0.1:8801/v1/attempts?mission=m12&live=true"] = httpx.Response(200, json=[mine | {"robot_id": MULE}])
    with pytest.raises(AgentUnreachable, match="something else"):
        await agents.live_attempts(ROVER, "m12")
    net.table[f"POST 127.0.0.1:8801/v1/attempts/{cancel['attempt_id']}/cancel"] = httpx.Response(
        202, json=example("cancel_answer--stopping") | {"attempt_id": "m12.r1.t99.a1"})
    with pytest.raises(AgentUnreachable, match="something else"):
        await agents.cancel(ROVER, cancel)
    for robot_id, version in ((MULE, 3), (ROVER, 4)):
        net.table[f"GET 127.0.0.1:8789/api/composer/robots/{robot_id}/versions/{version}/package.json"] = httpx.Response(200, json=build.package(ROVER))
        with pytest.raises(OSError, match="another package"):
            await composer.package(robot_id, version)


async def test_the_calls_without_an_answer(net, agents):
    answer, grant = example("answer--lead-allows-one-try"), example("grant--motion-tests")
    session = example("session--running")
    calls = [
        (f"POST 127.0.0.1:8801/v1/attempts/{answer['attempt_id']}/answer", 202, answer, lambda: agents.answer(ROVER, answer)),
        (f"PUT 127.0.0.1:8801/v1/grants/{grant['grant_id']}", 201, grant, lambda: agents.put_grant(ROVER, grant)),
        ("POST 127.0.0.1:8801/v1/grants/g-31/revoke", 202, None, lambda: agents.revoke(ROVER, "g-31")),
        ("PUT 127.0.0.1:8801/v1/session", 204, session, lambda: agents.put_session(ROVER, session)),
    ]
    for key, code, body, call in calls:
        net.table[key] = httpx.Response(code)
        assert await call() is None
        assert net.last == (key, body)
        net.table[key] = httpx.Response(503)
        with pytest.raises(AgentUnreachable, match="503"):
            await call()


async def test_an_id_cannot_leave_its_place_in_the_address(net, agents):
    net.table["POST 127.0.0.1:8801/v1/grants/..%2Fsession/revoke"] = httpx.Response(202)
    await agents.revoke(ROVER, "../session")


@pytest.mark.parametrize("answer, words", [
    (httpx.ConnectError("refused"), "ConnectError"), (httpx.Response(422), "422"), (httpx.Response(404), "404"),
    (httpx.Response(200, text="hello"), "JSON"), (httpx.Response(200, json={"schema": "hive.status/v1"}), "bad hive.status/v1"),
])
async def test_no_good_answer_means_unreachable_with_the_reason(net, agents, answer, words):
    goal = build.goal()
    net.table[f"PUT 127.0.0.1:8801/v1/attempts/{goal['attempt_id']}"] = answer
    with pytest.raises(AgentUnreachable, match=words):
        await agents.put_attempt(ROVER, goal)
    assert len(net.calls) == 1  # nothing is sent a second time


async def silent(_request: httpx.Request) -> httpx.Response:
    await asyncio.Event().wait()


async def test_every_call_ends_at_its_time_limit(monkeypatch, caplog):
    monkeypatch.setattr(rules, "AGENT_TIMEOUT_S", 0.01)
    async with httpx.AsyncClient(transport=httpx.MockTransport(silent)) as http:
        with pytest.raises(AgentUnreachable, match="TimeoutError"):
            await HttpAgents({ROVER: "http://127.0.0.1:8801"}, http).put_attempt(ROVER, build.goal())
        with pytest.raises(OSError, match="did not answer"):
            await HttpComposer(rules.COMPOSER_URL, http).robots()
        stop = example("stop_request--drone-down", "gateway")
        await HttpGateways({ROVER: "http://127.0.0.1:8811"}, http).stop_robot(ROVER, stop)
        assert "did not answer the stop" in caplog.text


# --- gateways ---

async def test_the_feed_of_a_gateway(net, gateways, caplog):
    state = build.gateway(ROVER)
    net.table["GET 127.0.0.1:8811/v1/feed"] = stream(("state", state | {"mode": "party"}), ("state", state))
    got = await collect(gateways, lambda put: gateways.start([ROVER], put), 2)
    assert got == [events.GatewayStream(ROVER, True), events.GatewayState(ROVER, state)]
    assert "party" in caplog.text


@pytest.mark.parametrize("cause", ["app_gone", "drone_down"])
async def test_a_stop_goes_to_the_gateway_of_that_robot(net, gateways, cause, caplog):
    request = pages.check(example("stop_request--drone-down", "gateway") | {"cause": cause})
    key = "POST 127.0.0.1:8812/api/gw/mule-01/stop"
    net.table[key] = httpx.Response(202, json={"schema": "hive.stop_answer/v1", "stop_id": request["stop_id"], "latch_epoch": 4})
    await gateways.stop_robot(MULE, request)
    assert net.last == (key, request)
    assert caplog.records == []


@pytest.mark.parametrize("cause", [None, *(c for c in pages.values("gateway:latch_cause") if c not in ("app_gone", "drone_down"))])
async def test_no_other_stop_is_sent(net, gateways, cause):
    request = {"schema": "hive.stop_request/v1", "stop_id": "stop-1"} | ({"cause": cause} if cause else {})
    with pytest.raises(ValueError, match="only for"):
        await gateways.stop_robot(ROVER, request)
    assert net.calls == []


@pytest.mark.parametrize("answer", [httpx.ConnectError("refused"), httpx.Response(500)])
async def test_a_stop_that_does_not_arrive_is_an_error_in_the_log(net, gateways, answer, caplog):
    net.table["POST 127.0.0.1:8811/api/gw/rover-01/stop"] = answer
    await gateways.stop_robot(ROVER, example("stop_request--drone-down", "gateway"))
    assert [r.levelname for r in caplog.records] == ["ERROR"]


# --- Composer ---

async def test_the_composer_stream_gives_the_robots_and_leaves_the_rest(net, composer, caplog):
    record = build.record(ROVER)
    net.table["GET 127.0.0.1:8789/api/composer/events"] = stream(
        ("run", "{}"), ("result", "{}"), ("robot", {"schema": "hive.robot_record/v1"}), ("robot", record))
    got = await collect(composer, composer.start, 2)
    assert got == [events.ComposerStream(True), events.RobotRecord(record)]
    assert len(caplog.records) == 1


async def test_robots_leaves_out_a_bad_record_and_logs_it(net, composer, caplog):
    good = [build.record(ROVER), build.record(MULE)]
    net.table["GET 127.0.0.1:8789/api/composer/robots"] = httpx.Response(200, json=[good[0], good[1] | {"state": "fine"}, good[1]])
    assert await composer.robots() == good
    assert "fine" in caplog.text


async def test_package_reads_the_file_of_that_version(net, composer):
    package = build.package(ROVER) | {"version": 3}
    net.table["GET 127.0.0.1:8789/api/composer/robots/rover-01/versions/3/package.json"] = httpx.Response(200, json=package)
    assert await composer.package(ROVER, 3) == package
    net.table["GET 127.0.0.1:8789/api/composer/robots/..%2Frover-01/versions/3/package.json"] = httpx.Response(200, json=package)
    with pytest.raises(OSError, match="another package"):  # not "refused": a robot id cannot leave its place in the address
        await composer.package("../rover-01", 3)


@pytest.mark.parametrize("answer", [httpx.ConnectError("refused"), httpx.Response(500), httpx.Response(500, json=[]), httpx.Response(200, text="<html>"),
                                    httpx.Response(200, json={"schema": "hive.package/v1"})])
async def test_a_composer_that_is_down_raises_oserror(net, composer, answer):
    net.table["GET 127.0.0.1:8789/api/composer/robots"] = answer
    net.table["GET 127.0.0.1:8789/api/composer/robots/rover-01/versions/3/package.json"] = answer
    with pytest.raises(OSError, match="Composer"):
        await composer.robots()
    with pytest.raises(OSError, match="Composer"):
        await composer.package(ROVER, 3)


async def test_a_port_closes_the_client_that_it_made():
    port = HttpComposer(rules.COMPOSER_URL)
    assert port._http.trust_env is False  # a proxy named in the environment is not asked for 127.0.0.1
    await port.stop()
    with pytest.raises(RuntimeError):
        await port.robots()
