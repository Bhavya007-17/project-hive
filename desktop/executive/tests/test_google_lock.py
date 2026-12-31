"""Lab pictures go to Google only with consent: its address is allowed only for cloud perception (`consent` in contracts/executive/model_slot.schema.json)."""

import json

import httpx
import pytest
from hive_common.model_slots import Keys, SlotReader
from hive_common.model_types import ModelAsk
from hive_common.models import ModelClient

from hive_exec.clock import FakeClock
from hive_exec.errors import Refused
from hive_exec.slots import SlotStore

GOOGLE = "https://generativelanguage.googleapis.com/v1beta/openai"
CONSENT = {"by": "Sam", "at": 1798111000}
ADDRESSES = [GOOGLE, "https://GenerativeLanguage.GoogleAPIs.COM./v1", "https://googleapis.com/v1",
             "https://x@aiplatform.googleapis.com:443/v1"]


def slot(job: str, endpoint: str, **over) -> dict:
    return {"schema": "hive.model_slot/v1", "job": job, "endpoint": endpoint, "model_id": "gemini-example",
            "runs_on": "cloud", "chosen_by": "Sam"} | over


class Google:
    def __init__(self) -> None:
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return httpx.Response(500, text="a pretend Google service")


def store(tmp_path, google: Google, endpoint: str) -> tuple[SlotStore, ModelClient]:
    keys = Keys({endpoint: "test-key-7f3a"})
    http = httpx.AsyncClient(transport=httpx.MockTransport(google))

    def client(reader):
        return ModelClient("executive", reader, keys, http=http)

    path = tmp_path / "model-slots.json"
    return SlotStore(path, keys, client, FakeClock()), client(SlotReader(path))


@pytest.mark.parametrize("endpoint", ADDRESSES)
async def test_googles_address_is_not_saved_for_another_job(tmp_path, endpoint):
    google = Google()
    saved, _ = store(tmp_path, google, endpoint)
    with pytest.raises(Refused) as refused:
        await saved.put(slot("look", endpoint), lambda: False)
    assert refused.value.refusal == "model_not_allowed" and "consent" in refused.value.words
    assert google.requests == [] and saved.answers() == []


@pytest.mark.parametrize("endpoint", ADDRESSES)
async def test_googles_address_in_the_stored_file_is_refused_before_anything_is_sent(tmp_path, endpoint):
    google = Google()
    saved, client = store(tmp_path, google, endpoint)
    (tmp_path / "model-slots.json").write_text(json.dumps([slot("look", endpoint)]), "utf-8")
    answer = await client.ask(ModelAsk(job="look", messages=[{"role": "user", "content": "What is there?"}]))
    assert answer.result == "refused" and google.requests == [] and saved.answers() == []
    assert "consent" in saved.planner_ok()


async def test_cloud_perception_with_consent_reaches_google(tmp_path):
    google = Google()
    saved, _ = store(tmp_path, google, GOOGLE)
    with pytest.raises(Refused):  # the pretend service fails the test steps, but it was asked
        await saved.put(slot("cloud_perception", GOOGLE, consent=CONSENT), lambda: False)
    assert google.requests


async def test_cloud_perception_without_consent_sends_nothing(tmp_path):
    google = Google()
    saved, _ = store(tmp_path, google, GOOGLE)
    with pytest.raises(ValueError, match="consent"):
        await saved.put(slot("cloud_perception", GOOGLE), lambda: False)
    assert google.requests == []


@pytest.mark.parametrize("endpoint", ["https://notgoogleapis.com/v1", "https://googleapis.com.example.org/v1"])
async def test_another_host_is_not_googles(tmp_path, endpoint):
    google = Google()
    saved, _ = store(tmp_path, google, endpoint)
    with pytest.raises(Refused) as refused:
        await saved.put(slot("look", endpoint), lambda: False)
    assert refused.value.refusal == "check_failed" and google.requests
