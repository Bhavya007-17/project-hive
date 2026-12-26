"""What may come in at all: the checks of Host, Origin and body before every route, and the checks of bodies and path pieces.

The service has no login. What keeps other web pages out is that a browser cannot forge Host, Origin and Sec-Fetch-Site.
"""

import re
from collections.abc import Collection

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from hive_common import pages

from ..errors import NotFound

WRITES = ("POST", "PUT", "DELETE")
CLIENT_HEADER = "x-hive-client"  # a web page can send it only after a preflight, and the preflight never allows it
COMPOSER = "composer"
_COMPOSER_WRITES = {"POST": re.compile(r"/api/exec/leases/motion"),
                    "PUT": re.compile(r"/api/exec/leases/motion/[^/]+"),
                    "DELETE": re.compile(r"/api/exec/leases/motion/[^/]+")}
_PREFLIGHT = {"Access-Control-Allow-Methods": "GET, POST, PUT, DELETE", "Access-Control-Allow-Headers": "Content-Type"}
MAX_ERRORS = 20  # a body of 64 KB can hold thousands of mistakes; nobody reads more than the first few


class Guard:
    """ASGI middleware, before everything else and for every method."""

    def __init__(self, app: ASGIApp, hosts: Collection[str], origins: Collection[str], max_body: int = 65536) -> None:
        self.app = app
        self.hosts = frozenset(hosts)
        self.origins = frozenset(origins)
        self.max_body = max_body

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":  # there is no WebSocket here
            return await send({"type": "websocket.close", "code": 1008})
        headers = Headers(scope=scope)
        if refusal := self._refusal(scope, headers):
            return await refusal(scope, receive, send)
        origin = headers.get("origin")
        if origin:
            send = _with_origin(send, origin)
            if scope["method"] == "OPTIONS" and "access-control-request-method" in headers:
                return await Response(status_code=204, headers=_PREFLIGHT)(scope, receive, send)
        if scope["method"] in WRITES:
            body = await self._read(receive)
            if body is None:
                return await _refuse(413, f"The body is larger than {self.max_body} bytes.")(scope, receive, send)
            if body and headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                return await _refuse(415, "A body must be application/json.")(scope, receive, send)
            receive = _replay(body, receive)
        await self.app(scope, receive, send)

    def _refusal(self, scope: Scope, headers: Headers) -> Response | None:
        hosts = headers.getlist("host")
        if len(hosts) != 1 or hosts[0].lower() not in self.hosts:
            return _refuse(421, "This service answers only to its own address.")
        origins = headers.getlist("origin")
        if origins:
            return None if len(origins) == 1 and origins[0] in self.origins else _refuse(403, "This origin is not allowed.")
        if headers.get("sec-fetch-site", "").lower() in ("cross-site", "same-site"):
            return _refuse(403, "A request from another web page is not allowed.")
        if scope["method"] in WRITES and not _from_composer(scope, headers):
            return _refuse(403, "A request that changes something needs an Origin.")
        return None

    async def _read(self, receive: Receive) -> bytes | None:
        """The whole body, or None when it is too large."""
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":  # the client left; the route then sees an empty or cut body
                return bytes(body)
            body += message.get("body", b"")
            if len(body) > self.max_body:
                return None
            if not message.get("more_body", False):
                return bytes(body)


def _from_composer(scope: Scope, headers: Headers) -> bool:
    """The Composer's program asks for the motion right of a calibration; it is no browser and has no Origin."""
    return headers.get(CLIENT_HEADER) == COMPOSER and bool(_COMPOSER_WRITES[scope["method"]].fullmatch(scope["path"]))


def _refuse(status: int, words: str) -> Response:
    return JSONResponse({"detail": words}, status_code=status)


def _with_origin(send: Send, origin: str) -> Send:
    async def wrapped(message: Message) -> None:
        if message["type"] == "http.response.start":
            headers = MutableHeaders(scope=message)
            headers["Access-Control-Allow-Origin"] = origin
            headers.add_vary_header("Origin")
        await send(message)

    return wrapped


def _replay(body: bytes, receive: Receive) -> Receive:
    """Gives the body that was read already, then the real messages, so that a disconnect is still seen."""
    given = False

    async def wrapped() -> Message:
        nonlocal given
        if given:
            return await receive()
        given = True
        return {"type": "http.request", "body": body, "more_body": False}

    return wrapped


class BadBody(Exception):
    """Becomes 422 with the list of errors. No error repeats a value of the body."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


async def read_page(request: Request, name: str) -> dict:
    """The body of a request as a checked page, for example hive.operator_act/v1."""
    try:
        body = pages.read(await request.body())
    except ValueError as error:
        raise BadBody(["$: the body is not valid JSON"]) from error
    if wrong := pages.errors(body, name):
        raise BadBody([plain_error(text) for text in wrong[:MAX_ERRORS]])
    return body


_SAID = (
    (re.compile(r"('[a-z0-9_]+' is a required property)"), "{0}"),
    (re.compile(r"Additional properties are not allowed .*", re.S), "it has a field that this page does not know"),
    (re.compile(r".* is not in the list ([a-z_]+:[a-z_]+)", re.S), "the value is not in the list {0}"),
    (re.compile(r".* is not of type ('[a-z]+'(?:, '[a-z]+')*)", re.S), "the value is not of type {0}"),
    (re.compile(r".* (is too long|is too short|should be non-empty)", re.S), "the value {0}"),
    (re.compile(r".* does not match .*", re.S), "the value does not have the right form"),
)


def plain_error(text: str) -> str:
    """An error of hive_common.pages without the value it quotes: a value may be a key that was pasted into a wrong field."""
    path, _, said = text.partition(": ")
    if not re.fullmatch(r"\$[A-Za-z0-9_.\[\]]*", path):
        path = "$"
    for form, words in _SAID:
        if found := form.fullmatch(said):
            return f"{path}: {words.format(*found.groups())}"
    return f"{path}: the value does not fit the page"


# The forms of ids in contracts/executive/*.schema.json.
_FORMS = {
    "mission_id": r"m[0-9]+",
    "task_id": r"t[0-9]+",
    "attempt_id": r"m[0-9]+\.r[0-9]+\.t[0-9]+\.a[0-9]+",
    "grant_id": r"(motion|mule_deck)-[0-9]+",
    "observation_id": r"o[0-9]+",
}
ROBOT_ID = r"^[a-z]+-[0-9]{2}$"


def piece(kind: str, value: str) -> str:
    """A piece of a path, only when it has the form of its page; so ".." and the like never become a file name."""
    if not re.fullmatch(_FORMS[kind], value):
        raise NotFound(f"There is no such {kind}.")
    return value
