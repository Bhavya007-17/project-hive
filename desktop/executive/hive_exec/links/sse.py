"""A small client for server-sent events that reconnects.

The format is https://html.spec.whatwg.org/multipage/server-sent-events.html, "Parsing an event stream". The field
`retry` is not used: how long to wait is a margin of Hive.
"""

import asyncio
import logging
import re
from collections.abc import Callable, Iterator

import httpx

from .. import rules

log = logging.getLogger(__name__)

# Lines are cut here and not with httpx's aiter_lines: that one also cuts at U+2028 and U+0085, which may stand inside
# the JSON text of an event.
_LINE_END = re.compile(rb"\r\n|\n|\r(?=.)", re.DOTALL)
_ID = re.compile(r"[!-~]*")  # the id goes back in a header, which takes no other signs
EVENT_BYTES = 4 * 1024 * 1024  # chosen; far more than any page, and little enough to hold in memory


class Parser:
    """Bytes in, whole events out. An event that the stream breaks off in the middle never comes out."""

    def __init__(self, last_id: str | None = None) -> None:
        self.last_id = last_id  # id of the newest whole event
        self._bytes = b""
        self._clear()

    def _clear(self) -> None:
        self._event, self._data, self._id = "", [], None
        self._kept = 0

    @property
    def size(self) -> int:
        """About how many bytes of an event are here that has not ended yet."""
        return self._kept + len(self._bytes)

    def feed(self, chunk: bytes) -> Iterator[tuple[str, str, str]]:
        """(event, id, data) of each event that this piece completes."""
        *lines, self._bytes = _LINE_END.split(self._bytes + chunk)
        for raw in lines:
            line = raw.decode("utf-8", "replace")
            if line:
                self._field(line)
                continue
            if self._id is not None:
                self.last_id = self._id
            if self._data:
                yield self._event or "message", self.last_id or "", "\n".join(self._data)
            self._clear()

    def _field(self, line: str) -> None:
        name, _, value = line.partition(":")  # a comment has an empty name
        value = value.removeprefix(" ")
        if name == "event":
            self._event = value
        elif name == "data":
            self._data.append(value)
            self._kept += len(value) + 1
        elif name == "id" and _ID.fullmatch(value):
            self._id = value


async def _read(client: httpx.AsyncClient, url: str, parser: Parser, on_event: Callable[[str, str, str], None],
                on_open: Callable[[], None]) -> str:
    """Reads one connection to its end. Returns why it ended."""
    headers = {"Accept": "text/event-stream", "Cache-Control": "no-store"}
    if parser.last_id:
        headers["Last-Event-ID"] = parser.last_id
    # No limit for reading: a stream may be silent for long.
    timeout = httpx.Timeout(rules.AGENT_TIMEOUT_S, read=None)
    try:
        async with client.stream("GET", url, headers=headers, timeout=timeout) as reply:
            kind = reply.headers.get("content-type", "").split(";")[0].strip()
            if reply.status_code != 200 or kind != "text/event-stream":
                return f"it answered {reply.status_code} {kind}"
            on_open()
            async for chunk in reply.aiter_bytes():
                for event in parser.feed(chunk):
                    on_event(*event)
                if parser.size > EVENT_BYTES:
                    return f"it sent an event that is larger than {EVENT_BYTES} bytes"
    except httpx.HTTPError as error:
        return f"{type(error).__name__} {error}".strip()
    return "the server ended it"


async def follow(client: httpx.AsyncClient, url: str, on_event: Callable[[str, str, str], None],  # event, id, data
                 on_open: Callable[[bool], None], *, last_id: str | None = None, retry_s: float = 1.0) -> None:
    """Follows a stream until it is cancelled. `on_open` is called once for each change: opened, closed.

    After a break it tries again at once, then every `retry_s` (M-reconnect). Two tries never start less than `retry_s`
    apart, so a server that takes the connection and drops it at once is not asked in a tight loop.
    """
    loop = asyncio.get_running_loop()
    parser_id, is_open, told = last_id, False, ""

    def opened() -> None:
        nonlocal is_open, told
        is_open, told = True, ""
        on_open(True)

    while True:
        began = loop.time()
        parser = Parser(parser_id)
        why = await _read(client, url, parser, on_event, opened)
        parser_id = parser.last_id
        if why != told:  # one line for each kind of failure, not one a second
            log.warning("The stream %s is closed: %s.", url, why)
            told = why
        if is_open:
            is_open = False
            on_open(False)
        await asyncio.sleep(max(0.0, began + retry_s - loop.time()))
