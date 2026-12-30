"""What a robot's brain does before it works: is each of its models still listed, and does it pass its three fixed steps?

The steps are the ones of the Test button (`hive_common.model_check`).
"""

import asyncio
import time
from dataclasses import dataclass

import httpx
from hive_common import model_services, pages
from hive_common.model_check import check_slot, failed_check
from hive_common.model_slots import Keys, SlotReader
from hive_common.models import ModelClient

JOBS = ("decide", "look", "veto", "done_judge")  # what one brain asks; a heartbeat has room for four checks
NAME_GONE = "The service no longer lists this name."  # the words of contracts/executive/examples/model_check--name-is-gone.json


@dataclass(frozen=True)
class StartCheck:
    checks: list[dict]  # hive.model_check/v1, for `model_checks` of the heartbeat
    hold: str  # why the robot has to hold and report "degraded"; empty when it may work


async def check_models(client: ModelClient, slots: SlotReader, keys: Keys, robot_id: str,
                       jobs: tuple[str, ...] = JOBS) -> StartCheck:
    """Checks the model of each job once. A key that is refused or a name that is gone costs no model call."""
    chosen = {job: slots.slot(job, robot_id) for job in jobs}
    found = {job: slot for job, slot in chosen.items() if slot}
    async with httpx.AsyncClient(trust_env=False) as http:
        addresses = {slot["endpoint"].removesuffix("/") for slot in found.values()}
        lists = dict(zip(addresses, await asyncio.gather(*(model_services.model_list(http, keys, a) for a in addresses)),
                         strict=True))

    async def check(slot: dict) -> dict:
        listed = lists[slot["endpoint"].removesuffix("/")]
        if listed.key_problem:
            return failed_check(slot, time.time(), listed.key_problem)
        if listed.names is not None and slot["model_id"] not in listed.names:
            return failed_check(slot, time.time(), NAME_GONE)
        return await check_slot(slot, client.with_slots)

    checks = [pages.check(done, "hive.model_check/v1") for done in await asyncio.gather(*map(check, found.values()))]
    problems = [slots.problem or f"No model is chosen for the job {job}." for job in jobs if job not in found]
    problems += [f"The model for {done['job']} failed its check: {done['words']}" for done in checks if not done["passed"]]
    return StartCheck(checks, problems[0] if problems else "")
