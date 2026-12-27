"""Four programs share one campus key: three robots and the planner ask at once, and nobody may get error 429.

The live version asks the real campus service: `HIVE_RUN_MARKED=1 pytest desktop/executive/tests/test_campus_share.py`,
with the key file `arc` in $CREDENTIALS_DIRECTORY (systemd LoadCredential). It says "not run" without it.
"""

import asyncio
import json
import os
from pathlib import Path

import httpx
import pytest
from hive_common import model_services
from hive_common.model_slots import Keys, SlotReader
from hive_common.model_types import ModelAsk
from hive_common.models import ModelClient
from hive_models.pretend_campus import PretendCampus, Reply

from hive_exec import slots as slot_tests

FLASH, THINKING = "DeepSeek-V4.1-Flash", "DeepSeek-V4.1-Flash-thinking-max"
ROBOTS = ("rover-01", "mule-01", "drone-01")
QUESTION = [{"role": "user", "content": "Answer with the word OK."}]
PICTURE = [{"role": "user", "content": [{"type": "text", "text": "Is there a red square in the picture?"},
                                        {"type": "image_url", "image_url": {"url": slot_tests._png(None)}}]}]


def slots_file(folder: Path, endpoint: str) -> Path:
    def slot(job: str, model: str, **over: str) -> dict:
        return {"schema": "hive.model_slot/v1", "job": job, "endpoint": endpoint, "model_id": model, "runs_on": "campus",
                "chosen_by": "Sam"} | over

    path = folder / "model-slots.json"
    path.write_text(json.dumps([slot("decide", THINKING), slot("decide", FLASH, robot_id="drone-01"), slot("look", FLASH),
                                slot("veto", "decision.vllm-sr/d3-mini"), slot("planner", FLASH)]), "utf-8")
    return path


async def all_ask_at_once(path: Path, keys: Keys, statuses: list[int]) -> list[str]:
    """Each program has its own client, as on the desktop, and asks more than its share at once."""
    async def seen(response: httpx.Response) -> None:
        statuses.append(response.status_code)

    async with httpx.AsyncClient(timeout=None, trust_env=False, event_hooks={"response": [seen]}) as http:
        def program(name: str) -> ModelClient:
            return ModelClient(name, SlotReader(path), keys, http=http)

        asks = []
        for robot in ROBOTS:
            client = program(robot)
            asks += [client.ask(ModelAsk(job=job, messages=PICTURE if job == "veto" else QUESTION, robot_id=robot))
                     for job in ("decide", "decide", "look", "look", "veto")]
        planner = program("executive")
        asks += [planner.ask(ModelAsk(job="planner", messages=QUESTION)) for _ in range(4)]
        return [answer.result for answer in await asyncio.gather(*asks)]


async def test_three_robots_and_the_planner_ask_at_once_and_nobody_gets_a_429(tmp_path):
    with PretendCampus(answer=lambda body: Reply("OK", delay_s=0.3)) as campus:
        statuses: list[int] = []
        results = await all_ask_at_once(slots_file(tmp_path, campus.endpoint), campus.keys(), statuses)
    assert results == ["answered"] * 19
    assert campus.too_many == 0 and 429 not in statuses
    assert campus.most["total"] > 8  # they did ask at the same time


@pytest.mark.network
@pytest.mark.key
async def test_the_campus_service_gives_nobody_a_429(tmp_path):
    folder = os.environ.get("CREDENTIALS_DIRECTORY")
    keys = Keys.load(Path(folder) if folder else None, {"arc": model_services.CAMPUS_URL})
    if not keys.has(model_services.CAMPUS_URL):
        pytest.skip("not run: there is no key file arc in $CREDENTIALS_DIRECTORY")
    statuses: list[int] = []
    results = await all_ask_at_once(slots_file(tmp_path, model_services.CAMPUS_URL), keys, statuses)
    print(f"campus answers: {statuses}\nresults: {results}")
    assert 429 not in statuses
    assert results == ["answered"] * 19
