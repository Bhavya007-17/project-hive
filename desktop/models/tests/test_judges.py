"""The judges can take a proof away and never give one."""

import asyncio
import json

import pytest
from hive_common import pages
from hive_common.models import ModelClient

from hive_models import judges
from hive_models.judges import CHECKS, Ruling, Veto, after_ruling, done_question, judge_done, veto_question
from hive_models.pictures import Picture
from hive_models.pretend_campus import GLM, VETO_MODEL, PretendCampus, Reply
from hive_models.scenes import mule_view
from hive_models.slots import FixedSlots, slot

PROVED = json.loads((pages.FOLDER / "executive/examples/proof--box-held.json").read_text("utf-8"))
UNPROVEN = json.loads((pages.FOLDER / "executive/examples/proof--deck-not-seen.json").read_text("utf-8"))
VIEWS = [Picture(mule_view("held", seed).url(), "wrist camera, GRAY", f"o{seed}") for seed in range(4)]


def ask(work, answer, **client):
    """Runs `work(client)` against a pretend service that has both judges."""
    async def run(campus):
        slots = FixedSlots(slot("veto", VETO_MODEL, campus.endpoint), slot("done_judge", GLM, campus.endpoint))
        asker = ModelClient("rover-01", slots, campus.keys(), **client)
        try:
            return await work(asker)
        finally:
            await asker.aclose()

    with PretendCampus(answer) as campus:
        return asyncio.run(run(campus)), campus


def looks(*scores, check="grasp"):
    """The rulings of one claim, look by look, when the model gives these numbers for yes."""
    left = iter(scores)

    async def work(client):
        veto = Veto(client, check, "The box is on the deck." if check == "done" else "", "rover-01")
        return [await veto.look((VIEWS[number],)) for number in range(len(scores))]

    return ask(work, lambda body: Reply(score=next(left)))[0]


@pytest.mark.parametrize(("scores", "outcomes", "objects"), [
    ([0.7], ["no_objection"], False),
    ([0.19, 0.19], ["look_again", "unproven"], True),
    ([0.0, 0.9], ["look_again", "no_objection"], False),
    ([0.2, 0.69], ["look_again", "unproven"], False),
    ([0.5, 0.1], ["look_again", "unproven"], False),
])
def test_the_first_no_asks_for_a_fresh_look_and_the_second_blocks(scores, outcomes, objects):
    rulings = looks(*scores)
    assert [ruling.outcome for ruling in rulings] == outcomes
    assert bool(rulings[-1].objection) is objects
    if objects:
        assert rulings[-1].objection["model"] == VETO_MODEL and rulings[-1].objection["observation_ids"] == ["o1"]


def test_a_claim_with_a_ruling_takes_no_more_looks():
    with pytest.raises(ValueError, match="already has its ruling"):
        looks(0.9, 0.9)


def test_the_same_picture_is_no_fresh_look():
    async def work(client):
        veto = Veto(client, "grasp")
        await veto.look((VIEWS[0],))
        await veto.look((VIEWS[0],))

    with pytest.raises(ValueError, match="fresh pictures"):
        ask(work, lambda body: Reply(score=0.1))


def test_no_answer_is_unproven_and_not_a_yes():
    async def work(client):
        return await Veto(client, "grasp").look((VIEWS[0],))

    ruling, campus = ask(work, lambda body: Reply(score=0.9, delay_s=5), quiet_s=0.3)
    assert ruling.outcome == "unproven" and ruling.objection is None and "no answer" in ruling.words
    assert after_ruling(PROVED, ruling)["verdict"] == "unproven"


def test_what_d3_mini_is_sent():
    async def work(client):
        return await Veto(client, "done", "The box is on the deck.").look(tuple(VIEWS[:2]))

    _, campus = ask(work, lambda body: Reply(score=0.9))
    [(path, body)] = campus.calls
    assert path.endswith("/systemone") and len(body["images"]) == 2
    assert body["questions"]["check"]["instructions"] == CHECKS["done"].question
    assert body["state"].startswith("GOAL: The box is on the deck.") and "PICTURE 2: wrist camera, GRAY" in body["state"]


def test_only_done_has_a_goal():
    for check, goal in (("done", ""), ("grasp", "The box is held.")):
        with pytest.raises(ValueError, match="goal"):
            veto_question(check, (VIEWS[0],), goal)


@pytest.mark.parametrize("outcome", ["no_objection", "look_again", "unproven"])
@pytest.mark.parametrize("proof", [PROVED, UNPROVEN, PROVED | {"verdict": "failed"}])
def test_no_ruling_ever_makes_a_proof(proof, outcome):
    objection = {"model": "m", "words": "The jaws are empty.", "observation_ids": ["o1"]} if outcome == "unproven" else None
    after = pages.check(after_ruling(proof, Ruling(outcome, objection=objection)), "hive.proof/v1")
    if proof["verdict"] == "proved":
        assert after["verdict"] == ("proved" if outcome == "no_objection" else "unproven")
        assert after.get("objection") == objection
    else:
        assert after == proof


GOAL = "The rover holds box_17."
PASSED = Ruling("no_objection")


def done(reply, proof=PROVED, veto=PASSED, in_the_air=False):
    return ask(lambda client: judge_done(client, GOAL, proof, veto, (VIEWS[0],), (VIEWS[1],), in_the_air=in_the_air),
               lambda body: reply)


@pytest.mark.parametrize(("verdict", "outcome"), [
    ("no_objection", "no_objection"), ("contradicted", "unproven"), ("unsure", "unproven"), ("yes", "unproven")])
def test_the_answers_of_the_judge_at_done(verdict, outcome):
    ruling, _ = done(Reply(json.dumps({"verdict": verdict, "words": "The jaws are empty."})))
    assert ruling.outcome == outcome
    assert bool(ruling.objection) is (verdict == "contradicted")
    pages.check(after_ruling(PROVED, ruling), "hive.proof/v1")


def test_the_judge_at_done_sees_the_goal_the_facts_and_both_pictures():
    _, campus = done(Reply(json.dumps({"verdict": "unsure", "words": "Too dark."})))
    [(_, body)] = campus.calls
    parts = body["messages"][-1]["content"]
    assert parts[0]["text"].startswith(f"GOAL: {GOAL}")
    assert "- held_by(box_17, rover-01/gripper): proved, measured 0.098 m, limit 0.1 m." in parts[0]["text"]
    assert [part["text"].split(".")[0] for part in parts if part["type"] == "text"][1:] == ["PICTURE 1: BEFORE", "PICTURE 2: AFTER"]


@pytest.mark.parametrize(("early", "words"), [
    ({"proof": UNPROVEN}, "sensors have not proved"),
    ({"veto": Ruling("look_again")}, "first judge"),
    ({"in_the_air": True}, "land first"),
])
def test_the_judge_at_done_is_never_asked_too_early(early, words):
    with pytest.raises(ValueError, match=words):
        done(Reply("{}"), **early)


def test_a_judge_that_does_not_answer_leaves_done_unproven():
    ruling, _ = done(Reply(status=500, error="down"))
    assert ruling.outcome == "unproven" and "no answer" in ruling.words


def test_facts_say_not_for_a_turned_check():
    assert "- not held_by(box_17, rover-01/gripper): proved." in judges.facts_of(UNPROVEN)
    assert "- on(box_17, mule-01/deck): unproven. [no sensor named]" in judges.facts_of(UNPROVEN)


def test_done_needs_a_picture_from_before():
    with pytest.raises(ValueError, match="before"):
        done_question(GOAL, PROVED, (), (VIEWS[0],))
