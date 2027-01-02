"""The program that reads a robot, when it never ends or takes too much. Only on Linux, as the service itself."""

import asyncio
import sys
import time

import pytest
from hive_composer.service import reading
from hive_composer.service.work import NotRead, Order

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the service runs on Linux only")
ORDER = Order("c1", "rover-01", 1, {})
QUIET = "import pathlib, signal, sys, time\nsignal.signal(signal.SIGTERM, lambda *_: (pathlib.Path(sys.argv[1], 'told').touch(), sys.exit(143)))\n"
DEAF = "import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"


def read(folder, program: str, **limits):
    return asyncio.run(reading.Reading(folder, [sys.executable, "-c", program], **limits)(ORDER))


def test_the_arm_with_the_most_open_spots_fits_into_the_time():
    """The Doosan arm: 405 open spots at 29 s each, as measured with the real campus models on the Dobot arm, and 4 minutes of reading."""
    assert reading.LONGEST_S > 405 * 29 + 240


def test_a_reading_that_never_ends_is_ended_and_says_so(tmp_path):
    with pytest.raises(NotRead, match="took longer than"):
        read(tmp_path, QUIET + "time.sleep(60)", longest_s=5)  # long enough to start Python on a busy computer
    assert (tmp_path / "c1/told").exists()  # it could remove its sandbox


def test_one_that_does_not_listen_is_killed(tmp_path, monkeypatch):
    monkeypatch.setattr(reading, "QUIET_END_S", 1)
    start = time.monotonic()
    with pytest.raises(NotRead, match="took longer than"):
        read(tmp_path, DEAF + "time.sleep(60)", longest_s=1)
    assert time.monotonic() - start < 10


def test_a_reading_that_the_computer_killed_names_the_memory(tmp_path):
    with pytest.raises(NotRead, match="memory"):
        read(tmp_path, "import os, signal\nos.kill(os.getpid(), signal.SIGKILL)")


ORIGINAL = "import os, pathlib, signal, subprocess, sys, time\nwork = pathlib.Path(sys.argv[1], 'work/repo1')\nwork.mkdir(parents=True)\n(work / 'wifi.yaml').touch()\n"
STAYS = "subprocess.Popen([sys.executable, '-c', 'import pathlib, sys, time; time.sleep(2); pathlib.Path(sys.argv[1]).touch()', sys.argv[1] + '/late'])\n"


@pytest.mark.parametrize("end", ["pathlib.Path(sys.argv[1], 'out/stopped.txt').write_text('No.'); sys.exit(3)", "sys.exit(1)", "time.sleep(60)",
                                 STAYS + "os.kill(os.getpid(), signal.SIGKILL)"])
def test_the_code_as_it_came_goes_when_the_reading_failed(tmp_path, end):
    with pytest.raises((NotRead, RuntimeError)):
        read(tmp_path, ORIGINAL + end, longest_s=2)
    time.sleep(2.5 if STAYS in end else 0)
    assert [one.name for one in (tmp_path / "c1").iterdir() if one.name not in ("order.json", "out")] == []


def test_the_code_as_it_came_goes_when_the_run_is_closed(tmp_path):
    async def closed():
        job = asyncio.create_task(reading.Reading(tmp_path, [sys.executable, "-c", ORIGINAL + "time.sleep(60)"])(ORDER))
        while not (tmp_path / "c1/work/repo1/wifi.yaml").exists():
            await asyncio.sleep(0.05)
        job.cancel()
        await asyncio.wait([job])
        return job.cancelled()
    assert asyncio.run(closed()) and not (tmp_path / "c1/work").exists()
