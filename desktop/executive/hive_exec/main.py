"""The start of the Executive: checks what must be there, puts the parts together and serves on 127.0.0.1.

`python -m hive_exec.main --write-margins "<name>"` writes the first margins file, signed with that name.
"""

import argparse
import asyncio
import contextlib
import json
import logging
import os
import socket
import sqlite3
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import uvicorn
from fastapi import FastAPI

from hive_common import pages

from . import margins, rules
from .clock import Clock, RealClock
from .errors import NotStarted
from .events import ModelChecked
from .http.app import create_app
from .http.stream import Presence
from .ids import RealIds
from .settings import Settings

if TYPE_CHECKING:
    from .engine import Engine
    from .slots import SlotStore

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
CANNOT_START = 78  # EX_CONFIG of sysexits.h; the systemd unit does not restart after it
WATCHDOG_S = 3.0  # the unit's WatchdogSec is 10 s, so two calls may be late
STEP_LATE_S = 5.0  # a tick comes every rules.TICK_S, and a call to a silent program ends after 1 s; chosen, a guess
READY_LOOK_S = 0.2  # how often the start looks whether the engine is ready; chosen
CLOSE_S = 2  # how long a stop waits for open event streams, which never end by themselves; chosen
WRITE_MARGINS = 'python -m hive_exec.main --write-margins "<name>"'
NOT_SET = "not set"  # contracts/executive/lists.json, list margin: a start value is a number, a range or these words


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m hive_exec.main", description="The Hive Executive.")
    parser.add_argument("--write-margins", metavar="NAME", help="write the first margins file with the start values, signed with this name")
    name = parser.parse_args(argv).write_margins
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # it writes a line for every request
    try:
        settings = Settings.from_env(os.environ)
        if name is not None:
            write_margins(settings, name, RealClock())
            print(f"The start values are in {settings.margins_file}, signed by {name.strip()}.")
            return 0
        check(settings)
        with alone(settings.missions_dir):
            # Taken here and not by the server, which opens its port only after the engine has written rows into the open mission.
            try:
                port = socket.create_server((HOST, settings.port))
            except OSError as error:
                print(f"Port {settings.port} on this computer cannot be used ({error.strerror or error}).", file=sys.stderr)
                return 1  # not 78: systemd tries again, and the port may be free by then
            with port:
                server = uvicorn.Server(server_config(build(settings), settings.port))
                with contextlib.suppress(KeyboardInterrupt):
                    server.run(sockets=[port])
    except NotStarted as reason:
        print(reason, file=sys.stderr)
        return CANNOT_START
    return 0 if server.started else 1


@contextlib.contextmanager
def alone(missions_dir: Path) -> Iterator[None]:
    """Holds the missions folder; the lock ends with the program, also when it is killed. NotStarted when another one holds it."""
    with contextlib.ExitStack() as after:
        try:
            held = after.enter_context(contextlib.closing(sqlite3.connect(missions_dir / "executive.lock", timeout=0, isolation_level=None)))
            held.execute("BEGIN EXCLUSIVE")
        except sqlite3.Error as error:
            raise NotStarted(f"Another Executive already works in {missions_dir}, or its lock file cannot be used ({error}).") from error
        yield


def check(settings: Settings) -> None:
    """Raises NotStarted. A missing margins file is the one thing that the person can make with a command."""
    try:
        settings.check()
    except NotStarted as reason:
        if isinstance(reason.__cause__, FileNotFoundError):
            raise NotStarted(f"There is no margins file at {settings.margins_file}; the lead writes the first one with: "
                             f"{WRITE_MARGINS}") from reason
        raise


def write_margins(settings: Settings, name: str, clock: Clock) -> None:
    """Writes every margin of the list with its start value. Never replaces a file: it may hold measured values."""
    if not (pages.FOLDER / "executive" / "lists.json").is_file():
        raise NotStarted(f"The contracts folder {pages.FOLDER} is missing; set HIVE_CONTRACTS to it.")
    if not 1 <= len(name.strip()) <= 60:  # the length of signed_by in hive.margins/v1
        raise NotStarted("The name after --write-margins must have 1 to 60 characters.")
    entries = [pages.entry("executive:margin", margin) for margin in pages.values("executive:margin")]
    entries = [e for e in entries if e.get("start", NOT_SET) != NOT_SET]
    if missing := sorted(set(margins.NEEDED) - {e["value"] for e in entries}):
        raise NotStarted(f"The list executive:margin has no start value for {', '.join(missing)}; no margins file was written.")
    page = {"schema": "hive.margins/v1", "version": "margins@1", "signed_by": name.strip(), "signed_at": clock.now(),
            "values": [{"margin": e["value"], "value": e["start"], "from": _source(e)} for e in entries]}
    margins.Margins(page)  # the same check as at the start of the service
    if settings.margins_file.exists():
        raise NotStarted(f"There is already a margins file at {settings.margins_file}; it was not changed.")
    # Written beside the file and renamed, so that a full disk never leaves a part of it under the real name.
    beside = settings.margins_file.with_name(settings.margins_file.name + ".new")
    try:
        with beside.open("w", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(page, indent=1, ensure_ascii=False) + "\n")
            file.flush()
            os.fsync(file.fileno())
        beside.replace(settings.margins_file)
    except OSError as error:
        with contextlib.suppress(OSError):
            beside.unlink()
        raise NotStarted(f"The margins file {settings.margins_file} cannot be written: {error.strerror or error}.") from error


def _source(entry: dict) -> str:
    label = f", {entry['start_label']}" if "start_label" in entry else ""
    source = entry.get("start_src") or entry.get("src") or entry["why"]  # the list gives a reason where it has no source
    return f"Start value of the list executive:margin{label}. Source: {source}"[:200]


def server_config(app: FastAPI, port: int) -> uvicorn.Config:
    return uvicorn.Config(app, host=HOST, port=port, workers=1, lifespan="on", ws="none", access_log=False,
                          server_header=False, proxy_headers=False, timeout_graceful_shutdown=CLOSE_S)


def build(settings: Settings) -> FastAPI:
    """Puts the real parts together. The imports stand here so that the checks and --write-margins work without ROS 2."""
    from hive_common.model_services import CAMPUS_URL
    from hive_common.model_slots import Keys, SlotReader
    from hive_common.models import ModelClient

    from .engine import Engine
    from .links import local_urls
    from .links.agents import HttpAgents
    from .links.composer import HttpComposer
    from .links.gateways import HttpGateways
    from .links.world_ros import RosWorld
    from .slots import SlotStore

    try:
        # The name of a file in the credentials folder is the name in LoadCredential= of the unit.
        keys = Keys.load(settings.credentials_dir, {"arc": CAMPUS_URL, "hokieai": settings.hokieai_url})
    except (OSError, ValueError) as error:
        raise NotStarted(f"A key file cannot be used: {error}") from error
    clock = RealClock()
    reader = SlotReader(settings.slots_file)
    signed = margins.load(settings.margins_file)
    models = ModelClient("executive", reader, keys, slow_s=signed.number("M-slow"), quiet_s=signed.number("M-quiet"))
    slots = SlotStore(settings.slots_file, keys, models.with_slots, clock,
                      on_checked=lambda slot: engine.put(ModelChecked(slot)))
    robots = possible_robots()
    engine = Engine(settings, signed, clock, RealIds(settings.missions_dir),
                    agents=HttpAgents(local_urls(robots, rules.AGENT_PORTS)),
                    gateways=HttpGateways(local_urls(robots, rules.GATEWAY_PORTS)),
                    composer=HttpComposer(rules.COMPOSER_URL), world=RosWorld(), models=models, slots=reader,
                    planner_ok=slots.planner_ok, planner_check=slots.check_planner,
                    robot_ok=slots.robot_ok, robots_check=slots.check_robots)
    app = create_app(engine, slots, Presence(engine.put))
    app.router.lifespan_context = lambda _: running(engine, slots, clock)
    return app


def possible_robots() -> list[str]:
    """Every id of the form rover-01. Which number a robot has is known only later, from its approved card."""
    return [f"{kind}-{number:02}" for kind in rules.AGENT_PORTS for number in range(100)]


@contextlib.asynccontextmanager
async def running(engine: "Engine", slots: "SlotStore", clock: Clock) -> AsyncIterator[None]:
    """From the start of the engine to its stop. uvicorn runs the end of it before it hands a SIGTERM on."""
    await engine.start()
    jobs = [asyncio.create_task(tell_systemd(engine, clock)), asyncio.create_task(slots.check_keys())]
    for job in jobs:
        job.add_done_callback(_log_failure)
    try:
        yield
    finally:
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        await engine.stop()


def _log_failure(job: asyncio.Task) -> None:
    if not job.cancelled() and (error := job.exception()):
        log.error("A job of the start failed.", exc_info=error)


async def tell_systemd(engine: "Engine", clock: Clock) -> None:
    """READY when the engine is ready, then a sign of life as long as the engine finishes its steps.

    When one hangs, systemd hears nothing and starts the program again. A stuck event loop is silent too.
    """
    while not engine.ready:
        await clock.sleep(READY_LOOK_S)
    sd_notify("READY=1")
    while True:
        late_s = clock.mono() - engine.last_step_mono
        if late_s <= STEP_LATE_S:
            sd_notify("WATCHDOG=1")
        else:
            log.error("The engine has finished no step for %.0f s, so systemd gets no sign of life.", late_s)
        await clock.sleep(WATCHDOG_S)


def sd_notify(state: str) -> None:
    """The protocol of sd_notify(3): one datagram to $NOTIFY_SOCKET. Without systemd it does nothing."""
    address = os.environ.get("NOTIFY_SOCKET")
    if not address:
        return
    if address.startswith("@"):  # an abstract socket
        address = "\0" + address[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as unix:
        unix.connect(address)
        unix.sendall(state.encode())


if __name__ == "__main__":
    sys.exit(main())
