"""What may come in at all: Host, Origin and size before every route, and the check of a body against its page.

The service has no login. What keeps other web pages out is that a browser cannot forge Host, Origin and Sec-Fetch-Site.
The rules are those of the Executive (hive_exec/http/guard.py). Here one route takes the bytes of a file, and its own limit
is in files.py.
"""

import re

from hive_common import pages
from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .. import shapes
from .refused import BadMessage

APP_ORIGINS = ("http://127.0.0.1:8780", "http://localhost:8780")
MAX_BODY = 262144  # bytes; chosen: a decision about several hundred questions fits


class Guard:
    """ASGI middleware, before everything else. The app has the same address as this service, so no other origin is let in."""

    def __init__(self, app: ASGIApp, port: int) -> None:
        self._app = app
        self._hosts = {f"{name}:{number}" for name in ("127.0.0.1", "localhost") for number in (8780, port)}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            return await self._app(scope, receive, send)
        if scope["type"] != "http":  # there is no WebSocket here
            return await send({"type": "websocket.close", "code": 1008})
        headers = Headers(scope=scope)
        if refusal := self._refusal(scope["method"], headers):
            return await refusal(scope, receive, send)
        if scope["method"] == "POST":
            body = await _read(receive)
            if body is None:
                return await _refuse(413, f"The body is larger than {MAX_BODY} bytes.")(scope, receive, send)
            if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                return await _refuse(415, "A body must be application/json.")(scope, receive, send)
            receive = _replay(body, receive)
        await self._app(scope, receive, send)

    def _refusal(self, method: str, headers: Headers) -> Response | None:
        hosts, origins = headers.getlist("host"), headers.getlist("origin")
        if len(hosts) != 1 or hosts[0].lower() not in self._hosts:
            return _refuse(421, "This service answers only to its own address.")
        if origins and (len(origins) > 1 or origins[0] not in APP_ORIGINS):
            return _refuse(403, "This origin is not allowed.")
        if not origins and headers.get("sec-fetch-site", "").lower() in ("cross-site", "same-site"):
            return _refuse(403, "A request from another web page is not allowed.")
        if not origins and method not in ("GET", "HEAD"):
            return _refuse(403, "A request that changes something needs an Origin.")
        return None


async def _read(receive: Receive) -> bytes | None:
    """The whole body, or None when it is too large."""
    body = bytearray()
    while True:
        message = await receive()
        body += message.get("body", b"")
        if len(body) > MAX_BODY:
            return None
        if message["type"] != "http.request" or not message.get("more_body", False):
            return bytes(body)


def _replay(body: bytes, receive: Receive) -> Receive:
    """Gives the body that was read already, then the real messages, so that a disconnect is still seen."""
    waiting: list[Message] = [{"type": "http.request", "body": body, "more_body": False}]

    async def wrapped() -> Message:
        return waiting.pop() if waiting else await receive()

    return wrapped


def _refuse(status: int, words: str) -> Response:
    return JSONResponse({"detail": words}, status_code=status)


async def read_page(request: Request, page: str) -> dict:
    """The body of a request as a checked page, for example hive.intake/v1. BadMessage with its first error."""
    try:
        body = pages.read(await request.body())
    except ValueError as error:
        raise BadMessage(["$: the body is no valid JSON"]) from error
    if wrong := pages.errors(body, page):
        raise BadMessage([without_value(wrong[0])])
    try:
        shapes.content_hash(body)  # everything is stored with its hash
    except ValueError as error:
        raise BadMessage(["$: a number in it is too large to be stored"]) from error
    return body


_SAID = (
    (re.compile(r"('[a-z0-9_]+' is a required property)"), "{0}"),
    (re.compile(r"Additional properties are not allowed .*", re.S), "it has a field that this page does not know"),
    (re.compile(r".* is not in the list ([a-z_]+:[a-z_]+)", re.S), "the value is not in the list {0}"),
    (re.compile(r".* is not of type ('[a-z]+'(?:, '[a-z]+')*)", re.S), "the value is not of type {0}"),
    (re.compile(r".* (is too long|is too short|should be non-empty)", re.S), "the value {0}"),
    (re.compile(r".* does not match .*", re.S), "the value does not have the right form"),
)


def without_value(text: str) -> str:
    """An error of hive_common.pages without the value it quotes: a value may be a key that was pasted into a wrong field."""
    path, _, said = text.partition(": ")
    if not re.fullmatch(r"\$[A-Za-z0-9_.\[\]]*", path):
        path = "$"
    for form, words in _SAID:
        if found := form.fullmatch(said):
            return f"{path}: {words.format(*found.groups())}"
    return f"{path}: the value does not fit the page"
