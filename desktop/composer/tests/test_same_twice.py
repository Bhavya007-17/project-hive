"""Two readings of the same code give the same facts, matches and description, and two runs the same package.

Each is its own process with its own folder and its own order of sets (PYTHONHASHSEED). It needs Betterleaks and, for
the three robots of task s3, their clones. The packages are made with draft bricks, which nobody approved.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CLONES = Path.home() / "composer-work/repos"
BETTERLEAKS = os.environ.get("BETTERLEAKS", "")
ROBOTS = {"bunker": ("agilexrobotics__bunker_ros2", "wheeled_base"),
          "jpl_rover": ("nasa-jpl__osr-rover-code", "wheeled_base"),
          "so101": ("ros-physical-ai__ros2_so_arm", "fixed_arm"),
          "px4_drone": (None, "multirotor")}  # the made-up drone with the made-up parameter file


def reading(name: str, folder: Path) -> str:
    """One reading of one robot, as one text."""
    from hive_composer import shapes
    from hive_composer.describe import manifest
    from hive_composer.library import load
    from hive_composer.match import find
    from hive_composer.read import pipeline
    from robots import made_up

    clone, body = ROBOTS[name]
    uploads = folder / "uploads"
    uploads.mkdir(parents=True)
    if clone is None:
        message, fetch = made_up.message("gray_camera_drone", uploads), made_up.fetcher
    else:
        commit = subprocess.run(["git", "-C", str(CLONES / clone), "rev-parse", "HEAD"], check=True,
                                capture_output=True, text=True).stdout.strip()
        message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "not_provided": ["deploy_config"], "by": "Tester",
                   "inputs": [{"kind": "code", "repo": "https://example.org/made-up/" + clone, "commit": commit,
                               "path": "."}]}

        def fetch(repo, commit, target):
            shutil.copytree(CLONES / clone, target, symlinks=True, ignore=shutil.ignore_patterns(".git"))

    read = pipeline.read(message, folder / "work", Path(BETTERLEAKS), message["robot_id"], uploads, fetch)
    library = load(drafts=True)
    matches = find.match(read.facts, library, body, message, "jazzy")
    description = manifest.describe(read.facts, matches, library, message["robot_id"], body)
    return "\n".join(shapes.write(read.facts) if at == 0 else repr_json(one)
                     for at, one in enumerate((read.facts, matches, description))) + \
        "\n" + " ".join(shapes.content_hash(one) for one in (read.facts, matches, description))


def repr_json(message: dict) -> str:
    import json

    return json.dumps(message, ensure_ascii=False, indent=1)


@pytest.mark.parametrize("name", ROBOTS)
def test_two_readings_are_the_same(name, tmp_path):
    clone = ROBOTS[name][0]
    if not BETTERLEAKS or clone and not (CLONES / clone).is_dir():
        pytest.skip("NOT RUN: it needs BETTERLEAKS and the clone of this robot")
    texts = []
    for seed in ("1", "2"):
        folder, out = tmp_path / f"run{seed}", tmp_path / f"out{seed}.txt"
        subprocess.run([sys.executable, __file__, name, str(folder), str(out)], check=True,
                       env=os.environ | {"PYTHONHASHSEED": seed})
        texts.append(out.read_text("utf-8"))
        assert str(tmp_path) not in texts[-1], "the folder of the run is in the output"
    assert texts[0] == texts[1]


def whole_run(name: str, folder: Path, run_id: str, now: float) -> str:
    """One whole run of one robot at a given time: all that it makes, as one JSON text."""
    from hive_composer import compose
    from hive_composer.sandbox import setups
    from hive_composer.service import work
    from run_robot import message_of

    uploads = folder / "uploads"
    uploads.mkdir(parents=True)
    message, fetch = message_of(name, uploads)
    robot = message["robot_id"]
    network = {robot: {"host_name": f"{robot}.hive.lan", "ip": "10.42.0.20", "ros_domain_id": 20, "ros_distro": "jazzy"}}
    settings = compose.Settings(Path(BETTERLEAKS), network, drafts=True, uploads=uploads, fetcher=fetch, now=lambda: now)
    order = work.Order(run_id, robot, 1, message)
    try:
        built, extra = compose.compose(order, folder / "work", settings)
    except setups.Several as several:  # nobody picked one: the first, both times
        shutil.rmtree(folder / "work")
        order = work.Order(run_id, robot, 1, message, setup_id=several.listed[0]["setup_id"])
        built, extra = compose.compose(order, folder / "work", settings)
    made = {"package": built.package, "graph": built.graph, "plan": built.plan, "bundle": built.bundle,
            "matches": built.matches} | extra
    return repr_json(made)


def differing(one, other, at: str = "") -> set[str]:
    """The names of the fields in which two messages differ, each with the way to it."""
    if isinstance(one, dict) and isinstance(other, dict) and one.keys() == other.keys():
        return set().union(*(differing(one[key], other[key], f"{at}.{key}") for key in one))
    if isinstance(one, list) and isinstance(other, list) and len(one) == len(other):
        return set().union(*(differing(a, b, f"{at}[]") for a, b in zip(one, other)))
    return set() if one == other else {at.lstrip(".")}


# What a run may write differently: when it was made, its number, and the hashes over these.
MAY_DIFFER = {"created_at", "stated_at", "run_id", "package_hash", "plan_hash", "bundle_hash"}


def run_apart(tmp_path: Path, label: str, seed: str, *words: str) -> str:
    out = tmp_path / f"{label}.txt"
    subprocess.run([sys.executable, __file__, *words[:1], str(tmp_path / label), str(out), *words[1:]], check=True,
                   env=os.environ | {"PYTHONHASHSEED": seed})
    text = out.read_text("utf-8")
    assert str(tmp_path) not in text, "the folder of the run is in the output"
    return text


def test_what_the_sandbox_says_is_the_same_in_every_run():
    from hive_composer.sandbox import box

    said = []
    for number, ident in (("8", "3f9a" * 16), ("91", "07bc" * 16)):
        line = (f"Error: crun at 2027-01-01T04:0{number[0]}:11.5+05:30, pid {number}: `/usr/bin/crun start {ident}` in "
                f"/tmp/hive-box-x{number}k/out for hive-box-{ident[:12]} failed: exit status 128")
        with pytest.raises(box.JobFailed) as stopped:
            box._judge(box.Ended(code=126, took_s=1, tail=line), set(), 120)
        said.append(str(stopped.value))
    assert said[0] == said[1]
    assert "start <id>" in said[0] and said[0].endswith("failed: exit status 128"), said[0]


@pytest.mark.parametrize("first, second", [
    ("TypeError: cannot join <launch.LocalSubstitution object at 0x7ff3a2b4c5d60>",
     "TypeError: cannot join <launch.LocalSubstitution object at 0x7f001122aab10>"),
    ("fatal error [signal SIGSEGV pc=0xc000123456]", "fatal error [signal SIGSEGV pc=0xc000654321]"),
    ("W0101 04:30:11.123456  245402 util.go:64] FATAL ERROR: x", "W0102 11:02:59.000001    7120 util.go:64] FATAL ERROR: x"),
    ("open /proc/24540/ns/net: permission denied", "open /proc/977/ns/net: permission denied"),
    ("unit run-r3f9a3f9a3f9a.scope failed", "unit run-u812.scope failed"),
])
def test_addresses_and_numbers_of_one_run_are_left_out(first, second):
    from hive_composer.sandbox import box

    assert box._stable(first) == box._stable(second)


@pytest.mark.parametrize("code, why", [(126, "no_box"), (1, "job"), (70, "no_box")])
def test_no_gap_of_a_failed_job_names_a_folder_of_this_computer(code, why):
    import tempfile

    from hive_composer.sandbox import box

    home, temporary, ident = str(Path.home()), tempfile.gettempdir(), "3f9a" * 16
    mounted = home + "/composer/runs/c7/work/clean/code1"
    line = f"cannot open {mounted}/own/a.yaml, {home}/.local/bin/runsc, {temporary}/hive-box-a8_x/out, /run/user/1000/c/{ident}"
    with pytest.raises(box.JobFailed) as stopped:
        box._judge(box.Ended(code=code, took_s=1, tail=box._stable(line, {"code1": Path(mounted)})), set(), 120)
    for said in (str(stopped.value), str(box.JobFailed("no_box", f"gVisor is not at {home}/.local/bin/runsc."))):
        assert not any(word in said for word in (home, temporary + "/", "/run/user/1000", ident, "runs/c7")), said
    assert stopped.value.why == why and "/code/code1/own/a.yaml" in str(stopped.value)


@pytest.mark.sandbox
@pytest.mark.parametrize("name", ROBOTS)
def test_two_runs_give_the_same_package_and_hash(name, tmp_path):
    import json

    clone = ROBOTS[name][0]
    if not BETTERLEAKS or clone and not (CLONES / clone).is_dir():
        pytest.skip("NOT RUN: it needs BETTERLEAKS and the clone of this robot")
    first = run_apart(tmp_path, "one", "1", name, "c1", "1000")
    assert first == run_apart(tmp_path, "two", "2", name, "c1", "1000"), "same order and time, other bytes"
    later = run_apart(tmp_path, "later", "2", name, "c2", "2000")
    paths = differing(json.loads(first), json.loads(later))
    print(sorted(paths))
    assert {path.rpartition(".")[2] for path in paths} <= MAY_DIFFER, sorted(paths)
    assert "package.created_at" in paths and "package.package_hash" in paths


if __name__ == "__main__":
    name, folder, out, *run = sys.argv[1:]
    text = whole_run(name, Path(folder), run[0], float(run[1])) if run else reading(name, Path(folder))
    Path(out).write_text(text, encoding="utf-8")
