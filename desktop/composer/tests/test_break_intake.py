"""Inputs that somebody else than the writer of intake.py thought of. Each one was a real or a likely robot."""

import hashlib

import pytest

from hive_common import pages
from hive_composer.read import intake

COMMIT = "4f1c" * 10


def message(*inputs, not_provided=(), **more):
    return {"schema": "hive.intake/v1", "robot_id": "rover-01", "inputs": list(inputs),
            "not_provided": list(not_provided), "by": "Tester"} | more


def code(path=".", repo="https://git.example/rover"):
    return {"kind": "code", "repo": repo, "commit": COMMIT, "path": path}


def take(tmp_path, files, *inputs, **more):
    def fetch(repo, commit, folder):
        for name, content in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(content)
    return intake.take(message(*(inputs or [code()]), **more), tmp_path / "place", uploads=tmp_path, fetcher=fetch)


def upload(tmp_path, kind, path, content=b"a: 1\n"):
    name = hashlib.sha256(content).hexdigest()
    (tmp_path / name).write_bytes(content)
    return {"kind": kind, "path": path, "content_hash": "sha256:" + name}


@pytest.mark.parametrize("first", [b"#!/usr/bin/env python3\n", b"#!/usr/bin/python3 -u\n"])
def test_a_python_node_without_an_ending_is_source(first):
    # rosbot_ros has rosbot_controller/scripts/arm_control: a node that would be missed without a word.
    assert intake.kind_of("robot/scripts/arm_control", first + b"import rclpy\n") == "source"


def test_a_shell_script_without_an_ending_is_a_deploy_config():
    assert intake.kind_of("robot/scripts/start", b"#!/bin/bash\nros2 launch a b.launch.py\n") == "deploy_config"


@pytest.mark.parametrize("name", ["mavros/launch/px4_config.yaml", "robot/launch/params/base.yaml"])
def test_a_parameter_file_in_a_launch_folder_is_a_parameter_file(name):
    assert intake.kind_of(name, b"/**:\n  ros__parameters:\n    limit: 1.0\n") == "parameter"


def test_a_yaml_launch_file_stays_a_launch_file():
    assert intake.kind_of("robot/launch/base.yaml", b"launch:\n- node:\n    pkg: a\n    exec: b\n") == "launch"
    assert intake.kind_of("robot/launch/base.launch.yaml", b"launch: []\n") == "launch"


@pytest.mark.parametrize("name", ["a/base.hxx", "a/base.ipp", "a/base.tpp", "firmware/firmware.ino"])
def test_other_endings_of_c_code_are_source(name):
    assert intake.kind_of(name, b"int a;\n") == "source"


def test_code_that_git_did_not_bring_is_a_gap(tmp_path):
    # ugv_sdk, mavros, PX4 and xarm_ros2 all have submodules. Git leaves their folders empty.
    modules = b'[submodule "sdk"]\n\tpath = src/sdk\n\turl = https://git.example/sdk\n'
    found = take(tmp_path, {".gitmodules": modules, "src/a.cpp": b"int a;\n"}, not_provided=["urdf"])
    assert any("src/sdk" in gap["text"] and gap["kind"] == "unreadable_source" for gap in found.gaps), found.gaps


@pytest.mark.parametrize("kind", ["param_file", "deploy_config"])
def test_a_required_input_nobody_spoke_of_is_a_gap(tmp_path, kind):
    found = take(tmp_path, {"a.cpp": b"int a;\n"})
    assert f"missing.{kind}" in {gap["id"] for gap in found.gaps}


def test_an_input_cannot_be_given_and_missing(tmp_path):
    with pytest.raises(intake.BadIntake):
        take(tmp_path, {"a.cpp": b"int a;\n"}, not_provided=["code"])


@pytest.mark.parametrize("repo", ["https://me:made-up-Pa55@git.example/rover", "https://made-up-token-81@git.example/rover"])
def test_an_address_with_a_password_is_refused_and_not_repeated(tmp_path, repo):
    with pytest.raises(intake.BadIntake) as wrong:
        take(tmp_path, {"a.cpp": b"int a;\n"}, code(repo=repo))
    assert "made-up" not in str(wrong.value)


def test_a_refused_address_is_not_repeated(tmp_path):
    with pytest.raises(intake.BadIntake) as wrong:
        take(tmp_path, {}, code(repo="http://me:made-up-Pa55@git.example/rover"))
    assert "made-up" not in str(wrong.value)


@pytest.mark.parametrize("path", ["..", ".", "/", "a/.."])
def test_an_upload_without_a_real_name_is_refused(tmp_path, path):
    with pytest.raises(intake.BadIntake):
        take(tmp_path, {}, upload(tmp_path, "param_file", path))


def test_two_trees_never_share_a_hash(tmp_path):
    one = b"1\n"
    name = "a\nsha256:" + hashlib.sha256(one).hexdigest() + "  b"
    listed = {"a": {"content_hash": intake.file_hash(one)}, "b": {"content_hash": intake.file_hash(one)}}
    joined = {name: {"content_hash": intake.file_hash(one)}}
    assert intake._tree_hash(listed, tmp_path, tmp_path) != intake._tree_hash(joined, tmp_path, tmp_path)


def test_every_gap_passes_the_format_with_odd_names(tmp_path):
    files = {"src/" + "long name " * 12 + f"{n}.bin": b"\0" for n in range(3)}
    found = take(tmp_path, files | {"a.cpp": b"int a;\n"}, not_provided=["urdf", "user_doc"])
    for gap in found.gaps:
        assert pages.errors(gap, "hive.gap/v1") == []


@pytest.mark.parametrize("address", [
    "https://example.org/robot.git?private_token=Gr8Mule-Kx27vQ", "https://example.org/robot#Gr8Mule-Kx27vQ",
    "https://example.org/https://me:Gr8Mule-Kx27vQ@example.org/robot", "git@example.org:me:Gr8Mule-Kx27vQ@x/robot",
])
def test_no_token_hides_in_the_rest_of_an_address(tmp_path, address):
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": [], "by": "Tester",
               "inputs": [{"kind": "code", "path": ".", "repo": address, "commit": "1" * 40}]}

    def fetcher(repo, commit, folder):
        folder.mkdir(parents=True)
        (folder / "a.py").write_text("x = 1\n")

    with pytest.raises(intake.BadIntake) as wrong:
        intake.take(message, tmp_path / "place", fetcher=fetcher)
    assert "Gr8Mule" not in str(wrong.value)


def test_code_that_is_only_an_archive_was_not_read(tmp_path):
    """Nobody unpacks it, so it is as good as no code at all and has to block motion."""
    import hashlib
    content = b"PK\x03\x04" + b"\0" * 40
    name = hashlib.sha256(content).hexdigest()
    (tmp_path / name).write_bytes(content)
    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Tester",
               "not_provided": ["urdf", "param_file", "deploy_config"],
               "inputs": [{"kind": "code", "path": "robot.zip", "content_hash": "sha256:" + name}]}
    taken = intake.take(message, tmp_path / "place", uploads=tmp_path)
    assert any(gap["about"] == "code" and gap["blocks"] == "all_motion" for gap in taken.gaps)
