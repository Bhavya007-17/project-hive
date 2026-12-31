"""The one command on the made-up tiny robot, with a stand-in for the step that sets up the skills."""

import json
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest
from hive_common import pages

import hive_models.clean_copy
from hive_composer import compose, level, shapes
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


def nothing_granted(facts, matches, description, library, robot_id, body, margins):
    part = {
        "id": f"{robot_id}/base",
        "kind": "base",
        "frame": f"{robot_id.replace('-', '_')}/base_link",
        "what": "The base.",
    }
    return {"parts": [part], "skills": [], "limits": [], "cannot": [], "gaps": []}


def settings(**changed):
    given = {
        "program": Path("betterleaks"),
        "network": NETWORK,
        "drafts": True,
        "fetcher": made_up.fetcher,
        "configure": nothing_granted,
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
    assert {"compose.launch_files", "compose.models"} <= ids
    compose.write(tmp_path / "out", built, extra)
    assert json.loads((tmp_path / "out/package.json").read_text(encoding="utf-8")) == built.package


@pytest.mark.parametrize(
    "given, said, changed",
    [
        (order(), "no address for rover-01", {"network": {}}),
        (order(setup_id="bringup"), "picked setup", {}),
    ],
)
def test_a_step_that_cannot_go_on_stops_with_a_sentence(given, said, changed, tmp_path):
    with pytest.raises(work.NotRead, match=said):
        compose.compose(given, tmp_path, settings(**changed))


def test_without_the_skill_step_nothing_is_made(tmp_path, monkeypatch):
    def missing(name):
        raise ModuleNotFoundError(name, name=name)

    monkeypatch.setattr(compose.importlib, "import_module", missing)
    with pytest.raises(work.NotRead, match="not built yet"):
        compose.compose(order(), tmp_path, settings(configure=None))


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
    assert built.package["join"]["may_command"] is False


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


class Several(ValueError):
    def __init__(self, listed):
        super().__init__("several setups")
        self.listed = listed


LISTED = [{"setup_id": "a", "title": "bringup a"}, {"setup_id": "b", "title": "bringup b"}]


@pytest.fixture
def setups_module(monkeypatch):
    monkeypatch.setitem(sys.modules, "hive_composer.sandbox.setups", types.SimpleNamespace(Several=Several))


def test_several_setups_are_no_stopped_step(tmp_path, setups_module):
    def pick(*given):
        raise Several(LISTED)

    with pytest.raises(Several):
        compose.compose(order(), tmp_path, settings(configure=pick))


def test_several_setups_are_written_for_the_person_to_pick(tmp_path, monkeypatch, setups_module):
    def pick(given, place, settings):
        raise Several(LISTED)

    folder = started_folder(tmp_path, monkeypatch)
    monkeypatch.setattr(compose, "compose", pick)
    assert compose.main([str(folder)]) == 0
    assert json.loads((folder / "out/setups.json").read_text(encoding="utf-8")) == LISTED


SLOW = """
import pathlib, sys, time
from hive_composer import compose, level, shapes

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


def test_no_campus_model_is_called_before_its_check_has_passed(tmp_path, monkeypatch):
    (tmp_path / "slots.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("HIVE_SLOTS", str(tmp_path / "slots.json"))
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))

    def no_client(*given, **named):
        raise AssertionError("no client of the campus models may be made")

    monkeypatch.setattr(compose, "ModelClient", no_client)
    monkeypatch.setattr(compose, "SlotReader", no_client)
    assert compose._campus() == (None, None)
