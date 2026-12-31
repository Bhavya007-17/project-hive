"""The Test button with the model picked for each job (desktop/models/candidates.json), on the real services and a temporary slots file.

`HIVE_RUN_MARKED=1 pytest -rs -s desktop/executive/tests/test_slots_live.py`, with the key files `arc` and `hokieai` in
$CREDENTIALS_DIRECTORY (systemd LoadCredential). The HokieAI address comes from ~/.config/hive/hokieai.json. A job
without its key or address says "not run". The done judge costs HokieAI money: 3 calls.

The test without a mark runs the same steps against the pretend campus service, which proves only that this file works.
"""

import json
import os
from pathlib import Path

import pytest
from hive_common import model_services, pages
from hive_common.model_slots import Keys
from hive_common.models import ModelClient
from hive_models.pretend_campus import PretendCampus
from hive_models.right_answers import passing

from hive_exec.clock import RealClock
from hive_exec.slots import SlotStore

TABLE = json.loads((Path(__file__).parents[2] / "models" / "candidates.json").read_text("utf-8"))
PICKED = {row["job"]: row["model"] for row in TABLE if row["picked"]}
HOKIEAI_MODELS = {"done_judge": PICKED.pop("done_judge")}
CAMPUS_MODELS = PICKED
JOBS = [*CAMPUS_MODELS, *HOKIEAI_MODELS]


async def press_test(job: str, model: str, endpoint: str, runs_on: str, keys: Keys, folder: Path) -> dict:
    """What the Test button does: the slot goes into a slots file, and the three fixed steps run on it."""
    slot = {"schema": "hive.model_slot/v1", "job": job, "endpoint": endpoint, "model_id": model, "runs_on": runs_on,
            "chosen_by": "Sam"}
    path = folder / "model-slots.json"
    path.write_text(json.dumps([pages.check(slot, "hive.model_slot/v1")]), "utf-8")
    store = SlotStore(path, keys, lambda reader: ModelClient("executive", reader, keys), RealClock())
    check = (await store.retest(job, None))["last_check"]
    print(f"{job}: {model}: passed={check['passed']} took_s={check.get('took_s')} {check.get('words', '')}")
    return check


@pytest.mark.parametrize("job", CAMPUS_MODELS)
async def test_the_button_against_the_pretend_campus(job, tmp_path):
    with PretendCampus(answer=passing, models=(*CAMPUS_MODELS.values(),)) as campus:
        check = await press_test(job, CAMPUS_MODELS[job], campus.endpoint, "campus", campus.keys(), tmp_path)
    assert check["passed"], check.get("words")


@pytest.mark.network
@pytest.mark.key
@pytest.mark.parametrize("job", JOBS)
async def test_the_picked_model_of_each_job_passes_the_test(job, tmp_path):
    folder = os.environ.get("CREDENTIALS_DIRECTORY")
    endpoints = {"arc": model_services.CAMPUS_URL, "hokieai": model_services.hokieai_url(Path.home())}
    keys = Keys.load(Path(folder) if folder else None, endpoints)
    name, runs_on = ("hokieai", "cloud") if job in HOKIEAI_MODELS else ("arc", "campus")
    if not endpoints[name]:
        pytest.skip("not run: ~/.config/hive/hokieai.json holds no HokieAI address")
    if not keys.has(endpoints[name]):
        pytest.skip(f"not run: there is no key file {name} in $CREDENTIALS_DIRECTORY")
    model = (CAMPUS_MODELS | HOKIEAI_MODELS)[job]
    check = await press_test(job, model, endpoints[name], runs_on, keys, tmp_path)
    assert check["passed"], check.get("words")
