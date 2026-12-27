"""Before a live script does any work: is there a key, does the service answer, does it take the key?"""

import socket

import pytest

from hive_models.live import ready
from hive_models.pretend_campus import PRETEND_KEY, PretendCampus


@pytest.fixture
def key_file(tmp_path, monkeypatch):
    (tmp_path / "arc").write_text(f"KEY={PRETEND_KEY}\n", "utf-8")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))


def test_a_service_that_answers_and_takes_the_key(key_file):
    with PretendCampus() as campus:
        keys, reason = ready(campus.endpoint)
    assert keys.has(campus.endpoint) and reason == "" and campus.calls == []


def test_a_service_that_cannot_be_reached_is_said_at_once(key_file):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))  # bound but not listening, so nothing answers there
        keys, reason = ready(f"http://127.0.0.1:{taken.getsockname()[1]}/api/v1")
    assert keys is None and reason.endswith("Is the VPN on?") and "cannot be reached" in reason
    assert PRETEND_KEY not in reason
