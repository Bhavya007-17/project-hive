"""The guard before every route: Host, Origin, Sec-Fetch-Site, kind and size of a body; and what an error text may say."""

import httpx
import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from hive_common import pages
from hive_exec import rules
from hive_exec.errors import NotFound
from hive_exec.http.guard import Guard, piece, plain_error

APP = rules.APP_ORIGINS[0]
JSON = {"content-type": "application/json"}
METHODS = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]


async def _echo(request: Request) -> PlainTextResponse:
    return PlainTextResponse(f"{request.method} {(await request.body()).decode()}")


def client(max_body: int = 65536) -> httpx.AsyncClient:
    inner = Starlette(routes=[Route("/{path:path}", _echo, methods=METHODS)])
    app = Guard(inner, rules.HOSTS, rules.APP_ORIGINS, max_body)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8788")


@pytest.mark.parametrize("method", METHODS)
async def test_a_foreign_host_is_refused_on_every_method(method):
    async with client() as http:
        for host in ("evil.example", "127.0.0.1", "localhost:80", "127.0.0.1:8788.evil.example", ""):
            answer = await http.request(method, "/x", headers={"host": host, "origin": APP})
            assert answer.status_code == 421, host


@pytest.mark.parametrize("method", METHODS)
async def test_a_foreign_origin_is_refused_on_every_method(method):
    async with client() as http:
        for origin in ("https://evil.example", "null", "http://localhost:3000", APP + ".evil.example"):
            answer = await http.request(method, "/x", headers={"origin": origin})
            assert answer.status_code == 403, origin
            assert "access-control-allow-origin" not in answer.headers


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("site", ["cross-site", "same-site"])
async def test_a_foreign_page_without_origin_is_refused(method, site):
    async with client() as http:
        assert (await http.request(method, "/x", headers={"sec-fetch-site": site})).status_code == 403


async def test_every_own_host_is_accepted_also_the_one_that_caddy_passes_on():
    async with client() as http:
        for host in (*rules.HOSTS, "LOCALHOST:8780"):
            answer = await http.get("/x", headers={"host": host, "sec-fetch-site": "same-origin"})
            assert answer.status_code == 200, host


async def test_two_hosts_or_two_origins_are_refused():
    async with client() as http:
        assert (await http.get("/x", headers=[("host", rules.HOSTS[0]), ("host", rules.HOSTS[1])])).status_code == 421
        assert (await http.get("/x", headers=[("origin", APP), ("origin", "https://evil.example")])).status_code == 403


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
async def test_a_write_needs_an_origin(method):
    async with client() as http:
        assert (await http.request(method, "/x")).status_code == 403
        assert (await http.request(method, "/x", headers={"origin": APP})).status_code == 200


async def test_the_composer_may_ask_for_the_motion_right_without_an_origin_and_for_nothing_else():
    own = {"x-hive-client": "composer"}
    async with client() as http:
        good = [("POST", "/api/exec/leases/motion"), ("PUT", "/api/exec/leases/motion/motion-3"), ("DELETE", "/api/exec/leases/motion/motion-3")]
        for method, path in good:
            assert (await http.request(method, path, headers=own)).status_code == 200, path
        for method, path in [("POST", "/api/exec/missions"), ("POST", "/api/exec/leases/motion/release"),
                             ("POST", "/api/exec/leases/mule_deck/release"), ("DELETE", "/api/exec/llm/slots/decide")]:
            assert (await http.request(method, path, headers=own)).status_code == 403, path
        foreign = own | {"origin": "https://evil.example"}
        assert (await http.post("/api/exec/leases/motion", headers=foreign)).status_code == 403
        assert (await http.post("/api/exec/leases/motion", headers={"x-hive-client": "app"})).status_code == 403


async def test_a_body_must_be_json():
    async with client() as http:
        for kind in ("text/plain", "application/x-www-form-urlencoded", "application/jsonp", None):
            headers = {"origin": APP} | ({"content-type": kind} if kind else {})
            assert (await http.post("/x", content=b"{}", headers=headers)).status_code == 415, kind
        answer = await http.post("/x", content=b"{}", headers={"origin": APP, "content-type": "application/json; charset=utf-8"})
        assert answer.text == "POST {}"


async def test_a_body_that_is_too_large_is_refused_also_in_pieces_without_a_length():
    async def pieces():
        for _ in range(3):
            yield b"12345"

    headers = {"origin": APP} | JSON
    async with client(max_body=10) as http:
        assert (await http.post("/x", content=b"1" * 11, headers=headers)).status_code == 413
        assert (await http.post("/x", content=pieces(), headers=headers)).status_code == 413
        assert (await http.post("/x", content=b"1" * 10, headers=headers)).text == "POST " + "1" * 10


async def test_a_preflight_is_answered_only_for_the_app_and_allows_no_own_header():
    asked = {"access-control-request-method": "PUT", "access-control-request-headers": "x-hive-client"}
    async with client() as http:
        answer = await http.options("/x", headers={"origin": APP} | asked)
        assert answer.status_code == 204
        assert answer.headers["access-control-allow-origin"] == APP
        assert answer.headers["access-control-allow-methods"] == "GET, POST, PUT, DELETE"
        assert answer.headers["access-control-allow-headers"] == "Content-Type"
        assert "access-control-allow-credentials" not in answer.headers
        assert answer.headers["vary"] == "Origin"
        assert (await http.options("/x", headers={"origin": "https://evil.example"} | asked)).status_code == 403
        assert (await http.options("/x", headers={"origin": APP})).text == "OPTIONS "  # no preflight: the routes answer


async def test_a_websocket_is_closed_before_any_route():
    sent = []

    async def inner(scope, receive, send) -> None:
        pytest.fail("the routes were reached")

    async def send(message: dict) -> None:
        sent.append(message)

    await Guard(inner, rules.HOSTS, rules.APP_ORIGINS)({"type": "websocket", "path": "/api/exec/events", "headers": []}, None, send)
    assert sent == [{"type": "websocket.close", "code": 1008}]


@pytest.mark.parametrize("kind, good, bad", [
    ("mission_id", "m12", ["..", "m12/..", "m12\n", "M12", "m", "m٣"]),
    ("task_id", "t4", ["..", "t4.", "x4", ""]),
    ("attempt_id", "m12.r1.t4.a1", ["m12.r1.t4", "m12.r1.t4.a1/..", "..\\m12.r1.t4.a1"]),
    ("grant_id", "motion-3", ["motion-", "body-3", "release"]),
    ("observation_id", "o55", ["..", "o55.jpg", "o55\0"]),
])
def test_a_path_piece_needs_its_form(kind, good, bad):
    assert piece(kind, good) == good
    for value in bad:
        with pytest.raises(NotFound):
            piece(kind, value)


SECRET = "sk-very-secret-1234"
SLOT = {"schema": "hive.model_slot/v1", "job": "decide", "endpoint": "https://llm-api.arc.vt.edu/api/v1",
        "model_id": "example-model", "runs_on": "campus", "chosen_by": "Sam"}


@pytest.mark.parametrize("change, said", [
    ({"api_key": SECRET}, "a field that this page does not know"),
    ({SECRET: 1}, "a field that this page does not know"),
    ({"job": SECRET}, "$.job: the value is not in the list executive:model_job"),
    ({"endpoint": SECRET}, "$.endpoint: the value does not have the right form"),
    ({"endpoint": f"x does not match {SECRET}"}, "$.endpoint: the value does not have the right form"),
    ({"model_id": [SECRET]}, "$.model_id: the value is not of type 'string'"),
    ({"model_id": SECRET * 500}, "$.model_id: the value is too long"),
    ({"schema": SECRET}, "$.schema: the value does not fit the page"),
])
def test_an_error_names_the_field_and_never_the_value(change, said):
    errors = [plain_error(text) for text in pages.errors(SLOT | change, "hive.model_slot/v1")]
    assert any(said in text for text in errors)
    assert SECRET not in " ".join(errors)


def test_a_path_that_holds_a_name_of_the_body_is_not_repeated():
    assert plain_error(f"$.args['{SECRET}']: 3 is not of type 'string'") == "$: the value is not of type 'string'"
    assert plain_error(f"$.{SECRET}: 3 is not of type 'string'") == "$: the value is not of type 'string'"


def test_a_missing_field_is_named():
    missing = {k: v for k, v in SLOT.items() if k != "chosen_by"}
    assert [plain_error(t) for t in pages.errors(missing, "hive.model_slot/v1")] == ["$: 'chosen_by' is a required property"]
