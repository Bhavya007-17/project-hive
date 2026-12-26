"""The event stream: which rows come, the ping, and which streams count as an open app."""

import asyncio
import json

import pytest
from starlette.datastructures import Headers

from hive_exec import rules
from hive_exec.events import AppStreams
from hive_exec.http import stream
from hive_exec.http.app import create_app
from hive_exec.http.stream import Presence, is_app, sse, start_after
from hive_exec.testing import build

BROWSER = {"host": "localhost:8780", "sec-fetch-site": "same-origin"}


class Engine:
    """Rows as the engine gives them: the ones that are there, then those that come while the stream is open."""

    ready = True

    def __init__(self, rows: int) -> None:
        self.ctx = build.make_ctx()
        self.rows = [build.row(n, "operator_message", words=f"Reihe {n} \u2028 \u00e9") for n in range(1, rows + 1)]
        self.ctx.state.last_event = rows
        self.more: asyncio.Queue = asyncio.Queue()
        self.put_in: list = []
        self.closed = 0

    def put(self, event) -> None:
        self.put_in.append(event)

    async def rows_after(self, after: int):
        try:
            for row in [r for r in self.rows if r["seq"] > after]:
                yield row
            while (row := await self.more.get()) is not None:
                yield row
        finally:
            self.closed += 1


class Reader:
    """One request to the whole app, with a client that can leave."""

    def __init__(self, engine: Engine, query: str = "", headers: dict | None = None, presence: Presence | None = None) -> None:
        self.presence = presence or Presence(engine.put)
        self.app = create_app(engine, None, self.presence)
        self.scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
                      "path": "/api/exec/events", "raw_path": b"/api/exec/events", "root_path": "", "query_string": query.encode(),
                      "headers": [(k.encode(), v.encode()) for k, v in (headers or BROWSER).items()],
                      "client": ("127.0.0.1", 5), "server": ("127.0.0.1", 8788)}
        self.left = asyncio.Event()
        self.start: dict = {}
        self.text = ""
        self.changed = asyncio.Event()

    async def __aenter__(self) -> "Reader":
        self.task = asyncio.create_task(self.app(self.scope, self._receive, self._send))
        return self

    async def __aexit__(self, *_) -> None:
        self.left.set()
        await asyncio.wait_for(self.task, 2)

    async def _receive(self) -> dict:
        await self.left.wait()
        return {"type": "http.disconnect"}

    async def _send(self, message: dict) -> None:
        if message["type"] == "http.response.start":
            self.start = message
        else:
            self.text += message["body"].decode()
        self.changed.set()

    async def until(self, true) -> None:
        async def look() -> None:
            while not true():
                self.changed.clear()
                await self.changed.wait()

        await asyncio.wait_for(look(), 2)

    def ids(self) -> list[int]:
        return [int(line[4:]) for line in self.text.splitlines() if line.startswith("id: ")]


async def test_a_row_is_one_message_with_its_number_the_name_log_and_the_whole_page():
    engine = Engine(1)
    async with Reader(engine) as reader:
        await reader.until(lambda: reader.ids() == [1])
        headers = Headers(raw=reader.start["headers"])
        assert reader.start["status"] == 200
        assert headers["content-type"].startswith("text/event-stream")
        assert headers["cache-control"] == "no-cache"
        message = reader.text.split("\n\n")[1].split("\n")
        assert message[:2] == ["id: 1", "event: log"]
        assert json.loads(message[2].removeprefix("data: ")) == engine.rows[0]
        assert len(message) == 3


async def test_the_rows_after_the_number_come_first_and_then_the_later_ones():
    engine = Engine(5)
    async with Reader(engine, "after=3") as reader:
        await reader.until(lambda: reader.ids() == [4, 5])
        engine.more.put_nowait(build.row(6, "operator_message"))
        await reader.until(lambda: reader.ids() == [4, 5, 6])


@pytest.mark.parametrize("last_id, first", [("4", 5), ("1", 3), ("x", 3), ("", 3), ("-1", 3), ("9" * 400, 3), ("\u00b2", 3)])
def test_the_higher_one_of_after_and_last_event_id_counts(last_id, first):
    assert start_after(2, last_id) + 1 == first


async def test_last_event_id_is_read_from_the_request():
    async with Reader(Engine(5), "after=2", BROWSER | {"last-event-id": "4"}) as reader:
        await reader.until(lambda: reader.ids() == [5])


async def test_a_number_from_an_earlier_mission_starts_the_newest_mission_from_its_first_row():
    async with Reader(Engine(2), "after=300") as reader:
        await reader.until(lambda: reader.ids() == [1, 2])


async def test_a_new_mission_on_an_open_stream_goes_on_with_number_one():
    engine = Engine(2)
    async with Reader(engine) as reader:
        await reader.until(lambda: reader.ids() == [1, 2])
        engine.more.put_nowait(build.row(1, "operator_message", mission_id="m13"))
        await reader.until(lambda: reader.ids() == [1, 2, 1])


async def test_a_quiet_stream_pings_and_loses_no_row(monkeypatch):
    monkeypatch.setattr(stream, "PING_S", 0.005)
    engine = Engine(1)
    async with Reader(engine) as reader:
        await reader.until(lambda: reader.text.count(": ping\n\n") >= 4)
        engine.more.put_nowait(build.row(2, "operator_message"))
        await reader.until(lambda: reader.ids() == [1, 2])


async def test_open_and_closed_streams_of_the_app_are_counted():
    engine = Engine(1)
    presence = Presence(engine.put)
    async with Reader(engine, presence=presence) as first:
        await first.until(lambda: first.ids() == [1])
        async with Reader(engine, headers={"host": "127.0.0.1:8780", "origin": rules.APP_ORIGINS[0]}, presence=presence) as second:
            await second.until(lambda: second.ids() == [1])
    assert engine.put_in == [AppStreams(1), AppStreams(2), AppStreams(1), AppStreams(0)]
    assert engine.closed == 2


async def test_a_stream_that_the_engine_ends_is_counted_as_closed():
    engine = Engine(0)
    engine.more.put_nowait(None)
    async with Reader(engine) as reader:
        await asyncio.wait_for(asyncio.shield(reader.task), 2)
    assert engine.put_in == [AppStreams(1), AppStreams(0)]


async def test_a_reader_that_leaves_while_a_row_is_on_its_way_frees_the_rows_of_the_engine_at_once():
    engine = Engine(1)
    reader = Reader(engine)
    stuck = asyncio.Event()
    send = reader._send

    async def slow(message: dict) -> None:
        await send(message)
        if b"id: 1" in message.get("body", b""):
            stuck.set()
            await asyncio.Event().wait()  # the client takes nothing more

    reader._send = slow
    async with reader:
        await asyncio.wait_for(stuck.wait(), 2)
    assert engine.closed == 1
    assert engine.put_in == [AppStreams(1), AppStreams(0)]


async def test_a_reader_that_takes_nothing_more_is_closed_and_does_not_count_as_an_open_app(monkeypatch):
    monkeypatch.setattr(stream, "SEND_S", 0.05)
    engine = Engine(1)
    reader = Reader(engine)

    async def frozen(message: dict) -> None:
        if message["type"] == "http.response.body":
            await asyncio.Event().wait()

    reader._send = frozen
    async with reader:
        await asyncio.wait_for(asyncio.shield(reader.task), 2)
    assert engine.put_in == [AppStreams(1), AppStreams(0)]


async def test_a_script_and_the_composer_may_read_and_do_not_count():
    for headers in ({"host": "127.0.0.1:8788"}, BROWSER | {"x-hive-client": "composer"}, {"host": "127.0.0.1:8788", "x-hive-client": "composer"}):
        engine = Engine(1)
        async with Reader(engine, headers=headers) as reader:
            await reader.until(lambda: reader.ids() == [1])
        assert engine.put_in == []


async def test_a_foreign_page_gets_no_stream():
    engine = Engine(1)
    async with Reader(engine, headers=BROWSER | {"origin": "https://evil.example"}) as reader:
        await reader.until(lambda: reader.start)
    assert reader.start["status"] == 403
    assert engine.put_in == []


@pytest.mark.parametrize("after", ["x", "-1", "1.5", "1e3", "9" * 40])
async def test_after_must_be_a_number(after):
    async with Reader(Engine(1), f"after={after}") as reader:
        await reader.until(lambda: reader.text)
    assert reader.start["status"] == 422


@pytest.mark.parametrize("headers, counts", [
    ({"sec-fetch-site": "same-origin"}, True),
    ({"origin": "http://localhost:8780"}, True),
    ({"origin": "https://evil.example", "sec-fetch-site": "same-origin"}, False),
    ({"sec-fetch-site": "none"}, False),
    ({}, False),
])
def test_what_counts_as_the_app(headers, counts):
    assert is_app(Headers(headers)) is counts


async def test_a_stream_without_presence_leaves_the_count_alone():
    engine = Engine(1)
    engine.more.put_nowait(None)
    answer = sse(engine, 0, None)
    assert [piece async for piece in answer.body_iterator][1].startswith("id: 1\n")
