"""The one command on the made-up tiny robot, with a stand-in for the step that sets up the skills."""

import json
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from hive_common import pages

import hive_models.clean_copy
from hive_composer import compose, level, library, shapes
from hive_composer.outputs.gap_report import stops
from hive_composer.sandbox import setups
from hive_composer.service import work

from .robots import made_up
from .test_level import BOTH, tried
from .test_level import match as a_match

NETWORK = {"rover-01": {"host_name": "rover-01.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11}}


@pytest.fixture(autouse=True)
def no_scanner(monkeypatch):
    monkeypatch.setattr(hive_models.clean_copy, "scan", lambda program, folder: [])


def order(name="silent_lidar", **changed):
    message = made_up.message(name, Path("."))
    return work.Order(**{"run_id": "c1", "robot_id": message["robot_id"], "version": 1, "intake": message} | changed)


def nothing_granted(facts, matches, description, library, cards, join, gaps, margins):
    robot_id = description["robot_id"]
    part = {
        "id": f"{robot_id}/base",
        "kind": "base",
        "frame": f"{robot_id.replace('-', '_')}/base_link",
        "what": "The base.",
    }
    return {"parts": [part], "skills": [], "limits": [], "cannot": [], "gaps": gaps}


def settings(**changed):
    given = {
        "program": Path("betterleaks"),
        "network": NETWORK,
        "drafts": True,
        "fetcher": made_up.fetcher,
        "configure": nothing_granted,
        "setups": lambda *given: [],
        "now": lambda: 1.0,
    }
    return compose.Settings(**given | changed)


def test_the_five_files_pass_their_formats_and_belong_together(tmp_path):
    built, extra = compose.compose(order(), tmp_path / "work", settings())
    assert pages.errors(built.package, "hive.package/v1") == []
    assert built.package["join"]["may_command"] is False and built.package["skills"] == []
    with pytest.raises(work.NotRead, match="no person has approved"):
        work.check(built, order())  # drafts never reach a person through the service
    approved = work.Built(built.package, built.graph, built.plan, built.bundle, built.matches | {"drafts": False})
    assert work.check(approved, order())
    ids = {gap["id"] for gap in built.package["gaps"]}
    assert "compose.ros_distro" in ids
    compose.write(tmp_path / "out", built, extra)
    assert json.loads((tmp_path / "out/package.json").read_text(encoding="utf-8")) == built.package


@pytest.mark.parametrize(
    "given, said, changed",
    [
        (order(), "no address for rover-01", {"network": {}}),
    ],
)
def test_a_step_that_cannot_go_on_stops_with_a_sentence(given, said, changed, tmp_path):
    with pytest.raises(work.NotRead, match=said):
        compose.compose(given, tmp_path, settings(**changed))


def test_a_mistake_of_a_program_is_not_told_as_something_about_the_files(tmp_path):
    with pytest.raises(ValueError, match="invalid literal"):
        compose.compose(order(), tmp_path, settings(configure=lambda *given: int("no number")))


def test_a_bad_order_stops_with_its_step_and_its_first_error(tmp_path):
    wrong = order()
    wrong.intake["inputs"][0]["commit"] = "main"
    with pytest.raises(work.NotRead, match="The step 'read' stopped: .*commit"):
        compose.compose(wrong, tmp_path, settings())


def test_the_command_writes_why_it_stopped(tmp_path, monkeypatch):
    monkeypatch.delenv("BETTERLEAKS", raising=False)
    (tmp_path / "order.json").write_text(json.dumps(order().__dict__), encoding="utf-8")
    assert compose.main([str(tmp_path)]) == 3
    assert "BETTERLEAKS" in (tmp_path / "out/stopped.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(made_up.ROBOTS))
def test_the_made_up_robots_end_in_a_package_or_say_why_not(name, tmp_path):
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    message = made_up.message(name, uploads)
    robot_id = message["robot_id"]
    given = work.Order("c1", robot_id, 1, message)
    network = {robot_id: {"host_name": f"{robot_id}.hive.lan", "ip": "10.42.0.20", "ros_domain_id": 20}}
    try:
        built, extra = compose.compose(
            given, tmp_path / "work", settings(network=network, uploads=uploads, fetcher=made_up.fetcher)
        )
    except work.NotRead as stopped:
        print(name, "stopped:", stopped)
        assert str(stopped)
        return
    print(
        name, built.package["body"], built.package["join"]["may_command"], [s["id"] for s in built.package["streams"]]
    )
    assert pages.errors(built.package, "hive.package/v1") == []
    assert not built.package["join"]["may_command"] or built.package["join"]["stop"]["trigger"].startswith("Hive's own stop")


def started_folder(tmp_path, monkeypatch):
    """A run folder that `main` can start in: the order, and the two settings from the environment."""
    (tmp_path / "order.json").write_text(json.dumps(order().__dict__), encoding="utf-8")
    (tmp_path / "network.json").write_text(json.dumps(NETWORK), encoding="utf-8")
    monkeypatch.setenv("BETTERLEAKS", "betterleaks")
    monkeypatch.setenv("HIVE_COMPOSER_NETWORK", str(tmp_path / "network.json"))
    return tmp_path


def test_a_second_run_in_the_same_folder_starts_without_the_old_work(tmp_path, monkeypatch):
    folder = started_folder(tmp_path, monkeypatch)
    (folder / "work/code1").mkdir(parents=True)
    (folder / "work/code1/old.py").write_text("old", encoding="utf-8")
    seen = []

    def look(given, place, settings):
        seen.append(place.exists())
        raise work.NotRead("enough")

    monkeypatch.setattr(compose, "compose", look)
    assert compose.main([str(folder)]) == 3
    assert seen == [False]


A_SETUP = setups.Setup((setups.Start("made_up/bringup.launch.py", {}),))
LISTED = [{"setup_id": A_SETUP.setup_id, "title": A_SETUP.title}]


def test_several_setups_are_no_stopped_step(tmp_path):
    def pick(*given):
        raise setups.Several([A_SETUP])

    with pytest.raises(setups.Several):
        compose.compose(order(), tmp_path, settings(setups=pick))


def test_several_setups_are_written_for_the_person_to_pick(tmp_path, monkeypatch):
    def pick(given, place, settings):
        raise setups.Several([A_SETUP])

    folder = started_folder(tmp_path, monkeypatch)
    monkeypatch.setattr(compose, "compose", pick)
    assert compose.main([str(folder)]) == 0
    assert json.loads((folder / "out/setups.json").read_text(encoding="utf-8")) == LISTED


def test_the_picked_setup_is_handed_to_the_sandbox_with_a_file_that_outlives_the_work_folder(tmp_path):
    seen = []

    def jobs(message, taken, cleaned, picked, known):
        seen.append((picked, known))
        return []

    built, _ = compose.compose(order(setup_id="s1"), tmp_path / "work", settings(setups=jobs))
    assert seen == [("s1", tmp_path / "setups.json")]
    assert "compose.launch_files" not in {gap["id"] for gap in built.package["gaps"]}


def test_the_gaps_of_configure_take_the_place_of_those_it_was_given(tmp_path):
    seen = {}

    def only_its_own(facts, matches, description, library, cards, join, gaps, margins):
        seen.update(cards=cards, join=join, handed=[gap["id"] for gap in gaps])
        made = nothing_granted(facts, matches, description, library, cards, join, gaps, margins)
        return made | {"gaps": []}

    built, _ = compose.compose(order(), tmp_path, settings(configure=only_its_own))
    assert seen["handed"] and seen["join"]["schema"] == "hive.join_record/v1" and isinstance(seen["cards"], list)
    assert not set(seen["handed"]) & {gap["id"] for gap in built.package["gaps"]}


SLOW = """
import pathlib, sys, time
from hive_composer import compose

def slow(order, place, settings):
    try:
        (place.parent / "started").touch()
        time.sleep(60)
    finally:
        (place.parent / "cleaned").touch()

compose.compose = slow
sys.exit(compose.main([sys.argv[1]]))
"""


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a program without a signal")
def test_sigterm_ends_the_run_through_its_finally_blocks(tmp_path, monkeypatch):
    folder = started_folder(tmp_path, monkeypatch)
    program = subprocess.Popen([sys.executable, "-c", SLOW, str(folder)])
    try:
        for _ in range(300):
            if (folder / "started").exists():
                break
            time.sleep(0.1)
        program.terminate()
        assert program.wait(timeout=10) == 143
    finally:
        program.kill()
    assert (folder / "cleaned").exists()


def with_ros(distro):
    return {"rover-01": NETWORK["rover-01"] | {"ros_distro": distro}}


def test_the_ros_of_the_network_settings_is_handed_to_the_match(tmp_path, monkeypatch):
    seen = []
    real = compose.find.match
    monkeypatch.setattr(
        compose.find, "match", lambda *given, **named: seen.append(named.get("ros_distro")) or real(*given, **named)
    )
    built, _ = compose.compose(order(), tmp_path, settings(network=with_ros("humble")))
    assert "humble" in seen
    assert "compose.ros_distro" not in {gap["id"] for gap in built.package["gaps"]}


def test_without_a_ros_in_the_settings_the_bundle_says_why_no_driver_is_proven(tmp_path):
    built, _ = compose.compose(order(), tmp_path, settings())
    assert "compose.ros_distro" in {gap["id"] for gap in built.package["gaps"]}
    assert any("ROS distribution" in warning["says"] for warning in built.bundle["warnings"])


SENSORS = [("usb_cam", "usb_cam_node_exe", "sensor.usb_cam_image"), ("rplidar_ros", "rplidar_composition", "sensor.rplidar_scan"),
           ("realsense2_camera", "realsense2_camera_node", "sensor.realsense_depth")]


@pytest.mark.parametrize("sensors", [SENSORS, *([one] for one in SENSORS)])
def test_the_released_driver_of_a_sensor_does_not_stop_the_run(sensors, tmp_path):
    """Only the launch file of the robot names such a driver. None of its topics stands in the code of the robot."""

    def fetch(repo, commit, folder):
        made_up.fetcher(repo, commit, folder)
        nodes = "".join(f'Node(package="{package}", executable="{program}", name="{package}"),\n' for package, program, _ in sensors)
        depends = "".join(f"<exec_depend>{package}</exec_depend>\n" for package, *_ in sensors)
        for name, before, new in [("launch/tern.launch.py", "        Node(package=\"tern_base\"", nodes),
                                  ("package.xml", "</package>", depends)]:
            file = folder / "tern_base" / name
            file.write_text(file.read_text("utf-8").replace(before, new + before), "utf-8")

    given = settings(network=with_ros("jazzy"), fetcher=fetch, configure=None)
    built, _ = compose.compose(order(), tmp_path / "work", given)
    assert pages.errors(built.package, "hive.package/v1") == []
    assert {brick for *_, brick in sensors} <= {match["brick"] for match in built.matches["matches"]}
    assert built.package["streams"] and all(fact["sources"] for fact in built.package["facts"])


PUBLIC = frozenset({made_up.ADDRESS + "silent_lidar"})


def meaning_gap(built):
    said = [gap["text"] for gap in built.package["gaps"] if gap["id"] == "compose.meaning"]
    return said[0] if said else ""


def test_private_code_goes_to_no_model_and_the_gap_says_so(tmp_path, monkeypatch):
    async def never(*given, **named):
        raise AssertionError("private code must not reach a model")

    monkeypatch.setattr(compose.meaning, "add", never)
    built, _ = compose.compose(order(), tmp_path, settings(client=object(), models={}))
    assert "not on the list of public code" in meaning_gap(built)


def test_public_code_is_searched_by_meaning(tmp_path, monkeypatch):
    seen = []

    async def add(matches, facts, library, body, folders, public, *rest, **named):
        seen.append(public)
        return matches

    monkeypatch.setattr(compose.meaning, "add", add)
    built, _ = compose.compose(order(), tmp_path, settings(public=PUBLIC, client=object(), models={}))
    assert seen == [PUBLIC] and meaning_gap(built) == ""


def test_a_campus_that_does_not_answer_is_a_gap_in_the_bundle_and_no_stop(tmp_path, monkeypatch):
    async def add(*given, **named):
        raise compose.Stopped("the model did not answer: no route")

    monkeypatch.setattr(compose.meaning, "add", add)
    built, _ = compose.compose(order(), tmp_path, settings(public=PUBLIC, client=object(), models={}))
    assert "no route" in meaning_gap(built)
    assert any("no route" in warning["says"] for warning in built.bundle["warnings"])


def test_the_made_up_px4_drone_ends_in_a_package_of_a_multirotor(tmp_path):
    """Finish line point 3, the drone: the parameter file is made up (tests/drone), so is the code (tests/robots/made_up)."""
    message = made_up.message("gray_camera_drone", tmp_path)
    network = {"drone-01": {"host_name": "drone-01.hive.lan", "ip": "10.42.0.20", "ros_domain_id": 20}}
    built, extra = compose.compose(
        work.Order("c1", "drone-01", 1, message),
        tmp_path / "work",
        settings(network=network, uploads=tmp_path, fetcher=made_up.fetcher),
    )
    assert built.package["body"] == "multirotor" and built.package["join"]["may_command"] is False
    assert pages.errors(built.package, "hive.package/v1") == []
    handed = {one["content_hash"] for one in message["inputs"] if "content_hash" in one}
    assert handed <= {one.get("content_hash") for one in built.package["inputs"]}
    read = [
        one for one in extra["facts.json"]["facts"] if one["value"] == "COM_DL_LOSS_T" or "COM_DL_LOSS_T" in str(one)
    ]
    assert read, "no fact of the made-up parameter file"


def l2_match():
    return level.decide(a_match(tried("structure", False), tried("meaning"), **BOTH) | {"part": "base"})


def answer(question, said, at=5.0):
    return {"question": question, "answer": said, "by": "Tester", "at": at}


def test_a_confirmed_l2_match_binds_and_is_not_asked_again():
    matches = {"matches": [l2_match()]}
    (question,) = compose.questions(matches, ())
    after = compose.confirmed(matches, (answer(question, "confirm"),))
    assert shapes.binds(after["matches"][0]) and after["matches"][0]["confirmed"] == {"by": "Tester", "at": 5.0}
    assert compose.questions(after, (answer(question, "confirm"),)) == []


def test_a_rejected_l2_match_does_not_bind_and_is_not_asked_again():
    matches = {"matches": [l2_match()]}
    (question,) = compose.questions(matches, ())
    said = (answer(question, "confirm"), answer(question, "reject", 6.0))  # the last answer counts
    after = compose.confirmed(matches, said)
    assert not shapes.binds(after["matches"][0]) and compose.questions(after, said) == []


def test_an_answer_about_something_else_binds_nothing():
    matches = {"matches": [l2_match()]}
    (question,) = compose.questions(matches, ())
    other = (answer(question | {"asks": "Is /other the base.velocity_command of the base?"}, "confirm"),)
    assert not shapes.binds(compose.confirmed(matches, other)["matches"][0])
    assert len(compose.questions(matches, other)) == 1


def test_a_yes_does_not_count_for_another_brick_at_the_same_place():
    matches = {"matches": [l2_match()]}
    (question,) = compose.questions(matches, ())
    other = {"matches": [matches["matches"][0] | {"brick": "base.another_brick"}]}
    assert len(compose.questions(other, (answer(question, "confirm"),))) == 1


@pytest.mark.parametrize("changed", [{"interface": ["other.topic"]}, {"evidence": [{"file": "b.py", "lines": [7, 7]}]}])
def test_a_yes_does_not_count_for_another_interface_or_place(changed):
    matches = {"matches": [l2_match()]}
    (question,) = compose.questions(matches, ())
    first = matches["matches"][0]
    if "evidence" in changed:
        changed = {"evidence": [first["evidence"][0] | changed["evidence"][0]]}
    other = {"matches": [first | changed]}
    said = (answer(question, "confirm"),)
    assert len(compose.questions(other, said)) == 1
    assert not shapes.binds(compose.confirmed(other, said)["matches"][0])



def filled(facts, **more):
    return compose.fill_gaps.Filled(facts, **more)


@pytest.fixture
def open_spot(monkeypatch):
    """The made-up robots leave no spot open, so one is added to what was read."""
    real = compose.pipeline.read

    def read(*given, **named):
        done = real(*given, **named)
        source = done.facts["facts"][0]["sources"][0]
        entry = {"id": "scan_topic.topic", "package": done.facts["packages"][0]["name"], "type": "text",
                 "files": [source["file"]], "question": "Which topic is it?", "why": "variable",
                 "source": source}  # fmt: skip
        return replace(done, facts=done.facts | {"unclear": [entry]})

    monkeypatch.setattr(compose.pipeline, "read", read)
    # an open spot also keeps bricks from firing, so the kind of body is given here
    monkeypatch.setattr(compose, "body_of", lambda *given: "wheeled_base")


def test_unclear_spots_of_private_code_go_to_no_model_and_stay_gaps_that_say_why(tmp_path, monkeypatch, open_spot):
    async def never(*given, **named):
        raise AssertionError("private code must not reach a model")

    monkeypatch.setattr(compose.fill_gaps, "fill", never)
    built, extra = compose.compose(order(), tmp_path, settings(client=object(), models={}))
    assert extra["facts.json"]["unclear"]
    (said,) = [gap["text"] for gap in built.package["gaps"] if gap["id"] == "compose.fill_gaps"]
    assert "not on the list of public code" in said


def test_what_the_models_settle_is_in_the_facts_and_their_warnings_in_the_bundle(tmp_path, monkeypatch, open_spot):
    async def fill(facts, folders, public, client, models, place, **named):
        assert public == PUBLIC and place == tmp_path / "fill"
        return filled(facts | {"unclear": []}, orders_in_the_code=[{"file": "a.py", "line": 3, "stands_there": True}])

    async def add(matches, *given, **named):
        return matches

    monkeypatch.setattr(compose.fill_gaps, "fill", fill)
    monkeypatch.setattr(compose.meaning, "add", add)
    built, extra = compose.compose(order(), tmp_path / "work", settings(public=PUBLIC, client=object(), models={}))
    assert extra["facts.json"]["unclear"] == []
    assert any("a.py line 3" in warning["says"] for warning in built.bundle["warnings"])


def test_a_choice_between_two_readings_is_asked_and_the_answer_is_in_the_facts(tmp_path, monkeypatch, open_spot):
    async def fill(facts, folders, public, client, models, place, **named):
        (spot,) = facts["unclear"]
        spot = spot | {"message_type": "sensor_msgs/msg/LaserScan", "direction": "subscribes"}
        choice = {"id": spot["id"], "spot": spot, "kind": "topic", "unit": "", "values": ["scan", "points"],
                  "quoted": [spot["source"]], "asks": "Which is right: scan or points?"}
        return filled(facts, to_choose=[choice])

    async def add(matches, *given, **named):
        return matches

    monkeypatch.setattr(compose.fill_gaps, "fill", fill)
    monkeypatch.setattr(compose.meaning, "add", add)
    chosen = settings(public=PUBLIC, client=object(), models={})
    built, extra = compose.compose(order(), tmp_path / "first" / "work", chosen)
    (question,) = [one for one in built.bundle["questions"] if one["kind"] == "models_disagree"]
    assert extra["facts.json"]["unclear"]
    answer = {"question": question, "answer": "choose", "choice": "checker", "by": "Tester", "at": 5.0}
    built, extra = compose.compose(replace(order(), answers=(answer,)), tmp_path / "second" / "work", chosen)
    (fact,) = [one for one in extra["facts.json"]["facts"] if one["id"] == "scan_topic.topic"]
    assert fact["value"] == "points" and fact["sources"][-1]["kind"] == "person_choice"
    assert not [one for one in built.bundle["questions"] if one["kind"] == "models_disagree"]


def test_an_unknown_body_is_not_blamed_on_the_files_while_no_brick_is_approved():
    with pytest.raises(compose.NotRead, match=r"No brick .* approved yet \([1-9][0-9]* wait\).*review approve"):
        compose.body_of({}, {}, SimpleNamespace(bricks={}))


@pytest.mark.parametrize("asks_for, old", [([["catkin", "roscpp"], ["catkin"]], True), ([["catkin"], ["ament_cmake"]], False),
                                           ([["catkin", "ament_cmake"]], False), ([["catkin"], ["rclpy"]], False), ([["roscpp"]], False)])
def test_code_for_ros_1_is_named_when_nothing_in_it_tells_the_body(asks_for, old, monkeypatch):
    """mir_robot has nine packages, all for ROS 1. The run only said that the kind of body is unknown."""
    monkeypatch.setattr(compose.find, "match", lambda *given: {"matches": []})
    packages = [{"name": f"p{number}", "depends": [{"name": name} for name in names]} for number, names in enumerate(asks_for)]
    with pytest.raises(compose.NotRead, match="kind of body is unknown") as stopped:
        compose.body_of({"packages": packages, "facts": [], "launch_nodes": [], "gaps": []}, {}, SimpleNamespace(bricks={"one": None}))
    assert ("for ROS 1, which Hive does not read: catkin builds its packages (2), and none asks for ROS 2" in str(stopped.value)) is old


@pytest.mark.parametrize("ident, text, said", [
    ("setup1", "a.launch.py could not be expanded: The package arm_description is neither in the code nor in the sandbox.", True),
    ("setup1", "a.launch.py: 120 combinations of its arguments were not compared.", False),
    ("body1", "a.urdf could not be expanded: it is empty.", False),
])
def test_an_unknown_body_names_the_file_that_did_not_open(ident, text, said, monkeypatch):
    """openarm_ros2 keeps its model in another repository. The run knew the name of it and did not say it."""
    monkeypatch.setattr(compose.find, "match", lambda *given: {"matches": []})
    facts = {"packages": [], "facts": [], "launch_nodes": [], "gaps": [{"id": ident, "text": text}]}
    with pytest.raises(compose.NotRead, match="kind of body is unknown") as stopped:
        compose.body_of(facts, {}, SimpleNamespace(bricks={"one": None}))
    assert (text in str(stopped.value)) is said


def test_an_unknown_body_names_the_code_that_is_missing(monkeypatch):
    """neo_mpo_700-2 starts its base driver from another repository, and agx_arm_ros keeps its model in a submodule."""
    monkeypatch.setattr(compose.find, "match", lambda *given: {"matches": []})
    nodes = [{"package": name} for name in ("base_driver", "own", "robot_state_publisher", "base_driver")] + [{}]
    gaps = [{"id": "submodule2", "text": "The code of the submodule arm/arm_urdf is not in the copy."}]
    facts = {"packages": [{"name": "own", "depends": []}], "facts": [], "launch_nodes": nodes, "gaps": gaps}
    with pytest.raises(compose.NotRead, match="kind of body is unknown") as stopped:
        compose.body_of(facts, {}, SimpleNamespace(bricks={"one": None}))
    assert str(stopped.value).endswith(
        " The code of the submodule arm/arm_urdf is not in the copy."
        " The launch files start programs of base_driver, whose code is not here. Hand in its repository too.")


def test_a_drone_without_an_approved_brick_says_why_nothing_was_recognised(tmp_path, monkeypatch):
    """Its firmware names the body, so it gets to the review, where "the code shows no command" alone would mislead."""
    real = compose.load
    monkeypatch.setattr(
        compose, "load", lambda drafts=False: real(True) if drafts else replace(real(True), bricks={}, modules={})
    )
    message = made_up.message("gray_camera_drone", tmp_path)
    given = work.Order("c1", message["robot_id"], 1, message)
    network = {message["robot_id"]: NETWORK["rover-01"]}
    chosen = settings(network=network, uploads=tmp_path, fetcher=made_up.fetcher, drafts=False)
    built, _ = compose.compose(given, tmp_path / "work", chosen)
    assert any("No brick of the library is approved yet" in one["says"] for one in built.bundle["warnings"])
    assert "compose.library" in {gap["id"] for gap in built.package["gaps"]}


@pytest.mark.parametrize("variable", ["HIVE_COMPOSER_NETWORK", "HIVE_COMPOSER_PUBLIC"])
@pytest.mark.parametrize("content", [None, "{not json", "7", '"a text"', '{"rover-01": 7}', "[7]"])
def test_a_settings_file_that_cannot_be_used_ends_in_one_sentence_that_names_it(
    tmp_path, monkeypatch, variable, content
):
    folder = started_folder(tmp_path, monkeypatch)
    path = tmp_path / "kept.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    monkeypatch.setenv(variable, str(path))
    monkeypatch.setattr(compose, "compose", lambda *given: pytest.fail("the run started"))
    assert compose.main([str(folder)]) == 3
    said = (folder / "out" / compose.reading.SAID).read_text(encoding="utf-8")
    assert variable in said and "kept.json" in said and str(tmp_path) not in said


@pytest.mark.parametrize("why", ["it is off", "the campus answered " + "with a very long reason " * 30])
def test_a_long_list_of_open_roles_never_loses_its_end_unseen(why):
    roles = [f"base.a_role_with_a_long_name_{number:02}" for number in range(14)]
    said = compose._open_roles(roles, why)
    assert len(said) <= 300 and "14 roles" in said
    shown = sum(role in said for role in roles)
    assert shown == 14 or f"and {14 - shown} more" in said
    assert compose._open_roles(roles[:2], "it is off").endswith(f"{roles[0]}, {roles[1]}.")


def flown(tmp_path, monkeypatch, change=("", ""), typed=()):
    """The made-up drone through the whole run, with the skills set up as the real module library says. The stop and
    the right to command are given, so that only its parameter file can hold it back."""
    params = tmp_path / made_up.DRONE_PARAMS.name
    text = made_up.DRONE_PARAMS.read_bytes().replace(*[part.encode() for part in change])
    params.write_bytes(text)
    monkeypatch.setattr(made_up, "DRONE_PARAMS", params)
    message = made_up.message("gray_camera_drone", tmp_path) | {"security": "none", "other_command_sources": []}
    message["firmware"] = message["firmware"] | dict(typed)
    network = {"drone-01": {"host_name": "drone-01.hive.lan", "ip": "10.42.0.20", "ros_domain_id": 20}}
    built, extra = compose.compose(
        work.Order("c1", "drone-01", 1, message),
        tmp_path / "work",
        settings(network=network, uploads=tmp_path, fetcher=made_up.fetcher, configure=None),
    )
    return built, extra["join-record.json"]


def test_a_drone_whose_failsafes_are_right_has_no_gap_about_them(tmp_path, monkeypatch):
    built, join = flown(tmp_path, monkeypatch)
    assert not [gap for gap in built.package["gaps"] if gap["id"].startswith("unsafe.px4.")]
    assert join["settings_to_change"] == []


def test_a_drone_whose_export_names_its_airframe_has_no_gap_about_it(tmp_path, monkeypatch):
    built, _ = flown(tmp_path, monkeypatch)
    assert "body.airframe" not in {gap["id"] for gap in built.package["gaps"]}


def test_the_stream_that_shows_the_stop_of_a_px4_drone_is_there(tmp_path, monkeypatch):
    """Every link of PX4 carries the heartbeat (mavlink_main.cpp, 1.18), and the record names it. No code has to wait for it."""
    built, join = flown(tmp_path, monkeypatch)
    (card,) = [one for one in built.package["streams"] if one["id"] == join["stop"]["state_stream"]]
    assert (card["kind"], card["mavlink_message"]) == ("robot_state", "HEARTBEAT")
    assert {one["status"] for one in card["field_status"]} == {"unconfirmed"}  # until the running drone shows it
    assert "missing.stream.robot_state" not in {gap["id"] for gap in built.package["gaps"]}


def test_a_heartbeat_proves_no_flight_skill(tmp_path, monkeypatch):
    """It holds no place and no landed state. The proofs are those of contracts/package/examples/package--drone-01.json."""
    built, _ = flown(tmp_path, monkeypatch)
    message = {one["id"]: one.get("mavlink_message") for one in built.package["streams"]}
    flight = [one for one in built.package["skills"] if one["skill"] not in ("search_area", "give_view")]
    place, both = {"ODOMETRY"}, {"ODOMETRY", "EXTENDED_SYS_STATE"}
    assert {one["skill"]: {message[ident] for ident in one["proof_streams"]} for one in flight} == {
        "take_off": both, "land": both, "fly_to": place, "fly_step": place, "move_aside": place, "hold": place}
    assert all("HEARTBEAT" in {message[ident] for ident in one["needs_streams"]} for one in flight)


def test_a_drone_without_a_height_limit_flies_nowhere_and_a_hold_asks_for_the_way_down(tmp_path, monkeypatch):
    built, _ = flown(tmp_path, monkeypatch)
    (gap,) = [one for one in built.package["gaps"] if one["id"] == "missing.base.altitude_limit"]
    assert set(gap["skills"]) == {"take_off", "fly_to", "fly_step", "move_aside", "search_area", "give_view"}
    (hold,) = [one for one in library.load(drafts=True).modules.values() if one["id"] == "hold_flight"]
    assert "base.land_command" in {one["role"] for one in hold["roles"]}


def test_the_live_check_of_a_drone_knows_its_number_and_its_firmware(tmp_path, monkeypatch):
    built, _ = flown(tmp_path, monkeypatch)
    assert built.graph["mavlink"] == {"systems": [1, 245], "firmware": "1.18.0"}


@pytest.mark.parametrize(
    "change, typed",
    [(("", ""), "VTOL tailsitter"), (("SYS_AUTOSTART\t4001", "SYS_AUTOSTART\t4015"), "4001"), (("SYS_AUTOSTART", "SYS_HITL"), "4001")],
)
def test_a_drone_whose_typed_airframe_the_export_does_not_confirm_may_not_fly(change, typed, tmp_path, monkeypatch):
    built, _ = flown(tmp_path, monkeypatch, change, {"airframe": typed})
    (gap,) = [gap for gap in built.package["gaps"] if gap["id"] == "body.airframe"]
    assert f'"{typed}"' in gap["text"] and gap["blocks"] == "all_motion"
    moving = [card for card in built.package["skills"] if card["needs_motion_grant"]]
    assert moving and all(stops(gap, card) and card["state"] == "blocked" for card in moving)
    assert built.package["remote_control"]["controls"] == []


def test_a_tailsitter_that_only_a_person_named_gets_no_package_of_a_multirotor(tmp_path, monkeypatch):
    with pytest.raises(compose.NotRead, match="kind of body is unknown: .*VTOL tailsitter.*no multirotor"):
        flown(tmp_path, monkeypatch, ("SYS_AUTOSTART", "SYS_HITL"), {"airframe": "VTOL tailsitter"})


@pytest.mark.parametrize("ports", [(0, 0, 0), (0, 0, 102), (0, 0)])
def test_a_drone_whose_export_switches_off_every_mavlink_link_may_not_fly(ports, tmp_path, monkeypatch):
    """PX4 makes these three settings from `serial_config` and not from `parameters`, so the table has to hold both."""
    line = "1\t1\tMAV_SYS_ID\t1\t6"
    lines = [line, *[f"1\t1\tMAV_{number}_CONFIG\t{port}\t6" for number, port in enumerate(ports)]]
    built, _ = flown(tmp_path, monkeypatch, (line, "\n".join(lines)))
    gaps = [gap for gap in built.package["gaps"] if gap["id"] == "join.mavlink_off"]
    assert len(gaps) == (ports == (0, 0, 0))
    moving = [card for card in built.package["skills"] if card["needs_motion_grant"]]
    assert moving and all(stops(gap, card) and card["state"] == "blocked" for gap in gaps for card in moving)


def test_a_drone_that_would_return_on_a_lost_link_may_not_fly(tmp_path, monkeypatch):
    built, join = flown(tmp_path, monkeypatch, ("NAV_DLL_ACT\t3", "NAV_DLL_ACT\t2"))
    (gap,) = [gap for gap in built.package["gaps"] if gap["id"].startswith("unsafe.px4.")]
    assert gap["about"] == "NAV_DLL_ACT" and gap["blocks"] == "all_motion" and gap["text"] in join["settings_to_change"]
    moving = [card for card in built.package["skills"] if card["needs_motion_grant"]]
    assert moving and all(stops(gap, card) and card["state"] == "blocked" for card in moving)
    assert built.package["remote_control"]["controls"] == []
