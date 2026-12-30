"""Puts the routes behind the guard and turns the exceptions of the Executive into answers."""

from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .. import rules
from ..errors import DiskRefused, NotFound, Refused
from . import api_mission, api_slots
from .guard import BadBody, Guard
from .stream import Presence

if TYPE_CHECKING:
    from ..engine import Engine
    from ..slots import SlotStore

MAX_WORDS = 300  # hive.exec_refusal/v1


def create_app(engine: "Engine", slots: "SlotStore", presence: Presence) -> FastAPI:
    """The engine is started and stopped by the caller."""
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)
    app.include_router(api_mission.router(engine, presence))
    app.include_router(api_slots.router(engine, slots))
    app.add_exception_handler(Refused, _refused)
    app.add_exception_handler(NotFound, _not_found)
    app.add_exception_handler(DiskRefused, _disk_refused)
    app.add_exception_handler(BadBody, _bad_body)
    app.add_exception_handler(RequestValidationError, _bad_query)
    port = engine.ctx.settings.port  # flowchart, block executive: the Host is 127.0.0.1 or localhost "with this port"
    app.add_middleware(Guard, hosts=(*rules.HOSTS, f"127.0.0.1:{port}", f"localhost:{port}"), origins=rules.APP_ORIGINS)
    return app


async def _refused(request: Request, error: Refused) -> Response:
    page = {"schema": "hive.exec_refusal/v1", "refusal": error.refusal, "words": error.words[:MAX_WORDS]}
    if error.plan_version is not None:
        page["plan_version"] = error.plan_version
    return JSONResponse(page, status_code=409)


async def _not_found(request: Request, error: NotFound) -> Response:
    return JSONResponse({"detail": str(error) or "Not found."}, status_code=404)


async def _disk_refused(request: Request, error: DiskRefused) -> Response:
    return JSONResponse({"detail": str(error)}, status_code=507)


async def _bad_body(request: Request, error: BadBody) -> Response:
    return JSONResponse({"detail": error.errors}, status_code=422)


async def _bad_query(request: Request, error: RequestValidationError) -> Response:
    """Without `input` and `ctx`, which repeat what was sent."""
    said = [f"{'.'.join(str(part) for part in e['loc'])}: {e['msg']}" for e in error.errors()]
    return JSONResponse({"detail": said}, status_code=422)
