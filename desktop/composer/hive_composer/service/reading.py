"""Runs one reading as its own program, so that a parser that hangs or runs out of memory does not take the service with it.

The folder of the run is the only thing between the two. The service writes order.json (work.Order) and an empty folder out/.
The program ends with 0 and leaves in out/ either setups.json or the five files of FILES. It ends with STOPPED and leaves
stopped.txt, one sentence for the person. Every other end is a mistake of the program. Unless it ended with 0, its folder
work/ goes: the code may stand in there as it came, with passwords in it.
"""

import asyncio
import contextlib
import dataclasses
import json
import os
import shutil
import signal
from pathlib import Path

from hive_common import pages

from .work import Built, NotRead, Order, Setups

FILES = {"package": "package.json", "graph": "expected-graph.json", "plan": "test-plan.json", "bundle": "bundle.json",
         "matches": "matches.json"}
SETUPS = "setups.json"
SAID = "stopped.txt"
STOPPED = 3
LONGEST_S = 14400  # chosen: the public arm with the most open spots has 405, and the campus models took 29 s for each on another arm: 3.3 hours
QUIET_END_S = 90  # chosen: the sandbox removes its container first, and Podman may take START_S of box.py for it


class Reading:
    """`command` gets the folder of the run as its last word. Cancelling ends the program and everything it started.

    The time limit holds for every step at once. The limit of memory is in the systemd unit of the service.
    """

    def __init__(self, runs: Path, command: list[str], longest_s: float = LONGEST_S) -> None:
        self._runs, self._command, self._longest_s = runs, command, longest_s

    async def __call__(self, order: Order) -> Setups | Built:
        folder = self._runs / order.run_id
        out = folder / "out"
        await asyncio.to_thread(shutil.rmtree, out, ignore_errors=True)
        out.mkdir(parents=True)
        (folder / "order.json").write_text(json.dumps(dataclasses.asdict(order), ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            await self._read(folder)
        except BaseException:  # also when the run was closed
            if (folder / "work").exists():
                await asyncio.to_thread(shutil.rmtree, folder / "work")
            raise
        return await asyncio.to_thread(_found, out)

    async def _read(self, folder: Path) -> None:
        try:
            ended = await self._run(folder)
        except TimeoutError:
            raise NotRead(f"Reading this code took longer than {self._longest_s / 60:.0f} minutes and was ended.") from None
        if ended == -signal.SIGKILL:
            raise NotRead("The computer ended the reading of this code. It does that when a program needs too much memory.")
        if ended == STOPPED:
            raise NotRead((folder / "out" / SAID).read_text(encoding="utf-8").strip())
        if ended != 0:
            raise RuntimeError(f"the program that reads a robot ended with {ended}")

    async def _run(self, folder: Path) -> int:
        program = await asyncio.create_subprocess_exec(*self._command, str(folder), stdin=asyncio.subprocess.DEVNULL,
                                                       start_new_session=True)  # its own group, to end it as a whole
        try:
            async with asyncio.timeout(self._longest_s):
                return await program.wait()
        finally:
            if program.returncode is None:
                await _end(program)
            elif program.returncode == -signal.SIGKILL:
                _tell(program.pid, signal.SIGKILL)  # what it had started goes on without it


async def _end(program: asyncio.subprocess.Process) -> None:
    _tell(program.pid, signal.SIGTERM)
    try:
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(QUIET_END_S):
                await program.wait()
    finally:
        if program.returncode is None:
            _tell(program.pid, signal.SIGKILL)
            await program.wait()


def _tell(group: int, what: signal.Signals) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(group, what)


def _found(out: Path) -> Setups | Built:
    if (out / SETUPS).is_file():
        return Setups(tuple(pages.read((out / SETUPS).read_bytes())))
    return Built(**{part: pages.read((out / name).read_bytes()) for part, name in FILES.items()})
