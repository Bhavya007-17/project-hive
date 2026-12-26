"""The parts of the mission player: the lines of the script, the join of a case, and the comparison."""

import pytest

from hive_common.pages import BadMessage

from hive_exec.clock import FakeClock
from hive_exec.errors import AgentConflict
from hive_exec.testing import build, script
from hive_exec.testing.compare import EARLY_S, LATE_S, Maps, Sent, expects, problems, same
from hive_exec.testing.player import Player
from hive_exec.testing.script import Line
from hive_exec.testing.shadow import RobotShadow, ScriptAgents, ScriptWorld

GOAL = {"schema": "hive.goal/v1", "attempt_id": "m12.r1.t1.a1", "robot_id": "rover-01", "kind": "task", "words": "Map the floor.",
        "sent_at": 1000.0}
ROW = {"schema": "hive.log_event/v1", "mission_id": "m12", "seq": 12, "at": 1000.0, "event": "proof", "task_id": "t1",
       "robot_id": "rover-01", "words": "The place of the rover is known."}


def line(n: int, t: float, carrier: str, body: dict, schema: str | None = None) -> Line:
    """A line that the Executive must send."""
    return Line(n, t, "executive.dispatch", "agent.accept", carrier, schema or body.get("schema"), body, f"note {n}")


def goal_line(n: int = 1, t: float = 100.0, **changed) -> Line:
    return line(n, t, "PUT /v1/attempts/m12.r1.t1.a1", GOAL | changed)


def row_line(n: int = 1, t: float = 100.0, **changed) -> Line:
    return Line(n, t, "executive.log", "app.events", "GET /api/exec/events", "hive.log_event/v1", ROW | changed, f"note {n}")


def goal(t: float = 100.0, index: int = 0, **changed) -> Sent:
    return Sent("goal", "m12.r1.t1.a1", GOAL | changed, t, index)


def row(t: float = 100.0, index: int = 0, **changed) -> Sent:
    return Sent("row", "proof t1 rover-01", ROW | changed, t, index)


def differences(theirs: dict, ours: dict, maps: Maps | None = None) -> list[str]:
    return same(goal_line(**theirs), goal(**ours), maps or Maps())


# The lines of the script


def test_the_good_mission_has_334_lines_and_ends_at_1200_3():
    lines = script.mission()
    assert (len(lines), lines[0].n, lines[-1].n, lines[-1].t) == (334, 1, 334, 1200.3)
    assert len([ln for ln in lines if expects(ln)]) == 105


def test_every_line_has_one_kind():
    by_number = {ln.n: ln for ln in script.mission()}
    assert [script.kind(by_number[n]) for n in (175, 176, 178, 180, 181)] == ["world", "expected", "answer", "input", "other"]


def test_an_expected_line_names_what_the_executive_must_send():
    by_number = {ln.n: ln for ln in script.mission()}
    assert [expects(by_number[n]) for n in (168, 176, 177, 179)] == [
        ("http", "POST /api/exec/mission/steps/t10/done"), ("row", "proof t10 mule-01"), ("goal", "m12.r1.t11.a1"),
        ("grant", "motion-5")]
    assert [expects(by_number[n]) for n in (175, 178, 180, 181)] == [None, None, None, None]


def test_a_call_of_the_executive_to_shared_perception_is_expected_and_one_of_a_robot_is_not():
    calls = [ln for ln in script.mission() if script.kind(ln) == "world" and script.is_call(ln)]
    own = [ln for ln in calls if ln.from_.startswith("executive.")]
    assert own and all(expects(ln)[0] == "world" for ln in own)
    assert all(expects(ln) is None for ln in calls if ln not in own)
    assert {script.service(ln) for ln in own} >= {"query", "write_plan", "match"}


def test_a_player_may_change_the_lines_it_reads():
    first = script.mission()
    first[40].body.clear()
    assert script.mission()[40].body


# The join of a case


@pytest.mark.parametrize("case_id", script.case_ids())
def test_a_case_plays_the_good_mission_up_to_its_line_and_counts_on_from_there(case_id, tmp_path):
    lines, good, joined = script.cases()[case_id], script.mission(), script.after(case_id)
    assert lines[:joined] == good[:joined]
    assert [ln.n for ln in lines] == list(range(1, len(lines) + 1))
    assert lines[joined:] != good[joined:len(lines)]
    assert Player(lines, tmp_path).good_until == joined


def test_the_cases_join_at_the_lines_of_the_file():
    assert {case_id: script.after(case_id) for case_id in ("stop-all", "two-boxes-fit", "battery-low")} == {
        "stop-all": 214, "two-boxes-fit": 130, "battery-low": 101}
    ends = {case_id: (len(lines), lines[-1].t) for case_id, lines in script.cases().items()}
    assert (ends["stop-all"], ends["model-silent"], ends["battery-low"]) == ((275, 1083.5), (274, 1738.3), (147, 727.8))


def test_the_good_mission_is_good_up_to_its_last_line(tmp_path):
    assert Player(script.mission(), tmp_path).good_until == 334


# Tolerances


def test_the_same_message_has_no_difference():
    assert differences({}, {}) == []


def test_every_field_counts_also_an_absent_one():
    assert differences({"needs": ["motion"]}, {}) == ['needs: missing, the script has ["motion"]']
    assert differences({}, {"needs": ["motion"]}) == ['needs: ["motion"], not in the script']
    assert differences({"kind": "observe"}, {}) == ['kind: "task", the script has "observe"']


@pytest.mark.parametrize(("late_s", "ours", "is_same"), [
    (0.0, 1001.5, True), (0.0, 998.5, True), (0.0, 1001.6, False), (0.0, 998.4, False),
    (-EARLY_S, 988.0, True), (-EARLY_S, 986.5, True), (-EARLY_S, 986.4, False),
    (-EARLY_S, 1000.0, True), (-EARLY_S, 994.0, False), (-EARLY_S, 1001.6, False)])
def test_a_time_of_the_executive_moves_with_the_sending_or_stays(late_s, ours, is_same):
    assert (same(goal_line(), goal(100.0 + late_s, sent_at=ours), Maps()) == []) is is_same


def test_a_right_that_has_run_out_already_is_a_difference():
    right = {"schema": "hive.grant/v1", "grant_id": "motion-1", "expires_mono_s": 18105.0}
    asked = line(1, 100.0, "PUT /v1/grants/motion-1", right)
    assert same(asked, Sent("grant", "motion-1", right | {"expires_mono_s": 18100.0}, 95.0, 0), Maps()) == []
    assert same(asked, Sent("grant", "motion-1", right | {"expires_mono_s": 18095.0}, 100.0, 0), Maps()) != []


@pytest.mark.parametrize(("after", "ours", "is_same"), [
    ("goal_sent", 1000.0 - EARLY_S, True), ("goal_sent", 1000.0 + LATE_S, True), ("goal_sent", 1000.0 - EARLY_S - 0.1, False),
    ("person_done", 998.5, True), ("person_done", 998.4, False), ("release_end", 996.0, False)])
def test_only_an_anchor_at_the_sending_of_a_goal_may_be_as_early_as_a_sending(after, ours, is_same):
    def proof(anchor_at):
        check = {"check": {"pred": "still", "fresh": {"after": after}}, "anchor_at": anchor_at}
        return {"message": {"schema": "hive.proof/v1", "attempt_id": "m12.r1.t1.a1", "checks": [check]}}

    assert (same(row_line(**proof(1000.0)), row(**proof(ours)), Maps()) == []) is is_same


@pytest.mark.parametrize(("ours", "is_same"), [(501.5, True), (498.5, True), (501.6, False), (498.4, False)])
def test_a_time_of_a_look_is_within_one_and_a_half_seconds(ours, is_same):
    assert (differences({"captured_at": 500.0}, {"captured_at": ours}) == []) is is_same


def test_a_difference_after_many_others_is_named_too():
    """The known differences of a case are held by their fields, so none may be dropped."""
    changed = {f"field_{index}": index for index in range(12)}
    _, different, _, _ = problems([goal_line(**changed)], [goal()], Maps(), {})
    assert all(f"{name}: missing" in different[0] for name in changed)


def test_a_path_is_compared_at_its_two_ends():
    def path(*points):
        return {"poses": [{"x_m": x, "y_m": y, "yaw_rad": yaw} for x, y, yaw in points]}

    theirs = path((0, 0, 0), (1, 0, 0), (2, 0, 0))
    assert differences(theirs, path((0.03, 0.03, 0.1), (5, 5, 3), (2, 0.05, -0.1))) == []
    assert differences(theirs, path((0, 0, 0), (2, 0, 0))) == []
    assert len(differences(theirs, path((0, 0.06, 0), (1, 0, 0), (2, 0, 0.11)))) == 2


@pytest.mark.parametrize(("ours", "is_same"), [(0.62, True), (0.58, True), (0.63, False), (0.57, False)])
def test_a_measured_value_is_within_two_hundredths(ours, is_same):
    assert (differences({"value": 0.6}, {"value": ours}) == []) is is_same


def test_any_other_number_is_exact():
    assert differences({"slow_after_s": 60}, {"slow_after_s": 60.0}) == []
    assert differences({"slow_after_s": 60}, {"slow_after_s": 61}) == ["slow_after_s: 61, the script has 60"]


def test_words_of_a_program_must_only_be_there_and_words_of_a_goal_are_exact():
    assert same(row_line(), row(words="Something else."), Maps()) == []
    assert same(row_line(), row(words=" "), Maps()) != []
    assert differences({}, {"words": "Map the floor"}) != []


def test_a_digest_is_new_in_every_run_and_stays_the_same_pair():
    maps = Maps()
    assert differences({"digest": "aa"}, {"digest": "11"}, maps) == []
    assert differences({"digest": "aa"}, {"digest": "11"}, maps) == []
    assert differences({"digest": "aa"}, {"digest": "22"}, maps) != []
    assert differences({"digest": "bb"}, {"digest": "11"}, maps) != []


def test_an_older_plan_is_named_by_the_pair_of_its_id():
    maps = Maps()
    assert differences({"plan_id": "m12-pl4"}, {"plan_id": "m12-pl7"}, maps) == []
    assert differences({"replaces": "m12-pl4"}, {"replaces": "m12-pl7"}, maps) == []
    assert differences({"replaces": "m12-pl4"}, {"replaces": "m12-pl8"}, maps) != []
    assert differences({"replaces": "m12-pl4"}, {"replaces": ""}, maps) != []


def test_only_the_budgets_that_the_line_lists_are_compared():
    both = [{"margin": "M-budget-look-again", "left": 1}, {"margin": "M-budget-look-repeat", "left": 2}]
    assert differences({"budgets_left": both[:1]}, {"budgets_left": both}) == []
    assert differences({"budgets_left": both}, {"budgets_left": [both[0], both[1] | {"left": 1}]}) != []


def test_the_state_page_may_show_the_arena_and_a_proof_and_nothing_else_more():
    state = {"schema": "hive.mission_state/v1", "state": "executing", "tasks": [{"task_id": "t1", "state": "done"}]}
    more = state | {"arena": {"verdict": "proved"}, "tasks": [{"task_id": "t1", "state": "done", "proof": {"verdict": "proved"}}]}
    asked = Line(1, 100.0, "executive.http", "app.state", "GET /api/exec/state", "hive.mission_state/v1", state, "")
    assert same(asked, Sent("state", "GET /api/exec/state", more, 100.0, 0), Maps()) == []
    assert same(asked, Sent("state", "GET /api/exec/state", more | {"ask": {}}, 100.0, 0), Maps()) == ["ask: {}, not in the script"]
    assert same(asked, Sent("state", "GET /api/exec/state", more | {"plan": {}}, 100.0, 0), Maps()) == ["plan: {}, not in the script"]


# The row for a click on Done, which the script does not count


def test_a_row_that_the_script_does_not_count_lowers_the_numbers_after_it():
    maps = Maps(hidden=[12, 40])
    assert [maps.shown(number) for number in (11, 13, 39, 41)] == [11, 12, 38, 39]
    assert same(row_line(seq=12), row(seq=13), maps) == []
    assert same(row_line(seq=12), row(seq=13), Maps()) == ["seq: 13, the script has 12"]
    assert same(row_line(seq=11), row(seq=11), maps) == []


def test_of_several_rows_with_one_key_the_one_with_the_number_of_the_script_is_meant():
    lines = [row_line(1, 100.0, seq=12), row_line(2, 100.0, seq=14)]
    sent = [row(100.0, 0, seq=12), row(100.0, 1, seq=13), row(100.0, 2, seq=15)]
    missing, different, extra, compared = problems(lines, sent, Maps(hidden=[14]), {})
    assert (missing, different, extra, compared) == ([], [], [], 2)


def test_in_battery_low_the_latch_during_the_covered_step_is_not_counted(tmp_path):
    lines = script.cases()["battery-low"]
    player = Player(lines, tmp_path)
    step = {"event": "person_step", "task_id": "t20"}
    for index, published in enumerate([step | {"seq": 28}, {"event": "stop_seen", "robot_id": "drone-01", "seq": 29},
                                       step | {"seq": 30, "operator_name": "Kim"}]):
        player.sent.append(Sent("published", "", published, 600.0, index))
    assert player._latched_meanwhile("t20", 29, 680.8) == [29]
    assert player._latched_meanwhile("t2", 29, 680.8) == []


# Missing, different and extra


def test_a_missing_and_an_extra_message_are_both_found():
    lines = [goal_line(1, 100.0), line(2, 101.0, "PUT /v1/grants/motion-1", {"schema": "hive.grant/v1", "grant_id": "motion-1"})]
    cancel = Sent("cancel", "m12.r1.t1.a1", {"schema": "hive.cancel/v1"}, 100.5, 1)
    missing, different, extra, compared = problems(lines, [goal(100.0, 0), cancel], Maps(), {})
    assert compared == 1 and different == []
    assert missing == ["n 2 t 101.0 grant motion-1: note 2"]
    assert extra == ["t 100.5 cancel m12.r1.t1.a1: no line of the script expects it"]


def test_a_message_is_found_from_twelve_seconds_before_to_one_and_a_half_after_its_line():
    for sent_at, found in ((100.0 - EARLY_S, True), (100.0 + LATE_S, True), (100.0 - EARLY_S - 0.1, False), (100.0 + LATE_S + 0.1, False)):
        missing, _, extra, _ = problems([goal_line(1, 100.0), goal_line(2, 300.0, kind="observe")],
                                        [goal(sent_at, 0, sent_at=1000.0), goal(300.0, 1, kind="observe")], Maps(), {})
        assert (missing == [], extra == []) == (found, found)


def test_a_renewed_right_and_a_repeated_session_are_no_extra_and_a_first_one_is():
    grant = {"schema": "hive.grant/v1", "grant_id": "motion-1"}
    lines = [line(1, 100.0, "PUT /v1/grants/motion-1", grant), goal_line(2, 110.0)]
    sent = [Sent("grant", "motion-1", grant, 100.0, 0), Sent("grant", "motion-1", grant, 101.0, 1), goal(110.0, 2)]
    assert problems(lines, sent, Maps(), {})[:3] == ([], [], [])
    first = [*sent, Sent("grant", "motion-2", grant, 102.0, 3)]
    assert problems(lines, first, Maps(), {})[2] == ["t 102.0 grant motion-2: no line of the script expects it"]


def test_what_comes_after_the_last_line_of_the_script_is_not_judged():
    late = Sent("goal", "m12.r1.t2.a1", GOAL, 100.5, 1)
    assert problems([goal_line(1, 100.0)], [goal(100.0, 0), late], Maps(), {})[2] == []


def test_commands_to_one_robot_keep_the_order_of_the_script():
    grant = {"schema": "hive.grant/v1", "grant_id": "motion-1"}
    lines = [goal_line(1, 100.0), line(2, 100.5, "PUT /v1/grants/motion-1", grant), goal_line(3, 200.0, kind="observe")]
    sent = [Sent("grant", "motion-1", grant, 100.0, 0), goal(100.0, 1), goal(200.0, 2, kind="observe")]
    robot_of = {0: "rover-01", 1: "rover-01", 2: "rover-01"}
    different = problems(lines, sent, Maps(), robot_of)[1]
    assert len(different) == 1 and "sent before goal m12.r1.t1.a1 of line 1" in different[0]
    assert problems(lines, sent, Maps(), {0: "rover-01", 1: "mule-01", 2: "mule-01"})[1] == []


def test_a_line_of_the_same_moment_does_not_hide_a_wrong_order():
    grant = {"schema": "hive.grant/v1", "grant_id": "motion-1"}
    lines = [goal_line(1, 100.0), line(2, 101.0, "PUT /v1/grants/motion-1", grant), line(3, 101.0, "PUT /v1/attempts/m12.r1.t2.a1", GOAL)]
    sent = [Sent("goal", "m12.r1.t2.a1", GOAL, 100.5, 0), goal(100.6, 1), Sent("grant", "motion-1", grant, 100.7, 2)]
    different = problems(lines, sent, Maps(), dict.fromkeys(range(3), "rover-01"))[1]
    assert len(different) == 1 and "n 3 t 101.0 goal m12.r1.t2.a1: sent before goal m12.r1.t1.a1 of line 1" in different[0]


# The agents behind the script


def agents(note=None) -> ScriptAgents:
    return ScriptAgents([], FakeClock(), {"rover-01": RobotShadow("rover-01")}, *([note] if note else []))


async def test_every_command_names_its_robot_also_when_its_page_does_not(tmp_path):
    """Else a cancel or a revoke is not compared in the order of the commands to its robot."""
    player = Player(script.mission(), tmp_path)
    played = agents(player._note)
    await played.put_grant("rover-01", build.example("executive", "grant--rover-moves"))
    await played.revoke("rover-01", "motion-7")
    await played.cancel("rover-01", build.example("executive", "cancel--operator-stopped"))
    await played.answer("rover-01", build.example("executive", "answer--drone-looked"))
    assert [made.kind for made in player.sent] == ["grant", "revoke", "cancel", "answer"]
    assert set(player.robot_of.values()) == {"rover-01"}


async def test_an_agent_refuses_what_does_not_fit_its_page():
    for send, page in (("put_attempt", "goal--grip"), ("cancel", "cancel--operator-stopped"), ("answer", "answer--drone-looked"),
                       ("put_grant", "grant--motion-tests"), ("put_session", "session--running")):
        with pytest.raises(BadMessage):
            await getattr(agents(), send)("rover-01", build.example("executive", page) | {"extra": 1})


async def test_an_answer_with_the_same_id_and_another_text_is_a_conflict():
    played, answer = agents(), build.example("executive", "answer--drone-looked")
    await played.answer("rover-01", answer)
    await played.answer("rover-01", answer)
    with pytest.raises(AgentConflict):
        await played.answer("rover-01", answer | {"attempt_id": "m12.r1.t99.a1"})


async def test_a_fault_that_the_engine_survives_is_a_difference(tmp_path, monkeypatch):
    lines = [ln for ln in script.mission() if ln.t <= 60.0]
    monkeypatch.setattr("hive_exec.track.on_beat", _broken)
    result = await Player(lines, tmp_path).play()
    assert any("AgentBeat failed: ZeroDivisionError" in problem for problem in result.different)


async def _broken(*_) -> None:
    raise ZeroDivisionError("a bug")


# The robot behind the script


def flown(page: str, **body) -> Line:
    return Line(1, 10.0, "agent.reflex", "network.drone-link", "", page, {"attempt_id": "m12.r1.t3.a1"} | body, "")


@pytest.mark.parametrize("late", [False, True])  # the goal of the Executive may come after the take-off of the script
def test_a_drone_is_in_the_air_from_its_take_off_to_the_next_feed_of_the_script(late):
    """The question to the lead waits for the landing (rule L). It cannot wait for a drone that the feed shows on the floor."""
    shadow, takes_off = RobotShadow("drone-01"), flown("hive.flight_command/v1", kind="take_off")
    landed = {"landed_state": "on_ground", "armed": False}
    shadow.feed["drone"] |= landed
    if late:
        shadow.take(takes_off)
        assert shadow.gateway(10.0)["drone"]["landed_state"] == "on_ground"
    shadow.take(flown("hive.status/v1", state="working", at=10.0))
    if not late:
        shadow.take(takes_off)
    shadow.take(flown("hive.status/v1", state="completed", at=20.0))
    assert shadow.gateway(21.0)["drone"] | {"landed_state": "in_air", "armed": True} == shadow.gateway(21.0)["drone"]
    shadow.take(flown("hive.gateway_state/v1", **build.gateway("drone-01") | {"drone": landed}))
    shadow.take(flown("hive.status/v1", state="completed", at=30.0))
    assert shadow.gateway(31.0)["drone"] == landed


def test_a_shadow_lists_a_right_from_the_grant_to_the_revoke():
    shadow = RobotShadow("rover-01")
    shadow.granted("motion-3")
    shadow.granted("motion-3")
    assert shadow.heartbeat(10.0)["grants_held"] == ["motion-3"]
    shadow.gave_back("motion-3")
    assert shadow.heartbeat(11.0)["grants_held"] == []


def test_a_shadow_with_an_open_attempt_lists_its_right_to_move_until_the_attempt_is_over():
    shadow = RobotShadow("mule-01")
    shadow.granted("motion-10")
    shadow.statuses["m12.r1.t16.a1"] = {"attempt_id": "m12.r1.t16.a1", "state": "working"}
    shadow.gave_back("motion-10")
    assert shadow.heartbeat(10.0)["grants_held"] == ["motion-10"]


def test_a_shadow_cannot_speak_of_a_goal_that_it_does_not_have():
    shadow = RobotShadow("rover-01")
    status = Line(1, 10.0, "agent.accept", "executive.track", "GET /v1/events", "hive.status/v1",
                  {"attempt_id": "m12.r1.t1.a1", "state": "working"}, "")
    assert shadow.waits(status)
    shadow.needs["m12.r1.t1.a1"] = ["motion"]
    assert shadow.waits(status)
    shadow.granted("motion-1")
    assert not shadow.waits(status)


# The shared perception behind the script


def world_at(t: float, tmp_path) -> ScriptWorld:
    """Shared perception in two-boxes-fit, with all lines up to t. The rover stops in front of box_17 at 592.8 and looks at 594.0."""
    world = ScriptWorld(script.cases()["two-boxes-fit"], FakeClock(t=t), tmp_path)
    for ln in world.lines:
        if ln.t <= t and script.kind(ln) == "world":
            world.hear(ln)
    return world


async def test_the_store_knows_the_newest_look_at_a_box_and_who_took_it(tmp_path):
    question = {"question": "find_object", "name": "box_17", "object_class": "box", "color": "", "size": "", "relation": "", "other": "",
                "max_age_s": 600, "min_confidence": 0}
    box = (await world_at(594.5, tmp_path).call("query", question))["objects"][0]
    look = next(belief for belief in box["beliefs"] if belief["property"] == "class")
    assert (look["observation_ids"][0], look["captured_at"], look["seen_by"][0]) == ("o574", 1798114194.0, "rover-01")
    assert (box["pose"]["sigma_x_m"], box["lidar_points"]) == (0.01, 212)


def test_the_frame_keeper_shows_a_robot_at_its_place_from_its_arrival_on(tmp_path):
    """Else the arrival comes with the look that must follow it, and nothing can prove that the robot is there."""
    world = world_at(592.0, tmp_path)
    before, arrival, after = (_place(world, t) for t in (592.0, 593.0, 594.0))
    assert before == (1.5, 0, 1798114192.0)
    assert arrival == (1.6, -0.63, 1798114192.8)
    assert after == (1.6, -0.63, 1798114194.0)


def _place(world: ScriptWorld, t: float) -> tuple[float, float, float]:
    world.clock.set(t)
    pose = world.keeper(["rover-01"])[0].pose
    return pose["pose"]["x_m"], pose["pose"]["y_m"], pose["captured_at"]
