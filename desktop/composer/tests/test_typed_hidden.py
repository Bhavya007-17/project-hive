"""A person types something in the intake that the filter then finds as a password in the code. The passwords are made up."""

import hashlib
import json
from pathlib import Path

import pytest
from hive_common import pages
from hive_composer.read import intake, redact
from hive_composer.read.intake import Intake, Taken
from hive_composer.read.redact import Cleaned
from hive_composer.sandbox import setups

from hive_models.clean_copy import HIDDEN

from .service.test_main import linux, needs_filter
from .test_break_password_whole import PASSWORD, PLANTED, Whole
from .test_break_redact import PROGRAM

OWN = "turtle4bot"  # a robot whose password is its own name


def free(node: dict, name: str = ""):
    """The fields of a format that take any words: no list, no pattern, no fixed value."""
    if node.get("type") == "string" and not {"pattern", "enum", "const", "x-list"} & node.keys():
        yield name
    for key, one in node.get("properties", {}).items():
        yield from free(one, key)
    if "items" in node:
        yield from free(node["items"], name)


@pytest.mark.parametrize(("page", "stays"), [
    ("intake", {"repo"}),  # an address: the code could not be found again without it
    ("review_decision", {"unit"}),  # the service takes only the unit that the limit has
])
def test_every_field_that_takes_free_words_is_hidden(page, stays):
    """A field that a format gets later is missing here until somebody decides about it."""
    found = set(free(json.loads((pages.FOLDER / f"onboarding/{page}.schema.json").read_text("utf-8"))))
    assert found - set(redact.TYPED) == stays


@needs_filter
def test_only_the_words_of_a_person_lose_the_value(tmp_path):
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Tester", "not_provided": [], "command_entry": "/cmd_vel",
               "other_command_sources": [f"radio, login {OWN}"],
               "inputs": [{"kind": "code", "path": ".", "repo": f"https://example.org/{OWN}", "commit": "1" * 40},
                          {"kind": "user_doc", "path": f"Grüße {OWN}.md", "content_hash": "sha256:" + "2" * 64},
                          {"kind": "urdf", "path": "a.xacro", "content_hash": "sha256:" + "3" * 64, "xacro_args": [f"name:={OWN}", "arm:=true"]}]}

    def fetcher(repo, commit, folder):
        folder.mkdir(parents=True)
        (folder / "a.yaml").write_text(f"password: {OWN}\n", encoding="utf-8")

    taken = intake.take(message | {"inputs": message["inputs"][:1]}, tmp_path / "place", fetcher=fetcher)
    hide = redact.clean(taken, tmp_path / "place", Path(PROGRAM)).hide
    hidden = message | {"other_command_sources": [f"radio, login {HIDDEN}"], "inputs": [
        message["inputs"][0], message["inputs"][1] | {"path": f"Grüße {HIDDEN}.md"},
        message["inputs"][2] | {"xacro_args": [f"name:={HIDDEN}", "arm:=true"]}]}
    assert hide(message) == hidden
    margin = {"limit_id": "base.speed", "value": 0.2, "says": f"as {OWN} is heavy", "by": OWN}
    assert hide((margin,)) == (margin | {"says": f"as {HIDDEN} is heavy", "by": HIDDEN},)
    answer = {"question": {"item_id": "q1", "asks": f"Is {OWN} the base?"}, "answer": "choose", "choice": "reader", "by": OWN}
    assert hide((answer,)) == (answer | {"by": HIDDEN},), "an answer has to fit its question, letter by letter"


def test_a_body_file_is_not_expanded_with_a_hidden_argument(tmp_path):
    (tmp_path / "a.xacro").write_text("<robot name='a'/>\n", encoding="utf-8")
    one = Taken("urdf1", "urdf", "a.xacro", "", folder=tmp_path, files={"a.xacro": {"kind": "xacro", "content_hash": ""}})
    message = {"inputs": [{"kind": "urdf", "path": "a.xacro", "xacro_args": [f"name:={HIDDEN}"]}]}
    jobs = setups.jobs(message, Intake("rover-01", (one,), (), (), ()), Cleaned({"urdf1": tmp_path}, (), (), {}), "",
                       tmp_path / "known.json", box=object())  # a sandbox that is asked for anything would be an error
    assert [(job.file, job.why) for job in jobs] == [("a.xacro", setups.HIDDEN_ARGUMENT)]


def upload(message, whole, name):
    content = b"# Tern\n"
    number = hashlib.sha256(content).hexdigest()
    assert whole.http.put(f"/files/sha256:{number}", content=content).status_code == 204
    message["inputs"].append({"kind": "user_doc", "path": name, "content_hash": f"sha256:{number}"})


TYPED = {
    "the name of an upload": lambda message, whole: upload(message, whole, f"{PASSWORD}.md"),
    "the folder of an upload": lambda message, whole: upload(message, whole, f"{PASSWORD}/manual.md"),
    "an argument": lambda message, whole: message["inputs"][1].update(xacro_args=[f"station:={PASSWORD}"]),
    "another sender": lambda message, whole: message.update(other_command_sources=[f"radio {PASSWORD}"]),
}


@linux
@needs_filter
@pytest.mark.parametrize("place", TYPED)
def test_what_a_person_typed_goes_into_no_output(tmp_path, place):
    """It stays where the service keeps the words of a person, and in the order that is made of them. Nothing else has it."""
    whole = Whole(tmp_path, "gray_camera_drone", PLANTED)
    with whole.running():
        run = whole.read(lambda message: TYPED[place](message, whole))
        assert run["state"] == "reviewing", (run, whole.log.read_text())
        assert {name for name in whole.everything() if not name.startswith("composer.sqlite")} == {"runs/c1/order.json"}
        assert (whole.folder / "runs/c1/order.json").stat().st_mode & 0o077 == 0, "only the user of the service reads it"
