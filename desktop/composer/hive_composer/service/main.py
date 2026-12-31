"""The start of the Composer service: python -m hive_composer.service.main. It serves on 127.0.0.1 only."""

import asyncio
import contextlib
import logging
import os
import socket
import sqlite3
import sys
import time
from functools import partial
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from .app import create_app
from .events import Events
from .files import Files
from .reading import Reading
from .runs import Runs
from .settings import NotStarted, Settings
from .store import Store
from .typed import refuse_secrets

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
CANNOT_START = 78  # EX_CONFIG of sysexits.h; the systemd unit does not restart after it
WATCHDOG_S = 3.0  # the unit's WatchdogSec is 10 s, so two calls may be late
CLOSE_S = 2  # how long a stop waits for open event streams, which never end by themselves; chosen
READER = [sys.executable, "-m", "hive_composer.compose"]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    os.umask(0o077)  # uploads and packages are for this user only
    try:
        settings = Settings.from_env()
        settings.check()
        with alone(settings.folder):
            try:
                port = socket.create_server((HOST, settings.port))
            except OSError as error:
                print(f"Port {settings.port} on this computer cannot be used ({error.strerror or error}).", file=sys.stderr)
                return 1  # not 78: systemd tries again, and the port may be free by then
            with port:
                server = uvicorn.Server(server_config(build(settings, READER), settings.port))
                with contextlib.suppress(KeyboardInterrupt):
                    server.run(sockets=[port])
    except NotStarted as reason:
        print(reason, file=sys.stderr)
        return CANNOT_START
    return 0 if server.started else 1


@contextlib.contextmanager
def alone(folder: Path) -> Iterator[None]:
    """Holds the folder. The lock ends with the program, also when it is killed. NotStarted when another one holds it."""
    with contextlib.closing(sqlite3.connect(folder / "service.lock", timeout=0, isolation_level=None)) as held:
        try:
            held.execute("BEGIN EXCLUSIVE")
        except sqlite3.Error as error:
            raise NotStarted(f"Another Composer already works in {folder}, or its lock file cannot be used ({error}).") from error
        yield


def server_config(app: FastAPI, port: int) -> uvicorn.Config:
    return uvicorn.Config(app, host=HOST, port=port, workers=1, lifespan="on", ws="none", access_log=False,
                          server_header=False, proxy_headers=False, timeout_graceful_shutdown=CLOSE_S)


def build(settings: Settings, reader: list[str]) -> FastAPI:
    try:
        store = Store(settings.folder)
    except (ValueError, sqlite3.Error) as error:
        raise NotStarted(f"What {settings.folder} holds cannot be used: {error}") from error
    files, events = Files(settings.folder / "uploads"), Events(store)
    runs = Runs(store, Reading(settings.folder / "runs", reader), time.time, files, events.changed)
    app = create_app(store, runs, files, events, settings.port, partial(refuse_secrets, program=Path(settings.betterleaks)))
    app.router.lifespan_context = lambda _: running(store, runs)
    return app


@contextlib.asynccontextmanager
async def running(store: Store, runs: Runs) -> AsyncIterator[None]:
    runs.start()
    alive = asyncio.create_task(tell_systemd())
    try:
        yield
    finally:
        alive.cancel()
        await runs.stop()
        store.close()


async def tell_systemd() -> None:
    """READY, then a sign of life as long as the event loop turns. When it hangs, systemd starts the service again."""
    sd_notify("READY=1")
    while True:
        sd_notify("WATCHDOG=1")
        await asyncio.sleep(WATCHDOG_S)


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
