"""The routes of the mission, the rights and the files: what reaches the engine, and what each answer looks like."""

import json

import httpx
import pytest

from hive_common import pages
from hive_exec import events, rules
from hive_exec.errors import DiskRefused, NotFound, Refused
from hive_exec.http.app import create_app
from hive_exec.http.stream import Presence
from hive_exec.log import FILE, MissionLog
from hive_exec.settings import Settings
from hive_exec.testing import build

SECRET = "sk-very-secret-1234"
ATTEMPT = "m12.r3.t8.a1"
STATE = build.example("executive", "mission_state--gripping")
GRANT = build.example("executive", "grant--motion-tests")


def page(name: str) -> dict:
    return build.example("executive", name)


ACT = page("operator_act--resume")
START = page("mission_request--red-box")
ANSWER = page("answer--lead-allows-one-try")
LEASE = page("lease_request--mule-tests")

# method, address below /api/exec, body, name of the body's page, the event, the status of the good answer, its refusals
ASKS = [
    ("POST", "missions", START, "mission_request", events.StartMission(START), 201,
     ("mission_running", "calibration_running", "robot_not_ready", "planner_down")),
    ("POST", "mission/clarify", page("question_answer--red"), "question_answer",
     events.AnswerQuestion(page("question_answer--red")), 200, ("wrong_state",)),
    ("POST", "mission/messages", page("operator_message--hint"), "operator_message",
     events.Message(page("operator_message--hint")), 200, ("wrong_state",)),
    ("POST", "mission/approval", page("approval--approve"), "approval",
     events.Approve(page("approval--approve")), 200, ("plan_changed", "wrong_state", "robot_not_ready")),
    ("POST", "mission/suspend", ACT, "operator_act", events.Suspend(ACT), 200, ("wrong_state",)),
    ("POST", "mission/resume", ACT, "operator_act", events.Resume(ACT), 200,
     ("wrong_state", "robot_not_ready", "drone_in_air", "map_lost")),
    ("POST", "mission/end", ACT, "operator_act", events.End(ACT), 200, ("wrong_state",)),
    ("POST", "mission/steps/t3/done", ACT, "operator_act", events.StepDone("t3", ACT), 200, ("wrong_state",)),
    ("POST", "mission/steps/t3/cannot", ACT, "operator_act", events.StepCannot("t3", ACT), 200, ("wrong_state",)),
    ("POST", f"mission/hand-ups/{ANSWER['attempt_id']}/answer", ANSWER, "answer",
     events.HandUpAnswer(ANSWER["attempt_id"], ANSWER), 200, ("wrong_state",)),
    ("POST", "leases/mule_deck/release", ACT, "operator_act", events.ReleaseLease("mule_deck", ACT), 200,
     ("not_safe_to_free", "wrong_state")),
    ("POST", "leases/motion/release", ACT, "operator_act", events.ReleaseLease("motion", ACT), 200, ("drone_in_air",)),
    ("POST", "leases/motion", LEASE, "lease_request", events.LeaseAsk(LEASE), 201,
     ("mission_running", "calibration_running", "person_on_floor")),
    ("PUT", "leases/motion/motion-3", None, None, events.LeaseRenew("motion-3"), 200, ()),
    ("DELETE", "leases/motion/motion-3", None, None, events.LeaseBack("motion-3"), 204, ()),
    ("POST", "views", page("view_request--kept-pictures"), "view_request",
     events.ViewAsk(page("view_request--kept-pictures")), 200, ("robot_not_ready",)),
]
WITH_BODY = [ask for ask in ASKS if ask[2]]
IDS = [f"{a[0]} {a[1]}" for a in ASKS]
BODY_IDS = [f"{a[0]} {a[1]}" for a in WITH_BODY]


class Engine:
    """Keeps what was asked, and gives `answer` or raises it."""

    def __init__(self, missions_dir) -> None:
        self.ctx = build.make_ctx(settings=Settings(missions_dir=missions_dir))
        self.ready = True
        self.asked: list[events.Event] = []
        self.answer: object = STATE

    def put(self, event) -> None: ...

    async def ask(self, event):
        self.asked.append(event)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    async def rows_after(self, after):
        for row in ():
            yield row


@pytest.fixture
def engine(tmp_path):
    return Engine(tmp_path)


@pytest.fixture
async def http(engine):
    app = create_app(engine, None, Presence(engine.put))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost:8780/api/exec/",
                                 headers={"origin": rules.APP_ORIGINS[1]}) as client:
        yield client


@pytest.mark.parametrize("method, path, body, name, event, status, refusals", ASKS, ids=IDS)
async def test_a_good_request_becomes_its_event_and_gives_the_reply(http, engine, method, path, body, name, event, status, refusals):
    answer = await http.request(method, path, json=body) if body else await http.request(method, path)
    assert answer.status_code == status
    assert engine.asked == [event]
    assert answer.content == b"" if status == 204 else answer.json() == STATE


@pytest.mark.parametrize("method, path, body, name, event, status, refusals", ASKS, ids=IDS)
async def test_each_refusal_is_a_page_and_a_missing_thing_is_404(http, engine, method, path, body, name, event, status, refusals):
    for refusal in refusals:
        engine.answer = Refused(refusal, "This cannot be done now.", 2 if refusal == "plan_changed" else None)
        answer = await http.request(method, path, json=body)
        assert answer.status_code == 409
        said = pages.check(answer.json(), "hive.exec_refusal/v1")
        assert (said["refusal"], said["words"]) == (refusal, "This cannot be done now.")
        assert said.get("plan_version") == (2 if refusal == "plan_changed" else None)
    engine.answer = NotFound("There is no such thing.")
    answer = await http.request(method, path, json=body) if body else await http.request(method, path)
    assert (answer.status_code, answer.json()) == (404, {"detail": "There is no such thing."})


@pytest.mark.parametrize("method, path, body, name, event, status, refusals", WITH_BODY, ids=BODY_IDS)
async def test_a_bad_body_is_refused_without_repeating_it(http, engine, method, path, body, name, event, status, refusals):
    first = next(field for field in body if field != "schema")
    for bad in (body | {"extra": SECRET}, body | {SECRET: 1}, body | {first: [SECRET]}, body | {"schema": SECRET}, [SECRET], SECRET, None, {}):
        answer = await http.request(method, path, json=bad)
        assert answer.status_code == 422, bad
        assert answer.json()["detail"] and SECRET not in answer.text
    assert engine.asked == []


@pytest.mark.parametrize("raw", [
    b"", b"{", b"\xff\xfe", b'{"a": NaN}', b'{"a": 1e999}', b'{"a": "\\ud83d"}', b"[" * 60000, b'{"a": ' + b"9" * 5000 + b"}",
])
async def test_what_is_not_json_text_is_refused(http, engine, raw):
    answer = await http.post("mission/suspend", content=raw, headers={"content-type": "application/json"})
    assert (answer.status_code, answer.json()) == (422, {"detail": ["$: the body is not valid JSON"]})
    assert engine.asked == []


async def test_a_bad_body_lists_at_most_twenty_errors(http, engine):
    bad = page("approval--approve") | {"allow": [f"{SECRET}-{n}" for n in range(50)]}
    answer = await http.post("mission/approval", json=bad)
    assert answer.status_code == 422
    assert len(answer.json()["detail"]) == 20 and SECRET not in answer.text
    assert engine.asked == []


async def test_the_attempt_in_the_address_must_be_the_one_in_the_body(http, engine):
    answer = await http.post("mission/hand-ups/m12.r9.t9.a9/answer", json=ANSWER)
    assert answer.status_code == 422
    assert engine.asked == []


@pytest.mark.parametrize("method, path", [
    ("POST", "mission/steps/{}/done"), ("POST", "mission/steps/{}/cannot"), ("POST", "mission/hand-ups/{}/answer"),
    ("POST", "leases/{}/release"), ("PUT", "leases/motion/{}"), ("DELETE", "leases/motion/{}"),
    ("GET", "missions/{}/frames/o55"), ("GET", "missions/m12/frames/{}"), ("GET", "missions/{}/export"),
])
async def test_a_path_piece_with_a_wrong_form_reaches_nothing(http, engine, monkeypatch, method, path):
    monkeypatch.setattr(MissionLog, "open", lambda folder: pytest.fail(f"{folder} was opened"))
    for value in ("%2e%2e", "..%2f..%2fetc", "..%5c..", "m12%0a", "x", "%00", "C:%5cx"):
        answer = await http.request(method, path.format(value), json=ACT if method == "POST" else None)
        assert answer.status_code == 404, value
    assert engine.asked == []


async def test_state_shows_the_whole_page_also_without_a_mission(http, engine):
    answer = await http.get("state")
    assert answer.status_code == 200
    assert pages.check(answer.json(), "hive.mission_state/v1")["mission_id"] == "m12"
    engine.ctx.state.state = None
    engine.ctx.state.last_event = 0
    assert (await http.get("state")).json() == {"schema": "hive.mission_state/v1", "last_event": 0, "grants": []}


async def test_state_carries_the_plan(http, engine):
    engine.ctx.state.plan = build.plan()
    assert (await http.get("state")).json()["plan"] == build.plan()


async def test_health_is_empty_and_says_503_until_the_engine_is_ready(http, engine):
    answer = await http.get("health")
    assert (answer.status_code, answer.content) == (200, b"")
    engine.ready = False
    answer = await http.get("health")
    assert (answer.status_code, answer.content) == (503, b"")


def write_log(missions_dir, mission_id: str) -> list[dict]:
    (missions_dir / mission_id).mkdir()
    log = MissionLog.create(missions_dir / mission_id, mission_id)
    rows = [build.row(1, "mission_created", mission_id=mission_id, words="The goal \u2028 came in.", message=START),
            build.row(2, "operator_message", mission_id=mission_id)]
    for row in rows:
        log.append(row)
    log.close()
    return rows


async def test_the_list_of_missions_and_the_export_come_from_the_logs(http, tmp_path):
    assert (await http.get("missions")).json() == []
    rows = write_log(tmp_path, "m12")
    write_log(tmp_path, "m13")
    listed = (await http.get("missions")).json()
    assert [pages.check(line, "hive.mission_summary/v1")["mission_id"] for line in listed] == ["m13", "m12"]
    answer = await http.get("missions/m12/export")
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "application/x-ndjson"
    assert [json.loads(line) for line in answer.text.split("\n")[:-1]] == rows
    assert (await http.get("missions/m99/export")).status_code == 404


@pytest.mark.parametrize("damage", [b"", b"this is no database, only a broken file" * 40])
async def test_a_log_that_cannot_be_read_is_said_and_no_crash(http, tmp_path, damage):
    (tmp_path / "m12").mkdir()
    (tmp_path / "m12" / FILE).write_bytes(damage)
    answer = await http.get("missions/m12/export")
    assert answer.status_code == 404 and "m12 cannot be read" in answer.json()["detail"]
    assert (await http.get("missions")).json() == []


async def test_a_disk_that_refuses_is_said_in_the_answer(http, engine):
    engine.answer = DiskRefused("The mission log did not take row 5 (operator_message): database or disk is full")
    answer = await http.post("mission/messages", json=page("operator_message--hint"))
    assert (answer.status_code, answer.json()) == (507, {"detail": str(engine.answer)})


async def test_a_picture_is_sent_as_jpeg(http, engine, tmp_path):
    engine.answer = tmp_path / "p1.jpg"
    assert (await http.get("missions/m12/frames/o55")).status_code == 404
    engine.answer.write_bytes(b"\xff\xd8picture")
    answer = await http.get("missions/m12/frames/o55")
    assert (answer.status_code, answer.content) == (200, b"\xff\xd8picture")
    assert answer.headers["content-type"] == "image/jpeg"
    assert engine.asked[-1] == events.FrameAsk("m12", "o55")
    engine.answer = NotFound("There is no such picture.")
    assert (await http.get("missions/m12/frames/o56")).status_code == 404


def all_routes(app) -> set[tuple[str, str]]:
    """Every method and path, read from the list of the shared pages, so that a route that is missing shows too."""
    listed = json.loads((pages.FOLDER / "executive" / "routes.json").read_text("utf-8"))
    return {(r["method"], r["path"]) for r in listed if r["path"].startswith("/api/exec/")}


FILL = {"{task_id}": "t3", "{attempt_id}": ATTEMPT, "{grant_id}": "motion-3", "{mission_id}": "m12",
        "{observation_id}": "o55", "{job}": "decide"}


async def test_every_route_of_the_shared_pages_exists_and_stands_behind_the_guard(engine):
    app = create_app(engine, None, Presence(engine.put))
    routes = all_routes(app)
    assert len(routes) == 26
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost:8780") as http:
        for method, path in sorted(routes):
            for name, value in FILL.items():
                path = path.replace(name, value)
            origin = {"origin": rules.APP_ORIGINS[1]}

            async def code(headers: dict, content: bytes | None = None, method: str = method, path: str = path) -> int:
                return (await http.request(method, path, headers=headers, content=content)).status_code

            assert await code({"origin": "https://evil.example"}) == 403, path
            assert await code({"sec-fetch-site": "cross-site"}) == 403, path
            assert await code(origin | {"host": "evil.example"}) == 421, path
            assert (await http.request("PATCH", path, headers=origin)).status_code == 405, path  # the path is known
            if method != "GET":
                assert await code({}) == 403, path
                assert await code(origin, b"{}") == 415, path
    assert engine.asked == []


async def test_the_port_of_the_settings_is_an_own_address_too(tmp_path):
    engine = Engine(tmp_path)
    engine.ctx.settings = Settings(missions_dir=tmp_path, port=9000)
    app = create_app(engine, None, Presence(engine.put))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:9000") as http:
        for host, status in (("127.0.0.1:9000", 200), ("localhost:9000", 200), ("localhost:8780", 200), ("127.0.0.1:9001", 421),
                             ("evil.example:9000", 421)):
            assert (await http.get("/api/exec/health", headers={"host": host})).status_code == status, host


async def test_an_address_with_a_slash_at_the_end_is_not_sent_on(http):
    answer = await http.get("state/")
    assert answer.status_code == 404
    assert "location" not in answer.headers


async def test_the_pages_of_openapi_are_off(http):
    for path in ("/docs", "/redoc", "/openapi.json", "/api/exec/openapi.json"):
        assert (await http.get(f"http://localhost:8780{path}")).status_code == 404
