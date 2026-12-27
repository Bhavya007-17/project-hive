"""A key goes only to its own address: no proxy of the environment and no redirect gets in between."""

import socket
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from hive_common.model_slots import Keys

from hive_models import library_calls
from hive_models.live import ready
from hive_models.pretend_campus import DEEPSEEK, PRETEND_KEY, VETO_MODEL, PretendCampus
from hive_models.raw_client import RawClient
from hive_models.scenes import mule_view

CHAT = {"model": DEEPSEEK, "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 50}
DECIDE = {"model": VETO_MODEL, "state": "x", "questions": {"check": {"type": "noul", "instructions": "Is it there?"}}}


def raw(call):
    def ask(endpoint):
        client = RawClient(endpoint, Keys({endpoint: PRETEND_KEY}))
        try:
            return call(client).error
        finally:
            client.close()
    return ask


def library(endpoint):
    return library_calls.with_tools(endpoint, PRETEND_KEY, DEEPSEEK, "Be short.", "Hello", [],
                                    {"stop": ("Stop.", {"type": "object", "properties": {}})}, "reasoning_content", 50).error


def library_decides(endpoint):
    return library_calls.yes_no(endpoint, PRETEND_KEY, VETO_MODEL, "Is it there?", mule_view("on_deck").url())["text_only"]


ASKS = {
    "models": raw(lambda client: client.models()), "chat": raw(lambda client: client.chat(CHAT)),
    "stream": raw(lambda client: client.chat(CHAT | {"stream": True})),
    "messages": raw(lambda client: client.messages(CHAT)), "decide": raw(lambda client: client.decide(DECIDE)),
    "library": library, "library decides": library_decides,
}
each_ask = pytest.mark.parametrize("ask", ASKS.values(), ids=ASKS)


@pytest.fixture
def dead_proxy(monkeypatch):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))  # bound but not listening, so a call through it fails
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            monkeypatch.setenv(name, f"http://127.0.0.1:{taken.getsockname()[1]}")
        monkeypatch.delenv("NO_PROXY", raising=False)
        yield


@contextmanager
def server(location=None):
    """Notes every request and sends it on to `location` with 302. Without a location it answers 200."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen.append(self.path)
            self.send_response(302 if location else 200)
            if location:
                self.send_header("Location", location + self.path)
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = do_POST = do_HEAD = answer

        def log_message(self, *_):
            pass

    running = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{running.server_address[1]}", seen
    finally:
        running.shutdown()
        running.server_close()


@each_ask
def test_a_proxy_of_the_environment_is_not_used(ask, dead_proxy):
    with PretendCampus() as campus:
        assert not ask(campus.endpoint)


@each_ask
def test_a_redirect_is_an_error_and_is_not_followed(ask):
    with server() as (other, seen_there), server(other) as (first, seen_here):
        assert ask(f"{first}/api/v1")
    assert seen_here and seen_there == []


def test_the_check_before_a_live_script_keeps_to_the_address_too(tmp_path, monkeypatch, dead_proxy):
    (tmp_path / "arc").write_text(PRETEND_KEY, "utf-8")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    with PretendCampus() as campus:
        assert ready(campus.endpoint)[1] == ""
    with server() as (other, seen_there), server(other) as (first, seen_here):
        ready(f"{first}/api/v1")
    assert seen_here and seen_there == []
