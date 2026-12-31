"""Every input has an id, a kind, a path and a hash, and is marked provided or missing."""

import hashlib
import shutil

import pytest

from hive_common import pages
from hive_composer.read import intake

COMMIT = "4f1c" * 10
TINY = {"src/a/package.xml": b"<package/>\n", "src/a/a.cpp": b"int a;\n", "src/a/a.stl": b"\0\1"}


def message(*inputs, not_provided=(), **more):
    return {"schema": "hive.intake/v1", "robot_id": "rover-01", "inputs": list(inputs),
            "not_provided": list(not_provided), "by": "Tester"} | more


def code(path="src", repo="https://git.example/rover"):
    return {"kind": "code", "repo": repo, "commit": COMMIT, "path": path}


def fetcher(files):
    def fetch(repo, commit, folder):
        for name, content in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(content)
    return fetch


def test_every_input_has_id_kind_path_and_hash(tmp_path):
    taken = intake.take(message(code()), tmp_path, fetcher=fetcher(TINY))
    record = taken.taken[0].record()
    assert record == {"id": "code1", "kind": "code", "path": "src", "commit": COMMIT, "content_hash": record["content_hash"]}
    assert record["content_hash"].startswith("sha256:") and len(record["content_hash"]) == 71
    assert taken.taken[0].files["src/a/a.cpp"] == {
        "content_hash": "sha256:" + hashlib.sha256(b"int a;\n").hexdigest(), "kind": "source"}
    assert taken.taken[0].files["src/a/a.stl"]["kind"] == "binary"


def test_the_same_code_gives_the_same_hashes(tmp_path):
    one = intake.take(message(code()), tmp_path / "1", fetcher=fetcher(TINY))
    two = intake.take(message(code()), tmp_path / "2", fetcher=fetcher(TINY))
    assert one.taken[0].content_hash == two.taken[0].content_hash
    changed = intake.take(message(code()), tmp_path / "3", fetcher=fetcher(TINY | {"src/a/a.cpp": b"int b;\n"}))
    assert changed.taken[0].content_hash != one.taken[0].content_hash


def test_missing_inputs_are_gaps_that_pass_the_format(tmp_path):
    found = intake.take(message(code(), not_provided=["deploy_config"]), tmp_path, fetcher=fetcher(TINY))
    assert {gap["id"] for gap in found.gaps} == {"missing.deploy_config", "missing.param_file",
                                                  "missing.urdf", "code1.binary"}
    for gap in found.gaps:
        assert pages.errors(gap, "hive.gap/v1") == []
    assert next(g for g in found.gaps if g["id"] == "missing.urdf")["blocks"] == "all_motion"


def test_a_drone_without_parameters_cannot_move(tmp_path):
    firmware = {"autopilot": "px4", "version": "1.18.0", "build_target": "x", "airframe": "4001_quad_x"}
    name = hashlib.sha256(b"x\n").hexdigest()
    manual = {"kind": "user_doc", "path": "frame.pdf", "content_hash": "sha256:" + name}
    (tmp_path / name).write_bytes(b"x\n")
    found = intake.take(message(manual, not_provided=["param_file"], firmware=firmware), tmp_path / "p", uploads=tmp_path)
    assert {(g["id"], g["blocks"]) for g in found.gaps} == {
        ("missing.param_file", "all_motion"), ("missing.code", "all_motion"), ("missing.deploy_config", "nothing")}


def test_a_bad_message_is_refused_with_its_first_error(tmp_path):
    with pytest.raises(intake.BadIntake, match="robot_id"):
        intake.take(message(code()) | {"robot_id": "Rover"}, tmp_path)


@pytest.mark.parametrize("repo", ["--upload-pack=touch x", "ext::sh -c id", "C:/code", "file:///etc"])
def test_an_address_that_git_would_read_as_an_order_is_refused(tmp_path, repo):
    with pytest.raises(intake.BadIntake, match="repository address"):
        intake.take(message(code(repo=repo)), tmp_path, fetcher=fetcher(TINY))


def test_a_path_out_of_the_copy_is_refused(tmp_path):
    with pytest.raises(intake.BadIntake, match="leads out"):
        intake.take(message(code("../..")), tmp_path, fetcher=fetcher(TINY))


def test_a_link_is_left_out_and_never_followed(tmp_path):
    secret = tmp_path / "outside.txt"
    secret.write_text("x")

    def fetch(repo, commit, folder):
        fetcher(TINY)(repo, commit, folder)
        try:
            (folder / "src/link").symlink_to(secret)
        except OSError:
            pytest.skip("this computer makes no links")

    found = intake.take(message(code()), tmp_path / "place", fetcher=fetch)
    assert "src/link" not in found.taken[0].files
    assert {"file": "src/link", "why": "It is a link.", "input": "code1"} in found.left_out


def test_an_upload_must_have_the_hash_it_was_sent_under(tmp_path):
    name = hashlib.sha256(b"a: 1\n").hexdigest()
    entry = {"kind": "param_file", "path": "base.yaml", "content_hash": "sha256:" + name}
    (tmp_path / name).write_bytes(b"a: 1\n")
    taken = intake.take(message(entry, not_provided=["code", "urdf"]), tmp_path / "p", uploads=tmp_path)
    assert taken.taken[0].content_hash == "sha256:" + name
    (tmp_path / name).write_bytes(b"a: 2\n")
    with pytest.raises(intake.BadIntake, match="does not have the hash"):
        intake.take(message(entry), tmp_path / "q", uploads=tmp_path)


def test_a_frozen_copy_cannot_be_written(tmp_path):
    (tmp_path / "a").write_text("x")
    intake.freeze(tmp_path)
    with pytest.raises(PermissionError):
        (tmp_path / "a").write_text("y")
    (tmp_path / "a").chmod(0o644)
    shutil.rmtree(tmp_path)
