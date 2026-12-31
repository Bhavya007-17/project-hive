"""What a step function gets. A step is `async def name(ctx: Ctx, ...) -> None`.

A step reads ctx.state again after every ctx.write, because the write replaces the values in it.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from .clock import Clock
from .events import Event
from .ids import Ids
from .margins import Margins
from .ports import AgentsPort, ComposerPort, GatewaysPort, ModelsPort, SlotsPort, WorldPort
from .settings import Settings
from .types import Fleet, Memory, MissionView


async def _no_check(*_: object) -> None:
    return None


@dataclass
class Ctx:
    settings: Settings
    margins: Margins
    clock: Clock
    ids: Ids
    agents: AgentsPort
    gateways: GatewaysPort
    composer: ComposerPort
    world: WorldPort
    models: ModelsPort
    slots: SlotsPort
    state: MissionView
    fleet: Fleet
    mem: Memory
    write: Callable[..., dict]  # write(event, words, **fields) -> row
    start_job: Callable[[str, Awaitable[Event]], None]  # name, coroutine that ends with an event; the same name replaces
    drop_job: Callable[[str], None]
    open_log: Callable[[str, str], None]  # mission_id, folder: makes the log file
    planner_ok: Callable[[], str | None] = lambda: None  # None, or one sentence why the planner slot cannot be used
    planner_check: Callable[[], Awaitable[str | None]] = _no_check  # the test steps of the planner; None, or why they failed
    robot_ok: Callable[[str], str | None] = lambda robot_id: None  # None, or why the model that drives this robot cannot be used
    robots_check: Callable[[list[str]], Awaitable[str | None]] = _no_check  # the same steps for the models that drive these robots
    unsaved: Callable[[], int] = lambda: 0  # the rows that stay in memory until the disk takes rows again

    def check(self) -> "CheckCtx":
        return CheckCtx(self.world, self.fleet, self.mem, self.margins, self.clock.now(), self.clock.mono(), self.state)


@dataclass(frozen=True)
class CheckCtx:
    """What the checks get: no way to write and no way to command."""

    world: WorldPort
    fleet: Fleet
    mem: Memory
    margins: Margins
    now: float
    mono: float
    state: MissionView
