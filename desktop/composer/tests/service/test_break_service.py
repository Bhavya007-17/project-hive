"""Inputs that look right and are not, on the runs of the service."""

import copy
import json

import pytest
from hive_composer.service.store import APPROVAL, BUNDLE, PACKAGE, REVIEW

from . import made
from .test_routes import APP, service  # noqa: F401
from .test_runs import bench, refused, reviewing  # noqa: F401


def with_skill(state):
    def change(order):
        skills = copy.deepcopy(made.example("package--rover-01", "package")["skills"])
        next(one for one in skills if one["state"] == "granted_pending_test")["state"] = state
        return made.built(order, skills=skills)
    return change


@pytest.mark.parametrize("state", ["tested", "paused", "taken_away"])
async def test_no_package_says_that_a_skill_was_tested_before_a_test_ran(bench, state):  # noqa: F811
    bench.gives = [with_skill(state)]
    bench.runs.add(made.intake())
    assert (await bench.settle())["state"] == "failed"
    assert not bench.store.lines(PACKAGE) and not bench.bundle()


async def test_no_package_says_that_it_is_calibrated_before_anything_was_measured(bench):  # noqa: F811
    bench.gives = [lambda order: made.built(order, calibrated=True)]
    bench.runs.add(made.intake())
    assert (await bench.settle())["state"] == "failed"


@pytest.mark.parametrize("value", [10**17, 10**400, 1e300])
async def test_a_number_that_cannot_be_stored_is_a_refusal_and_no_crash(service, value):  # noqa: F811
    bundle = await service.reviewing()
    margin = {"limit_id": "base.clearance", "value": value, "unit": "m", "says": "more room"}
    answer = await service.http.post("/api/composer/runs/c1/review", json=made.decision("change", bundle, margins=[margin]),
                                     headers=APP)
    assert answer.status_code in (200, 409, 422), answer.text
    assert answer.status_code == 200 or not service.store.lines(REVIEW)


async def test_the_screen_of_the_bundle_before_the_last_answer_approves_nothing(bench):  # noqa: F811
    await reviewing(bench)
    seen = bench.bundle()
    margin = {"limit_id": "base.speed", "value": 0.2, "unit": "m/s", "says": "narrow room"}
    bench.gives = [lambda order: made.built(order, questions=[])]
    bench.runs.review("c1", made.decision("change", seen, margins=[margin]))
    with refused("wrong_state"):
        bench.runs.review("c1", made.decision("approve", seen))
    await bench.settle()
    with refused("stale_hash"):
        bench.runs.review("c1", made.decision("approve", seen))
    mixed = made.decision("approve", bench.bundle()) | {"bundle_hash": seen["bundle_hash"]}
    with refused("stale_hash"):
        bench.runs.review("c1", mixed)
    assert not bench.store.lines(APPROVAL)


async def test_a_second_approval_and_a_change_after_it_are_refused(bench):  # noqa: F811
    await reviewing(bench)
    bundle = bench.bundle()
    bench.runs.review("c1", made.decision("approve", bundle))
    for verdict, more in (("approve", {}), ("reject", {"says": "no"})):
        with refused("wrong_state"):
            bench.runs.review("c1", made.decision(verdict, bundle, **more))
    assert len(bench.store.lines(APPROVAL)) == 1 and len(bench.store.lines(BUNDLE)) == 1


async def test_closing_while_the_files_are_being_written_shows_no_bundle_to_approve(bench):  # noqa: F811
    bench.runs.add(made.intake())
    bench.runs.command("c1", made.command("close"))
    assert (await bench.settle())["state"] == "closed"
    with refused("wrong_state"):
        bench.runs.review("c1", {"verdict": "approve"})
    assert bench.robot()["state"] == "new" and "run_id" not in bench.robot()


ODD = {"deep list": b"[" * 100_000, "deep object": b'{"a":' * 40_000, "deep but whole": b"[" * 3000 + b"]" * 3000,
       "half a sign": b'{"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "\\ud800"}', "nan": b'{"schema": NaN}',
       "nothing": b"", "no text": b"\xff\xfe\x00"}


@pytest.mark.parametrize("path", ["runs", "runs/c1/review", "runs/c1/commands", "runs/c1/approval",
                                  "runs/c1/tests/footprint"])
@pytest.mark.parametrize("body", ODD.values(), ids=ODD)
async def test_an_odd_body_is_refused_with_a_sentence(service, path, body):  # noqa: F811
    await service.reviewing()
    answer = await service.http.post(f"/api/composer/{path}", content=body, headers=APP | {"Content-Type": "application/json"})
    assert answer.status_code in (400, 409, 415, 422), answer.text
    assert answer.json()["detail"]


async def test_a_name_with_half_a_sign_is_not_stored(service):  # noqa: F811
    body = made.intake() | {"by": "HALF"}
    text = json.dumps(body).replace("HALF", "\\ud800").encode()
    answer = await service.http.post("/api/composer/runs", content=text, headers=APP | {"Content-Type": "application/json"})
    assert answer.status_code in (400, 422), answer.text
