"""Every route of contracts/onboarding/routes.json.

What belongs to Onboarding answers with the refusal of the format: there is no test, no measurement and no last approval yet.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Callable

from fastapi import FastAPI
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response

from .events import Events, Stream
from .files import Files
from .guard import Guard, read_page
from .refused import BadMessage, Refused
from .runs import Runs
from .store import APPROVAL, BUNDLE, COMMAND, GRAPH, INTAKE, PACKAGE, PLAN, REVIEW, ROBOT, RUN, Store, of_version

log = logging.getLogger(__name__)

BASE = "/api/composer"
STORED = {"package.json": PACKAGE, "expected-graph.json": GRAPH}  # calibration.json comes with Onboarding


def create_app(store: Store, runs: Runs, files: Files, events: Events, port: int, refuse_secrets: Callable[[dict], None]) -> FastAPI:
    """The caller starts and stops the runs. `refuse_secrets` raises BadMessage for a message that must not be stored."""
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)
    _robots(app, store)
    _runs(app, store, runs, refuse_secrets)

    @app.put(f"{BASE}/files/{{content_hash}}")
    async def put_file(content_hash: str, request: Request) -> Response:
        await files.take(content_hash, request.stream())
        return Response(status_code=204)

    @app.get(f"{BASE}/approvals")
    async def approvals() -> Response:
        return JSONResponse([message for _, message in store.lines(APPROVAL)])

    @app.get(f"{BASE}/events")
    async def stream() -> Response:
        return Stream(events.follow())

    app.add_exception_handler(Refused, _refused)
    app.add_exception_handler(BadMessage, _bad_message)
    app.add_exception_handler(ClientDisconnect, _gone)
    app.add_exception_handler(OSError, _disk)
    app.add_exception_handler(sqlite3.Error, _disk)
    app.add_middleware(Guard, port=port)
    return app


def _robots(app: FastAPI, store: Store) -> None:
    def record(robot_id: str) -> dict:
        if found := store.last(ROBOT, robot_id):
            return found
        raise Refused("unknown_id", "The Composer does not know this robot.")

    @app.get(f"{BASE}/robots")
    async def robots() -> Response:
        return JSONResponse(store.newest(ROBOT))

    @app.get(f"{BASE}/robots/{{robot_id}}")
    async def robot(robot_id: str) -> Response:
        return JSONResponse(record(robot_id))

    @app.get(f"{BASE}/robots/{{robot_id}}/gaps")
    async def gaps(robot_id: str) -> Response:
        version = record(robot_id).get("version")
        if version is None:
            raise Refused("unknown_id", "No version of this robot is in use, so there is no list of its gaps.")
        package = store.last(PACKAGE, of_version(robot_id, version))
        return JSONResponse({"schema": "hive.gap_report/v1", "robot_id": robot_id, "version": version, "gaps": package["gaps"]})

    @app.get(f"{BASE}/robots/{{robot_id}}/drift")
    async def drift(robot_id: str) -> Response:
        record(robot_id)
        raise Refused("unknown_id", "There is no drift report. The change check belongs to Onboarding, which is not built yet.")

    @app.get(f"{BASE}/robots/{{robot_id}}/versions/{{version}}/{{file}}")
    async def version_file(robot_id: str, version: str, file: str) -> Response:
        return _as_stored(store, STORED.get(file), f"{robot_id}/{version}")


def _runs(app: FastAPI, store: Store, runs: Runs, refuse_secrets: Callable[[dict], None]) -> None:
    async def to_store(request: Request, page: str) -> dict:
        message = await read_page(request, page)
        await asyncio.to_thread(refuse_secrets, message)
        return message

    @app.get(f"{BASE}/runs")
    async def all_runs() -> Response:
        return JSONResponse(sorted(store.newest(RUN), key=lambda run: int(run["run_id"][1:]), reverse=True))

    @app.post(f"{BASE}/runs")
    async def add(request: Request) -> Response:
        return JSONResponse(runs.add(await to_store(request, INTAKE)))

    @app.get(f"{BASE}/runs/{{run_id}}")
    async def run(run_id: str) -> Response:
        return JSONResponse(runs.run(run_id))

    @app.get(f"{BASE}/runs/{{run_id}}/bundle")
    async def bundle(run_id: str) -> Response:
        return _as_stored(store, BUNDLE, run_id)

    @app.get(f"{BASE}/runs/{{run_id}}/plan")
    async def plan(run_id: str) -> Response:
        return _as_stored(store, PLAN, run_id)

    @app.get(f"{BASE}/runs/{{run_id}}/results")
    async def results(run_id: str) -> Response:
        runs.run(run_id)
        return JSONResponse([])  # nothing was tested, so there is no result

    @app.post(f"{BASE}/runs/{{run_id}}/commands")
    async def command(run_id: str, request: Request) -> Response:
        return JSONResponse(runs.command(run_id, await to_store(request, COMMAND)))

    @app.post(f"{BASE}/runs/{{run_id}}/review")
    async def review(run_id: str, request: Request) -> Response:
        return JSONResponse(runs.review(run_id, await to_store(request, REVIEW)))

    @app.post(f"{BASE}/runs/{{run_id}}/tests/{{test_id}}")
    async def test(run_id: str, test_id: str, request: Request) -> Response:
        await read_page(request, "hive.test_command/v1")
        runs.run(run_id)
        if test_id not in [one["test_id"] for one in (store.last(PLAN, run_id) or {"tests": []})["tests"]]:
            raise Refused("unknown_id", "The plan of this run has no such test.")
        return runs.not_built(run_id)

    @app.post(f"{BASE}/runs/{{run_id}}/approval")
    async def approval(run_id: str, request: Request) -> Response:
        await read_page(request, "hive.final_decision/v1")
        return runs.not_built(run_id)


def _as_stored(store: Store, page: str | None, about: str) -> Response:
    """The text from the disk: others wait only one second for a large package."""
    text = store.text(page, about) if page else None
    if text is None:
        raise Refused("unknown_id", "There is no such file here.")
    return Response(text, media_type="application/json")


async def _refused(request: Request, error: Refused) -> Response:
    missing = request.method == "GET" and error.code == "unknown_id"
    page = {"schema": "hive.composer_refusal/v1", "code": error.code, "says": error.says}
    return JSONResponse(page, status_code=404 if missing else 409)


async def _bad_message(request: Request, error: BadMessage) -> Response:
    return JSONResponse({"detail": error.errors[0]}, status_code=422)


async def _gone(request: Request, error: ClientDisconnect) -> Response:
    return Response(status_code=400)  # nobody reads it


async def _disk(request: Request, error: Exception) -> Response:
    log.error("%s %s: the disk refused.", request.method, request.url.path, exc_info=error)
    return JSONResponse({"detail": "The Composer cannot write to its disk. Nothing was changed."}, status_code=507)
