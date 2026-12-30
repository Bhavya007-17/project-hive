"""The routes of the mission, the shared rights and the pictures. The list is contracts/executive/routes.json."""

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Query, Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse

from .. import events, view
from ..errors import NotFound
from ..log import MissionLog, list_missions
from .guard import BadBody, piece, read_page
from .stream import Presence, is_app, sse, start_after

if TYPE_CHECKING:
    from ..engine import Engine

ACT = "hive.operator_act/v1"
RELEASED = ("mule_deck", "motion")  # the shared rights that are granted at all


def router(engine: "Engine", presence: Presence) -> APIRouter:
    routes = APIRouter(prefix="/api/exec")
    _add_reading(routes, engine, presence)
    _add_mission(routes, engine)
    _add_leases(routes, engine)
    _add_files(routes, engine)
    return routes


def _add_reading(routes: APIRouter, engine: "Engine", presence: Presence) -> None:
    @routes.get("/health")
    async def health() -> Response:
        return Response(status_code=200 if engine.ready else 503)

    @routes.get("/state")
    async def state() -> Response:
        return JSONResponse(view.mission_state(engine.ctx.state, with_plan=True))

    @routes.get("/events")
    async def stream(request: Request, after: Annotated[int, Query(ge=0, le=2**53)] = 0) -> StreamingResponse:
        first = start_after(after, request.headers.get("last-event-id"))
        return sse(engine, first, presence if is_app(request.headers) else None)

    @routes.get("/missions")
    async def missions() -> Response:
        return JSONResponse(await asyncio.to_thread(list_missions, engine.ctx.settings.missions_dir))


def _add_mission(routes: APIRouter, engine: "Engine") -> None:
    @routes.post("/missions")
    async def start(request: Request) -> Response:
        page = await read_page(request, "hive.mission_request/v1")
        return JSONResponse(await engine.ask(events.StartMission(page)), status_code=201)

    def takes(path: str, page_name: str, event: type[events.Event]) -> None:
        """One route that hands its page to the engine and answers with the new state."""

        async def handler(request: Request) -> Response:
            return JSONResponse(await engine.ask(event(await read_page(request, page_name))))

        routes.add_api_route(f"/mission/{path}", handler, methods=["POST"], name=path)

    takes("clarify", "hive.question_answer/v1", events.AnswerQuestion)
    takes("messages", "hive.operator_message/v1", events.Message)
    takes("approval", "hive.approval/v1", events.Approve)
    takes("suspend", ACT, events.Suspend)
    takes("resume", ACT, events.Resume)
    takes("end", ACT, events.End)

    @routes.post("/mission/steps/{task_id}/done")
    async def done(task_id: str, request: Request) -> Response:
        return JSONResponse(await engine.ask(events.StepDone(piece("task_id", task_id), await read_page(request, ACT))))

    @routes.post("/mission/steps/{task_id}/cannot")
    async def cannot(task_id: str, request: Request) -> Response:
        return JSONResponse(await engine.ask(events.StepCannot(piece("task_id", task_id), await read_page(request, ACT))))

    @routes.post("/mission/hand-ups/{attempt_id}/answer")
    async def answer(attempt_id: str, request: Request) -> Response:
        piece("attempt_id", attempt_id)
        page = await read_page(request, "hive.answer/v1")
        if page["attempt_id"] != attempt_id:
            raise BadBody(["$.attempt_id: it differs from the one in the address"])
        return JSONResponse(await engine.ask(events.HandUpAnswer(attempt_id, page)))


def _add_leases(routes: APIRouter, engine: "Engine") -> None:
    @routes.post("/leases/{resource}/release")
    async def release(resource: str, request: Request) -> Response:
        if resource not in RELEASED:
            raise NotFound("There is no such shared right.")
        return JSONResponse(await engine.ask(events.ReleaseLease(resource, await read_page(request, ACT))))

    @routes.post("/leases/motion")
    async def ask(request: Request) -> Response:
        page = await read_page(request, "hive.lease_request/v1")
        return JSONResponse(await engine.ask(events.LeaseAsk(page)), status_code=201)

    @routes.put("/leases/motion/{grant_id}")
    async def renew(grant_id: str) -> Response:
        return JSONResponse(await engine.ask(events.LeaseRenew(piece("grant_id", grant_id))))

    @routes.delete("/leases/motion/{grant_id}")
    async def give_back(grant_id: str) -> Response:
        await engine.ask(events.LeaseBack(piece("grant_id", grant_id)))
        return Response(status_code=204)


def _add_files(routes: APIRouter, engine: "Engine") -> None:
    @routes.post("/views")
    async def views(request: Request) -> Response:
        return JSONResponse(await engine.ask(events.ViewAsk(await read_page(request, "hive.view_request/v1"))))

    @routes.get("/missions/{mission_id}/frames/{observation_id}")
    async def frame(mission_id: str, observation_id: str) -> Response:
        asked = events.FrameAsk(piece("mission_id", mission_id), piece("observation_id", observation_id))
        file: Path = await engine.ask(asked)
        if not file.is_file():
            raise NotFound("The picture is not on the disk.")
        return FileResponse(file, media_type="image/jpeg")

    @routes.get("/missions/{mission_id}/export")
    async def export(mission_id: str) -> Response:
        folder = engine.ctx.settings.missions_dir / piece("mission_id", mission_id)
        rows = await asyncio.to_thread(_rows, folder)
        body = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows)
        return Response(body, media_type="application/x-ndjson")


def _rows(folder: Path) -> list[dict]:
    """Opens the log a second time: a SQLite connection belongs to the thread that made it."""
    try:
        log = MissionLog.open(folder)
        try:
            return log.rows()
        finally:
            log.close()
    except FileNotFoundError as error:
        raise NotFound("There is no such mission.") from error
    except (sqlite3.Error, ValueError) as error:
        raise NotFound(f"The log of {folder.name} cannot be read: {error}") from error
