import asyncio
from types import SimpleNamespace

import httpx
import pytest

from hive_exec import rules
from hive_exec.links import sse
from hive_exec.links.sse import Parser, follow

URL = "http://127.0.0.1:8801/v1/events"


def parse(*chunks: bytes) -> list[tuple[str, str, str]]:
    parser = Parser()
    return [event for chunk in chunks for event in parser.feed(chunk)]


# --- the format ---

def test_an_event_that_comes_in_pieces_is_one_event():
    whole = 'id: ab:1\nevent: status\ndata: {"words":"größer"}\n\n'.encode()
    expected = [("status", "ab:1", '{"words":"größer"}')]
    assert parse(whole) == expected
    assert parse(*(whole[i:i + 1] for i in range(len(whole)))) == expected


@pytest.mark.parametrize("end", ["\n", "\r\n"])
def test_both_line_ends_also_when_the_piece_ends_between_them(end):
    whole = f"event: a{end}data: 1{end}{end}event: b{end}data: 2{end}{end}".encode()
    for cut in range(len(whole)):
        assert parse(whole[:cut], whole[cut:]) == [("a", "", "1"), ("b", "", "2")], cut


def test_comments_and_unknown_fields_are_skipped_and_two_data_lines_are_joined():
    assert parse(b": ping\n\nretry: 5\ndata: one\ndata:two\n\n") == [("message", "", "one\ntwo")]


def test_line_signs_inside_the_text_do_not_cut_the_line():
    text = '{"words":"a\u2028b\u0085c"}'
    assert parse(f"data: {text}\n\n".encode()) == [("message", "", text)]


def test_an_event_without_an_id_keeps_the_last_one():
    assert [event[1] for event in parse(b"id: 7\ndata: a\n\ndata: b\n\n")] == ["7", "7"]


def test_a_broken_off_event_does_not_count_and_neither_does_its_id():
    parser = Parser()
    assert list(parser.feed(b"id: 1\ndata: a\n\nid: 2\ndata: b\n")) == [("message", "1", "a")]
    assert parser.last_id == "1"


def test_only_one_space_is_cut_and_an_id_is_skipped_with_a_null_and_cleared_when_empty():
    events = parse(b"id: 7\ndata:  a\n\nid: 8\0\ndata: b\n\nid:\ndata: c\n\n")
    assert events == [("message", "7", " a"), ("message", "7", "b"), ("message", "", "c")]


# --- following ---

class Pieces(httpx.AsyncByteStream):
    """The body of one connection. `lasts_s` passes before it breaks; `ends` closes it in good order."""

    def __init__(self, server: "Server", chunks: list[bytes], lasts_s: float, ends: bool) -> None:
        self.server, self.chunks, self.lasts_s, self.ends = server, chunks, lasts_s, ends

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk
        self.server.time += self.lasts_s
        if not self.ends:
            raise httpx.ReadError("gone")


class Server:
    """A server with a script, and the time it runs in. Each connection takes the next line of the script; at the end of
    the script the follower is left hanging."""

    def __init__(self, monkeypatch) -> None:
        self.time = 0.0
        self.script: list = []
        self.asked: list[tuple[float, str | None]] = []  # when, Last-Event-ID
        self.seen: list = []
        self.finished = asyncio.Event()

        async def sleep(seconds: float) -> None:
            self.time += seconds
            await asyncio.sleep(0)

        clock = SimpleNamespace(time=lambda: self.time)
        monkeypatch.setattr(sse, "asyncio", SimpleNamespace(sleep=sleep, get_running_loop=lambda: clock))

    def stream(self, *chunks: bytes, lasts_s: float = 10.0, ends: bool = False) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream; charset=utf-8"},
                              stream=Pieces(self, list(chunks), lasts_s, ends))

    async def answer(self, request: httpx.Request) -> httpx.Response:
        self.asked.append((self.time, request.headers.get("last-event-id")))
        if not self.script:
            self.finished.set()
            await asyncio.Event().wait()
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    async def play(self, *script, **options) -> None:
        self.script = list(script)
        async with httpx.AsyncClient(transport=httpx.MockTransport(self.answer)) as client:
            task = asyncio.create_task(follow(client, URL, lambda *event: self.seen.append(event), self.seen.append, **options))
            await asyncio.wait_for(self.finished.wait(), 5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task


@pytest.fixture
async def server(monkeypatch):
    return Server(monkeypatch)


REFUSED = httpx.ConnectError("refused")


async def test_after_a_break_it_tries_at_once_then_every_second(server):
    await server.play(server.stream(lasts_s=10), REFUSED, REFUSED, REFUSED)
    assert [when for when, _ in server.asked] == [0, 10, 11, 12, 13]


async def test_open_and_closed_are_told_once_for_each_change(server):
    await server.play(REFUSED, REFUSED, server.stream(b"data: a\n\n"), REFUSED, REFUSED, server.stream(ends=True))
    assert server.seen == [True, ("message", "", "a"), False, True, False]


async def test_the_last_id_is_sent_after_a_break(server):
    first = server.stream(b"id: 5f:1\ndata: a\n\n", b"id: 5f:2\ndata: b\n\nid: 5f:3\ndata: c\n")
    await server.play(first, REFUSED, server.stream(b": ping\n\n"))
    assert [last for _, last in server.asked] == [None, "5f:2", "5f:2", "5f:2"]


async def test_an_id_that_fits_into_no_header_is_skipped(server):
    first = server.stream(b"id: 5f:1\ndata: a\n\n", *(b"id: %s\ndata: b\n\n" % bad for bad in ("ü".encode(), b"5f:\x01", b" 5f:2 ")))
    await server.play(first, REFUSED)
    assert len(server.seen) == 6 and [last for _, last in server.asked] == [None, "5f:1", "5f:1"]


@pytest.mark.parametrize("piece", [b"x" * 100, b"data: " + b"x" * 93 + b"\n"])
async def test_an_event_without_an_end_closes_the_stream(server, piece, monkeypatch, caplog):
    monkeypatch.setattr(sse, "EVENT_BYTES", 1000)
    await server.play(server.stream(b"data: a\n\n", *[piece] * 20))
    assert server.seen == [True, ("message", "", "a"), False]
    assert "larger than" in caplog.text


async def test_it_can_begin_with_an_id(server):
    await server.play(last_id="5f:9")
    assert server.asked == [(0, "5f:9")]


async def test_a_server_that_drops_the_connection_at_once_is_not_asked_in_a_tight_loop(server):
    await server.play(*(server.stream(lasts_s=0, ends=True) for _ in range(3)))
    assert [when for when, _ in server.asked] == [0, 1, 2, 3]


async def test_retry_s_sets_the_pace(server):
    await server.play(REFUSED, REFUSED, retry_s=0.25)
    assert [when for when, _ in server.asked] == [0, 0.25, 0.5]


@pytest.mark.parametrize("answer", [httpx.Response(503), httpx.Response(200, json={})])
async def test_an_answer_that_is_no_stream_does_not_count_as_open(server, answer, caplog):
    await server.play(answer)
    assert server.seen == []
    assert str(answer.status_code) in caplog.text


async def test_one_line_in_the_log_for_a_server_that_stays_away(server, caplog):
    await server.play(REFUSED, REFUSED, REFUSED)
    assert len(caplog.records) == 1


async def test_a_connection_has_a_time_limit_and_a_silent_stream_has_none():
    limits = []

    async def answer(request: httpx.Request) -> httpx.Response:
        limits.append(request.extensions["timeout"])
        await asyncio.Event().wait()

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        task = asyncio.create_task(follow(client, URL, lambda *event: None, lambda is_open: None))
        async with asyncio.timeout(5):
            while not limits:
                await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    limit = rules.AGENT_TIMEOUT_S
    assert limits == [{"connect": limit, "read": None, "write": limit, "pool": limit}]
