"""The sandbox around a job: what comes out, how it ends, and how Podman is called. Nothing here starts a container."""

import json
import os
import re
import sys
from pathlib import Path

import pytest
from hive_composer.sandbox import box
from hive_composer.sandbox.box import Box, Ended, JobFailed

linux = pytest.mark.skipif(sys.platform == "win32", reason="the sandbox runs on Linux only")
CODE = {"code1": Path("/srv/code1")}


def command(**changes) -> list[str]:
    given = {"name": "n", "box": Box(runsc=Path("/r/runsc")), "image": "sha256:1", "order": {}, "code": CODE, "out": Path("/w/out")}
    return box.podman(**given | changes)


def test_the_container_has_no_network_no_rights_and_nothing_to_write_but_out_and_tmp():
    words = command()
    for needed in ("--network=none", "--read-only", "--cap-drop=all", "--security-opt=no-new-privileges", "--pull=never",
                   "--http-proxy=false", "--memory=4096m", "--memory-swap=4096m", "--cpus=2", "--pids-limit=256",
                   "--timeout=120", "--runtime=/r/runsc", "--runtime-flag=device-cgroup=best-effort",
                   "--runtime-flag=platform=systrap"):
        assert needed in words
    mounts = [word for word in words if word.startswith("--mount=")]
    assert mounts == ["--mount=type=bind,source=/srv/code1,target=/code/code1,ro=true",
                      "--mount=type=bind,source=/w/out,target=/out"]


def test_no_way_around_the_limits_and_no_second_runtime():
    files = [path for path in box.HERE.rglob("*") if path.is_file() and path.suffix != ".pyc"]
    whole = "\n".join(path.read_text(encoding="utf-8") for path in files)
    for forbidden in ("ignore-cgroups", "privileged", "crun", "runc", "network=host", "seccomp=unconfined"):
        assert not re.search(rf"\b{forbidden}\b", whole)


@pytest.mark.parametrize("name", ["/srv/a,readonly=false", "/srv/a b", "/srv/a\nb", ""])
def test_a_path_that_podman_would_read_as_options_is_refused(name):
    with pytest.raises(JobFailed) as wrong:
        command(code={"code1": name})
    assert wrong.value.why == "no_box"


def test_the_keys_of_the_service_do_not_reach_podman(monkeypatch):
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", "/run/keys")
    monkeypatch.setenv("CONTAINERS_CONF", "/home/me/own.conf")
    assert "CREDENTIALS_DIRECTORY" not in box._env()
    assert box._env()["CONTAINERS_CONF"] == str(box.HERE / "containers.conf")


def test_the_list_of_system_calls_refuses_what_it_does_not_name():
    profile = json.loads((box.HERE / "seccomp.json").read_text(encoding="utf-8"))
    assert profile["defaultAction"] == "SCMP_ACT_ERRNO"
    free = {name for rule in profile["syscalls"] if rule["action"] == "SCMP_ACT_ALLOW" and "args" not in rule for name in rule["names"]}
    assert not free & {"socket", "connect", "bind", "mount", "ptrace", "bpf", "unshare", "setns", "clone", "chroot", "keyctl",
                       "io_uring_setup", "perf_event_open", "userfaultfd", "memfd_create", "mknod", "setuid"}
    (socket,) = [rule for rule in profile["syscalls"] if rule["names"] == ["socket"]]
    assert socket["args"] == [{"index": 0, "value": 1, "op": "SCMP_CMP_EQ"}]  # AF_UNIX


@pytest.mark.parametrize(("ended", "hit", "why"), [
    (Ended(code=255, took_s=121), set(), "time"),
    (Ended(code=-9, took_s=181, stopped="time"), set(), "time"),
    (Ended(code=137, took_s=9), {"memory"}, "memory"),
    (Ended(code=2, took_s=9), {"processes"}, "processes"),
    (Ended(code=-9, took_s=9, stopped="output"), set(), "output"),
    (Ended(code=126, took_s=1, tail="Error: OCI runtime error"), set(), "no_box"),
    (Ended(code=box.NO_BOX, took_s=1), set(), "no_box"),
    (Ended(code=3, took_s=1, tail="noise\nKeyError: x\n"), set(), "job"),
])
def test_every_bad_end_has_its_word(ended, hit, why):
    with pytest.raises(JobFailed) as wrong:
        box._judge(ended, hit, 120)
    assert wrong.value.why == why
    assert 0 < len(str(wrong.value)) <= 250


def test_the_counters_of_the_kernel_say_which_limit_was_hit(tmp_path):
    events = tmp_path / "events"
    assert box._limits_hit(events) == set()
    events.write_text("low 0\nmax 7\noom 1\noom_kill 0\noom_group_kill 1\npids_max 0\n")
    assert box._limits_hit(events) == set()
    events.write_text("oom_kill 2\npids_max 13\n")
    assert box._limits_hit(events) == {"memory", "processes"}


def test_what_a_job_says_is_one_line_of_plain_signs():
    with pytest.raises(JobFailed) as wrong:
        box._judge(Ended(code=3, took_s=1, tail="first\n\x1b[31mred\u202e" + "x" * 999), set(), 120)
    assert re.fullmatch(r"[\x20-\x7e]{1,200}", str(wrong.value))


@linux
def test_plain_text_files_come_out(tmp_path):
    (tmp_path / "result.json").write_text("{}")
    assert box.collect(tmp_path) == {"result.json": b"{}"}


@linux
@pytest.mark.parametrize("make", [
    lambda folder: (folder / "a.txt").symlink_to("/etc/hostname"),
    lambda folder: os.mkfifo(folder / "a.txt"),
    lambda folder: (folder / "a.txt").mkdir(),
    lambda folder: (folder / "a.bin").write_bytes(b"\x7fELF\0\0"),
    lambda folder: (folder / "a.txt").write_bytes(b"\xff\xfe"),
    lambda folder: (folder / "a b\n.txt").write_text("x"),
    lambda folder: (folder / ".hidden").write_text("x"),
], ids=["link", "pipe", "folder", "binary", "not utf-8", "bad name", "hidden"])
def test_anything_but_a_plain_text_file_fails_the_job(tmp_path, make):
    make(tmp_path)
    with pytest.raises(JobFailed) as wrong:
        box.collect(tmp_path)
    assert wrong.value.why == "output"


@linux
def test_too_much_output_fails_the_job(tmp_path, monkeypatch):
    monkeypatch.setattr(box, "OUT_FILES", 3)
    for number in range(4):
        (tmp_path / f"{number}.txt").write_text("x")
    with pytest.raises(JobFailed, match="more than"):
        box.collect(tmp_path)


@linux
def test_a_missing_or_other_gvisor_is_no_sandbox(tmp_path):
    with pytest.raises(JobFailed) as wrong:
        Box(runsc=tmp_path / "runsc").image_id()
    assert wrong.value.why == "no_box"
    other = tmp_path / "other"
    other.write_text("#!/bin/sh\necho runsc version release-20250101.0\n")
    other.chmod(0o755)
    with pytest.raises(JobFailed, match="gVisor release-20261223.0"):
        Box(runsc=other).image_id()


@linux
def test_what_podman_leaves_where_it_was_started_goes_with_the_job(tmp_path, monkeypatch):
    """On a full memory Podman's helper writes a file `oom` into the current folder. It once lay in this repository."""
    here, out = tmp_path / "here", tmp_path / "work/out"
    here.mkdir()
    out.mkdir(parents=True)
    monkeypatch.chdir(here)
    assert box._watch(["sh", "-c", "touch oom"], "n", out, 10).code == 0
    assert not list(here.iterdir())


@linux
def test_a_job_that_writes_too_much_is_stopped_while_it_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(box, "OUT_MB", 1)
    monkeypatch.setattr(box, "_tell", lambda command: None)
    out = tmp_path / "out"
    out.mkdir()
    ended = box._watch(["sh", "-c", f"head -c 3000000 /dev/zero > {out}/a; exec sleep 20"], "n", out, 15)
    assert (ended.stopped, ended.took_s < 5) == ("output", True)
