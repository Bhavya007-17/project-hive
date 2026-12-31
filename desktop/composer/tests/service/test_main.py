"""The real program: it starts, reads in a second program, is killed, and goes on. Only on Linux, as the service itself."""

import contextlib
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from hive_composer.service import main
from hive_composer.service.settings import NotStarted, Settings

from . import made

linux = pytest.mark.skipif(sys.platform == "win32", reason="the service runs on Linux only")
APP = {"origin": "http://localhost:8780"}
# The search by meaning is not needed here: only the made-up reader reads.
START = """
import sys
from hive_composer.service import main, settings
main.READER = [sys.executable, sys.argv[1]]
settings.find_spec = lambda name: True
sys.exit(main.main())
"""


class Program:
    def __init__(self, folder: Path) -> None:
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        self.env = os.environ | {"HIVE_COMPOSER": str(folder), "HIVE_COMPOSER_PORT": str(port)}
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{port}/api/composer", headers=APP)

    @contextlib.contextmanager
    def running(self):
        reader = Path(__file__).with_name("made_reader.py")
        program = subprocess.Popen([sys.executable, "-c", START, str(reader)], env=self.env, stderr=subprocess.PIPE, text=True)
        try:
            self.until(lambda: self.http.get("/runs").status_code == 200)
            yield program
        finally:
            program.kill()
            program.wait()

    def until(self, there, longest_s: float = 20) -> None:
        end = time.monotonic() + longest_s
        while time.monotonic() < end:
            with contextlib.suppress(httpx.TransportError):
                if there():
                    return
            time.sleep(0.05)
        pytest.fail("it did not happen in time")

    def state(self, run_id: str = "c1") -> str:
        return self.http.get(f"/runs/{run_id}").json()["state"]


@linux
def test_a_killed_service_goes_on_where_it_was(tmp_path):
    program = Program(tmp_path)
    with program.running():
        assert program.http.post("/runs", json=made.intake()).status_code == 200
        program.until(lambda: program.state() == "picking_setup")
        (tmp_path / "runs/slow").touch()
        assert program.http.post("/runs/c1/commands", json=made.command("pick_setup", setup_id="with_arm")).status_code == 200
        program.until((tmp_path / "runs/c1/waits").exists)
        assert program.state() == "reading"
    (tmp_path / "runs/slow").unlink()
    with program.running() as service:
        program.until(lambda: program.state() == "reviewing")
        assert (tmp_path / "composer.sqlite").stat().st_mode & 0o077 == 0
        service.send_signal(signal.SIGTERM)
        assert service.wait(10) in (0, -signal.SIGTERM)


@linux
def test_closing_a_run_ends_its_program_as_a_whole(tmp_path):
    program = Program(tmp_path)
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs/slow").touch()
    with program.running():
        program.http.post("/runs", json=made.intake())
        program.until((tmp_path / "runs/c1/waits").exists)
        assert program.http.post("/runs/c1/commands", json=made.command("close")).json()["state"] == "closed"
        program.until((tmp_path / "runs/c1/told").exists)


@linux
def test_a_program_that_fails_is_a_failed_run(tmp_path):
    program = Program(tmp_path)
    with program.running():
        for number, robot_id in enumerate(("crash-01", "stop-01"), 1):
            program.http.post("/runs", json=made.intake(robot_id))
            program.until(lambda run_id=f"c{number}": program.state(run_id) == "failed")
        assert "a mistake" not in program.http.get("/runs/c1").text
        assert program.http.get("/runs/c2").json()["says"] == "The repository cannot be reached."


@linux
def test_two_services_never_share_a_folder(tmp_path):
    with main.alone(tmp_path), pytest.raises(NotStarted, match="Another Composer"), main.alone(tmp_path):
        pass


@pytest.mark.parametrize(("env", "says"), [
    ({"HIVE_COMPOSER_PORT": "http"}, "HIVE_COMPOSER_PORT"), ({"HIVE_COMPOSER_PORT": "70000"}, "HIVE_COMPOSER_PORT"),
    ({"HIVE_COMPOSER": "/there/is/none"}, "HIVE_COMPOSER")])
def test_what_is_missing_is_said_before_the_start(env, says):
    with pytest.raises(NotStarted, match=says):
        Settings.from_env(env).check()


def test_without_the_search_by_meaning_it_does_not_start(tmp_path, monkeypatch):
    monkeypatch.setattr("hive_composer.service.settings.find_spec", lambda name: None)
    with pytest.raises(NotStarted, match="--extra meaning"):
        Settings(tmp_path).check()
