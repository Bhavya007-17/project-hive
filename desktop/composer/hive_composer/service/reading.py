"""Runs one reading as its own program, so that a parser that hangs or runs out of memory does not take the service with it.

The folder of the run is the only thing between the two. The service writes order.json (work.Order) and an empty folder out/.
The program ends with 0 and leaves in out/ either setups.json or the five files of FILES. It ends with STOPPED and leaves
stopped.txt, one sentence for the person. Every other end is a mistake of the program.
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
QUIET_END_S = 90  # chosen: the sandbox removes its container first, and Podman may take START_S of box.py for it


class Reading:
    """`command` gets the folder of the run as its last word. Cancelling ends the program and everything it started."""

    def __init__(self, runs: Path, command: list[str]) -> None:
        self._runs, self._command = runs, command

    async def __call__(self, order: Order) -> Setups | Built:
        folder = self._runs / order.run_id
        out = folder / "out"
        await asyncio.to_thread(shutil.rmtree, out, ignore_errors=True)
        out.mkdir(parents=True)
        (folder / "order.json").write_text(json.dumps(dataclasses.asdict(order), ensure_ascii=False, indent=1), encoding="utf-8")
        ended = await self._run(folder)
        if ended == STOPPED:
            raise NotRead((out / SAID).read_text(encoding="utf-8").strip())
        if ended != 0:
            raise RuntimeError(f"the program that reads a robot ended with {ended}")
        return await asyncio.to_thread(_found, out)

    async def _run(self, folder: Path) -> int:
        program = await asyncio.create_subprocess_exec(*self._command, str(folder), stdin=asyncio.subprocess.DEVNULL,
                                                       start_new_session=True)  # its own group, to end it as a whole
        try:
            return await program.wait()
        except asyncio.CancelledError:
            _tell(program.pid, signal.SIGTERM)
            try:
                async with asyncio.timeout(QUIET_END_S):
                    await program.wait()
            except TimeoutError:
                _tell(program.pid, signal.SIGKILL)
                await program.wait()
            raise


def _tell(group: int, what: signal.Signals) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(group, what)


def _found(out: Path) -> Setups | Built:
    if (out / SETUPS).is_file():
        return Setups(tuple(pages.read((out / SETUPS).read_bytes())))
    return Built(**{part: pages.read((out / name).read_bytes()) for part, name in FILES.items()})
