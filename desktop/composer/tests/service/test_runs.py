"""The steps of a run up to the first click, with a made-up reader."""

import asyncio

import pytest
from hive_common import pages
from hive_composer.service.refused import BadMessage, Refused
from hive_composer.service.runs import Runs
from hive_composer.service.store import APPROVAL, BUNDLE, INTAKE, PACKAGE, REVIEW, ROBOT, RUN, Store
from hive_composer.service.work import NotRead, Setups

from . import made


class Kept(set):
    """The uploads, by their hashes; all of them are old."""

    has, forget = set.__contains__, set.discard

    def old(self):
        return set(self)


class Bench:
    """The runs on a real store, and a reader that gives the next thing of `gives`. A reading waits while `gate` is closed."""

    def __init__(self, folder):
        self.folder, self.clock, self.gives, self.orders, self.told = folder, made.Clock(), [], [], []
        self.gate = asyncio.Event()
        self.gate.set()
        self.files = Kept()
        self.open()

    def open(self):
        self.store = Store(self.folder, self.clock)
        self.runs = Runs(self.store, self.read, self.clock, self.files, lambda *what: self.told.append(what))

    async def read(self, order):
        self.orders.append(order)
        await self.gate.wait()
        found = self.gives.pop(0) if self.gives else made.built(order)
        if isinstance(found, Exception):
            raise found
        return found(order) if callable(found) else found

    async def settle(self, run_id="c1"):
        async with asyncio.timeout(10):
            while job := self.runs._jobs.get(run_id):
                await asyncio.wait([job])
        return self.runs.run(run_id)

    async def restart(self):
        await self.runs.stop()
        self.store.close()
        self.open()
        self.runs.start()

    def robot(self, robot_id="rover-01"):
        return self.store.last(ROBOT, robot_id)

    def bundle(self, run_id="c1"):
        return self.store.last(BUNDLE, run_id)

    def states(self, run_id="c1"):
        return [run["state"] for _, run in self.store.lines(RUN, run_id)]


@pytest.fixture
async def bench(tmp_path):
    made_bench = Bench(tmp_path)
    yield made_bench
    await made_bench.runs.stop()
    made_bench.store.close()


async def reviewing(bench, *gives):
    bench.gives += gives
    bench.runs.add(made.intake())
    run = await bench.settle()
    assert run["state"] == "reviewing", run
    return run


def refused(code, says=None):
    class Wanted:
        def __enter__(self):
            self.raises = pytest.raises(Refused, match=says)
            self.found = self.raises.__enter__()

        def __exit__(self, *error):
            done = self.raises.__exit__(*error)
            assert self.found.value.code == code
            pages.check({"schema": "hive.composer_refusal/v1", "code": code, "says": self.found.value.says})
            return done
    return Wanted()


# The way of a run


async def test_from_the_files_to_the_first_click(bench):
    bench.gives = [made.SETUPS]
    assert bench.runs.add(made.intake())["state"] == "reading"
    assert bench.robot() == {"schema": ROBOT, "robot_id": "rover-01", "state": "new", "changed_at": bench.robot()["changed_at"],
                             "paused": [], "run_id": "c1"}
    picking = await bench.settle()
    assert picking["state"] == "picking_setup" and picking["setups"] == list(made.SETUPS.setups)

    bench.runs.command("c1", made.command("pick_setup", setup_id="base_only"))
    run = await bench.settle()
    assert run["state"] == "reviewing" and run["plan_hash"] == bench.bundle()["plan_hash"]
    assert [order.setup_id for order in bench.orders] == ["", "base_only"]

    ready = bench.runs.review("c1", made.decision("approve", bench.bundle()))
    assert (ready["state"], ready["waits_for"]) == ("ready", "robot_join")
    assert bench.states() == ["intake", "reading", "picking_setup", "reading", "reviewing", "ready"]
    robot, bundle = bench.robot(), bench.bundle()
    assert (robot["state"], robot["version"], robot["run_id"]) == ("reviewed", 1, "c1") and "package_hash" not in robot
    [(_, approval)] = bench.store.lines(APPROVAL)
    package = bench.store.last(PACKAGE, "rover-01/1")
    assert approval == {"schema": APPROVAL, "kind": "review", "run_id": "c1", "robot_id": "rover-01", "version": 1, "by": "Maya",
                        "at": robot["changed_at"], "bundle_hash": bundle["bundle_hash"], "plan_hash": bundle["plan_hash"],
                        "inputs": [{"input_id": one["id"], "content_hash": one["content_hash"]} for one in package["inputs"]]}


async def test_the_answers_of_a_person_go_into_the_next_reading(bench):
    await reviewing(bench)
    first = bench.bundle()
    margin = {"limit_id": "base.speed", "value": 0.2, "unit": "m/s", "says": "Slower in the small room."}
    bench.gives = [lambda order: made.built(order, questions=[made.QUESTIONS[1] | {"item_id": "q1"}])]
    bench.runs.review("c1", made.decision("change", first, answers=[{"item_id": "q1", "answer": "confirm"}], margins=[margin]))
    await bench.settle()
    second = bench.bundle()
    bench.runs.review("c1", made.decision("change", second, answers=[{"item_id": "q1", "answer": "choose", "choice": "second"}]))
    assert (await bench.settle())["state"] == "reviewing"

    order = bench.orders[-1]
    assert [(one["question"]["kind"], one["answer"], one.get("choice")) for one in order.answers] == [
        ("l2_match", "confirm", None), ("conflict", "choose", "second")]  # both were q1, each in its own bundle
    [(at, _), _] = bench.store.lines(REVIEW, "c1")
    assert order.margins == (margin | {"by": "Maya", "at": at},)
    assert {order.version for order in bench.orders} == {1}


async def test_a_failure_is_shown_and_can_be_read_again(bench):
    bench.gives = [NotRead("The repository cannot be reached."), ValueError("a secret word in an error")]
    bench.runs.add(made.intake())
    failed = await bench.settle()
    assert (failed["state"], failed["says"]) == ("failed", "The repository cannot be reached.")
    bench.runs.command("c1", made.command("read_again"))
    failed = await bench.settle()
    assert failed["state"] == "failed" and "secret" not in failed["says"]
    bench.runs.command("c1", made.command("read_again"))
    assert (await bench.settle())["state"] == "reviewing"


async def test_a_reading_that_stops_without_a_word_is_a_failure_too(bench):
    bench.gives = [NotRead("")]
    bench.runs.add(made.intake())
    failed = await bench.settle()
    assert failed["state"] == "failed" and "without saying why" in failed["says"]


# A restart


async def test_a_restart_goes_on_with_the_same_order(bench):
    bench.gives = [made.SETUPS]
    bench.runs.add(made.intake())
    await bench.settle()
    bench.gate.clear()
    bench.runs.command("c1", made.command("pick_setup", setup_id="with_arm"))
    await asyncio.sleep(0.05)
    await bench.restart()
    assert bench.runs.run("c1")["state"] == "reading"
    bench.gate.set()
    assert (await bench.settle())["state"] == "reviewing"
    assert bench.orders[-1] == bench.orders[-2] and bench.orders[-1].setup_id == "with_arm"


@pytest.mark.parametrize("state", ["picking_setup", "reviewing", "ready", "failed", "closed"])
async def test_a_restart_leaves_a_waiting_run_as_it_is(bench, state):
    bench.gives = {"picking_setup": [made.SETUPS], "failed": [NotRead("No.")]}.get(state, [])
    bench.runs.add(made.intake())
    await bench.settle()
    if state == "ready":
        bench.runs.review("c1", made.decision("approve", bench.bundle()))
    if state == "closed":
        bench.runs.command("c1", made.command("close"))
    before = (bench.runs.run("c1"), bench.robot(), bench.bundle(), bench.store.lines(APPROVAL), len(bench.orders))
    assert before[0]["state"] == state
    await bench.restart()
    await asyncio.sleep(0.05)
    assert before == (bench.runs.run("c1"), bench.robot(), bench.bundle(), bench.store.lines(APPROVAL), len(bench.orders))


# What is refused


async def test_one_open_run_for_each_robot(bench):
    await reviewing(bench)
    with refused("run_open", "c1"):
        bench.runs.add(made.intake())
    assert bench.runs.add(made.intake("mule-01"))["run_id"] == "c2"
    assert (await bench.settle("c2"))["robot_id"] == "mule-01"


@pytest.mark.parametrize("state", ["calibrating", "calibrated", "live"])
async def test_a_robot_beyond_the_review_is_left_to_onboarding(bench, state):
    way = ["new", "reviewed", "calibrating", "calibrated", "live"]
    for number, one in enumerate(way[:way.index(state) + 1]):
        live = {"version": 1, "package_hash": "sha256:" + "0" * 64} if one == "live" else {}
        bench.store.write({"schema": ROBOT, "robot_id": "rover-01", "state": one, "changed_at": 1_805_000_000 + number,
                           "paused": []} | live)
    with refused("wrong_state", "Onboarding"):
        bench.runs.add(made.intake())
    assert bench.store.lines(INTAKE) == []


async def test_an_address_with_a_password_is_never_stored(bench):
    message = made.intake()
    message["inputs"][0]["repo"] = "https://maya:hunter2@git.example/rover"
    with pytest.raises(BadMessage) as found:
        bench.runs.add(message)
    assert "hunter2" not in str(found.value) and "$.inputs[0].repo" in str(found.value)
    bench.store._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert b"hunter2" not in (bench.folder / "composer.sqlite").read_bytes()
    assert bench.robot() is None


async def test_the_files_have_to_be_there_and_not_marked_as_missing(bench):
    upload = {"kind": "param_file", "content_hash": "sha256:" + "a" * 64, "path": "drone.params"}
    with refused("unknown_id", "input 1 was not uploaded"):
        bench.runs.add(made.intake(inputs=[upload]))
    bench.files.add(upload["content_hash"])
    with pytest.raises(BadMessage, match="param_file is handed in as well"):
        bench.runs.add(made.intake(inputs=[upload], not_provided=["param_file"]))
    assert bench.runs.add(made.intake(inputs=[upload]))["state"] == "reading"


async def test_a_command_needs_its_state(bench):
    bench.gives = [made.SETUPS]
    bench.runs.add(made.intake())
    with refused("wrong_state", "reading"):
        bench.runs.command("c1", made.command("pick_setup", setup_id="with_arm"))
    await bench.settle()
    with refused("unknown_id", "no such setup"):
        bench.runs.command("c1", made.command("pick_setup", setup_id="with_wings"))
    with refused("wrong_state"):
        bench.runs.command("c1", made.command("read_again"))
    with refused("wrong_state", "Nothing was stopped"):
        bench.runs.command("c1", made.command("resume"))
    with refused("wrong_state", "first decision"):
        bench.runs.review("c1", {"verdict": "approve"})
    with refused("unknown_id", "no run c5"):
        bench.runs.command("c5", made.command("close"))
    assert bench.states() == ["intake", "reading", "picking_setup"]


async def test_only_the_bundle_on_the_screen_counts(bench):
    await reviewing(bench)
    old = bench.bundle()
    bench.gives = [lambda order: made.built(order, questions=[])]
    bench.runs.review("c1", made.decision("change", old, answers=[{"item_id": "q1", "answer": "reject"}]))
    with refused("wrong_state"):
        bench.runs.review("c1", made.decision("approve", old))
    await bench.settle()
    for wrong in (made.decision("approve", old), made.decision("approve", bench.bundle()) | {"plan_hash": "sha256:" + "0" * 64}):
        with refused("stale_hash"):
            bench.runs.review("c1", wrong)
    assert bench.robot()["state"] == "new" and bench.store.lines(APPROVAL) == []


WRONG_ANSWERS = [
    ({"answers": [{"item_id": "q9", "answer": "confirm"}]}, "unknown_id", "q9"),
    ({"answers": [{"item_id": "q1", "answer": "opt_in"}]}, "unknown_id", "cannot be answered"),
    ({"answers": [{"item_id": "q2", "answer": "confirm"}]}, "unknown_id", "cannot be answered"),
    ({"answers": [{"item_id": "q2", "answer": "choose", "choice": "third"}]}, "unknown_id", "no such choice"),
    ({"answers": [{"item_id": "q1", "answer": "confirm"}, {"item_id": "q1", "answer": "reject"}]}, "unknown_id", "q1"),
    ({"margins": [{"limit_id": "base.speed", "value": 0.31, "unit": "m/s", "says": "x"}]}, "margin_loosens", "0.3 m/s"),
    ({"margins": [{"limit_id": "base.speed", "value": -1, "unit": "m/s", "says": "x"}]}, "margin_loosens", "below zero"),
    ({"margins": [{"limit_id": "base.clearance", "value": 0.01, "unit": "m", "says": "x"}]}, "margin_loosens", "0.05 m"),
    ({"margins": [{"limit_id": "base.speed", "value": 0.1, "unit": "m", "says": "x"}]}, "margin_loosens", "same unit"),
    ({"margins": [{"limit_id": "gripper.width", "value": 0.1, "unit": "m", "says": "x"}]}, "margin_loosens", "which it means"),
    ({"margins": [{"limit_id": "base.height", "value": 0.1, "unit": "m", "says": "x"}]}, "unknown_id", "base.height"),
]


@pytest.mark.parametrize(("said", "code", "says"), WRONG_ANSWERS)
async def test_a_wrong_answer_changes_nothing(bench, said, code, says):
    await reviewing(bench)
    with refused(code, says):
        bench.runs.review("c1", made.decision("change", bench.bundle(), **said))
    assert bench.runs.run("c1")["state"] == "reviewing" and bench.store.lines(REVIEW) == []


# The uploads


async def test_an_upload_goes_when_no_open_run_needs_it(bench):
    one, both = ({"kind": "param_file", "path": f"{letter}.params", "content_hash": f"sha256:{letter * 64}"} for letter in "ab")
    bench.files |= {one["content_hash"], both["content_hash"], "sha256:" + "c" * 64}
    for robot_id, inputs in (("rover-01", [one, both]), ("mule-01", [both])):
        bench.runs.add(made.intake(robot_id, inputs=inputs, not_provided=[]))
    await bench.settle("c2")
    bench.runs.command("c1", made.command("close"))
    assert bench.files == {both["content_hash"], "sha256:" + "c" * 64}
    await bench.restart()  # nobody named the third file for a long time
    assert bench.files == {both["content_hash"]}
    bench.runs.command("c2", made.command("close"))
    assert not bench.files


async def test_an_upload_goes_with_the_first_click(bench):
    upload = {"kind": "param_file", "path": "drone.params", "content_hash": f"sha256:{'a' * 64}"}
    bench.files.add(upload["content_hash"])
    bench.runs.add(made.intake(inputs=[upload], not_provided=[]))
    await bench.settle("c1")
    assert (bench.runs.run("c1")["state"], len(bench.files)) == ("reviewing", 1), "an answer starts the next reading, and that one opens the upload again"
    bench.runs.review("c1", made.decision("approve", bench.bundle()))
    assert bench.runs.run("c1")["state"] == "ready" and not bench.files


# What comes back from the reading


BAD = {
    "draft bricks": (lambda order: made.built(order, drafts=True), "no person has approved"),
    "another version": (lambda order: made.built(order, version=7), "another version"),
    "another robot": (lambda order: made.built(order, robot_id="mule-01"), "another robot_id"),
    "no inputs": (lambda order: made.built(order, inputs=[]), "every file that was handed in"),
    "another parent": (lambda order: made.built(order, parent_version=3), "parent version"),
    "a bad page": (lambda order: made.built(order, limits="none"), "does not fit its format"),
    "a question twice": (lambda order: made.built(order, questions=made.QUESTIONS[:1] * 2), "same number"),
}


@pytest.mark.parametrize("name", BAD)
async def test_what_does_not_belong_to_the_order_never_reaches_a_person(bench, name):
    bench.gives, says = [BAD[name][0]], BAD[name][1]
    bench.runs.add(made.intake())
    run = await bench.settle()
    assert run["state"] == "failed" and says in run["says"]
    assert bench.bundle() is None and bench.store.lines(PACKAGE) == []


async def test_a_format_error_does_not_show_a_line_of_the_robots_code(bench):
    bench.gives = [lambda order: made.built(order, limits="password = 'planted'")]
    bench.runs.add(made.intake())
    assert (await bench.settle())["says"].endswith("$.limits: the value is not of type 'array'")


@pytest.mark.parametrize("part", ["package", "graph", "plan", "bundle"])
async def test_one_changed_word_breaks_the_hashes(bench, part):
    def changed(order):
        built = made.built(order)
        message = getattr(built, part)
        first = {"package": "facts", "graph": "nodes", "plan": "tests", "bundle": "questions"}[part]
        message[first] = message[first][1:]
        return built
    bench.gives = [changed]
    bench.runs.add(made.intake())
    run = await bench.settle()
    assert run["state"] == "failed" and "do not belong together" in run["says"]


# The end of a run


async def test_closing_takes_the_first_click_back(bench):
    await reviewing(bench)
    bench.runs.review("c1", made.decision("approve", bench.bundle()))
    with refused("wrong_state", "Onboarding"):
        bench.runs.not_built("c1")
    closed = bench.runs.command("c1", made.command("close"))
    assert closed["says"] == "Closed by Maya."
    robot = bench.robot()
    assert robot["state"] == "new" and "run_id" not in robot and "version" not in robot
    for ask in (lambda: bench.runs.command("c1", made.command("close")), lambda: bench.runs.not_built("c1"),
                lambda: bench.runs.review("c1", made.decision("approve", bench.bundle()))):
        with refused("wrong_state", "is over"):
            ask()
    bench.runs.add(made.intake())
    await bench.settle("c2")
    assert bench.bundle("c2")["version"] == 2


async def test_a_rejection_needs_its_reason_on_the_run(bench):
    await reviewing(bench)
    closed = bench.runs.review("c1", made.decision("reject", bench.bundle(), says="The arm is missing."))
    assert (closed["state"], closed["says"]) == ("closed", "Maya rejected it: The arm is missing.")
    assert bench.store.lines(APPROVAL) == [] and bench.robot()["state"] == "new"


async def test_closing_stops_the_reading(bench):
    bench.gate.clear()
    bench.runs.add(made.intake())
    await asyncio.sleep(0.05)
    bench.runs.command("c1", made.command("close"))
    bench.gate.set()
    await bench.settle()
    assert bench.states() == ["intake", "reading", "closed"] and bench.bundle() is None


async def test_one_reading_at_a_time(bench):
    bench.gate.clear()
    bench.runs.add(made.intake())
    bench.runs.add(made.intake("mule-01"))
    await asyncio.sleep(0.05)
    assert [order.run_id for order in bench.orders] == ["c1"]
    bench.gate.set()
    await bench.settle("c2")
    assert [order.run_id for order in bench.orders] == ["c1", "c2"]


# Who may be commanded, and who hears of it


async def test_a_missing_join_field_means_only_reading(bench):
    message = made.intake()
    del message["security"], message["command_entry"]
    bench.runs.add(message)
    assert bench.robot()["no_commands"] == "Not known: the command input, the security state. Hive may only read this robot."
    await bench.settle()
    bench.runs.review("c1", made.decision("approve", bench.bundle()))
    assert "no_commands" not in bench.robot()  # the package found what the person left out


async def test_the_package_says_whether_hive_may_command(bench):
    join = made.example("package--rover-01", "package")["join"] | {"may_command": False, "security_mode": "unknown"}
    await reviewing(bench, lambda order: made.built(order, join=join))
    bench.runs.review("c1", made.decision("approve", bench.bundle()))
    assert bench.robot()["no_commands"] == "Not known: the security state. Hive may only read this robot."


async def test_every_change_is_told(bench):
    await reviewing(bench)
    assert bench.told == [(ROBOT, "rover-01"), (RUN, "c1"), (RUN, "c1"), (RUN, "c1")]
    assert isinstance(made.SETUPS, Setups)
