"""The event stream of the app, and the count of open apps."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

from starlette.datastructures import Headers
from starlette.responses import StreamingResponse
from starlette.types import Message, Receive, Scope, Send

from .. import rules
from ..events import AppStreams
from ..ports import Put
from .guard import CLIENT_HEADER

if TYPE_CHECKING:
    from ..engine import Engine

log = logging.getLogger(__name__)

PING_S = 5.0  # chosen: a dead connection shows only when something is sent
PING = ": ping\n\n"
SEND_S = 10.0  # chosen: an app takes a row within milliseconds; one that takes nothing for so long is frozen


class Presence:
    """Counts the open streams of the app and tells the engine at every change."""

    def __init__(self, put: Put) -> None:
        self._put = put
        self.count = 0

    def opened(self) -> None:
        self.count += 1
        self._put(AppStreams(self.count))

    def closed(self) -> None:
        self.count -= 1
        self._put(AppStreams(self.count))


def is_app(headers: Headers) -> bool:
    """Whether a stream is the open app. A browser sends no Origin with a GET to its own address, but it says same-origin.

    A script says neither, so it may read the stream and still does not keep a mission running.
    """
    if CLIENT_HEADER in headers:
        return False
    origin = headers.get("origin")
    return origin in rules.APP_ORIGINS if origin else headers.get("sec-fetch-site", "").lower() == "same-origin"


def start_after(after: int, last_event_id: str | None) -> int:
    """The higher one of the address and the header Last-Event-ID, which a browser sends when it connects again."""
    if last_event_id and last_event_id.isascii() and last_event_id.isdigit() and len(last_event_id) <= 15:
        return max(after, int(last_event_id))
    return after


def sse(engine: "Engine", after: int, presence: Presence | None) -> StreamingResponse:
    """The rows after `after`, then the new ones. presence: None for a reader that is not the app."""
    if after > engine.ctx.state.last_event:  # the number is from an earlier mission: each mission starts again with 1
        after = 0
    return _Stream(_messages(engine.rows_after(after)), presence)


class _Stream(StreamingResponse):
    """Counts itself here and not in the generator: a generator that is dropped between two rows ends too late."""

    def __init__(self, messages: AsyncIterator[str], presence: Presence | None) -> None:
        super().__init__(messages, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
        self._presence = presence

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def in_time(message: Message) -> None:
            async with asyncio.timeout(SEND_S):
                await send(message)

        if self._presence:
            self._presence.opened()
        try:
            await super().__call__(scope, receive, in_time)
        except TimeoutError:
            log.warning("A reader of the event stream took nothing for %s s, so its stream is closed.", SEND_S)
        finally:
            if self._presence:
                self._presence.closed()
            await self.body_iterator.aclose()


async def _messages(rows: AsyncIterator[dict]) -> AsyncIterator[str]:
    yield PING  # so that the browser sees at once that the stream is open
    coming: asyncio.Future | None = None
    try:
        while True:
            coming = coming or asyncio.ensure_future(anext(rows))
            done, _ = await asyncio.wait({coming}, timeout=PING_S)
            if not done:
                yield PING
                continue
            try:
                row = coming.result()
            except StopAsyncIteration:
                return
            coming = None
            yield f"id: {row['seq']}\nevent: log\ndata: {json.dumps(row, ensure_ascii=False, separators=(',', ':'))}\n\n"
    finally:
        if coming:
            coming.cancel()
            await asyncio.wait({coming})
        if aclose := getattr(rows, "aclose", None):
            await aclose()
