"""The finished sandbox against launch files that misbehave (tests/sandbox/walls, all made up by hand). Needs gVisor.

HIVE_TEST_GVISOR_PLATFORM=ptrace runs them on a computer where systrap cannot start, such as WSL with mirrored networking.
That shows every wall but systrap itself.
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from hive_composer.sandbox import box
from hive_composer.sandbox.box import Box, JobFailed

pytestmark = pytest.mark.sandbox
WALLS = Path(__file__).parent / "sandbox/walls"
BOX = Box(platform=os.environ.get("HIVE_TEST_GVISOR_PLATFORM", box.PLATFORM))


@pytest.fixture(scope="module")
def code(tmp_path_factory):
    folder = tmp_path_factory.mktemp("code")
    subprocess.run(["cp", "-r", str(WALLS), str(folder)], check=True)
    return {"code1": folder}


@pytest.fixture(scope="module")
def ready(code):
    """One quiet job first. Without gVisor the tests are skipped, loudly, and nothing else takes its place."""
    try:
        return run(BOX, code, "quiet")
    except JobFailed as wrong:
        if wrong.why == "no_box":
            pytest.skip(f"NO SANDBOX, NOTHING WAS SHOWN ABOUT IT: {wrong}")
        raise


def run(sandbox: Box, code: dict, name: str) -> dict[str, bytes]:
    return sandbox.run({"do": "launch", "file": f"code1/walls/launch/{name}.launch.py", "arguments": {}}, code)


def nothing_left() -> bool:
    left = subprocess.run(["podman", "ps", "-a", "-q", "--filter", "name=hive-box-"], capture_output=True, text=True, check=True)
    scopes = subprocess.run(["systemctl", "--user", "list-units", "--no-legend", "--all", "hive-box-*"], capture_output=True,
                            text=True, check=True)
    return not left.stdout.strip() and not scopes.stdout.strip()


def test_a_quiet_launch_file_comes_out_as_text(ready):
    found = json.loads(ready["result.json"])
    assert [(one["package"], one["program"], one["settings"]) for one in found["nodes"]] == [
        ("walls", "quiet", [{"name": "speed", "value": 0.5}])]


def test_a_network_connection_does_not_reach_this_computer(ready, code):
    calls = []
    with socket.create_server(("0.0.0.0", 0)) as server:
        threading.Thread(target=lambda: calls.append(server.accept()), daemon=True).start()
        (code["code1"] / "walls/launch/port.txt").write_text(str(server.getsockname()[1]))
        with pytest.raises(JobFailed, match=r"no network, cards: (\['lo'\]|\[\])") as wrong:
            run(BOX, code, "calls_out")
        assert wrong.value.why == "job"
        assert not calls


def test_nothing_outside_its_folder_is_written(ready, code):
    before = {path: path.read_bytes() for path in code["code1"].rglob("*") if path.is_file()}
    with pytest.raises(JobFailed, match="not written") as wrong:
        run(BOX, code, "writes_outside")
    assert wrong.value.why == "job"
    assert before == {path: path.read_bytes() for path in code["code1"].rglob("*") if path.is_file()}


def test_too_many_processes_are_stopped(ready, code):
    with pytest.raises(JobFailed) as wrong:
        run(BOX, code, "too_many")
    assert wrong.value.why == "processes"
    assert nothing_left()


def test_too_much_memory_is_stopped(ready, code):
    with pytest.raises(JobFailed) as wrong:
        run(BOX, code, "eats_memory")
    assert wrong.value.why == "memory"
    assert nothing_left()


def test_a_composer_that_is_killed_leaves_no_box_behind(ready, code):
    """Nobody is left to remove it then. Four such boxes lay on the computer after two runs that were stopped."""
    order = {"do": "launch", "file": "code1/walls/launch/never_ends.launch.py", "arguments": {}}
    program = ("import sys; from pathlib import Path; from hive_composer.sandbox.box import Box; "
               f"Box(platform={BOX.platform!r}, seconds=10).run({order!r}, {{'code1': Path(sys.argv[1])}})")
    composer = subprocess.Popen([sys.executable, "-c", program, str(code["code1"])], cwd=Path(__file__).parents[1])
    until = time.monotonic() + box.START_S
    while nothing_left() and time.monotonic() < until:
        time.sleep(0.2)
    assert not nothing_left(), "the box never started"
    composer.kill()
    composer.wait()
    until = time.monotonic() + 10 + box.START_S
    while not nothing_left() and time.monotonic() < until:
        time.sleep(0.5)
    assert nothing_left()


def test_a_launch_file_that_never_ends_is_stopped(ready, code):
    began = time.monotonic()
    with pytest.raises(JobFailed) as wrong:
        run(replace(BOX, seconds=10), code, "never_ends")
    assert wrong.value.why == "time"
    assert time.monotonic() - began < 10 + box.START_S
    assert nothing_left()


def test_a_link_out_of_the_output_folder_is_not_read(ready, code):
    with pytest.raises(JobFailed) as wrong:
        run(BOX, code, "leaks")
    assert wrong.value.why == "output"
