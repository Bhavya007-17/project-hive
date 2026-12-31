"""The steps of a run, from the files that a person hands in up to the first review click.

intake, reading, picking_setup, reviewing, ready. What comes after belongs to Onboarding, which is not built: every request
for it is refused. A run that was reading when the service stopped is read again when it starts.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from ..read.intake import REPOSITORY
from . import review
from .files import Files
from .refused import BadMessage, Refused
from .store import (APPROVAL, BUNDLE, COMMAND, INTAKE, PACKAGE, PLAN, REVIEW, ROBOT, RUN, BadStep, Store, is_over,
                    of_version)
from .work import Built, NotRead, Order, Setups, check

log = logging.getLogger(__name__)

NOT_BUILT = "That step belongs to Onboarding, which is not built yet."
OVER = "This run is over. Add the robot again."
JOIN_FIELDS = {"command_entry": "the command input", "security": "the security state",
               "other_command_sources": "the list of other command sources"}


class Runs:
    """Call it from the event loop only. `reader` does one reading and raises NotRead when it stops."""

    def __init__(self, store: Store, reader: Callable[[Order], Awaitable[Setups | Built]], now: Callable[[], float],
                 files: Files, changed: Callable[[str, str], None] = lambda page, about: None) -> None:
        self._store, self._reader, self._now, self._files, self._changed = store, reader, now, files, changed
        self._jobs: dict[str, asyncio.Task] = {}
        self._one_at_a_time = asyncio.Lock()  # a reading takes up to 4 GB for its sandbox

    def start(self) -> None:
        self._forget(self._files.old() - self._needed())
        for run in self._store.newest(RUN):
            if run["state"] == "reading":
                self._begin(run["run_id"])

    async def stop(self) -> None:
        """The runs keep the state `reading` and go on at the next start."""
        jobs = list(self._jobs.values())
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)

    def run(self, run_id: str) -> dict:
        if run := self._store.last(RUN, run_id):
            return run
        raise Refused("unknown_id", f"There is no run {run_id}.")

    # What a person asks for

    def add(self, intake: dict) -> dict:
        self._check_inputs(intake)
        robot_id, run_id = intake["robot_id"], self._store.next_run()
        robot = self._store.last(ROBOT, robot_id) or {"schema": ROBOT, "robot_id": robot_id, "state": "new",
                                                      "changed_at": self._now(), "paused": []}
        if "run_id" in robot:
            raise Refused("run_open", f"{robot_id} already has the open run {robot['run_id']}.")
        if robot["state"] != "new":  # comparing with an approved version is the change check of Onboarding
            raise Refused("wrong_state", f"{robot_id} is {robot['state']}. {NOT_BUILT}")
        missing = [words for field, words in JOIN_FIELDS.items() if field not in intake]
        robot = _may_command(robot, missing) | {"run_id": run_id}
        first = {"schema": RUN, "run_id": run_id, "robot_id": robot_id, "state": "intake", "changed_at": self._now()}
        self._save(intake, robot, first, self._moved(first, "reading"), run_id=run_id)
        self._begin(run_id)
        return self.run(run_id)

    def command(self, run_id: str, command: dict) -> dict:
        run, wanted = self._open(run_id), command["command"]
        if wanted == "close":
            return self._end(run, f"Closed by {command['by']}.", command)
        if wanted == "resume":
            raise Refused("wrong_state", "Nothing was stopped, so nothing can be resumed.")
        needs = {"pick_setup": "picking_setup", "read_again": "failed"}[wanted]
        if run["state"] != needs:
            raise Refused("wrong_state", f"The run is {run['state']}, not {needs}.")
        if wanted == "pick_setup" and command["setup_id"] not in [one["setup_id"] for one in run["setups"]]:
            raise Refused("unknown_id", "There is no such setup.")
        return self._read_again(run, command)

    def review(self, run_id: str, decision: dict) -> dict:
        run, bundle = self._open(run_id), self._store.last(BUNDLE, run_id)
        if run["state"] != "reviewing":
            raise Refused("wrong_state", "Nothing waits for the first decision.")
        if (decision["bundle_hash"], decision["plan_hash"]) != (bundle["bundle_hash"], bundle["plan_hash"]):
            raise Refused("stale_hash", "The bundle was rebuilt while you read it. Load it again.")
        if decision["verdict"] == "reject":
            return self._end(run, f"{decision['by']} rejected it: {decision['says']}", decision)
        package = self._store.last(PACKAGE, of_version(bundle["robot_id"], bundle["version"]))
        if decision["verdict"] == "change":
            review.check(decision, bundle, package["limits"])
            return self._read_again(run, decision)
        return self._approve(run, decision, bundle, package)

    def not_built(self, run_id: str) -> None:
        """Tests, measuring and the last approval. Never a pretended result."""
        run = self._open(run_id)
        raise Refused("wrong_state", f"The run is {run['state']}. {NOT_BUILT}")

    # What follows from it

    def _approve(self, run: dict, decision: dict, bundle: dict, package: dict) -> dict:
        now, version = self._now(), bundle["version"]
        about = {"run_id": run["run_id"], "robot_id": run["robot_id"], "version": version}
        inputs = [{"input_id": one["id"], "content_hash": one["content_hash"]} for one in package["inputs"]]
        approval = {"schema": APPROVAL, "kind": "review", **about, "by": decision["by"], "at": now,
                    "bundle_hash": bundle["bundle_hash"], "plan_hash": bundle["plan_hash"], "inputs": inputs}
        robot = self._store.last(ROBOT, run["robot_id"]) | {"state": "reviewed", "changed_at": now, "version": version}
        plan = self._store.last(PLAN, run["run_id"])
        ready = self._moved(run, "ready", waits_for="robot_join", tests=[{"test_id": one["test_id"]} for one in plan["tests"]],
                            says=f"Reviewed by {decision['by']}. The robot has to join the network next. {NOT_BUILT}")
        needed = self._needed()
        self._save(decision, approval, _may_command(robot, review.not_known(package["join"])), ready, run_id=run["run_id"])
        self._forget(needed - self._needed())
        return self.run(run["run_id"])

    def _end(self, run: dict, says: str, asked: dict) -> dict:
        """Closes the run. Without a run nothing may move the robot, so the first click counts no more."""
        robot, needed = self._store.last(ROBOT, run["robot_id"]), self._needed()
        del robot["run_id"]
        if robot["state"] == "reviewed":
            robot |= {"state": "new", "changed_at": self._now()}
            del robot["version"]
        self._save(asked, self._moved(run, "closed", says=says), robot, run_id=run["run_id"])
        if job := self._jobs.get(run["run_id"]):
            job.cancel()
        self._forget(needed - self._needed())
        return self.run(run["run_id"])

    def _read_again(self, run: dict, asked: dict) -> dict:
        self._save(asked, self._moved(run, "reading"), run_id=run["run_id"])
        self._begin(run["run_id"])
        return self.run(run["run_id"])

    # The reading

    def _begin(self, run_id: str) -> None:
        before = self._jobs.get(run_id)
        job = self._jobs[run_id] = asyncio.create_task(self._work(run_id, before))
        job.add_done_callback(lambda done: self._jobs.pop(run_id) if self._jobs.get(run_id) is done else None)

    async def _work(self, run_id: str, before: asyncio.Task | None) -> None:
        if before:
            await asyncio.wait([before])
        async with self._one_at_a_time:
            try:
                found, order = None, self._order(run_id)
                found = await self._reader(order)
                if isinstance(found, Built):
                    await asyncio.to_thread(check, found, order)
                await self._take(run_id, found)
            except NotRead as stopped:
                self._fail(run_id, str(stopped))
            except BadStep:
                log.info("The run %s was closed while its reading ended.", run_id)
            except Exception:
                log.exception("The reading of the run %s stopped.", run_id)
                self._fail(run_id, "A program of the Composer stopped with an error. The log of the service says where.")

    async def _take(self, run_id: str, found: Setups | Built) -> None:
        run = self.run(run_id)
        if isinstance(found, Setups):
            self._save(self._moved(run, "picking_setup", setups=list(found.setups)))
            return
        moved = self._moved(run, "reviewing", plan_hash=found.bundle["plan_hash"])
        # In a thread, because the check of a large package takes longer than others wait for an answer.
        await asyncio.to_thread(self._store.write, found.package, found.graph, found.plan, found.bundle, moved)
        self._changed(RUN, run_id)

    def _fail(self, run_id: str, says: str) -> None:
        run = self.run(run_id)
        if run["state"] == "reading":
            self._save(self._moved(run, "failed", says=says or "The reading stopped without saying why."))

    def _order(self, run_id: str) -> Order:
        """Everything that was said about this run, from the store only: a restart gives the same order."""
        intake = self._store.last(INTAKE, run_id)
        robot_id = intake["robot_id"]
        bundles = {bundle["bundle_hash"]: bundle for _, bundle in self._store.lines(BUNDLE, run_id)}
        picked = [one["setup_id"] for _, one in self._store.lines(COMMAND, run_id) if one["command"] == "pick_setup"]
        said = [(at, one) for at, one in self._store.lines(REVIEW, run_id) if one["verdict"] == "change"]
        versions = [bundle["version"] for bundle in bundles.values()]
        return Order(run_id, robot_id, versions[0] if versions else self._store.next_version(robot_id), intake,
                     self._store.last(ROBOT, robot_id).get("version"), picked[-1] if picked else "",
                     tuple(answer for at, one in said for answer in review.answers(one, at, bundles[one["bundle_hash"]])),
                     tuple(margin | {"by": one["by"], "at": at} for at, one in said for margin in one.get("margins", [])))

    # Small things

    def _check_inputs(self, intake: dict) -> None:
        """What would fail in the reading anyway, or must not even be stored: an address can hold a password."""
        for number, one in enumerate(intake["inputs"]):
            if "repo" in one and not REPOSITORY.fullmatch(one["repo"]):
                raise BadMessage([f"$.inputs[{number}].repo: this is no repository address: it starts with https://, ssh:// "
                                  "or git@host:, without a password"])
            if one["kind"] in intake["not_provided"]:
                raise BadMessage([f"$.not_provided: the input {one['kind']} is handed in as well"])
            if "content_hash" in one and not self._files.has(one["content_hash"]):
                raise Refused("unknown_id", f"The file of input {number + 1} was not uploaded.")

    def _needed(self) -> set[str]:
        """The uploads that a reading may still open. The others go: they are the originals, which may hold a password."""
        open_ones = [run["run_id"] for run in self._store.newest(RUN) if not is_over(run) and run["state"] != "ready"]
        return {one["content_hash"] for run_id in open_ones for one in self._store.last(INTAKE, run_id)["inputs"]
                if "content_hash" in one}

    def _forget(self, uploads: set[str]) -> None:
        for one in uploads:
            self._files.forget(one)

    def _open(self, run_id: str) -> dict:
        run = self.run(run_id)
        if is_over(run):
            raise Refused("wrong_state", OVER)
        return run

    def _moved(self, run: dict, state: str, **more) -> dict:
        kept = {key: run[key] for key in ("schema", "run_id", "robot_id", "plan_hash") if key in run}
        return kept | {"state": state, "changed_at": self._now()} | more

    def _save(self, *messages: dict, run_id: str = "") -> None:
        self._store.write(*messages, run_id=run_id)
        for message in messages:
            if message["schema"] in (RUN, ROBOT):
                self._changed(message["schema"], message["run_id"] if message["schema"] == RUN else message["robot_id"])


def _may_command(robot: dict, missing: list[str]) -> dict:
    robot = {key: value for key, value in robot.items() if key != "no_commands"}
    return robot | ({"no_commands": f"Not known: {', '.join(missing)}. Hive may only read this robot."} if missing else {})
