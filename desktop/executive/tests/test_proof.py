"""The proofs of whole tasks: the recorded good mission, the anchors, and the rule of one picture for the delivery."""

import copy
import json

import pytest
from hive_common import pages

from hive_exec import proof
from hive_exec.testing import build
from hive_exec.types import AttemptRec, GrantRec, MissionView, RobotNow, TaskRec

START = 1798113600.0  # script time 0
LINES = [json.loads(line) for line in (pages.FOLDER / "mission" / "mission.jsonl").read_text("utf-8").splitlines() if line.strip()]
CASES = {case["id"]: case for case in json.loads((pages.FOLDER / "mission" / "cases.json").read_text("utf-8"))}


def is_proof(line: dict) -> bool:
    return line.get("schema") == "hive.log_event/v1" and line["body"].get("event") == "proof"


def story(case_id: str) -> list[dict]:
    """The good mission up to the turn, then what happens in the case."""
    case = CASES[case_id]
    return [line for line in LINES if line["n"] <= case["after"]] + case["lines"]


PROOFS = {line["n"]: line["body"]["message"] for line in LINES if is_proof(line)}
CASE_PROOFS = [(name, index) for name in CASES for index, line in enumerate(story(name)) if is_proof(line) and "n" not in line]


def newest(observations: list[dict]) -> dict:
    return max(observations, key=lambda o: o["captured_at"])


def as_belief(seen: dict) -> dict:
    """A fact of the store that rests on one observation."""
    relation = seen["kind"] == "relation"
    return {"subject": seen["subject"], "property": "" if relation else seen["property"], "relation": seen.get("relation", ""),
            "value": seen["other"] if relation else seen["value"], "state": "observed", "confidence": 0.95,
            "captured_at": seen["captured_at"], "seen_by": [seen["observer"]], "observation_ids": [seen["observation_id"]]}


class Replay:
    """A recorded story up to one line: what the Executive has heard by then, and the recorded answers around it."""

    def __init__(self, lines: list[dict], until: int) -> None:
        self.lines, self.line = lines, lines[until]
        self.ctx = build.make_ctx(MissionView(mission_id="m12", state="executing", started_at=START))
        self.used: set[int] = set()
        for robot_id in ("rover-01", "mule-01", "drone-01"):
            self.ctx.fleet.robots[robot_id] = RobotNow(robot_id, package=build.package(robot_id), still_mono=18000.0)
        for line in lines[:until]:
            self.hear(line)
        self.ctx.clock.set(self.line["t"])
        for robot in self.ctx.fleet.robots.values():  # a gateway repeats its state all the time
            robot.gateway = copy.deepcopy(robot.gateway) | {"sent_at": self.ctx.clock.now()}
        self.ctx.world.answers = {"query": self.query, "match": self.match}

    def hear(self, line: dict) -> None:
        state, body = self.ctx.state, line.get("body")
        match line.get("schema"):
            case "hive.goal/v1":
                name, version, task_id, _ = body["attempt_id"].split(".")
                state.attempts[body["attempt_id"]] = AttemptRec(body["attempt_id"], task_id, body["robot_id"], int(version[1:]),
                                                                body["kind"], body, START + line["t"])
            case "hive.status/v1":
                attempt = state.attempts[body["attempt_id"]]
                attempt.state, attempt.state_at = body["state"], body["at"]
            case "hive.proof/v1":
                state.attempts[body["attempt_id"]].agent_proof = body
            case "hive.grant/v1":
                state.grants[body["grant_id"]] = GrantRec(body["grant_id"], body["resource"], body["robot_id"], body["holder"],
                                                          START + line["t"])
            case "hive.observation/v1":
                self.ctx.mem.observations[body["observation_id"]] = body
            case "hive.gateway_state/v1":
                self.ctx.fleet.robots[body["robot_id"]].gateway = body
            case "hive.heartbeat/v1":
                self.ctx.fleet.robots[body["robot_id"]].heartbeat = body
            case "hive.operator_act/v1":
                self.asked_person.done_at = START + line["t"]
            case "hive.log_event/v1" if body["event"] == "person_step":
                self.asked_person = state.tasks[body["task_id"]] = TaskRec({"task_id": body["task_id"]})
            case "hive.log_event/v1" if body["event"] == "resume_requested":
                state.resumed_at = START + line["t"]
            case "hive.log_event/v1" if body["event"] == "arena_checked":
                state.arena = body["message"]
            case "hive.log_event/v1" if body["event"] == "proof":
                for check in body["message"]["checks"]:
                    if check["check"]["pred"] == "bound" and check["verdict"] == "proved":
                        state.target = check["check"]["args"][1]
            case "hive_interfaces/srv/Match" if body["request"]["action"] == "read":
                self.ctx.mem.last_match = body["answer"]["match"]

    def recorded(self, service: str, request: dict) -> dict | None:
        """The answer of the script to the same question, asked at most 5 s before or after."""
        for index, line in enumerate(self.lines):
            if line.get("schema") == f"hive_interfaces/srv/{service}" and line["body"]["request"] == request \
                    and abs(line["t"] - self.line["t"]) <= 5 and index not in self.used:
                self.used.add(index)
                return copy.deepcopy(line["body"]["answer"])
        return None

    def query(self, request: dict) -> dict:
        """The script leaves some questions out. Then the newest observations that it published answer."""
        if given := self.recorded("Query", request):
            return given
        name, heard = request["name"], self.ctx.mem.observations.values()
        match request["question"]:
            case "get_robot_pose":
                seen = [o for o in heard if o["kind"] == "pose" and o["subject"] == name == o["observer"]]
                return {"robots": [newest(seen) | {"robot_id": name, "state": "good"}]}
            case "get_relations":
                seen = [o for o in heard if o["kind"] == "relation" and o["subject"] == name and o["relation"] == request["relation"]
                        and o["other"] == request["other"]]
                return {"objects": [{"name": name, "beliefs": [as_belief(newest(seen))] if seen else []}]}
            case "find_object":
                boxes = {o["subject"] for o in heard if o["kind"] == "detection" and o.get("value") == "box" and "subject" in o}
                found = [newest([o for o in heard if o["kind"] == "detection" and o.get("subject") == box]) for box in sorted(boxes)]
                return {"objects": [{"name": o["subject"], "pose": o["pose"], "lidar_points": o["evidence"].get("lidar_points", 0),
                                     "beliefs": [as_belief(o)]} for o in found]}
        raise AssertionError(f"The script answers no such question: {request}")

    def match(self, request: dict) -> dict:
        given = self.recorded("Match", request)
        assert given, f"The script has no such match call: {request}"
        return given


def asked(expected: dict) -> list[dict]:
    """The checks of the plan behind a recorded proof: `bound` gets its second word only with the result."""
    checks = [copy.deepcopy(entry["check"]) for entry in expected["checks"]]
    for check in checks:
        if check["pred"] == "bound":
            check["args"] = ["target"]
    return checks


async def compare(lines: list[dict], until: int) -> None:
    """The script was written with other limits for the pose and the speed than the start values, so limits are not compared."""
    expected = lines[until]["body"]["message"]
    replay = Replay(lines, until)
    attempt = replay.ctx.state.attempts.get(expected["attempt_id"])
    if attempt and attempt.kind == "observe":  # the engine notes when the robot arrived
        own = [e["anchor_at"] for e in expected["checks"] if "after_task" not in e["check"]["fresh"]]
        replay.ctx.mem.waits |= {f"at:{attempt.attempt_id}": at for at in own}

    made = await proof.run(replay.ctx.check(), expected["attempt_id"], expected["robot_id"], asked(expected), {})

    pages.check(made, "hive.proof/v1")
    assert made["verdict"] == expected["verdict"], made
    for entry, wanted in zip(made["checks"], expected["checks"], strict=True):
        assert entry["check"] == wanted["check"]
        assert entry["verdict"] == wanted["verdict"], entry
        assert entry["anchor_at"] == pytest.approx(wanted["anchor_at"], abs=1.5)
        assert "value" in entry or "value" not in wanted
        if "value" in wanted:
            assert entry["value"] == pytest.approx(wanted["value"], abs=0.02)
            assert entry["unit"] == wanted["unit"]
        if not wanted["evidence"]:
            assert entry["evidence"] == []
            continue
        first, cited = entry["evidence"][0], wanted["evidence"][0]
        for name in ("observation_id", "state_read", "robot_id", "sensor", "has_picture"):
            assert first.get(name) == cited.get(name), entry
        assert first["captured_at"] == pytest.approx(cited["captured_at"], abs=1.5)


@pytest.mark.parametrize("line", list(PROOFS))
async def test_every_proof_of_the_good_mission_comes_out_again(line):
    await compare(LINES, next(index for index, other in enumerate(LINES) if other["n"] == line))


@pytest.mark.parametrize(("case_id", "until"), CASE_PROOFS)
async def test_every_proof_of_the_cases_comes_out_again(case_id, until):
    await compare(story(case_id), until)


def test_the_script_holds_these_proofs():
    assert (len(PROOFS), len(CASE_PROOFS)) == (17, 21)


async def test_after_a_resume_a_proof_names_the_resume():
    ctx = moving_ctx()
    now = ctx.clock.now()
    ctx.state.resumed_at = now - 3
    made = await proof.run(ctx.check(), "m12.r1.t12.a1", "rover-01", [STILL], {"goal_sent": now - 50})
    assert (made["verdict"], made["checks"][0]["anchor_at"]) == ("proved", now - 3)


# ---- anchors

def check_(pred="at", after="move_end", prover="executive", args=("rover-01", "{pose}", "M-at-tol"), max_age="M-age-telemetry", **more):
    fresh = {"after": after, "max_age": max_age}
    if "after_task" in more:
        fresh["after_task"] = more.pop("after_task")
    return {"pred": pred, "args": list(args), "fresh": fresh, "prover": prover, **more}


def attempt_(attempt_id="m12.r1.t12.a1", kind="task", sent_at=START + 100, **over):
    task_id = attempt_id.split(".")[2]
    return AttemptRec(attempt_id, task_id, "rover-01", 1, kind, build.goal(attempt_id=attempt_id), sent_at, **over)


def agent_proof(attempt_id, after, anchor_at):
    page = build.proof(attempt_id)
    page["checks"] = [page["checks"][0] | {"check": check_(after=after, prover="self"), "anchor_at": anchor_at}]
    return pages.check(page, "hive.proof/v1")


def state_with(*attempts, tasks=None):
    return MissionView(mission_id="m12", state="executing", attempts={a.attempt_id: a for a in attempts}, tasks=tasks or {})


def test_the_anchor_of_a_goal_is_the_time_it_was_sent():
    ctx = build.make_ctx(state_with(attempt_()))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after="goal_sent"), "m12.r1.t12.a1") == START + 100


def test_the_anchor_of_a_drive_comes_from_the_proof_of_the_agent():
    first = attempt_(agent_proof=agent_proof("m12.r1.t12.a1", "move_end", START + 150))
    ctx = build.make_ctx(state_with(first, attempt_("m12.r1.t14.a1")))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after_task="t12"), "m12.r1.t14.a1") == START + 150
    assert proof.anchors_for(ctx.state, ctx.mem, check_(), "m12.r1.t12.a1") == START + 150
    assert proof.anchors_for(ctx.state, ctx.mem, check_(), "m12.r1.t14.a1") is None  # its own agent proved nothing yet
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after="grasp_end"), "m12.r1.t12.a1") is None


def test_what_the_agent_proved_after_the_event_of_another_task_is_not_its_own_event():
    page = agent_proof("m12.r1.t12.a1", "move_end", START + 150)
    other = page["checks"][0] | {"check": check_(after="move_end", after_task="t9", prover="self"), "anchor_at": START + 40}
    page["checks"] = [other, *page["checks"]]
    ctx = build.make_ctx(state_with(attempt_(agent_proof=pages.check(page, "hive.proof/v1"))))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(), "m12.r1.t12.a1") == START + 150


def test_a_second_try_does_not_borrow_the_anchor_of_the_first():
    first = attempt_(agent_proof=agent_proof("m12.r1.t12.a1", "move_end", START + 150))
    second = attempt_("m12.r1.t12.a2", sent_at=START + 200)
    ctx = build.make_ctx(state_with(first, second))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(), "m12.r1.t12.a2") is None
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after="goal_sent", after_task="t12"), "m12.r1.t14.a1") == START + 200


def test_an_event_of_the_agent_cannot_lie_before_its_goal_and_must_be_a_time():
    early = attempt_(agent_proof=agent_proof("m12.r1.t12.a1", "move_end", START + 150) | {"robot_id": "rover-01"})
    early.agent_proof["checks"][0]["anchor_at"] = START - 5000  # a look from before the goal would count as one after the drive
    ctx = build.make_ctx(state_with(early))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(), "m12.r1.t12.a1") == START + 100
    for no_time in (float("nan"), float("inf")):
        early.agent_proof["checks"][0]["anchor_at"] = no_time
        assert proof.anchors_for(ctx.state, ctx.mem, check_(), "m12.r1.t12.a1") is None


def test_an_agent_proof_from_an_older_plan_still_gives_the_anchor():
    old = attempt_("m12.r1.t15.a1", sent_at=START + 50, agent_proof=agent_proof("m12.r1.t15.a1", "release_end", START + 70))
    ctx = build.make_ctx(state_with(old, attempt_("m12.r2.t21.a1", kind="observe")))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after="release_end", after_task="t15"), "m12.r2.t21.a1") == START + 70


def test_the_anchor_of_a_person_step_is_the_click_on_done():
    tasks = {"t10": TaskRec({"task_id": "t10"}, done_at=START + 40), "t17": TaskRec({"task_id": "t17"})}
    ctx = build.make_ctx(state_with(attempt_("m12.r1.t11.a1", kind="observe"), tasks=tasks))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after="person_done"), "m12.r1.t10.a1") == START + 40
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after="person_done", after_task="t10"), "m12.r1.t11.a1") == START + 40
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after="person_done"), "m12.r1.t17.a1") is None


def test_the_anchor_of_a_look_is_its_arrival_and_before_that_the_start_of_its_work():
    look = attempt_("m12.r1.t18.a1", kind="observe", state="working", state_at=START + 103, worked_at=START + 103)
    ctx = build.make_ctx(state_with(look))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(), look.attempt_id) == START + 103
    ctx.mem.waits["at:m12.r1.t18.a1"] = START + 120
    assert proof.anchors_for(ctx.state, ctx.mem, check_(), look.attempt_id) == START + 120


def test_a_look_that_is_over_keeps_the_start_of_its_work_as_anchor():
    # The Executive proves a look after its status "completed": the anchor is still the status "working".
    look = attempt_("m12.r1.t4.a1", kind="observe", state="completed", state_at=START + 114, worked_at=START + 101)
    ctx = build.make_ctx(state_with(look))
    assert proof.anchors_for(ctx.state, ctx.mem, check_(after="hover_start"), look.attempt_id) == START + 101


def test_the_end_of_the_mission_is_known_only_when_the_files_are_closed():
    ctx = build.make_ctx(state_with())
    assert proof.anchors_for(ctx.state, ctx.mem, check_("saved", "ending", args=("mission",)), "m12.r1.t19.a1") is None
    ctx.mem.close_answer = {"answer": {"code": "ok", "answered_at": START + 9}}
    assert proof.anchors_for(ctx.state, ctx.mem, check_("saved", "ending", args=("mission",)), "m12.r1.t19.a1") == START + 9


# ---- a whole proof

def moving_ctx():
    ctx = build.make_ctx(state_with(attempt_()))
    ctx.fleet.robots["mule-01"] = RobotNow("mule-01", package=build.package("mule-01"), still_mono=17000.0,
                                           gateway=build.gateway("mule-01", sent_at=ctx.clock.now(), measured={"v_mps": 0, "w_radps": 0}), heartbeat=build.heartbeat("mule-01"))
    return ctx


STILL = check_("still", "goal_sent", args=("mule-01",))


async def test_an_event_that_has_not_happened_leaves_the_check_unproven():
    ctx = moving_ctx()
    made = await proof.run(ctx.check(), "m12.r1.t12.a1", "rover-01", [check_(after="move_end")], {})
    pages.check(made, "hive.proof/v1")
    assert (made["verdict"], made["checks"][0]["evidence"]) == ("unproven", [])
    assert ctx.world.calls == []


async def test_an_anchor_that_the_caller_gives_wins_and_belongs_to_its_task():
    ctx = moving_ctx()
    now = ctx.clock.now()
    made = await proof.run(ctx.check(), "m12.r1.t12.a1", "rover-01", [STILL], {"goal_sent": now - 5})
    assert (made["verdict"], made["checks"][0]["anchor_at"]) == ("proved", now - 5)
    other = STILL | {"fresh": STILL["fresh"] | {"after_task": "t99"}}
    made = await proof.run(ctx.check(), "m12.r1.t12.a1", "rover-01", [other], {"goal_sent": now - 5})
    assert made["verdict"] == "unproven"  # the plain word is about this attempt, not about t99
    made = await proof.run(ctx.check(), "m12.r1.t12.a1", "rover-01", [other], {"goal_sent@t99": now - 7})
    assert (made["verdict"], made["checks"][0]["anchor_at"]) == ("proved", now - 7)


@pytest.mark.parametrize(("found", "whole"), [
    (["proved", "proved"], "proved"), (["proved", "unproven"], "unproven"), (["unproven", "failed"], "failed"), ([], "unproven")])
def test_the_worst_check_decides(found, whole):
    assert proof.verdict_of([{"verdict": v} for v in found]) == whole


def seen(number, kind, captured_at, stream="color", **more):
    page = {"schema": "hive.observation/v1", "observation_id": f"o{number}", "kind": kind, "observer": "drone-01", "stream": stream,
            "filter": {"filter_id": "deck_view", "version": "1.0"}, "trigger": "request", "captured_at": captured_at,
            "stored_at": captured_at + 1, "evidence": {"picture_id": f"p{number}", "pixel_box": [600, 300, 40, 40]}} | more
    return page


def delivery_ctx(times, streams=("color", "color", "color")):
    """The red box on the deck in home base, each fact seen in a picture of its own time."""
    ctx = build.make_ctx(state_with(attempt_("m12.r1.t18.a1", kind="observe")))
    ctx.state.target = "box_17"
    ctx.fleet.robots["drone-01"] = RobotNow("drone-01", package=build.package("drone-01"))
    now = ctx.clock.now()
    facts = [("", "in", "home_base", "relation"), ("color", "", "red", "attribute"), ("", "on", "mule-01/deck", "relation")]
    beliefs = []
    for number, ((prop, relation, value, kind), age, stream) in enumerate(zip(facts, times, streams, strict=True), start=1):
        ctx.mem.observations[f"o{number}"] = seen(number, kind, now - age, stream)
        beliefs.append({"subject": "box_17", "property": prop, "relation": relation, "value": value, "state": "observed", "confidence": 0.95,
                        "captured_at": now - age, "age_s": age, "seen_by": ["drone-01"], "observation_ids": [f"o{number}"], "derived_by": ""})
    ctx.world.answers["query"] = [{"objects": [{"name": "box_17", "beliefs": beliefs}]}]
    return ctx


DELIVERED = [check_(pred, args=args, max_age="M-age-relation") for pred, args in
             (("in_zone", ("box_17", "home_base")), ("color", ("box_17", "red")), ("on", ("box_17", "mule-01/deck")))]


async def test_place_color_and_surface_in_one_picture_prove_the_delivery():
    ctx = delivery_ctx((3, 3, 3))
    made = await proof.run(ctx.check(), "m12.r1.t18.a1", "drone-01", DELIVERED, {"move_end": ctx.clock.now() - 20})
    pages.check(made, "hive.proof/v1")
    assert made["verdict"] == "proved", made
    assert len(ctx.world.calls) == 1  # one question, so all three come from one state of the world


async def test_two_pictures_do_not_prove_the_delivery():
    ctx = delivery_ctx((3, 3, 9))
    made = await proof.run(ctx.check(), "m12.r1.t18.a1", "drone-01", DELIVERED, {"move_end": ctx.clock.now() - 20})
    pages.check(made, "hive.proof/v1")
    assert [e["verdict"] for e in made["checks"]] == ["unproven"] * 3
    assert "one picture" in made["checks"][0]["words"]


def later_look(ctx, number, age, **what):
    """The rover looks at the deck after the picture of the drone. A look that says the same stands behind the belief too."""
    look = seen(number, what.pop("kind", "relation"), ctx.clock.now() - age, "lidar", observer="rover-01", subject="box_17") | what
    ctx.mem.observations[f"o{number}"] = look
    on = ctx.world.answers["query"][0]["objects"][0]["beliefs"][2]
    if (look.get("relation"), look.get("other")) == ("on", "mule-01/deck"):
        on |= {"captured_at": look["captured_at"], "seen_by": ["rover-01", "drone-01"], "observation_ids": [f"o{number}", *on["observation_ids"]]}


ON_DECK = {"relation": "on", "other": "mule-01/deck"}


async def test_a_later_look_that_says_the_same_does_not_hide_the_picture():
    ctx = delivery_ctx((9, 9, 9))
    later_look(ctx, 4, 2, **ON_DECK)
    made = await proof.run(ctx.check(), "m12.r1.t18.a1", "drone-01", DELIVERED, {"move_end": ctx.clock.now() - 20})
    pages.check(made, "hive.proof/v1")
    assert made["verdict"] == "proved", made
    assert [entry["evidence"][0]["observation_id"] for entry in made["checks"]] == ["o1", "o2", "o3"]


@pytest.mark.parametrize("says", [
    {"kind": "absence"}, {"kind": "absence", "subject": "mule-01/deck"}, {"relation": "held_by", "other": "rover-01/gripper"},
    {"relation": "on", "other": "mule-02/deck"}, {"relation": "in", "other": "home_base.landing_pad"},
    {"kind": "attribute", "property": "color", "value": "brown"}],
    ids=["the box is gone", "the deck is empty", "in the jaws", "on another deck", "in another zone", "another color"])
async def test_a_later_look_that_says_something_else_takes_the_proof_from_the_picture(says):
    ctx = delivery_ctx((9, 9, 9))
    ctx.mem.zones = [{"name": name, "corners": [{"x": x, "y": y, "z": 0.0} for x, y in ((low, 0), (low + 1, 0), (low + 1, 1), (low, 1))]}
                     for name, low in (("home_base", 0), ("home_base.landing_pad", 5))]
    later_look(ctx, 4, 5, **says)
    later_look(ctx, 5, 2, **ON_DECK)
    made = await proof.run(ctx.check(), "m12.r1.t18.a1", "drone-01", DELIVERED, {"move_end": ctx.clock.now() - 20})
    assert made["verdict"] == "unproven", made


async def test_a_picture_from_before_the_stop_of_the_mule_does_not_prove_the_delivery():
    ctx = delivery_ctx((30, 30, 30))
    made = await proof.run(ctx.check(), "m12.r1.t18.a1", "drone-01", DELIVERED, {"move_end": ctx.clock.now() - 20})
    assert made["verdict"] == "unproven"


# ---- the sentence

def test_the_sentence_names_the_task_and_what_is_proved():
    page = PROOFS[267]
    assert proof.words_of({"task_id": "t15"}, page) == "t15: box_17 is on mule-01/deck, and mule-01 stood still."


def test_the_sentence_of_an_unproven_check_says_why():
    page = PROOFS[119]
    said = proof.words_of({"task_id": "t3"}, page)
    assert said == "t3: The nearest box is box_17, but the pattern of all boxes names box_14."


@pytest.mark.parametrize("line", list(PROOFS))
def test_every_sentence_fits_a_row(line):
    assert 0 < len(proof.words_of({"task_id": "t1"}, PROOFS[line])) <= 200
