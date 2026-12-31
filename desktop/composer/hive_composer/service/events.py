"""The event stream: every robot and every open run once, then each of them again when it changes."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from starlette.responses import StreamingResponse
from starlette.types import Message, Receive, Scope, Send

from .store import ID, ROBOT, RUN, Store, is_over

log = logging.getLogger(__name__)

NAMES = {RUN: "run", ROBOT: "robot"}  # the third name, result, comes with Onboarding
PING_S = 5.0  # chosen, as in the Executive: a dead connection shows only when something is sent
PING = ": ping\n\n"
SEND_S = 10.0  # chosen, as in the Executive: a reader that takes nothing for so long is frozen


class _Reader:
    """What one listener still has to get. A slow one gets the newest state of a thing, not every step of it."""

    def __init__(self) -> None:
        self.waiting: dict[tuple[str, str], None] = {}
        self.woken = asyncio.Event()

    def add(self, page: str, about: str) -> None:
        self.waiting[page, about] = None
        self.woken.set()


class Events:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._readers: set[_Reader] = set()

    def changed(self, page: str, about: str) -> None:
        for reader in self._readers:
            reader.add(page, about)

    async def follow(self) -> AsyncIterator[str]:
        reader = _Reader()
        self._readers.add(reader)
        try:
            for page in (ROBOT, RUN):
                for message in self._store.newest(page):
                    if page == ROBOT or not is_over(message):
                        reader.add(page, message[ID[page]])
            yield PING  # so that the reader sees at once that the stream is open
            while True:
                while reader.waiting:
                    page, about = next(iter(reader.waiting))
                    del reader.waiting[page, about]
                    yield f"event: {NAMES[page]}\ndata: {self._store.text(page, about)}\n\n"
                reader.woken.clear()
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(PING_S):
                        await reader.woken.wait()
                if not reader.waiting:
                    yield PING
        finally:
            self._readers.discard(reader)


class Stream(StreamingResponse):
    """Ends when the reader takes nothing for SEND_S, and closes the messages in any case."""

    def __init__(self, messages: AsyncIterator[str]) -> None:
        super().__init__(messages, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def in_time(message: Message) -> None:
            async with asyncio.timeout(SEND_S):
                await send(message)

        try:
            await super().__call__(scope, receive, in_time)
        except TimeoutError:
            log.warning("A reader of the event stream took nothing for %s s, so its stream is closed.", SEND_S)
        finally:
            await self.body_iterator.aclose()
