"""The sandbox around a job: what comes out, how it ends, and how Podman is called. Nothing here starts a container."""

import json
import os
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest
from hive_composer.sandbox import box
from hive_composer.sandbox.box import Box, Ended, JobFailed

linux = pytest.mark.skipif(sys.platform == "win32", reason="the sandbox runs on Linux only")
CODE = {"code1": Path("/srv/code1")}


def command(**changes) -> list[str]:
    given = {"name": "n", "box": Box(runsc=Path("/r/runsc")), "image": "sha256:1", "order": {}, "code": CODE, "out": Path("/w/out")}
    return box.podman(**given | changes)


@linux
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


@linux
def test_the_reason_does_not_name_the_folder_of_this_computer():
    """It becomes a gap in the bundle, and the folder holds the name of a user."""
    with pytest.raises(JobFailed) as failed:
        command(code={"code1": Path("/home/tester/a b")})
    assert "tester" not in str(failed.value) and "' '" in str(failed.value)


def test_the_keys_of_the_service_do_not_reach_podman(monkeypatch):
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", "/run/keys")
    monkeypatch.setenv("CONTAINERS_CONF", "/home/me/own.conf")
    assert "CREDENTIALS_DIRECTORY" not in box._env()
    assert box._env()["CONTAINERS_CONF"] == str(box.HERE / "containers.conf")


@linux
def test_podman_is_looked_for_only_among_the_programs_of_this_computer(monkeypatch, tmp_path):
    (tmp_path / "podman").write_text("#!/bin/sh\necho not the real one\n")
    (tmp_path / "podman").chmod(0o700)
    monkeypatch.setenv("PATH", f"{tmp_path}:/mnt/c/Windows:{os.environ['PATH']}")
    assert "not the real one" not in box._ask(["podman", "--version"])
    assert str(tmp_path) not in box._env()["PATH"] and "/mnt/" not in box._env()["PATH"]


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
    (Ended(code=-9, took_s=181, stopped=True), set(), "time"),
    (Ended(code=137, took_s=9), {"memory"}, "memory"),
    (Ended(code=2, took_s=9), {"processes"}, "processes"),
    (Ended(code=3, took_s=9, tail="OSError: [Errno 28] No space left on device: '/out/a'"), set(), "output"),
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


def packed(folder: Path, most: int = 10**7) -> Path:
    """The end of enter.sh, without the container."""
    end = (box.HERE / "enter.sh").read_text(encoding="utf-8")
    end = end[end.index("(cd "):end.index("exit ")]
    file = folder.with_name("out.tar")
    subprocess.run(["sh", "-c", end], check=True, env={"PATH": os.environ["PATH"], "out": str(folder), "packed": str(file), "out_mb": str(most // 2**20)})
    return file


@pytest.fixture
def out(tmp_path):
    (tmp_path / "out").mkdir()
    yield tmp_path / "out"
    subprocess.run(["rm", "-rf", str(tmp_path / "out")], check=True)  # Python cannot remove the deep folders, and pytest would try


@linux
def test_plain_text_files_come_out(out):
    assert box.collect(packed(out)) == {}
    for name in ("result.json", "robot_1.urdf", "T"):
        (out / name).write_text("{}")
    assert list(box.collect(packed(out)).items()) == [("T", b"{}"), ("result.json", b"{}"), ("robot_1.urdf", b"{}")]


def deep(folder: Path) -> None:
    here = Path.cwd()
    os.chdir(folder)
    for _ in range(1500):
        os.mkdir("d")
        os.chdir("d")
    os.chdir(here)


def holes(folder: Path) -> None:
    for number in range(4):
        with (folder / f"{number}.txt").open("wb") as file:
            file.truncate(60 * 2**20)


@linux
@pytest.mark.parametrize("make", [
    lambda folder: (folder / "a.txt").symlink_to("/etc/hostname"),
    lambda folder: os.mkfifo(folder / "a.txt"),
    lambda folder: (folder / "a.txt").mkdir(),
    lambda folder: (folder / "a.bin").write_bytes(b"\x7fELF\0\0"),
    lambda folder: (folder / "a.txt").write_bytes(b"\xff\xfe"),
    lambda folder: (folder / "a b\n.txt").write_text("x"),
    lambda folder: (folder / ".hidden").write_text("x"),
    lambda folder: (folder / "--checkpoint-action=exec=touch gone").write_text("x"),
    lambda folder: ((folder / "a.txt").write_text("x"), os.link(folder / "a.txt", folder / "b.txt")),
    deep, holes,
], ids=["link", "pipe", "folder", "binary", "not utf-8", "bad name", "hidden", "option", "second name", "deep", "holes"])
def test_anything_but_a_plain_text_file_fails_the_job(out, make):
    make(out)
    with pytest.raises(JobFailed) as wrong:
        box.collect(packed(out))
    assert wrong.value.why == "output"
    assert out.with_name("out.tar").stat().st_size < 20 * 2**20


@linux
def test_too_much_output_fails_the_job(out, monkeypatch):
    monkeypatch.setattr(box, "OUT_FILES", 3)
    for number in range(4):
        (out / f"{number}.txt").write_text("x")
    with pytest.raises(JobFailed, match="more than"):
        box.collect(packed(out))


@linux
def test_only_a_job_without_robot_code_can_say_that_there_is_no_sandbox(monkeypatch):
    def watch(command, name, work, longest_s):
        alone = json.loads(command[-1]) == box.NOTHING
        (work / "out.tar").write_bytes(b"\0" * 10240)
        return Ended(code=codes[alone], took_s=1)
    monkeypatch.setattr(box, "_watch", watch)
    monkeypatch.setattr(box, "_tell", lambda command: None)
    monkeypatch.setattr(Box, "image_id", lambda self: "sha256:1")
    for of_nothing, why in ((0, "job"), (box.NO_BOX, "no_box"), (126, "no_box")):
        codes = {True: of_nothing, False: box.NO_BOX}
        with pytest.raises(JobFailed) as wrong:
            Box().run({"do": "launch"}, CODE)
        assert wrong.value.why == why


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
    here, work = tmp_path / "here", tmp_path / "work"
    here.mkdir()
    work.mkdir()
    monkeypatch.chdir(here)
    assert box._watch(["sh", "-c", "touch oom"], "n", work, 10).code == 0
    assert not list(here.iterdir())


TRACE = "Traceback (most recent call last):\n  File \"/opt/x.py\", line 1, in f\n    import a\nModuleNotFoundError: No module named 'a'\n"


@pytest.mark.parametrize(("printed", "said"), [
    (TRACE, "ModuleNotFoundError: No module named 'a'"),
    ("error: package 'b' not found\nwhen processing file: c.xacro\n", "error: package 'b' not found when processing file: c.xacro"),
    ("\x1b[31mwarning: old\x1b[0m\n" + TRACE, "warning: old ModuleNotFoundError: No module named 'a'"),
])
def test_the_gap_of_a_failed_command_tells_what_the_command_said(monkeypatch, printed, said):
    """Its own words stood behind the long path of the file, and the end of the line was cut off."""
    monkeypatch.syspath_prepend(str(Path(box.__file__).parent / "image"))
    import job
    wrong = RuntimeError(f"executed command failed. Command: /opt/ros/jazzy/bin/xacro {'/long' * 40}/a.xacro\nCaptured stderr output: {printed}")
    assert job.reason(wrong).startswith(f"RuntimeError: {said} (executed command failed. Command: /opt/ros/jazzy/bin/xacro /long")
    assert len(job.reason(wrong)) <= 200


@pytest.mark.parametrize(("kind", "text", "said"), [
    ("SubstitutionFailure", "error: <class 'ament_index_python.packages.PackageNotFoundError'>: \"package 'lbr_description' not found, "
     "searching: ['/tmp/robot', '/opt/ros/jazzy']\"", "The package lbr_description is neither in the code nor in the sandbox."),
    ("RuntimeError", "Included launch description missing required argument 'robot_ip' (description: 'IP address.'), given: []",
     "It needs a value for robot_ip, which only this robot has. Hand in its start script, with the line that starts this file."),
    ("RuntimeError", "Required launch argument 'robot_sn' (description: 'Serial number.') was not provided",
     "It needs a value for robot_sn, which only this robot has. Hand in its start script, with the line that starts this file."),
    ("RuntimeError", 'Required launch argument "robot_sn" was not provided.',
     "It needs a value for robot_sn, which only this robot has. Hand in its start script, with the line that starts this file."),
    ("RuntimeError", "no such thing", "RuntimeError: no such thing"),
    ("TypeError", "function missing required argument 'day' (pos 3)", "TypeError: function missing required argument 'day' (pos 3)"),
    ("TypeError", "Missing required argument 'x'", "TypeError: Missing required argument 'x'"),
    ("TypeError", "main() missing 1 required positional argument: 'ctx'", "TypeError: main() missing 1 required positional argument: 'ctx'"),
    ("RuntimeError", "required argument 'robot_ip' is set to a value that does not fit",
     "RuntimeError: required argument 'robot_ip' is set to a value that does not fit"),
    ("RuntimeError", f"Required launch argument '{'do this. ' * 40}' was not provided", f"RuntimeError: Required launch argument '{'do this. ' * 40}"[:200]),
])
def test_the_gap_says_what_is_missing_in_plain_words(monkeypatch, kind, text, said):
    """xarm_ros2, flexiv_ros2 and fanuc_driver stop at a value that stands in no repository. The way to give it exists and was not said."""
    monkeypatch.syspath_prepend(str(Path(box.__file__).parent / "image"))
    import job
    assert job.reason(type(kind, (Exception,), {})(text)) == said


ONE, TWO = {"name": "robot_description", "file": "robot_1.urdf"}, {"name": "robot_description", "file": "robot_2.urdf"}
RENAMED = ["--ros-args", "-r", "__node:=left"]


@pytest.mark.parametrize(("asked", "nodes", "answer"), [
    ("/rsp", [{"settings": [ONE]}], "<robot A>"),
    ("rsp", [{"settings": [ONE, TWO]}], "<robot B>"),  # the later one wins
    ("/rsp", [{"settings": [ONE, TWO, ONE]}], None),  # unless a third one is written in another section
    ("/rsp", [{"settings": [ONE, {"file": "rate.yaml"}]}], "<robot A>"),
    ("/rsp", [{"settings": [ONE, {"file": "model.yaml"}]}], None),
    ("/rsp", [{"settings": [{"file": "model.yaml"}, ONE]}], None),  # its section for this node comes after the one for all
    ("/rsp", [{"settings": [ONE, {"file": "params_1.yaml"}]}], None),  # one that launch wrote just now
    ("/rsp", [{"settings": [ONE, {"file": "broken.yaml"}]}], None),
    ("/rsp", [{"settings": [ONE, {"file": "gone.yaml"}]}], None),
    ("/rsp", [{"settings": [ONE], "arguments": ["--ros-args", "-p", "robot_description:=x"]}], None),
    ("/rsp", [{"settings": [ONE], "arguments": ["--ros-args", "--params-file", "model.yaml"]}], None),
    ("/rsp", [{"settings": [ONE], "arguments": ["--ros-args", "--params-file", "rate.yaml", "-p", "rate:=5"]}], "<robot A>"),
    ("/rsp", [{"settings": [ONE], "arguments": RENAMED}], None),
    ("/left", [{"settings": [ONE], "arguments": RENAMED}], "<robot A>"),
    ("/left", [{"settings": [ONE], "arguments": ["--ros-args", "--remap", "__name:=left", "-r", "__node:=b"]}], "<robot A>"),  # the first one wins
    ("/left", [{"settings": [ONE], "arguments": ["__node:=left"]}], "<robot A>"),  # the old form, which rcl still takes
    ("/left", [{"settings": [ONE], "arguments": ["--ros-args", "--", "-r", "__node:=left"]}], "<robot A>"),
    ("/rsp", [{"settings": [ONE], "arguments": ["--ros-args", "-r", "other:__node:=left"]}], "<robot A>"),
    ("/left", [{"settings": [ONE], "arguments": ["--ros-args", "-r", "program:__node:=left"]}], "<robot A>"),
    ("/a/rsp", [{"settings": [ONE], "arguments": ["--ros-args", "-r", "__ns:=/a"]}], "<robot A>"),
    ("/a/rsp", [{"settings": [ONE], "arguments": ["--ros-args", "-r", "__ns:=/a"], "namespace": "/b"}], "<robot A>"),
    ("/rsp", [{"settings": [ONE], "renames": [{"from": "__node", "to": "left"}]}], "<robot A>"),  # name= stands in front of it
    ("/left", [{"settings": [ONE], "renames": [{"from": "__node", "to": "left"}], "name": None}], "<robot A>"),
    ("/program", [{"settings": [ONE], "name": None}], "<robot A>"),
    ("/rsp", [{"settings": [ONE]}, {"settings": [TWO]}], None),  # nobody knows which of the two answers
    ("/rsp", [{"settings": [ONE]}, {"settings": [ONE]}], "<robot A>"),
    ("/rsp", [{"settings": [ONE]}, {"settings": [TWO], "arguments": RENAMED}], "<robot A>"),
    ("/rsp", [{"settings": [{"name": "robot_description", "value": "x"}]}], None),
    ("/rsp", [], None),
])
def test_a_node_answers_under_its_own_name_with_what_it_would_have(monkeypatch, tmp_path, asked, nodes, answer):
    """As rcl and rclcpp of Jazzy do it: the first rule for a name wins. Settings are sorted by the section of the parameter
    files that they stand in, so a file that names the setting too can win wherever it stands. Then nobody guesses."""
    monkeypatch.syspath_prepend(str(Path(box.__file__).parent / "image"))
    import job
    command = types.ModuleType("launch.substitutions.command")
    for name, module in {"launch": types.ModuleType("launch"), "launch.substitutions": types.ModuleType("launch.substitutions"),
                         "launch.substitutions.command": command}.items():
        monkeypatch.setitem(sys.modules, name, module)
    sys.modules["launch.substitutions"].command = command
    monkeypatch.setattr(job, "CODE", tmp_path)
    (tmp_path / "rate.yaml").write_text("rsp:\n  ros__parameters:\n    rate: 5.0  # robot_description comes from the launch file\n")
    (tmp_path / "model.yaml").write_text("/**:\n  ros__parameters:\n    rate: 5.0\nrsp:\n  ros__parameters:\n    robot_description: x\n")
    (tmp_path / "broken.yaml").write_text("rsp: [\n")
    walk = job.Walk(types.SimpleNamespace(environment={}))
    walk.texts = {"<robot A>": "robot_1.urdf", "<robot B>": "robot_2.urdf", "a:\n  rsp: {ros__parameters: {robot_description: x}}\n": "params_1.yaml"}
    walk.nodes = [{"program": "program", "name": "rsp", "namespace": None, "arguments": [], "renames": []} | one for one in nodes]
    walk.answer()
    words = ["ros2", "param", "get", "--hide-type", asked, "robot_description"]
    if answer:
        assert command.subprocess.run(words).stdout == answer
    else:
        with pytest.raises(job.Running, match="^It asks the running robot"):
            command.subprocess.run(words)


@pytest.mark.parametrize(("wrong", "said"), [
    (KeyError("LDS_MODEL"), "It needs the variable LDS_MODEL of the robot's computer, and nobody gave it. Hand in"),
    (Exception("environment variable 'LDS_MODEL' does not exist"), "It needs the variable LDS_MODEL of the robot's computer, and"),
    (TypeError("float() argument must be a string or a real number, not 'NoneType'"),
     "TypeError: float() argument must be a string or a real number, not 'NoneType'. It asked for the variable LDS_MODEL of the "
     "robot's computer, and nobody gave it. Hand in"),
    (KeyError("size"), "KeyError: 'size'. It asked for the variable LDS_MODEL of the robot's computer, and"),
])
def test_the_gap_names_the_variable_of_the_robots_computer(monkeypatch, wrong, said):
    monkeypatch.syspath_prepend(str(Path(box.__file__).parent / "image"))
    import hive_asked
    import job
    monkeypatch.setattr(hive_asked, "missing", {"LDS_MODEL": None})
    assert job.reason(wrong).startswith(said) and "export LDS_MODEL=" in job.reason(wrong)
