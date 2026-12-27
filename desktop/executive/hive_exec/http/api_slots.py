"""The routes of the Models page: which model does which job. No route takes or shows a key; a page with one is refused."""

from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Query, Request
from starlette.responses import JSONResponse, Response

from hive_common import pages

from ..errors import NotFound
from .guard import ROBOT_ID, BadBody, read_page

if TYPE_CHECKING:
    from ..engine import Engine
    from ..slots import SlotStore

RobotId = Annotated[str | None, Query(pattern=ROBOT_ID)]


def router(engine: "Engine", slots: "SlotStore") -> APIRouter:
    routes = APIRouter(prefix="/api/exec/llm/slots")

    def mission_runs() -> bool:
        """A suspended mission does not run. Before a robot gets a goal again, dispatch compares the agents' models with the plan."""
        return engine.ctx.state.state not in (None, "ended", "suspended")

    @routes.get("")
    async def all_slots() -> Response:
        return JSONResponse(slots.answers())

    @routes.put("/{job}")
    async def put(job: str, request: Request) -> Response:
        _known(job)
        page = await read_page(request, "hive.model_slot/v1")
        if page["job"] != job:
            raise BadBody(["$.job: it differs from the one in the address"])
        return JSONResponse(await slots.put(page, mission_runs))

    @routes.delete("/{job}")
    async def delete(job: str, robot_id: RobotId = None) -> Response:
        slots.delete(_known(job), robot_id, mission_runs())
        return Response(status_code=204)

    @routes.post("/{job}/test")
    async def test(job: str, robot_id: RobotId = None) -> Response:
        return JSONResponse(await slots.retest(_known(job), robot_id))

    return routes


def _known(job: str) -> str:
    if job not in pages.values("executive:model_job"):
        raise NotFound("There is no such job.")
    return job
