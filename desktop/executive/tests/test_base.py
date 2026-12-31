import asyncio
import importlib
import json
import sys
import time

import pytest

from hive_common import pages
from hive_common.model_types import ModelAnswer, ModelAsk
from hive_exec import ids
from hive_exec import margins as margins_module
from hive_exec.clock import FakeClock, RealClock
from hive_exec.errors import AgentConflict, AgentUnreachable, NotStarted, WorldDown
from hive_exec.margins import NEEDED, Margins
from hive_exec.settings import Settings
from hive_exec.testing import build
from hive_exec.testing.fakes import FakeAgents, FakeModels, FakeSlots, FakeWorld, srv_fields
from hive_exec.types import AttemptRec, Fleet, GrantRec, MissionView, RobotNow

ROBOTS = ("rover-01", "mule-01", "drone-01")
SCRIPT = pages.FOLDER / "mission" / "mission.jsonl"


def script_row(n: int) -> dict:
    return next(r for r in map(json.loads, SCRIPT.read_text("utf-8").splitlines()) if r["n"] == n)


# builders


@pytest.mark.parametrize("robot_id", ROBOTS)
def test_robot_builders_give_valid_pages(robot_id):
    assert pages.errors(build.heartbeat(robot_id)) == []
    assert pages.errors(build.gateway(robot_id)) == []
    assert pages.errors(build.record(robot_id)) == []
    assert pages.errors(build.package(robot_id)) == []


def test_other_builders_give_valid_pages():
    assert pages.errors(build.goal()) == []
    assert pages.errors(build.status("m12.r3.t8.a1", "working")) == []
    assert pages.errors(build.plan()) == []
    assert pages.errors(build.draft()) == []
    assert pages.errors(build.margins()) == []
    assert pages.errors(build.row(1, "executive_started")) == []
    assert pages.errors(build.proof()) == []
    assert all(pages.errors(build.slot(job)) == [] for job in pages.values("executive:model_job"))


def test_overrides_replace_fields():
    assert build.heartbeat("mule-01", mode="manual")["mode"] == "manual"
    assert build.record("rover-01", paused=[{"skill": "pick", "says": "Settings changed."}])["paused"][0]["skill"] == "pick"
    assert Margins(build.margins({"M-still": 0.5})).number("M-still") == 0.5


def test_record_holds_the_hash_of_its_package():
    assert build.record("drone-01")["package_hash"] == build.package("drone-01")["package_hash"]


def test_derive_draft_of_the_plan_of_the_script_is_a_valid_draft():
    plan = script_row(31)["body"]["plan"]
    draft = build.derive_draft(plan)
    assert pages.errors(draft) == []
    assert [t["task_id"] for t in draft["tasks"]] == [t["task_id"] for t in plan["tasks"]]
    assert "robot_id" not in draft["tasks"][0] and "stage" not in draft["tasks"][0]
    assert draft["goal_checks"] == plan["goal_checks"]
    person = next(t for t in plan["tasks"] if t["kind"] == "person")
    assert next(t for t in draft["tasks"] if t["task_id"] == person["task_id"])["person"] == person["person"]["step"]


def test_make_ctx_gives_a_working_context(ctx):
    assert ctx.state.state == "executing" and ctx.state.budgets["M-budget-look-again"] > 0
    assert ctx.check().now == ctx.clock.now()
    ctx.start_job("a", asyncio.sleep(0))
    ctx.start_job("a", asyncio.sleep(0))
    assert list(ctx.jobs) == ["a"]
    ctx.drop_job("a")
    assert ctx.jobs == {}


# settings


def test_settings_defaults(tmp_path):
    s = Settings.from_env({"HOME": str(tmp_path)})
    assert s.port == 8788 and s.hokieai_url == "" and s.credentials_dir is None
    assert s.missions_dir.parts[-2:] == ("hive", "missions")
    assert s.margins_file.name == "margins.json" and s.slots_file.name == "model-slots.json"


def test_settings_from_environment(tmp_path):
    file = tmp_path / ".config" / "hive" / "hokieai.json"
    file.parent.mkdir(parents=True)
    file.write_text('{"endpoint": "https://h.example"}', "utf-8")
    s = Settings.from_env({"HIVE_MISSIONS": "/m", "HIVE_MARGINS": "/g.json", "HIVE_SLOTS": "/s.json", "HIVE_EXEC_PORT": "9000",
                           "HOME": str(tmp_path), "CREDENTIALS_DIRECTORY": "/cred"})
    assert (s.port, s.hokieai_url) == (9000, "https://h.example/openai/v1")
    assert (s.missions_dir.name, s.margins_file.name, s.slots_file.name, s.credentials_dir.name) == ("m", "g.json", "s.json", "cred")


def test_settings_refuse_a_hokieai_file_that_cannot_be_used(tmp_path):
    file = tmp_path / ".config" / "hive" / "hokieai.json"
    file.parent.mkdir(parents=True)
    file.write_text("{}", "utf-8")
    with pytest.raises(NotStarted, match="hokieai.json"):
        Settings.from_env({"HOME": str(tmp_path)})


@pytest.mark.parametrize("port", ["abc", "-1", "0", "70000"])
def test_settings_refuse_what_is_no_port(port):
    with pytest.raises(NotStarted, match="HIVE_EXEC_PORT"):
        Settings.from_env({"HIVE_EXEC_PORT": port})


@pytest.fixture
def ready_settings(tmp_path, monkeypatch):
    (tmp_path / "missions").mkdir()
    (tmp_path / "margins.json").write_text(json.dumps(build.margins()), "utf-8")
    monkeypatch.setattr("hive_exec.settings.import_module", lambda name: object())
    return Settings(missions_dir=tmp_path / "missions", margins_file=tmp_path / "margins.json")


def test_settings_check_passes_when_everything_is_there(ready_settings):
    ready_settings.check()


def test_settings_check_names_a_missing_contracts_folder(ready_settings, tmp_path, monkeypatch):
    monkeypatch.setattr(pages, "FOLDER", tmp_path / "nowhere")
    with pytest.raises(NotStarted, match="contracts folder"):
        ready_settings.check()


def test_settings_check_names_a_missing_margins_file(ready_settings):
    ready_settings.margins_file.unlink()
    with pytest.raises(NotStarted, match="margins file .* cannot be read"):
        ready_settings.check()


def test_settings_check_names_a_margin_that_is_missing(ready_settings):
    page = build.margins()
    page["values"] = [v for v in page["values"] if v["margin"] != "M-quiet"]
    ready_settings.margins_file.write_text(json.dumps(page), "utf-8")
    with pytest.raises(NotStarted, match="M-quiet"):
        ready_settings.check()


def test_settings_check_names_a_missing_missions_folder(ready_settings):
    ready_settings.missions_dir.rmdir()
    with pytest.raises(NotStarted, match="missions folder"):
        ready_settings.check()


@pytest.mark.parametrize("library", ["rclpy", "hive_interfaces"])
def test_settings_check_names_a_missing_ros_library(ready_settings, monkeypatch, library):
    def load(name):
        if name.startswith(library):
            raise ModuleNotFoundError(f"No module named {library!r}")

    monkeypatch.setattr("hive_exec.settings.import_module", load)
    with pytest.raises(NotStarted, match=f"library {library} "):
        ready_settings.check()


def test_settings_check_loads_the_ros_library_and_names_what_it_lacks(ready_settings, monkeypatch, tmp_path):
    """The first real start: rclpy was there, but the environment of the service had no yaml, which rclpy imports."""
    (tmp_path / "rclpy").mkdir()
    (tmp_path / "rclpy" / "__init__.py").write_text("import a_module_that_is_not_there\n", "utf-8")
    monkeypatch.syspath_prepend(tmp_path)
    for name in [name for name in sys.modules if name.partition(".")[0] == "rclpy"]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr("hive_exec.settings.import_module", importlib.import_module)
    with pytest.raises(NotStarted, match="library rclpy cannot be loaded .*a_module_that_is_not_there"):
        ready_settings.check()


# margins


def test_margins_number_and_span():
    m = Margins(build.margins())
    assert m.version == "margins@1"
    assert m.number("M-still") == 0.005
    assert m.span("M-park") == (1, 2.5)


def test_margins_refuse_a_span_as_a_number_and_the_reverse():
    m = Margins(build.margins())
    with pytest.raises(ValueError):
        m.number("M-park")
    with pytest.raises(ValueError):
        m.span("M-still")


def test_margins_resolve():
    m = Margins(build.margins())
    assert m.resolve("M-still") == 0.005
    assert m.resolve("M-park") == (1, 2.5)
    assert m.resolve("home_base") == "home_base"
    assert m.resolve("rover-01/gripper") == "rover-01/gripper"
    with pytest.raises(KeyError):
        m.resolve("M-not-a-margin")


def test_a_robot_specific_value_wins():
    page = build.margins()
    page["values"].append({"margin": "M-still", "value": 0.02, "robot_id": "rover-01", "from": "Measured at calibration."})
    m = Margins(page)
    assert m.number("M-still", "rover-01") == 0.02
    assert m.number("M-still", "mule-01") == 0.005
    assert m.number("M-still") == 0.005


def test_a_missing_margin_stops_the_start():
    page = build.margins()
    page["values"] = [v for v in page["values"] if v["margin"] not in ("M-still", "M-quiet")]
    with pytest.raises(NotStarted, match="M-still, M-quiet"):
        Margins(page)


def test_a_margin_set_only_for_one_robot_is_still_missing():
    page = build.margins()
    page["values"] = [v for v in page["values"] if v["margin"] != "M-still"]
    page["values"].append({"margin": "M-still", "value": 0.02, "robot_id": "rover-01", "from": "x"})
    with pytest.raises(NotStarted, match="M-still"):
        Margins(page)


def test_a_margin_set_twice_stops_the_start():
    page = build.margins()
    page["values"].append(dict(page["values"][0]))
    with pytest.raises(NotStarted, match="twice"):
        Margins(page)


@pytest.mark.parametrize("margin, value, says", [("M-slow", [1, 2], "one number"), ("M-held-gap", 0.1, "a span")])
def test_a_number_instead_of_a_span_and_the_reverse_stop_the_start(margin, value, says):
    with pytest.raises(NotStarted, match=f"{margin} must be {says}"):
        Margins(build.margins({margin: value}))


def test_a_page_that_does_not_fit_stops_the_start():
    with pytest.raises(NotStarted, match="not a valid"):
        Margins({"schema": "hive.margins/v1"})


def test_load_reads_a_file_and_names_its_faults(tmp_path):
    good = tmp_path / "margins.json"
    good.write_text(json.dumps(build.margins()), "utf-8")
    assert margins_module.load(good).number("M-still") == 0.005
    bad = tmp_path / "bad.json"
    for text in ("{", good.read_text("utf-8").replace("0.005", "NaN", 1), "[" * 100_000):
        bad.write_text(text, "utf-8")
        with pytest.raises(NotStarted, match="not JSON"):
            margins_module.load(bad)
    with pytest.raises(NotStarted, match="cannot be read"):
        margins_module.load(tmp_path / "none.json")


def test_needed_is_the_list_of_margins():
    assert sorted(NEEDED) == sorted(pages.values("executive:margin"))


# ids and clock


def test_attempt_ids_go_both_ways():
    assert ids.attempt_id("m12", 1, "t4", 2) == "m12.r1.t4.a2"
    assert ids.parse_attempt_id("m12.r1.t4.a2") == ("m12", 1, "t4", 2)
    assert ids.parse_attempt_id(ids.attempt_id("m7", 12, "t30", 11)) == ("m7", 12, "t30", 11)
    with pytest.raises(ValueError):
        ids.parse_attempt_id("m12.t4")


def test_robot_ns():
    assert ids.robot_ns("rover-01") == "rover_01"


def test_next_mission_number_comes_from_the_folders(tmp_path):
    real = ids.RealIds(tmp_path)
    assert real.mission() == "m1"
    for name in ("m3", "m12", "m9"):
        (tmp_path / name).mkdir()
    (tmp_path / "m99").write_text("a file, not a mission")
    (tmp_path / "mx").mkdir()
    assert real.mission() == "m13"


def test_epochs_and_short_ids(tmp_path):
    real = ids.RealIds(tmp_path)
    assert real.epoch().startswith("ex-") and real.epoch() != real.epoch()
    assert [real.short("can"), real.short("can"), real.short("q")] == ["can-1", "can-2", "q-1"]
    fake = ids.FakeIds()
    assert (fake.mission(), fake.epoch(), fake.short("view"), fake.short("view")) == ("m12", "ex-88f0", "view-1", "view-2")


async def test_fake_clock_moves_only_when_told_and_never_goes_back():
    clock = FakeClock()
    assert clock.now() == 1798113600.0 and clock.mono() == 18000.0
    clock.set(5)
    assert (clock.now(), clock.mono()) == (1798113605.0, 18005.0)
    await clock.sleep(2.5)
    assert clock.now() == 1798113607.5
    with pytest.raises(ValueError):
        clock.set(1)
    assert clock.t == 7.5


def test_real_clock_gives_the_time_of_the_system():
    clock = RealClock()
    assert abs(clock.now() - time.time()) < 1
    assert clock.mono() <= time.monotonic()


# fake ports


async def test_fake_agents_keep_calls_in_order_and_answer_from_the_table():
    agents = FakeAgents()
    goal = build.goal()
    status = await agents.put_attempt("rover-01", goal)
    assert status["state"] == "submitted" and status["attempt_id"] == goal["attempt_id"]
    agents.statuses[goal["attempt_id"]] = build.status(goal["attempt_id"], "rejected", reason="stale_session", words="The session is old.")
    assert (await agents.put_attempt("rover-01", goal))["state"] == "rejected"
    assert await agents.get_attempt("rover-01", "m12.r3.t8.a1") == (None, None)
    answer = await agents.cancel("rover-01", {"schema": "hive.cancel/v1", "cancel_id": "can-1", "attempt_id": goal["attempt_id"], "words": "Stop."})
    assert answer["result"] == "canceling"
    assert [c[0] for c in agents.calls] == ["put_attempt", "put_attempt", "get_attempt", "cancel"]


async def test_fake_agents_refuse_a_bad_page_and_can_be_broken():
    agents = FakeAgents()
    with pytest.raises(pages.BadMessage):
        await agents.put_attempt("rover-01", {"schema": "hive.goal/v1"})
    agents.break_("rover-01")
    with pytest.raises(AgentUnreachable):
        await agents.put_attempt("rover-01", build.goal())
    agents.fix("rover-01")
    agents.conflicts.add(build.goal()["attempt_id"])
    with pytest.raises(AgentConflict):
        await agents.put_attempt("rover-01", build.goal())


async def test_fake_agents_refuse_a_bad_answer_from_the_test_table():
    agents = FakeAgents()
    agents.statuses["m12.r3.t8.a1"] = {"schema": "hive.status/v1"}
    with pytest.raises(pages.BadMessage):
        await agents.put_attempt("rover-01", build.goal())


async def test_fake_world_answers_every_field_of_every_service():
    world = FakeWorld()
    for service in ("query", "coverage", "can_see", "propose_pose", "write_plan", "match", "run_filter", "open_mission", "close_mission"):
        wanted = {name for _, name in srv_fields(service)[1]}
        request = {name: None for _, name in srv_fields(service)[0]}
        assert set(await world.call(service, request)) == wanted


async def test_fake_world_lays_answers_over_the_default_and_repeats_the_last():
    world = FakeWorld()
    world.answers["coverage"] = [{"seen_share": 0.5}, {"seen_share": 1.0, "answer": {"code": "no_mission"}}]
    request = {"zone": "", "corners": [], "grow_m": 0, "except_names": [], "seen_after": 0}
    first = await world.call("coverage", request)
    second = await world.call("coverage", request)
    third = await world.call("coverage", request)
    assert first["seen_share"] == 0.5 and first["answer"]["code"] == "ok"
    assert second["answer"]["code"] == "no_mission" and second["answer"]["map_session"] == "m12.s1"
    assert third == second
    world.answers["coverage"] = lambda req: {"is_clear": req["zone"] == "pad"}
    assert (await world.call("coverage", request | {"zone": "pad"}))["is_clear"] is True


async def test_fake_world_refuses_a_request_with_a_wrong_field_and_can_be_down():
    world = FakeWorld()
    with pytest.raises(ValueError, match="coverage"):
        await world.call("coverage", {"zone": ""})
    world.down = True
    with pytest.raises(WorldDown):
        await world.call("close_mission", {"mission_id": "m12"})


def test_fake_world_checks_the_rows_it_publishes():
    world = FakeWorld()
    world.publish_row(build.row(1, "executive_started"))
    world.snapshot()
    assert [c[0] for c in world.calls] == ["publish_row", "snapshot"] and len(world.rows) == 1
    with pytest.raises(pages.BadMessage):
        world.publish_row({"schema": "hive.log_event/v1"})


async def test_fake_models_answer_in_order_and_refuse_a_call_nobody_prepared():
    models = FakeModels([ModelAnswer("answered", text="a"), ModelAnswer("quiet")])
    ask = ModelAsk(job="planner", messages=[])
    assert (await models.ask(ask)).text == "a"
    assert (await models.ask(ask)).result == "quiet"
    with pytest.raises(AssertionError, match="planner"):
        await models.ask(ask)
    assert [c[1] for c in models.calls] == [ask, ask, ask]


def test_fake_slots_hold_a_slot_for_every_job_and_can_be_emptied():
    slots = FakeSlots()
    assert {s["job"] for s in slots.all()} == set(pages.values("executive:model_job"))
    assert slots.slot("planner")["job"] == "planner"
    assert slots.slot("planner", "rover-01") == slots.slot("planner")  # it has none of its own
    assert FakeSlots([]).slot("planner") is None


# the state


def attempt(attempt_id: str, state: str, robot_id: str = "rover-01") -> AttemptRec:
    _, version, task_id, _ = ids.parse_attempt_id(attempt_id)
    return AttemptRec(attempt_id, task_id, robot_id, version, "task", {}, 0.0, state=state)


def test_live_attempt_finds_the_first_one_that_may_still_run():
    view = MissionView()
    assert view.live_attempt() is None
    view.attempts["m12.r1.t1.a1"] = attempt("m12.r1.t1.a1", "completed")
    view.attempts["m12.r1.t2.a1"] = attempt("m12.r1.t2.a1", "unknown", "mule-01")
    view.attempts["m12.r1.t3.a1"] = attempt("m12.r1.t3.a1", "working")
    assert view.live_attempt().attempt_id == "m12.r1.t2.a1"
    assert view.live_attempt("rover-01").attempt_id == "m12.r1.t3.a1"
    assert view.live_attempt("drone-01") is None


def test_held_grants_count_while_held_or_revoking_only():
    view = MissionView()
    view.grants["motion-1"] = GrantRec("motion-1", "motion", "rover-01", "a", 0.0, state="back")
    assert view.held("motion") is None
    view.grants["motion-2"] = GrantRec("motion-2", "motion", "rover-01", "a", 0.0, state="revoking")
    assert view.held("motion").grant_id == "motion-2"
    assert view.held("mule_deck") is None


def test_next_attempt_number_counts_under_the_newest_plan_version():
    view = MissionView(plan={"plan_version": 2})
    assert view.next_attempt_number("t4") == 1
    for a in ("m12.r1.t4.a1", "m12.r2.t4.a1", "m12.r2.t4.a2", "m12.r2.t5.a1"):
        view.attempts[a] = attempt(a, "failed")
    assert view.next_attempt_number("t4") == 3
    assert view.next_attempt_number("t9") == 1


# Fleet.ready

NOW = 100.0


def fleet_of(robot_id: str = "rover-01", **robot) -> Fleet:
    state = RobotNow(robot_id, record=build.record(robot_id), heartbeat=build.heartbeat(robot_id), heartbeat_mono=NOW - 0.5,
                     gateway=build.gateway(robot_id), gateway_mono=NOW - 0.1)
    for key, value in robot.items():
        setattr(state, key, value)
    return Fleet(robots={robot_id: state})


@pytest.fixture
def m():
    return Margins(build.margins())


@pytest.mark.parametrize("robot_id", ROBOTS)
def test_a_good_robot_is_ready(robot_id, m):
    assert fleet_of(robot_id).ready(robot_id, NOW, m) is None


def test_not_ready_without_a_record(m):
    assert "not known" in Fleet().ready("rover-01", NOW, m)
    assert "not known" in fleet_of(record=None).ready("rover-01", NOW, m)


def test_not_ready_when_the_record_is_not_live(m):
    assert "not live" in fleet_of(record=build.record("rover-01", state="calibrating")).ready("rover-01", NOW, m)


def test_not_ready_with_no_commands(m):
    assert "no commands" in fleet_of(record=build.record("rover-01", no_commands=True)).ready("rover-01", NOW, m)


def test_not_ready_without_gateway_state_or_with_a_bad_link(m):
    assert "no state" in fleet_of(gateway=None).ready("rover-01", NOW, m)
    lost = build.gateway("rover-01", link={"state": "lost"})
    assert "link to rover-01 is lost" in fleet_of(gateway=lost).ready("rover-01", NOW, m)


def test_not_ready_when_latched(m):
    fleet = fleet_of(gateway=build.gateway("rover-01", latched=True))
    assert fleet.latched("rover-01") and not Fleet().latched("rover-01")
    assert "re-armed" in fleet.ready("rover-01", NOW, m)


def test_not_ready_when_someone_else_drives(m):
    assert "mode is pilot" in fleet_of(gateway=build.gateway("rover-01", mode="pilot")).ready("rover-01", NOW, m)
    assert "mode is manual" in fleet_of(heartbeat=build.heartbeat("rover-01", mode="manual")).ready("rover-01", NOW, m)


def test_not_ready_without_a_heartbeat_or_with_a_silent_agent(m):
    assert "no heartbeat" in fleet_of(heartbeat=None).ready("rover-01", NOW, m)
    limit = m.number("M-agent-silent", "rover-01")
    assert fleet_of(heartbeat_mono=NOW - limit + 0.1).ready("rover-01", NOW, m) is None
    assert "silent" in fleet_of(heartbeat_mono=NOW - limit).ready("rover-01", NOW, m)


def test_the_silence_limit_of_a_robot_wins():
    page = build.margins()
    page["values"].append({"margin": "M-agent-silent", "value": 1.0, "robot_id": "rover-01", "from": "x"})
    assert "silent" in fleet_of(heartbeat_mono=NOW - 2).ready("rover-01", NOW, Margins(page))


def test_not_ready_after_a_failed_model_check(m):
    check = {"job": "decide", "model_id": "x", "at": 1798111801.2, "passed": False, "words": "The service no longer lists this name."}
    beat = build.heartbeat("rover-01", model_checks=[check])
    assert "no longer lists" in fleet_of(heartbeat=beat).ready("rover-01", NOW, m)
    assert fleet_of(heartbeat=build.heartbeat("rover-01", model_checks=[check | {"passed": True}])).ready("rover-01", NOW, m) is None


def test_not_ready_with_a_quiet_model(m):
    assert "does not answer" in fleet_of(heartbeat=build.heartbeat("rover-01", model_state="quiet")).ready("rover-01", NOW, m)
    assert fleet_of(heartbeat=build.heartbeat("rover-01", model_state="slow")).ready("rover-01", NOW, m) is None


def test_a_drone_on_the_ground_needs_fit_failsafes_and_a_passed_preflight(m):
    gateway = build.gateway("drone-01")
    gateway["drone"]["failsafes_fit"] = False
    gateway["drone"]["misfits"] = ["COM_LOW_BAT_ACT"]
    assert "COM_LOW_BAT_ACT" in fleet_of("drone-01", gateway=gateway).ready("drone-01", NOW, m)
    gateway = build.gateway("drone-01")
    gateway["drone"]["preflight_ok"] = False
    gateway["drone"]["preflight_blocked"] = ["settings"]
    assert "settings" in fleet_of("drone-01", gateway=gateway).ready("drone-01", NOW, m)
    del gateway["drone"]["preflight_ok"]
    assert "preflight" in fleet_of("drone-01", gateway=gateway).ready("drone-01", NOW, m)


def test_a_drone_in_the_air_is_not_held_to_the_preflight(m):
    gateway = build.gateway("drone-01")
    gateway["drone"] |= {"landed_state": "in_air", "failsafes_fit": False, "misfits": ["X"]}
    assert fleet_of("drone-01", gateway=gateway).ready("drone-01", NOW, m) is None
