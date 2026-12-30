"""The model of each job: the file, its tests and what the Models page shows. No key passes through here."""

import asyncio
import contextlib
import json
import logging
import os
from collections.abc import Callable
from pathlib import Path

import httpx

from hive_common import model_services, pages
from hive_common.model_check import check_slot, failed_check
from hive_common.model_slots import Keys, SlotReader, google_refusal
from hive_common.models import ModelClient

from .clock import Clock
from .errors import NotFound, Refused

log = logging.getLogger(__name__)

ONLY_IN_ANSWERS = ("key_present", "last_check")
WAY_OUT = "Then press Test on the Models page."  # a failed check stays until a test passes


class SlotStore:
    def __init__(self, path: Path, keys: Keys, client_for: Callable[[SlotReader], ModelClient], clock: Clock,
                 on_checked: Callable[[dict], None] = lambda slot: None) -> None:
        self._path = path
        self._keys = keys
        self._client_for = client_for
        self._clock = clock
        self._on_checked = on_checked
        self._reader = SlotReader(path)
        self._checks_path = path.with_name(f"{path.stem}-checks.json")
        self._tested = self._read_tested()  # the newest test of each choice, also on disk
        self._checks = {choice: row["check"] for choice, row in self._tested.items()}  # and what the free key checks found
        self._runs: dict[tuple, asyncio.Task] = {}  # the tests for a mission that are running now

    def answers(self) -> list[dict]:
        """hive.model_slot/v1 of every filled job, with the newest check and whether its key is here."""
        return [self._answer(slot) for slot in self._reader.all()]

    async def test(self, slot: dict) -> dict:
        """The three fixed steps on exactly this slot. Gives a hive.model_check/v1 and saves nothing."""
        return await check_slot(slot, self._client_for, self._clock.now, self._clock.mono)

    def _check_free(self, mission_runs: bool) -> None:
        """Refuses a change while a mission runs, or when saving would lose the other choices in the file."""
        if mission_runs:
            raise Refused("wrong_state", "A mission runs. Change models after it has ended or while it is suspended.")
        self._reader.all()
        if self._reader.problem:
            raise Refused("check_failed", f"{self._reader.problem[:250]} Repair or remove the file first.")

    async def put(self, slot: dict, mission_runs: Callable[[], bool]) -> dict:
        """Tests the choice and saves it only when it passed. The job keeps the model it had otherwise.

        The test can take minutes, so `mission_runs` is asked again after it.
        """
        self._check_free(mission_runs())
        slot = {name: value for name, value in slot.items() if name not in ONLY_IN_ANSWERS}
        pages.check(slot, "hive.model_slot/v1")
        if why_not := google_refusal(slot):
            raise Refused("model_not_allowed", why_not)
        if not self._keys.has(slot["endpoint"]):
            raise Refused("model_not_allowed", f"The desktop has no key for {slot['endpoint']}, so nothing is sent there.")
        check = await self.test(slot)
        if not check["passed"]:
            raise Refused("check_failed", check["words"])
        self._check_free(mission_runs())
        kept = [s for s in self._reader.all() if _owner(s) != _owner(slot)]
        self._save([*kept, slot])
        return self._checked(slot, check)

    async def retest(self, job: str, robot_id: str | None) -> dict:
        slot = self._own(job, robot_id)
        return self._checked(slot, await self.test(slot))

    def delete(self, job: str, robot_id: str | None, mission_runs: bool) -> None:
        if mission_runs:
            raise Refused("wrong_state", "A mission runs. Change models after it has ended or while it is suspended.")
        slot = self._own(job, robot_id)
        self._save([s for s in self._reader.all() if _owner(s) != _owner(slot)])

    async def check_keys(self, http: httpx.AsyncClient | None = None) -> None:
        """The free check of each key at the start. A refused key fails every job of its address, without a model call.

        Each answer counts as soon as it is there, and never over a check that was made while the service was asked. It
        is not kept on disk, because every start asks again.
        """
        async with http or httpx.AsyncClient(trust_env=False) as client:
            for address in self._keys.addresses():
                before = dict(self._checks)
                words = await model_services.key_problem(client, self._keys, address)
                if not words:
                    continue
                log.error(words)
                for slot in self._reader.all():
                    choice = _choice(slot)
                    if slot["endpoint"].removesuffix("/") == address and self._checks.get(choice) is before.get(choice):
                        self._show(slot, failed_check(slot, self._clock.now(), words))

    async def check_planner(self) -> str | None:
        """The 3 test steps of the planner's model, when a mission starts or goes on. None when it passed."""
        await self._run_tests([self._reader.slot("planner")])
        return self.planner_ok()

    async def check_robots(self, robot_ids: list[str]) -> str | None:
        """The same for the models that drive these robots, all at once. A model that drives several is tested once."""
        await self._run_tests([self._reader.slot("decide", robot_id) for robot_id in robot_ids])
        return next(filter(None, map(self.robot_ok, robot_ids)), None)

    async def _run_tests(self, slots: list[dict | None]) -> None:
        chosen = {_choice(slot): slot for slot in slots if slot and self._keys.has(slot["endpoint"])}
        for choice, slot in chosen.items():
            if choice not in self._runs or self._runs[choice].done():
                self._runs[choice] = asyncio.create_task(self._test_and_keep(slot))
        # A dropped question leaves the tests running; the next one waits for the same.
        await asyncio.gather(*(asyncio.shield(self._runs[choice]) for choice in chosen))

    async def _test_and_keep(self, slot: dict) -> None:
        self._checked(slot, await self.test(slot))

    def planner_ok(self) -> str | None:
        """None, or one sentence why no mission can start. A failed check stays until a test passes."""
        slot = self._reader.slot("planner")
        if slot is None:
            return self._reader.problem or "No model is chosen for the planner."
        if not self._keys.has(slot["endpoint"]):
            return f"The desktop has no key for {slot['endpoint']}."
        check = self._checks.get(_choice(slot))
        if check is None or check["passed"]:  # untested: the test runs when a mission starts
            return None
        return _and_way_out(check["words"])

    def robot_ok(self, robot_id: str) -> str | None:
        """None, or one sentence why the model that drives this robot cannot be used."""
        slot = self._reader.slot("decide", robot_id)
        if slot is None:
            return self._reader.problem or f"No model is chosen that drives {robot_id}."
        if not self._keys.has(slot["endpoint"]):
            return f"The desktop has no key for {slot['endpoint']}, where the model of {robot_id} runs."
        check = self._checks.get(_choice(slot))
        if check is None or check["passed"]:
            return None
        return _and_way_out(f"The model of {robot_id} failed its test: {check['words']}")

    def _own(self, job: str, robot_id: str | None) -> dict:
        for slot in self._reader.all():
            if _owner(slot) == (job, robot_id):
                return slot
        raise NotFound(f"No model is chosen for the job {job}{f' of {robot_id}' if robot_id else ''}.")

    def _answer(self, slot: dict) -> dict:
        check = self._checks.get(_choice(slot))
        return slot | {"key_present": self._keys.has(slot["endpoint"])} | ({"last_check": check} if check else {})

    def _checked(self, slot: dict, check: dict) -> dict:
        """Keeps the result of a test, on disk too, so that a failed model is still failed after a restart."""
        choice = _choice(slot)
        before = self._tested.get(choice, {}).get("version")
        ran = check.get("version_seen") if check["passed"] else None
        if before and ran and ran != before:
            check = check | {"words": f"The service now runs {ran} under this name; before it was {before}."}
        self._tested[choice] = {"choice": list(choice), "check": check, "version": ran or before}
        try:
            _write(self._checks_path, list(self._tested.values()))
        except OSError as error:
            log.error("The result of this test is lost at a restart, because %s cannot be written: %s", self._checks_path.name,
                      error.strerror or error)
        return self._show(slot, check)

    def _show(self, slot: dict, check: dict) -> dict:
        self._checks[_choice(slot)] = check
        answer = self._answer(slot)
        self._on_checked(answer)
        return answer

    def _read_tested(self) -> dict[tuple, dict]:
        """Choice to {"choice", "check": its newest test, "version": what the service ran at its last passed test}."""
        if not self._checks_path.exists():
            return {}
        try:
            rows = pages.read(self._checks_path.read_text("utf-8"))
            for row in rows:
                pages.check(row["check"], "hive.model_check/v1")
            return {tuple(row["choice"]): {name: row[name] for name in ("choice", "check", "version")} for row in rows}
        except (OSError, ValueError, KeyError, TypeError) as error:
            log.error("%s cannot be used, so every model counts as never tested: %s", self._checks_path.name, error)
            return {}

    def _save(self, slots: list[dict]) -> None:
        try:
            _write(self._path, slots)
        except OSError as error:
            raise Refused("check_failed", f"The slots file cannot be written: {error.strerror or error}. Nothing was changed.") from error


def _write(path: Path, rows: list[dict]) -> None:
    """Written beside the file and renamed, so that no reader ever sees half a file."""
    beside = path.with_name(path.name + ".new")
    try:
        with beside.open("w", encoding="utf-8", newline="\n") as file:
            json.dump(rows, file, ensure_ascii=False, indent=1)
            file.flush()
            os.fsync(file.fileno())
        beside.replace(path)
    except OSError:
        with contextlib.suppress(OSError):
            beside.unlink()
        raise


def _and_way_out(words: str) -> str:
    return f"{words[: 299 - len(WAY_OUT)]} {WAY_OUT}"


def _owner(slot: dict) -> tuple[str, str | None]:
    return slot["job"], slot.get("robot_id")


def _choice(slot: dict) -> tuple:
    """A check counts only for exactly this choice; an edited file asks for another test."""
    return (*_owner(slot), slot["endpoint"], slot["model_id"], slot.get("thinking"))
