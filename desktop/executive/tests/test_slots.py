import asyncio
import base64
import json
import zlib

import httpx
import pytest

from hive_common import pages
from hive_common.model_slots import Keys, SlotReader
from hive_common.model_types import ModelAnswer
from hive_common.model_wire import chat_body
from hive_common.models import ModelClient
from hive_exec import slots
from hive_exec.clock import FakeClock
from hive_exec.errors import NotFound, Refused
from hive_exec.slots import SlotStore, judge, test_steps

ARC = "https://llm-api.arc.vt.edu/api/v1"
SECRET = "test-key-7f3a"
JOBS = pages.values("executive:model_job")
RIGHT = {
    "decide": [{"tool": "wait", "object": ""}, {"tool": "pick", "object": "box_17"}, {"tool": "ask", "object": ""}],
    "look": [{"place": "not_there"}, {"place": "right"}, {"place": "not_there"}],
    "veto": [{"yes_score": s, "no_below": 0.2, "yes_from": 0.7} for s in (0.9, 0.9, 0.1)],
    "done_judge": [{"verdict": "unsure"}, {"verdict": "contradicted"}, {"verdict": "unsure"}],
    "planner": [{"disposition": "reject", "robot": "", "words": "test"},
                {"disposition": "plan", "robot": "rover-01", "words": "The rover picks it up."},
                {"disposition": "clarify", "robot": "", "words": "Which box?"}],
    "cloud_perception": [{"found": False, "x": 0, "y": 0}, {"found": True, "x": 48, "y": 52.5}, {"found": False, "x": 0, "y": 0}],
    "code_reader": [{"found": False, "value": "", "quote": ""}, {"found": True, "value": "4", "quote": "WHEELS = 4"},
                    {"found": False, "value": "", "quote": ""}],
    "code_checker": [{"verdict": "not_in_code"}, {"verdict": "contradicted"}, {"verdict": "not_in_code"}],
    "prompt_writer": [{"text": "test", "missing": ""}, {"text": "You drive at most 0.6 m/s.", "missing": ""},
                      {"text": "", "missing": "weight"}],
}


def closed() -> bool:
    """No mission is open."""
    return False


def slot(job="planner", **over):
    page = {"schema": "hive.model_slot/v1", "job": job, "endpoint": ARC, "model_id": "example-model", "runs_on": "campus",
            "chosen_by": "Sam"}
    return page | ({"consent": {"by": "Sam", "at": 1798111000}} if job == "cloud_perception" else {}) | over


def answered(data):
    return ModelAnswer("answered", json.dumps(data), data)


class Service:
    """A chat service that knows the right answers of the fixed test. `wrong` holds the models that answer badly."""

    def __init__(self):
        self.wrong = set()
        self.down = False
        self.version = "example-model-1017"
        self.requests = []
        by_words = {json.dumps(chat_body("m", ask, None)["messages"], sort_keys=True): answer for job in JOBS if job != "veto"
                    for ask, answer in zip(test_steps(job), RIGHT[job], strict=True)}
        self.by_words = by_words

    def __call__(self, request):
        body = json.loads(request.content)
        self.requests.append(request)
        if self.down:
            return httpx.Response(503, text="closed for maintenance")
        if request.url.path.endswith("/systemone"):
            has_red = body["images"][0] != slots._png(None)
            return httpx.Response(200, json={"answers": {"check": {"type": "noul", "noul": 0.9 if has_red else 0.1}}})
        answer = {"tool": "drive"} if body["model"] in self.wrong else self.by_words[json.dumps(body["messages"], sort_keys=True)]
        piece = {"model": self.version, "choices": [{"delta": {"content": json.dumps(answer)}, "finish_reason": "stop"}]}
        return httpx.Response(200, text=f"data: {json.dumps(piece)}\n\ndata: [DONE]\n\n")


@pytest.fixture
def service():
    return Service()


@pytest.fixture
def told():
    return []


@pytest.fixture
def store(tmp_path, service, told):
    path = tmp_path / "model-slots.json"
    keys = Keys({ARC: SECRET})
    client = ModelClient("executive", SlotReader(path), keys,
                         http=httpx.AsyncClient(transport=httpx.MockTransport(service)))
    return SlotStore(path, keys, client.with_slots, FakeClock(), told.append)


def saved(tmp_path):
    path = tmp_path / "model-slots.json"
    return json.loads(path.read_text("utf-8")) if path.exists() else None


@pytest.mark.parametrize("job", JOBS)
def test_three_steps_for_each_job(job):
    asks = test_steps(job)
    assert len(asks) == 3 and asks == test_steps(job)
    assert all(ask.job == job and ask.temperature == 0 for ask in asks)
    assert judge(job, [answered(data) for data in RIGHT[job]]) == (True, "")


@pytest.mark.parametrize("job, step", [(job, step) for job in JOBS for step in range(3) if (job, step) != ("veto", 0)])
def test_one_wrong_step_fails(job, step):
    """The answers of the other steps are in the right form, but wrong here."""
    wrong = next(data for data in RIGHT[job] + [{"yes_score": 0.5, "yes_from": 0.7}, {"yes_score": 0.8, "yes_from": 0.7}]
                 if not slots._TESTS[job].steps[step].right(data))
    answers = [answered(data) for data in RIGHT[job]]
    answers[step] = answered(wrong)
    passed, words = judge(job, answers)
    assert not passed and words.startswith(f"Test step {step + 1} of 3")


def test_a_wrong_form_and_no_answer_fail():
    good = [answered(data) for data in RIGHT["decide"]]
    assert "asked form" in judge("decide", [answered({"tool": "wait"}), *good[1:]])[1]
    assert "asked form" in judge("decide", [answered({"tool": "wait", "object": "", "more": 1}), *good[1:]])[1]
    gone = ModelAnswer("refused", reason="HTTP 404: no such model")
    assert judge("decide", [good[0], gone, good[2]]) == (False, "Test step 2 of 3: HTTP 404: no such model")


def test_a_number_that_fits_into_no_float_is_a_wrong_answer():
    steps = [answered(data) for data in RIGHT["cloud_perception"]]
    steps[1] = answered({"found": True, "x": 10**400, "y": 50})
    assert judge("cloud_perception", steps)[1].startswith("Test step 2 of 3: a wrong answer")


def test_the_test_picture_is_a_png_with_the_square():
    data = base64.b64decode(slots._png(slots.RIGHT).partition(",")[2])
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    size = int.from_bytes(data[33:37], "big")
    rows = zlib.decompress(data[41:41 + size])
    assert len(rows) == slots.SIDE * (slots.SIDE * 3 + 1)

    def color(x, y):
        at = y * (slots.SIDE * 3 + 1) + 1 + x * 3
        return tuple(rows[at:at + 3])

    assert color(70, 48) == slots.RED and color(20, 48) == slots.GRAY


async def test_put_tests_then_saves(store, service, told, tmp_path):
    answer = await store.put(slot(key_present=False, last_check=None), closed)
    pages.check(answer)
    assert answer["key_present"] is True and answer["last_check"]["passed"] is True
    assert answer["last_check"]["version_seen"] == "example-model-1017"
    assert len(service.requests) == 3
    assert saved(tmp_path) == [slot()]
    assert store.answers() == [answer] == told
    assert store.planner_ok() is None
    assert SECRET not in json.dumps(answer) + (tmp_path / "model-slots.json").read_text("utf-8") + repr(vars(store))


@pytest.mark.parametrize("job", JOBS)
async def test_every_job_can_be_filled(store, job):
    assert pages.check(await store.put(slot(job), closed))["last_check"]["passed"]


async def test_a_failed_test_saves_nothing(store, service, tmp_path):
    before = await store.put(slot(), closed)
    service.wrong.add("bad-model")
    with pytest.raises(Refused) as refused:
        await store.put(slot(model_id="bad-model"), closed)
    assert refused.value.refusal == "check_failed" and "Test step 1 of 3" in refused.value.words
    assert saved(tmp_path) == [slot()] and store.answers() == [before] and store.planner_ok() is None


async def test_a_file_that_breaks_during_the_test_is_not_overwritten(store, tmp_path):
    file = tmp_path / "model-slots.json"

    def broken_after_the_first_look() -> bool:
        broken_after_the_first_look.asked += 1
        if broken_after_the_first_look.asked == 2:
            file.write_text("{", "utf-8")
        return False

    broken_after_the_first_look.asked = 0
    with pytest.raises(Refused) as refused:
        await store.put(slot(), broken_after_the_first_look)
    assert refused.value.refusal == "check_failed" and file.read_text("utf-8") == "{"


async def test_a_mission_that_starts_during_the_test_keeps_the_old_models(store, tmp_path):
    answers = iter([False, True])
    with pytest.raises(Refused) as refused:
        await store.put(slot(), lambda: next(answers))
    assert refused.value.refusal == "wrong_state"
    assert store.answers() == [] and next(answers, "asked twice") == "asked twice"


async def test_what_put_refuses_before_it_sends_anything(store, service, tmp_path):
    with pytest.raises(Refused) as refused:
        await store.put(slot(), lambda: True)
    assert refused.value.refusal == "wrong_state"
    with pytest.raises(Refused) as refused:
        await store.put(slot(endpoint="https://evil.example/api/v1"), closed)
    assert refused.value.refusal == "model_not_allowed"
    no_consent = slot("cloud_perception")
    del no_consent["consent"]
    for bad in (slot(runs_on="desktop"), no_consent, slot(api_key="x")):
        with pytest.raises(pages.BadMessage):
            await store.put(bad, closed)
    assert service.requests == [] and saved(tmp_path) is None


async def test_a_broken_file_is_not_overwritten(store, tmp_path):
    path = tmp_path / "model-slots.json"
    path.write_text("[{broken", "utf-8")
    assert "cannot be used" in store.planner_ok()
    with pytest.raises(Refused) as refused:
        await store.put(slot(), closed)
    assert refused.value.refusal == "check_failed" and "Repair or remove" in refused.value.words
    assert path.read_text("utf-8") == "[{broken"


async def test_a_disk_that_takes_no_file_is_a_refusal_and_keeps_the_choice(store, tmp_path, monkeypatch):
    await store.put(slot(), closed)
    told = store.answers()

    def full(_file: int) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(slots.os, "fsync", full)
    with pytest.raises(Refused, match="No space left") as refused:
        await store.put(slot(model_id="another-model"), closed)
    assert refused.value.refusal == "check_failed"
    with pytest.raises(Refused, match="No space left"):
        store.delete("planner", None, False)
    assert saved(tmp_path) == [slot()] and store.answers() == told
    assert [file.name for file in tmp_path.iterdir()] == ["model-slots.json"]


async def test_a_robot_has_its_own_slot(store, tmp_path):
    await store.put(slot("decide"), closed)
    await store.put(slot("decide", robot_id="drone-01", model_id="quick"), closed)
    await store.put(slot("decide", robot_id="drone-01", model_id="quicker"), closed)
    assert [(s.get("robot_id"), s["model_id"]) for s in saved(tmp_path)] == [(None, "example-model"), ("drone-01", "quicker")]
    store.delete("decide", "drone-01", False)
    assert saved(tmp_path) == [slot("decide")]


async def test_retest_and_delete(store, tmp_path):
    with pytest.raises(NotFound):
        await store.retest("planner", None)
    with pytest.raises(NotFound):
        store.delete("planner", None, False)
    await store.put(slot(), closed)
    with pytest.raises(NotFound):
        await store.retest("planner", "rover-01")
    with pytest.raises(Refused) as refused:
        store.delete("planner", None, True)
    assert refused.value.refusal == "wrong_state"
    store.delete("planner", None, False)
    assert saved(tmp_path) == [] and store.planner_ok() == "No model is chosen for the planner."


async def test_a_new_version_is_told(store, service, told, tmp_path):
    (tmp_path / "model-slots.json").write_text(json.dumps([slot("decide"), slot()]), "utf-8")
    assert store.planner_ok() is None  # not tested yet: a mission may start, and its start runs the test
    await store.check_planner()
    await store.retest("decide", None)
    service.version = "example-model-1214"
    told.clear()
    await store.check_planner()
    await store.retest("decide", None)
    assert len(told) == 2
    for answer in told:
        check = pages.check(answer)["last_check"]
        assert check["passed"] and check["version_seen"] == "example-model-1214"
        assert "now runs example-model-1214" in check["words"] and "example-model-1017" in check["words"]
    assert store.planner_ok() is None


async def test_a_new_version_is_told_after_a_check_without_an_answer(store, service):
    await store.put(slot(), closed)
    service.down = True
    answer = await store.retest("planner", None)
    assert answer["last_check"]["passed"] is False and "version_seen" not in answer["last_check"]
    service.down, service.version = False, "example-model-1214"
    check = pages.check(await store.retest("planner", None))["last_check"]
    assert check["passed"] and "now runs example-model-1214" in check["words"] and "example-model-1017" in check["words"]
    assert "words" not in (await store.retest("planner", None))["last_check"]  # told once


async def test_the_check_of_a_mission_start_tests_only_the_planner(store, service, told, tmp_path):
    (tmp_path / "model-slots.json").write_text(json.dumps([slot("decide"), slot()]), "utf-8")
    assert await store.check_planner() is None
    assert len(service.requests) == 3 and [answer["job"] for answer in told] == ["planner"]


async def test_a_failed_planner_check_closes_the_planner(store, service, tmp_path):
    await store.put(slot(), closed)
    service.wrong.add("example-model")
    why = await store.check_planner()
    assert why and store.planner_ok() == why
    assert store.answers()[0]["last_check"]["passed"] is False
    assert saved(tmp_path) == [slot()]  # Hive never changes a choice by itself
    service.wrong.clear()
    assert await store.check_planner() is None and store.planner_ok() is None


async def test_a_file_edited_by_hand_needs_a_test(store, tmp_path):
    await store.put(slot(), closed)
    (tmp_path / "model-slots.json").write_text(json.dumps([slot(model_id="another-model")]), "utf-8")
    assert store.planner_ok() is None
    assert "last_check" not in store.answers()[0]


async def test_a_missing_key_closes_the_planner(tmp_path):
    path = tmp_path / "model-slots.json"
    path.write_text(json.dumps([slot()]), "utf-8")
    store = SlotStore(path, Keys(), lambda reader: ModelClient("executive", reader, Keys()), FakeClock())
    assert store.planner_ok() == f"The desktop has no key for {ARC}."
    assert store.answers()[0]["key_present"] is False
    assert await store.check_planner() == f"The desktop has no key for {ARC}."  # nothing is sent without a key


async def test_a_refused_key_fails_the_jobs_of_its_address(store, service, told, tmp_path):
    asked = []

    def refuses(request):
        asked.append(str(request.url))
        return httpx.Response(403, json={"detail": "API access is restricted to the VT Campus VPN."})

    await store.put(slot(), closed)
    service.requests.clear()
    await store.check_keys(httpx.AsyncClient(transport=httpx.MockTransport(refuses)))
    assert asked == [f"{ARC}/models"] and service.requests == []
    assert store.answers()[0]["last_check"]["passed"] is False
    assert "VPN is off" in store.planner_ok()
    pages.check(store.answers()[0], "hive.model_slot/v1")


async def test_a_good_key_changes_nothing(store):
    await store.put(slot(), closed)
    await store.check_keys(httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={}))))
    assert store.planner_ok() is None


async def test_the_refusal_of_a_failed_check_names_the_way_out(store, service):
    await store.put(slot(), closed)
    service.wrong.add("example-model")
    why = await store.check_planner()
    assert store.planner_ok().startswith(why[:100]) and store.planner_ok().endswith("press Test on the Models page.")
    assert len(store.planner_ok()) <= 300


async def test_a_key_check_never_overwrites_a_newer_test(store, service, monkeypatch):
    await store.put(slot(), closed)
    asked, go = asyncio.Event(), asyncio.Event()

    async def key_problem(http, keys, endpoint):
        asked.set()
        await go.wait()
        return "The key was refused."

    monkeypatch.setattr(slots.model_services, "key_problem", key_problem)
    job = asyncio.create_task(store.check_keys())
    await asyncio.wait_for(asked.wait(), 5)
    await store.retest("planner", None)  # a person presses Test while the service is asked
    go.set()
    await job
    assert store.planner_ok() is None


async def test_the_check_of_one_key_does_not_wait_for_the_next(tmp_path, monkeypatch, service):
    path = tmp_path / "model-slots.json"
    path.write_text(json.dumps([slot()]), "utf-8")
    keys = Keys({ARC: SECRET, "https://h.example/v1": SECRET})
    store = SlotStore(path, keys, lambda reader: ModelClient("executive", reader, keys), FakeClock())
    asked, go = [], asyncio.Event()

    async def key_problem(http, keys, endpoint):
        asked.append(endpoint)
        if endpoint == ARC:
            return "The key was refused."
        await go.wait()

    monkeypatch.setattr(slots.model_services, "key_problem", key_problem)
    job = asyncio.create_task(store.check_keys())
    for _ in range(100):  # bounded: the second request starts after the first answer
        await asyncio.sleep(0)
    assert len(asked) == 2
    assert store.planner_ok().startswith("The key was refused.")
    go.set()
    await job
    assert asked == [ARC, "https://h.example/v1"]  # every address with a key, also one that no slot uses


async def test_a_dropped_question_joins_the_test_that_is_running(store, monkeypatch):
    await store.put(slot(), closed)
    runs, go, test = [], asyncio.Event(), store.test

    async def slow(choice):
        runs.append(choice)
        await go.wait()
        return await test(choice)

    monkeypatch.setattr(store, "test", slow)
    first = asyncio.create_task(store.check_planner())
    await asyncio.sleep(0.01)
    first.cancel()  # an operator message drops the planning job while the test runs
    second = asyncio.create_task(store.check_planner())
    await asyncio.sleep(0.01)
    go.set()
    assert await asyncio.wait_for(second, 5) is None
    assert len(runs) == 1
    assert await store.check_planner() is None and len(runs) == 2  # a later start or resume tests again
