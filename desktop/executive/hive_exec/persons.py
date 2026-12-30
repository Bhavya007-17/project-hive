"""The steps that a person does by hand: show the card, take the click, and check what the click claims."""

from . import arena, proof
from .ctx import Ctx
from .errors import Refused, WorldDown
from .project import step_of
from .recovery import classify, question
from .rules import PERSON_WAIT_S
from .types import TaskRec

WORDS_MAX = 300  # hive.log_event/v1, words
_COVERS = ("place_robot", "swap_battery")  # steps that switch a robot on, so it must be ready and re-armed after them

_PILOT = "Safety pilot: press Done when you are ready for the {}flight."
_FIRST_PILOT = "Safety pilot: take the remote, check its switches and press Done when you are ready."
_PRESS = {
    "swap_battery": "Press Done when the app shows its link and clock as good.",
    "place_robot": "Twist its red button out, leave the arena and press Done.",
}
_PROVED = {
    "pilot_ready": "The pilot is ready and the drone's place is known.",
    "swap_battery": "The battery is changed and the drone's place is known again.",
    "place_robot": "The {robot} stands on the square and its place is known.",
    "fix_layout": "The boxes are moved and the floor fits the rules.",
}


async def show(ctx: Ctx, task_id: str) -> None:
    rec = ctx.state.tasks[task_id]
    ctx.write("person_step", _card(ctx, rec.task), task_id=task_id)


async def on_done(ctx: Ctx, task_id: str, act: dict) -> None:
    """The click on Done. A second click is allowed: the check then wants evidence that is newer than it."""
    _shown(ctx, task_id)
    name = act["operator_name"]
    ctx.write("person_step", f"{name} says that the step is done.", task_id=task_id, operator_name=name)


async def on_cannot(ctx: Ctx, task_id: str, act: dict) -> None:
    """The person cannot do the step: the mission is suspended and the lead reads why.

    The row has no operator_name, because the log reads a person_step row with a name as a click on Done.
    """
    _shown(ctx, task_id)
    from . import suspend  # package `stops`; needed only here

    words = f"{act['operator_name']} cannot do this step: {act.get('words', 'no reason given')}"[:WORDS_MAX]
    ctx.write("person_step", words, task_id=task_id)
    await suspend.suspend(ctx, "person_step", act=act, words=words)


async def check(ctx: Ctx, task_id: str) -> None:
    """Tests on fresh data what the click claims. Only a proof that holds is written; after PERSON_WAIT_S the lead is asked."""
    rec = ctx.state.tasks[task_id]
    if rec.state != "running" or rec.done_at is None:
        return
    late = ctx.clock.now() - rec.done_at >= PERSON_WAIT_S
    robot_id = _robot(ctx, rec.task)
    ids = {"attempt_id": f"{ctx.state.mission_id}.r{ctx.state.plan['plan_version']}.{task_id}.a1", "task_id": task_id, "robot_id": robot_id}
    missing = _not_ready(ctx, rec.task)
    if missing is None:
        try:
            await _look_at_the_floor(ctx, rec, late)
            made = await proof.run(ctx.check(), ids["attempt_id"], robot_id, rec.task["success"], {})
        except WorldDown as error:
            if not late:
                raise
            missing = str(error)
        else:
            if made["verdict"] == "proved":
                kind = robot_id.split("-")[0]
                ctx.write("proof", _PROVED.get(step_of(rec.task), proof.words_of(rec.task, made)).format(robot=kind), message=made, **ids)
                return
            missing = next((entry["words"] for entry in made["checks"] if entry["verdict"] != "proved" and "words" in entry), "Nothing proves it.")
    if late:
        words = question(f"{rec.done_by} pressed Done, but the step is not proved.", missing, "Press Done again when it is right.")
        ctx.write("recovery", words, reason="PRECONDITION_MISSING", decided_by="code", task_id=task_id, robot_id=robot_id,
                  **{"class": classify("PRECONDITION_MISSING")["class"]})
        return
    from . import flow  # package `engine`

    flow.note_try(ctx.mem, flow.CheckPerson(task_id), ctx.clock.mono())


def _shown(ctx: Ctx, task_id: str) -> TaskRec:
    rec = ctx.state.tasks.get(task_id)
    if rec is None or rec.task["kind"] != "person" or rec.shown_at is None or rec.state != "running":
        raise Refused("wrong_state", "This step is not open now.")
    return rec


def _card(ctx: Ctx, task: dict) -> str:
    step = step_of(task)
    if step == "pilot_ready":
        others = [r for r in ctx.state.tasks.values() if step_of(r.task) == step and r.task["task_id"] != task["task_id"]]
        if not any(r.shown_at for r in others):
            return _FIRST_PILOT
        return _PILOT.format("" if any(r.state == "waiting" for r in others) else "last ")
    return f"{task['words']} {_PRESS.get(step, 'Press Done when it is done.')}"[:WORDS_MAX]


def _robot(ctx: Ctx, task: dict) -> str:
    """The robot that the step is about. The proof page wants one also for a step that is about the floor."""
    return next(iter(task["person"].get("about", [])), ctx.state.plan["versions"]["packages"][0]["robot_id"])


def _not_ready(ctx: Ctx, task: dict) -> str | None:
    """What the step must bring besides its checks, or None when it is there."""
    step, about = step_of(task), task["person"].get("about", [])
    if step in _COVERS:
        return next((why for r in about if (why := ctx.fleet.ready(r, ctx.clock.mono(), ctx.margins))), None)
    if step == "pilot_ready":
        for robot_id in about:
            robot = ctx.fleet.robots.get(robot_id)
            drone = (robot.gateway or {}).get("drone") if robot else None
            if drone is None:
                return f"The gateway of {robot_id} has sent no state yet."
            if drone["landed_state"] == "on_ground" and drone.get("preflight_ok") is not True:
                return f"The preflight check of {robot_id} is not passed: {', '.join(drone.get('preflight_blocked', [])) or 'not reported'}."
    return None


async def _look_at_the_floor(ctx: Ctx, rec: TaskRec, late: bool) -> None:
    """A step that must make the floor fit is proved by a report that is newer than the click."""
    if not any(c["pred"] == "arena_ok" for c in rec.task["success"]) or (ctx.state.arena and ctx.state.arena["made_at"] > rec.done_at):
        return
    report = await arena.check_on_map(ctx.check())
    if report["verdict"] == "proved" or late:
        fits = "fits" if report["verdict"] == "proved" else "does not fit"
        ctx.write("arena_checked", f"The floor {fits} the rules on the map.", message=report, observation_ids=report["observation_ids"])
