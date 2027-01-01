"""Which setups the code holds, with a box that answers what the test says. The real sandbox is in test_sandbox_walls.py."""

import importlib.util
import json
import random
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from hive_composer.read.intake import BadIntake, Intake, Taken, kind_of
from hive_composer.read.redact import Cleaned
from hive_composer.sandbox import scripts, setups
from hive_composer.sandbox.box import JobFailed

IMAGE = Path(setups.__file__).with_name("image")
sys.path.insert(0, str(IMAGE))  # as in the image: job.py takes hive_asked.py from its own folder
spec = importlib.util.spec_from_file_location("job", IMAGE / "job.py")
job = importlib.util.module_from_spec(spec)
spec.loader.exec_module(job)

BODY = b"<robot name='r'><link name='base'/></robot>"
PACKAGE = {"my_robot/package.xml": "<package><name>my_robot</name></package>"}


class FakeBox:
    """`choices`: launch file to what each set of arguments gives. A set with the same word starts the same robot."""

    def __init__(self, choices: dict | None = None, bodies: dict | None = None, fails: dict | None = None) -> None:
        self.choices, self.bodies, self.fails, self.asked = choices or {}, bodies or {}, fails or {}, []

    def run(self, order, code):
        self.asked.append((order["do"], order["file"], order["arguments"]))
        name = Path(order["file"]).name
        if name in self.fails or "*" in self.fails:
            raise JobFailed(*self.fails.get(name, self.fails.get("*")))
        given = order["arguments"]
        if order["do"] in ("compare", "fingerprint"):
            sets = self.choices.get(name, [({}, name)])
            if order["do"] == "fingerprint":
                sets = [(given, next((key for one, key in sets if one == given), f"{name} {given}"))]
            return {"result.json": json.dumps({"left_out": 0, "sets": [{"arguments": one, "hash": key} for one, key in sets]}).encode()}
        body = {"robot_1.urdf": self.bodies[name]} if name in self.bodies else {}
        return {"result.json": b'{"version": "1.2.3"}'} | body


class Robot:
    def __init__(self, folder: Path, files: dict[str, str], xacro: dict[str, list[str] | None] | None = None) -> None:
        self.known = folder / "setups.json"
        repo = folder / "clean/repo1"
        for name, text in (PACKAGE | files).items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(text, "utf-8")
        listed = {name: {"kind": kind_of(name, text.encode())} for name, text in (PACKAGE | files).items()}
        taken = [Taken("code1", "code", ".", "", folder=repo, files=listed)]
        self.message = {"inputs": [{"kind": "code", "path": "."}]}
        for number, (name, given) in enumerate((xacro or {}).items(), 1):
            taken.append(Taken(f"urdf{number}", "urdf", name, "", folder=repo, files={name: listed[name]}))
            self.message["inputs"].append({"kind": "urdf", "path": name} | ({"xacro_args": given} if given else {}))
        self.taken = Intake("rover-01", tuple(taken), (), (), ())
        self.cleaned = Cleaned({one.id: repo for one in taken}, (), (), {})

    def jobs(self, box, picked=""):
        return setups.jobs(self.message, self.taken, self.cleaned, picked, self.known, box)

    def listed(self, box):
        with pytest.raises(setups.Several) as several:
            self.jobs(box)
        return {one["title"]: one["setup_id"] for one in several.value.listed}


def launch(*names):
    return {f"my_robot/launch/{name}": "" for name in names}


# How many setups there are


def test_one_setup_goes_on_without_a_question(tmp_path):
    box = FakeBox({"a.launch.py": [({}, "same"), ({"debug": "true"}, "same")]}, {"a.launch.py": BODY})
    [done] = Robot(tmp_path, launch("a.launch.py")).jobs(box)
    assert (done.program, done.version, done.file, done.arguments, done.why) == ("launch", "1.2.3", "my_robot/launch/a.launch.py", {}, "")
    assert done.made_from == ("code1",) and done.files["robot_1.urdf"] == BODY


def test_no_launch_file_is_no_setup(tmp_path):
    assert Robot(tmp_path, {"my_robot/a.py": "x = 1"}).jobs(FakeBox()) == []


def test_a_python_file_beside_the_launch_files_is_no_setup(tmp_path):
    """`launch/__init__.py` and helpers stand in many packages. ros2 launch refuses a file without generate_launch_description."""
    text = "def generate_launch_description():\n    return LaunchDescription([])\n"
    files = {"my_robot/launch/__init__.py": "", "my_robot/launch/tools.py": "def ports():\n    return []\n", "my_robot/launch/up.py": text}
    [done] = Robot(tmp_path, files).jobs(FakeBox())
    assert done.file == "my_robot/launch/up.py"


def test_two_different_results_are_asked_and_the_pick_fixes_the_arguments(tmp_path):
    robot = Robot(tmp_path, launch("a.launch.py", "b.launch.py"))
    box = FakeBox({"a.launch.py": [({}, "1"), ({"arm": "true"}, "2")], "b.launch.py": [({}, "1")]})
    listed = robot.listed(box)
    assert list(listed) == ["my_robot/launch/a.launch.py", "my_robot/launch/a.launch.py arm:=true"]  # b is the same as a
    box.asked.clear()
    [done] = robot.jobs(box, listed["my_robot/launch/a.launch.py arm:=true"])
    assert done.arguments == {"arm": "true"}
    assert box.asked == [("launch", "repo1/my_robot/launch/a.launch.py", {"arm": "true"})]  # nothing is compared again
    robot.known.unlink()  # a reading that starts anew finds the same names
    assert robot.jobs(box, listed["my_robot/launch/a.launch.py arm:=true"]) == [done]


def test_a_pick_that_is_not_there_stops(tmp_path):
    robot = Robot(tmp_path, launch("a.launch.py", "b.launch.py"))
    robot.listed(FakeBox())
    with pytest.raises(ValueError, match="not in the code"):
        robot.jobs(FakeBox(), "s000000000000")


def test_what_the_robot_does_not_run_is_no_setup(tmp_path):
    files = launch("a.launch.py") | {"my_robot/test/t.launch.py": "", "my_robot/examples/e.launch.py": "", ".github/x.launch.py": "",
                                     "old/COLCON_IGNORE": "", "old/launch/o.launch.py": ""}
    assert len(Robot(tmp_path, files).jobs(FakeBox())) == 1


# Start scripts


SCRIPT = """#!/bin/bash
# ros2 launch my_robot old.launch.py
source install/setup.bash && ros2 launch my_robot a.launch.py arm:=true name:="my robot" &
echo "ros2 launch my_robot c.launch.py"
ros2 launch ./my_robot/launch/b.launch.py
"""


def test_a_start_script_is_one_setup_with_all_its_launch_files(tmp_path):
    robot = Robot(tmp_path, launch("a.launch.py", "b.launch.py", "c.launch.py") | {"start.sh": SCRIPT})
    listed = robot.listed(FakeBox())
    first = "start.sh: my_robot/launch/a.launch.py arm:=true name:=my robot, my_robot/launch/b.launch.py"
    assert list(listed) == [first, *(f"my_robot/launch/{name}.launch.py" for name in "abc")]
    done = robot.jobs(FakeBox(), listed[first])
    assert [(one.file[-11:], one.arguments) for one in done] == [("a.launch.py", {"arm": "true", "name": "my robot"}), ("b.launch.py", {})]


def test_each_branch_of_a_script_is_a_setup_of_its_own(tmp_path):
    script = ("ros2 launch my_robot a.launch.py\nif [ -f x ]; then echo; fi\nif [ \"$1\" = lidar ]; then\n  ros2 launch my_robot b.launch.py\n"
              "else\n  ros2 launch my_robot c.launch.py\nfi\n")
    listed = Robot(tmp_path, launch("a.launch.py", "b.launch.py", "c.launch.py") | {"start.sh": script}).listed(FakeBox())
    assert list(listed)[:2] == [f"start.sh: my_robot/launch/a.launch.py, my_robot/launch/{name}.launch.py" for name in "bc"]


A, B = "ros2 launch my_robot a.launch.py", "ros2 launch my_robot b.launch.py"


@pytest.mark.parametrize(("text", "expected"), [
    (f"if [ x ]; then {A}; elif [ y ]; then {B}; fi", ["a", "b"]),
    (f"if [ x ]; then\n  if [ y ]; then {A} & fi\n  {B}\nfi", ["a b", "b"]),
    (f"if [ x ]; then {A} & fi\nif [ y ]; then {B} & fi", ["a b", "a", "b"]),
    (f"[ -e /dev/arm ] && {A} &\n{B}", ["a b", "b"]),
    (f"source x && {A}", ["a"]),
    (f"[ -d ws ] || {{ echo no; exit 1; }}\n{A}", ["a"]),
    (f"if [ x ]; then {A}; exit 0; fi\n{B}", ["a", "b"]),
    (f"if [ x ]; then exec {A}; fi\n{B}", ["a", "b"]),
    (f"real() {{\n  {A}\n}}\nfunction sim\n{{\n  {B}\n}}\ncase $1 in\n real|robot) real;;\n sim ) sim ;;\n *) exit 2;;\nesac", ["a", "b"]),
    (f"never() {{ {A}; }}\n{B}", ["b"]),
    (f"again() {{ {A}; again; }}\nagain", ["a"]),
    (f"while true; do {A}; done # if", ["a"]),
    (f"for i in 1 2; do\n  {A} &\ndone\nwait\n{B}", ["a b"]),
    (f"fi\nesac\n}}\n;;\n{A}\ncase", ["a"]),
    (f"arm() {{\n  [ x ] || return 1\n  {A} &\n}}\narm\n{B}", ["b", "a b"]),
    (f"arm() {{ {A}; return; {B}; }}\narm\narm", ["a a"]),
    (f"{A} &\n[ x ] && return\n{B}", ["a", "a b"]),
    (f"usage() {{ cat <<-'END' >&2\n  {A}\n  END\n}}\n[ $# = 0 ] && usage && exit 1\n{B}", ["b"]),
    (f"[ $1 = -h ] && cat << EOF && exit\n{A}\nEOF\n{B}", ["b"]),
    (f"cat > robot.service <<EOF\nExecStart={A}\nEOF", ["a"]),
    (f"cat <<EOF | sudo tee robot.service\nExecStart={A}\nEOF", ["a"]),
    (f"bash <<EOF\n{A}\nEOF", ["a"]),
    (f"cat <<< EOF\n{A}\nEOF", ["a"]),
    (f"echo $((1<<n))\n{A}\ncat <<EOF\n{B}", ["a b"]),
    (f"bash <<EOF\n{A}\nexit 0\nEOF\n{B}", ["a b"]),
    (f"ssh pi '{A}; exit 0'\n{B}", ["a b"]),
    (f"bash -c \"if [ x ]; then {A}; exit; fi; {B}\"\n{A}", ["a a", "b a"]),
    (f"where=$(cd ws || exit 1; pwd)\n{A}", ["a"]),
    (f"(source x; {A}) &\n[ x ] && ({B})", ["a b", "a"]),
    (f"exec {A} &\n{B}", ["a b"]),
    (f"exec > robot.log\n{A}", ["a"]),
    (f"case $1 in\n (sim) {A};;\n real) {B};;\nesac", ["a", "b"]),
    (f"echo don't\n{A}\nexit\n{B}", ["a"]),
    (f"echo \"never closed\n{A}\nexit\n{B}", ["a"]),
    (f"{A} name:=\"x; exit\"\n{B}", ["a b"]),
    (f"echo -e \"#!/bin/bash\nsource x\n{A}\" > start.sh", ["a"]),
    (f"echo '{A}' | sudo tee start.sh", ["a"]),
    (f"if ! {A}; then exit 1; fi\n{B}", ["a b"]),
    (f"if [ x ]; then {A}; elif {B}; then echo; fi", ["a", "b"]),
    (f"go() ( {A} )\nfar()\n(\n  cd ws; exit\n)\nfar\ngo\n{B}", ["a b"]),
    (f"go()\n{{\n  (cd ws)\n  {A}\n}}\ngo\n{B}", ["a b"]),
    (f"screen -X stuff \"{A}\\n\"\nscreen -X stuff '{B}^M'\nscreen -X stuff $'{B}\\015'", ["a b b"]),
    (f"alias arm='{A}'\necho \"alias arm='{A}'\" >> ~/.bashrc\n{B}", ["b"]),
    (f"echo \"now {A}\" >> robot.log\necho \"{A}\" >&2\n{B}", ["b"]),
])
def test_the_ways_through_a_script(text, expected):
    found, more = scripts.ways(text)
    assert [" ".join(words.split()[1][0] for words in one) for one in found] == expected and not more


def test_a_script_with_too_many_ways_says_so(tmp_path):
    text = "".join(f"[ x{number} ] && {A} n:={number}\n" for number in range(12))
    assert scripts.ways(text)[1] and len(scripts.ways(text)[0]) <= scripts.MOST
    assert scripts.ways("if x; then\n" * 5000 + A) == ([], True)
    *_, gap = Robot(tmp_path, launch("a.launch.py") | {"start.sh": "if x; then\n" * 5000 + A}).jobs(FakeBox())
    assert gap.file == "start.sh" and "not followed" in gap.why


@pytest.mark.parametrize("text", [f"{A}\n" * 33, "f() { " + f"{A}; " * 9 + "}\n" + "f\n" * 4, "#" * scripts.LONGEST + f"\n{A}"])
def test_a_way_or_a_script_that_is_too_long_says_so(text):
    assert scripts.ways(text) == ([], True)


def test_no_text_stops_the_reader_of_scripts():
    parts = ["if", "then", "else", "elif", "fi", "case", "case x in", "esac", ";;", ";", "&&", "||", "&", "|", "{", "}", "a)", "*)", "f()",
             "f", "function f", "exit", "exit 1", "return", "cat <<a", "a", "<<", "[ x ]", "\n", A, B, "#", "(", ")", '"', "'", "`", "$(", "((", "\\", ">"]
    pick = random.Random(0)
    for _ in range(3000):
        for one in scripts.ways(" ".join(pick.choices(parts, k=25)))[0]:
            assert one


@pytest.mark.parametrize(("name", "text"), [
    ("Dockerfile", 'FROM ros:jazzy\nCMD ["ros2", "launch", "my_robot", "a.launch.py", "arm:=true"]\n'),
    ("docker-compose.yml", "services:\n  robot:\n    command: ros2 launch my_robot a.launch.py arm:=true\n"),
    ("robot.service", "[Service]\nExecStart=/bin/bash -c 'ros2 launch my_robot a.launch.py arm:=true'\n"),
    ("start.sh", 'tmux send-keys "ros2 launch --noninteractive my_robot \\\n   a.launch.py arm:=true" C-m\n')])
def test_where_a_start_command_can_stand(tmp_path, name, text):
    listed = Robot(tmp_path, launch("a.launch.py") | {name: text}).listed(FakeBox())
    assert list(listed) == [f"{name}: my_robot/launch/a.launch.py arm:=true", "my_robot/launch/a.launch.py"]


@pytest.mark.parametrize("line", ["ros2 launch my_robot $1", "ros2 launch my_robot a.launch.py arm:=$ARM", "ros2 launch nav2_bringup nav.launch.py",
                                  "ros2 launch my_robot gone.launch.py"])
def test_a_start_line_that_nobody_can_follow_is_a_gap(tmp_path, line):
    done, gap = Robot(tmp_path, launch("a.launch.py") | {"start.sh": line}).jobs(FakeBox())
    assert not done.why and gap.file == "start.sh" and line.removeprefix("ros2 launch ") in gap.why


def test_a_start_line_with_a_hidden_word_says_that_an_argument_can_be_missing(tmp_path):
    """The filter hides a password together with what stands behind it in its line."""
    robot = Robot(tmp_path, launch("a.launch.py") | {"start.sh": "ros2 launch my_robot a.launch.py arm:=true password:=<hidden>\n"})
    done, gap = robot.jobs(FakeBox(), robot.listed(FakeBox())["start.sh: my_robot/launch/a.launch.py arm:=true password:=<hidden>"])
    assert done.arguments == {"arm": "true", "password": "<hidden>"}
    assert gap.file == "start.sh" and "hidden" in gap.why and "can be missing" in gap.why


@pytest.mark.parametrize(("text", "expected"), [
    (f"export MODEL=burger\n{A}", ["MODEL=burger a"]),
    (f"export MODEL='waffle pi' OTHER=1\n{A}", ["MODEL='waffle pi' a"]),
    (f"MODEL=burger {A}\n{B}", ["MODEL=burger a", "b"]),
    (f"(export MODEL=burger; {A})\n{B}", ["MODEL=burger a", "b"]),
    (f"export MODEL=burger\ntmux new -d '{A}'", ["MODEL=burger a"]),
    (f"tmux new -d 'export MODEL=burger; {A}'\n{B}", ["MODEL=burger a", "b"]),
    (f"pick() {{ export MODEL=burger; }}\npick\n{A}", ["MODEL=burger a"]),
    (f"[Service]\nEnvironment=\"MODEL=burger\"\nExecStart={A}", ['MODEL="burger" a']),
    (f"MODEL=burger\n{A}", ["a"]),
    (f"export MODEL=burger\nexport MODEL=$1\n{A}", ["MODEL=$1 a"]),
    (f"export MODEL=burger\nunset MODEL\n{A}", ["MODEL=$ a"]),
])
def test_a_launch_gets_what_the_script_exports_before_it(text, expected):
    """turtlebot3, ugv_ws and Dobot choose the model of the robot by a variable of its computer."""
    [found], more = scripts.ways(text, {"MODEL"})
    assert [words.replace(A.removeprefix("ros2 launch "), "a").replace(B.removeprefix("ros2 launch "), "b") for words in found] == expected
    assert not more


@pytest.mark.parametrize(("text", "expected"), [
    (f"export MODEL=burger\nMODEL=${{1:-$MODEL}}\n{A}", ["MODEL=$? a"]),  # bash keeps it exported
    (f"export MODEL=burger\nMODEL=\"$(pick \"$1\" one)\" # which\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\nMODEL=waffle COLOR=red\n{A}", ["MODEL=waffle a"]),
    (f"export MODEL=$1\nMODEL='waffle pi'\n{A}", ["MODEL='waffle pi' a"]),
    (f"export MODEL=burger\nMODEL=waffle make\nMODEL=waffle {B}\n{A}", ["MODEL=waffle b", "MODEL=burger a"]),
    (f"export MODEL=burger\nunset MODEL\nMODEL=waffle\n{A}", ["MODEL=$ a"]),  # and unset ends that
    (f"export MODEL=burger\nexport -n MODEL\nMODEL=waffle\n{A}", ["MODEL=$ a"]),
    (f"export MODEL=burger\nexport MODEL+=_pi\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\nMODEL+=_pi\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\"_\"$1\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\nsource /etc/robot.env\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\n. ./robot.env && {A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\neval \"$(cat robot.env)\"\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\nexport $(grep -v '^#' robot.env | xargs)\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\nexport $(echo MODEL=waffle)\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\nsource \"/opt/ros/$ROS_DISTRO/setup.bash\"\n. ~/ws/install/local_setup.sh\nexport WS=$(dirname $0)\n{A}", ["MODEL=burger a"]),
    (f"source /etc/robot.env\nexport MODEL=burger\n{A}", ["MODEL=burger a"]),
    (f"export MODEL=burger\nread -p 'Which one? ' MODEL\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\nwhile getopts m: MODEL; do :; done\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\ndeclare -x MODEL=waffle\n{A}", ["MODEL=$? a"]),
    (f"export MODEL=burger\ngo() {{ local MODEL=waffle; {A}; }}\ngo\nMODEL=pi\n{B}", ["MODEL=$? a", "MODEL=$ b"]),
    (f"export MODEL=burger\ngo() {{ local MODEL; export MODEL=waffle; {A}; }}\ngo\n{B}", ["MODEL=waffle a", "MODEL=$ b"]),
    (f"export MODEL=burger\nfor MODEL in waffle burger; do {A}; done", ["MODEL=$? a"]),
    (f"export MODEL=burger\nenv -u MODEL {A}\n{B}", ["MODEL=$ a", "MODEL=burger b"]),
    (f"export MODEL=burger\nenv -i {A}", ["MODEL=$ a"]),
    (f"export MODEL=burger\nsudo {A}\nsudo -E {B}", ["MODEL=$ a", "MODEL=burger b"]),
    (f"MODEL=burger sudo {A}\nsudo MODEL=burger {B}", ["a", "MODEL=burger b"]),
    (f"export MODEL=burger\nssh robot 'MODEL=pi; {A}'\n{B}", ["MODEL=$ a", "MODEL=burger b"]),
    (f"export MODEL=burger\nssh robot 'export MODEL=waffle; {A}'", ["MODEL=waffle a"]),
    (f"export MODEL=burger\nssh robot <<EOF\nMODEL=pi\n{A}\nEOF\nbash <<EOF\n{B}\nEOF", ["MODEL=$ a", "MODEL=burger b"]),
    (f"export MODEL=burger\ncat > robot.service <<EOF\nExecStart={A}\nEOF\n{B}", ["MODEL=$ a", "MODEL=burger b"]),
    (f"export MODEL=burger\necho '{A}' > start.sh\n{B}", ["MODEL=$ a", "MODEL=burger b"]),
    (f"docker run -e MODEL=burger robot {A}", ["MODEL=burger a"]),
    (f"export MODEL=burger\ndocker exec robot {A}", ["MODEL=$ a"]),
    (f"export MODEL=burger\ntmux new -d 'MODEL=$1; {A}'\n{B}", ["MODEL=$? a", "MODEL=burger b"]),
    (f"export MODEL=burger\ntmux send-keys 'export MODEL=waffle' C-m\ntmux send-keys '{A}' C-m", ["MODEL=$? a"]),
    (f"go() {{ bash -c 'MODEL=waffle; {A}'; }}\nexport MODEL=burger\ngo", ["MODEL=waffle a"]),
    (f"[Service]\nEnvironmentFile=-/etc/robot.env\nEnvironment=MODEL=burger\nExecStart={A}", ["MODEL=$? a"]),  # the file wins
    (f"[Service]\nEnvironment=MODEL=burger\nExecStart={A}\nUnsetEnvironment=MODEL", ["MODEL=$? a"]),
])
def test_what_comes_after_an_export_counts(text, expected):
    """A value that only a run knows is said as one. The one before it would be another robot."""
    [found], more = scripts.ways(text, {"MODEL"})
    assert [words.replace(A.removeprefix("ros2 launch "), "a").replace(B.removeprefix("ros2 launch "), "b") for words in found] == expected
    assert not more


@pytest.mark.parametrize("change", ["[ -n \"$1\" ] && MODEL=$1", "if [ -f robot.env ]; then source robot.env; fi",
                                    "while getopts m: o; do case $o in m) MODEL=$OPTARG;; esac; done"])
def test_a_change_on_one_way_leaves_the_other_way_as_it_is(change):
    found, more = scripts.ways(f"export MODEL=burger\n{change}\n{A}", {"MODEL"})
    assert sorted(one[0].partition(" ")[0] for one in found) == ["MODEL=$?", "MODEL=burger"] and not more


def test_a_variable_that_no_launch_gets_makes_no_ways():
    """Most names of a script stand somewhere in the code, too. Only an exported one reaches a launch file."""
    text = "export MODEL=burger\n" + "".join(f"if [ $1 = {name} ]; then {name}=1; else {name}=2; fi\n" for name in "abcdefgh")
    assert scripts.ways(text + A, {"MODEL", *"abcdefgh"}) == ([["MODEL=burger my_robot a.launch.py"]], False)
    steps = "export MODEL=burger\n" + "".join(f"if [ $1 = {name} ]; then MODEL={name}; fi\n" for name in "abcdefgh")
    assert scripts.ways(steps, {"MODEL"}) == ([], False)  # a script that launches nothing has no way to leave out
    assert scripts.ways(steps + "ros2 \\\n launch my_robot a.launch.py", {"MODEL"})[1]
    windows = f"tmux new -d 'source robot.env; {A}'\n" * 15
    [found], more = scripts.ways("export MODEL=burger\n" + windows, {"MODEL"})
    assert len(found) == 15 and not more


def test_each_model_that_a_script_exports_is_a_way_of_its_own():
    text = f"if [ $1 = big ]; then export MODEL=waffle; else export MODEL=burger; fi\n{A}"
    assert [one[0].partition(" ")[0] for one in scripts.ways(text, {"MODEL"})[0]] == ["MODEL=waffle", "MODEL=burger"]
    assert len(scripts.ways(text)[0]) == 1  # nobody asks for it, so it makes no difference


def test_two_repositories_can_each_have_a_script_of_the_same_name(tmp_path):
    robot = Robot(tmp_path, launch("a.launch.py", "b.launch.py") | {"start.sh": A})
    second = tmp_path / "clean/repo2"
    second.mkdir()
    (second / "start.sh").write_text(B, "utf-8")
    robot.taken = replace(robot.taken, taken=(*robot.taken.taken, Taken("code2", "code", ".", "", folder=second, files={
        "start.sh": {"kind": kind_of("start.sh", b"")}})))
    robot.cleaned = replace(robot.cleaned, folders=robot.cleaned.folders | {"code2": second})
    robot.message["inputs"].append({"kind": "code", "path": "."})
    assert list(robot.listed(FakeBox())) == ["start.sh: my_robot/launch/a.launch.py", "start.sh: my_robot/launch/b.launch.py"]


def test_the_sandbox_gets_the_variables_that_the_code_asks_for(tmp_path):
    script = "export MODEL=burger COLOR=red\nexport PLACE=$1\nros2 launch my_robot a.launch.py\n"
    code = {"my_robot/launch/a.launch.py": "os.environ['MODEL'], os.environ['PLACE']"}
    robot, orders = Robot(tmp_path, code | {"start.sh": script}), []

    class Box(FakeBox):
        def run(self, order, code):
            orders.append(order)
            return super().run(order, code)

    box = Box(fails={"a.launch.py": ("job", "no MODEL")})
    listed = robot.listed(box)
    assert list(listed) == ["start.sh: MODEL=burger my_robot/launch/a.launch.py (not expanded)", "my_robot/launch/a.launch.py (not expanded)"]
    robot.jobs(box, next(iter(listed.values())))
    assert [one["environment"] for one in orders] == [{"MODEL": "burger"}, {}, {"MODEL": "burger"}]


# What cannot be expanded


def test_a_file_that_fails_can_still_be_picked_and_is_a_gap_then(tmp_path):
    robot = Robot(tmp_path, launch("a.launch.py", "b.launch.py"))
    box = FakeBox(fails={"b.launch.py": ("job", "The package nav2 is neither in the code nor in the sandbox.")})
    listed = robot.listed(box)
    [done] = robot.jobs(box, listed["my_robot/launch/b.launch.py (not expanded)"])
    assert "nav2" in done.why and not done.files and done.file == "repo1/my_robot/launch/b.launch.py"


def test_a_picked_setup_that_is_gone_is_told_as_such(tmp_path):
    robot, box = Robot(tmp_path, launch("a.launch.py", "b.launch.py")), FakeBox()
    robot.listed(box)
    with pytest.raises(BadIntake, match="not in the code any more"):
        robot.jobs(box, "no-such-setup")


def test_the_same_launch_is_compared_once(tmp_path):
    script = f"{A}\n{A}\n[ x ] && {A} v:=1\n[ y ] && {A} v:=2\n"
    box = FakeBox()
    Robot(tmp_path, launch("a.launch.py") | {"start.sh": script}).listed(box)
    assert sorted(what for what, *_ in box.asked) == ["compare", "fingerprint", "fingerprint", "fingerprint"]


def test_above_the_limit_every_launch_file_is_still_listed(tmp_path, monkeypatch):
    monkeypatch.setattr(setups, "MOST_COMPARED", 2)
    robot, box = Robot(tmp_path, launch(*(f"{name}.launch.py" for name in "abcd"))), FakeBox()
    listed = robot.listed(box)
    assert [title.removeprefix("my_robot/launch/") for title in listed] == ["a.launch.py", "b.launch.py", "c.launch.py (not expanded)",
                                                                             "d.launch.py (not expanded)"]
    assert len(box.asked) == 2
    done, gap = robot.jobs(box, listed["my_robot/launch/d.launch.py (not expanded)"])
    assert done.files and not done.why and gap.why == setups.TOO_MANY


def test_what_is_open_about_setups_that_nobody_picked_is_one_gap(tmp_path):
    """A robot with 45 launch files of MoveIt gave 64 gaps about the launch files of other arms."""
    class LeftOut(FakeBox):
        def run(self, order, code):
            files = super().run(order, code)
            result = json.loads(files["result.json"])
            return files | {"result.json": json.dumps(result | ({"left_out": 243} if "left_out" in result else {})).encode()}

    robot, box = Robot(tmp_path, launch(*(f"{name}.launch.py" for name in "abcd"))), LeftOut()
    listed = robot.listed(box)
    done, own, others = robot.jobs(box, listed["my_robot/launch/b.launch.py"])
    assert done.files and (own.file, own.why) == ("my_robot/launch/b.launch.py", "243 combinations of its arguments were not compared.")
    assert others.file == "my_robot/launch/a.launch.py" and "3 places" in others.why and "243 combinations" in others.why


def test_two_launch_files_are_compared_at_the_same_time_and_the_list_keeps_its_order(tmp_path, monkeypatch):
    """One after another, an arm with 45 launch files of MoveIt took six minutes."""
    monkeypatch.setattr(setups, "_at_once", lambda: 2)
    both = threading.Barrier(2, timeout=5)

    class Slow(FakeBox):
        def run(self, order, code):
            if not order["file"].endswith("/a.launch.py"):  # the first one alone: it shows whether there is a sandbox
                both.wait()
                time.sleep(0.05 if order["file"].endswith(("/b.launch.py", "/d.launch.py")) else 0)
            return super().run(order, code)

    robot = Robot(tmp_path, launch(*(f"{name}.launch.py" for name in "abcde")))
    assert list(robot.listed(Slow())) == [f"my_robot/launch/{name}.launch.py" for name in "abcde"]


@pytest.mark.parametrize("free_kb, lanes", [(9_500_000, 2), (9_000_000, 1), (1_000_000, 1)])
def test_a_second_sandbox_starts_only_where_the_memory_of_both_is_free(tmp_path, monkeypatch, free_kb, lanes):
    (tmp_path / "meminfo").write_text(f"MemTotal:       12000000 kB\nMemAvailable:   {free_kb} kB\n", "utf-8")
    monkeypatch.setattr(setups, "MEMORY", tmp_path / "meminfo")
    assert setups._at_once() == lanes


def test_without_the_sandbox_nothing_runs_and_everything_is_a_gap(tmp_path):
    robot = Robot(tmp_path, launch("a.launch.py", "b.launch.py"))
    box = FakeBox(fails={"*": ("no_box", "gVisor did not start.")})
    listed = robot.listed(box)
    assert len(listed) == 2 and len(box.asked) == 1  # asked once, not for every file
    [done] = robot.jobs(box, next(iter(listed.values())))
    assert done.why == "gVisor did not start."


@pytest.mark.parametrize("result", [b"", b"[]", b'{"sets": []}', b'{"left_out": 0, "sets": [{"arguments": {"a": 1}}]}',
                                    b'{"left_out": 0, "sets": [{"arguments": {}, "hash": 1}]}', b'{"left_out": 0, "sets": [{}]}'])
def test_a_result_that_robot_code_spoiled_counts_as_failed(tmp_path, result):
    class Spoiled(FakeBox):
        def run(self, order, code):
            return {"result.json": result}
    [done] = Robot(tmp_path, launch("a.launch.py")).jobs(Spoiled())
    assert "cannot be read" in done.why


# The body


XACRO = {"my_robot/urdf/r.urdf.xacro": "<robot/>"}


def test_the_given_arguments_of_the_real_robot_make_the_body(tmp_path):
    robot = Robot(tmp_path, launch("a.launch.py") | XACRO, {"my_robot/urdf/r.urdf.xacro": ["arm:=true", "name:=a:=b"]})
    launched, body = robot.jobs(FakeBox(bodies={"r.urdf.xacro": BODY}))
    assert (launched.program, body.program, body.arguments) == ("launch", "xacro", {"arm": "true", "name": "a:=b"})


@pytest.mark.parametrize(("given", "expanded", "why"), [
    (None, BODY, None), (["arm:=true"], b"<!-- made --><robot name='r'>\n  <link name='base'/>\n</robot>", None),
    (["arm:=true"], b"<robot name='other'/>", setups.OTHER_BODY)])
def test_the_body_that_the_launch_file_makes_comes_first(tmp_path, given, expanded, why):
    robot = Robot(tmp_path, launch("a.launch.py") | XACRO, {"my_robot/urdf/r.urdf.xacro": given})
    first, *more = robot.jobs(FakeBox(bodies={"a.launch.py": BODY, "r.urdf.xacro": expanded}))
    assert first.files["robot_1.urdf"] == BODY and [one.why for one in more] == ([why] if why else [])


def test_a_body_with_open_arguments_is_asked(tmp_path):
    choices = {"r.urdf.xacro": [({}, "1"), ({"arm": "true"}, "2")]}
    xacro = {"my_robot/urdf/r.urdf.xacro": None}
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    listed = Robot(tmp_path / "one", XACRO, xacro).listed(FakeBox(choices))
    assert list(listed) == ["my_robot/urdf/r.urdf.xacro", "my_robot/urdf/r.urdf.xacro arm:=true"]
    _, gap = Robot(tmp_path / "two", launch("a.launch.py") | XACRO, xacro).jobs(FakeBox(choices))
    assert gap.why == setups.ASKS.format("arm")


# The choices of the arguments, as the program in the sandbox makes them


def argument(name, default, *choices, value=None):
    return {"name": name, "default": default, "value": value, "choices": list(choices)}


def test_every_known_choice_is_made():
    sets, left_out = job.variations([argument("arm", "true"), argument("mode", "slow", "slow", "fast", "crawl"), argument("port", "/dev/a"),
                                     argument("given", "false"), argument("arm", "false"), argument("needed", None)], {"given": "true"})
    assert left_out == 0 and sets[0] == {} and len(sets) == 6
    assert {"arm": "false", "mode": "fast"} in sets and {"mode": "crawl"} in sets
    assert not any("port" in one or "given" in one for one in sets)


def test_too_many_combinations_are_counted():
    sets, left_out = job.variations([argument(f"a{number}", "False") for number in range(6)], {})
    assert sets == [{}, *({f"a{number}": "True"} for number in range(6))] and left_out == 64 - 7


def test_the_two_programs_agree_on_the_longest_list():
    assert job.MOST == setups.MOST


CMAKE = """
project(own)
# install(DIRECTORY old DESTINATION share/own/launch)
install(
  DIRECTORY description/launch description/urdf
  DESTINATION share/own
)
install(DIRECTORY bringup/launch bringup/config DESTINATION "share/${PROJECT_NAME}")
install(FILES extra/a.yaml extra/gone.yaml DESTINATION ${CMAKE_INSTALL_PREFIX}/share/${PROJECT_NAME}/config/more)
install(DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}/maps/ DESTINATION share/own/worlds PATTERN "*.png" EXCLUDE)
install(DIRECTORY rviz DESTINATION share/own)
install(DIRECTORY ../other DESTINATION share/own)
install(DIRECTORY bringup DESTINATION share/own_other)
install(FILES extra/a.yaml DESTINATION share/own/../../..)
install(PROGRAMS run.py DESTINATION lib/own)
"""
TREE = ["package.xml", "description/launch/view.launch.py", "description/urdf/own.urdf", "bringup/launch/own.launch.py",
        "bringup/config/own.yaml", "extra/a.yaml", "maps/hall.yaml", "rviz/own.rviz", "run.py"]


def test_a_package_lies_as_its_build_installs_it(tmp_path, monkeypatch):
    package, robot = tmp_path / "code/own", tmp_path / "robot"
    for name in TREE:
        (package / name).parent.mkdir(parents=True, exist_ok=True)
        (package / name).write_text(name, "utf-8")
    (tmp_path / "code/other").mkdir()
    (package / "CMakeLists.txt").write_text(CMAKE, "utf-8")
    before = sorted(package.rglob("*"))
    monkeypatch.setattr(job, "ROBOT", robot)
    (robot / "share").mkdir(parents=True)
    share = robot / "share/own"
    assert job.install(package, "own", share) == []
    installed = {"launch/view.launch.py": "description/launch/view.launch.py", "launch/own.launch.py": "bringup/launch/own.launch.py",
                 "urdf/own.urdf": "description/urdf/own.urdf", "config/own.yaml": "bringup/config/own.yaml",
                 "config/more/a.yaml": "extra/a.yaml", "worlds/hall.yaml": "maps/hall.yaml"}
    for name, source in (installed | {one: one for one in TREE}).items():
        assert (share / name).read_text("utf-8") == source, name
        assert (share / name).resolve() == package / source  # a fact names the file of the robot, not the link
    assert not (share / "other").exists()
    assert [one.name for one in robot.iterdir()] == ["share"] and [one.name for one in (robot / "share").iterdir()] == ["own"]
    assert sorted(package.rglob("*")) == before  # nothing is laid into the robot's own folder


def installed(tmp_path, monkeypatch, cmake: str, files: dict[str, str]) -> tuple[Path, list[str]]:
    """The share folder of a package with this CMakeLists.txt, and what is said about it."""
    package, robot = tmp_path / "code/own", tmp_path / "robot"
    for name, text in (files | {"launch/up.launch.py": "up", "CMakeLists.txt": cmake}).items():
        (package / name).parent.mkdir(parents=True, exist_ok=True)
        (package / name).write_text(text, "utf-8")
    monkeypatch.setattr(job, "ROBOT", robot)
    (robot / "share").mkdir(parents=True)
    said = job.install(package, "own", robot / "share/own")
    assert (robot / "share/own/launch/up.launch.py").read_text("utf-8") == "up"  # whatever else is wrong
    return robot / "share/own", said


TO = "DESTINATION share/own"


@pytest.mark.parametrize("cmake, files, place, text", [
    (f"install(FILES config/real.yaml {TO}/config RENAME own.yaml)", {"config/real.yaml": "real", "config/own.yaml": "old"},
     "config/own.yaml", "real"),
    (f"install(FILES {'a' * 300} config/real.yaml {TO}/more)", {"config/real.yaml": "real"}, "more/real.yaml", "real"),
    (f"#[[\ninstall(DIRECTORY old/config {TO})\n]]", {"old/config/a.yaml": "old", "config/a.yaml": "right"}, "config/a.yaml", "right"),
    (f"#[==[\ninstall(DIRECTORY old/config {TO})\n]] ]==]", {"old/config/a.yaml": "old", "config/a.yaml": "right"}, "config/a.yaml", "right"),
    (f"if(SIM)\ninstall(DIRECTORY sim/config {TO})\nendif()", {"sim/config/a.yaml": "sim"}, "config/a.yaml", "sim"),
    (f'install(DIRECTORY maps {TO} PATTERN "*.png" EXCLUDE)\n' * 2, {"maps/a.yaml": "a"}, "maps/a.yaml", "a"),
], ids=["another name", "a file whose name is too long to be there", "a comment over lines", "a comment with signs", "a folder that only the simulator has", "the same line twice"])
def test_what_an_install_line_does_is_done_without_a_word(tmp_path, monkeypatch, cmake, files, place, text):
    share, said = installed(tmp_path, monkeypatch, cmake, files)
    assert (share / place).read_text("utf-8") == text and said == []


@pytest.mark.parametrize("cmake, files, word", [
    (f"install(DIRECTORY maps {TO}/{'a' * 300})", {"maps/a.yaml": "a"}, "maps"),
    (f"install(DIRECTORY x/maps {TO})\ninstall(FILES y/maps {TO})", {"x/maps/a.yaml": "a", "y/maps": "a file"}, "y/maps"),
    (f"install(FILES a.yaml {TO}/readme/more)", {"a.yaml": "a", "readme": "r"}, "a.yaml"),
    (f"install(FILES scripts/launch {TO})", {"scripts/launch": "#!/bin/sh"}, "scripts/launch"),
    (f"install(DIRECTORY x/readme {TO})", {"readme": "r", "x/readme/a": "a"}, "x/readme"),
    (f"if(SIM)\ninstall(DIRECTORY sim/config {TO})\nelse()\ninstall(DIRECTORY real/config {TO})\nendif()",
     {"sim/config/a.yaml": "sim", "real/config/a.yaml": "real"}, "config/a.yaml"),
    (f"if(SIM)\ninstall(DIRECTORY sim/config {TO})\nendif()", {"sim/config/a.yaml": "sim", "config/a.yaml": "real"}, "config/a.yaml"),
    (f'install(DIRECTORY sim/config {TO} PATTERN "a.yaml" EXCLUDE)', {"sim/config/a.yaml": "sim", "config/a.yaml": "real"}, "config/a.yaml"),
], ids=["a name that is too long", "a file on a folder", "a place below a file", "a file on the launch folder", "a folder on a file",
        "two places by a condition", "a condition over a file of the source", "a file that is left out"])
def test_an_install_line_that_nobody_can_follow_is_said_and_stops_nothing(tmp_path, monkeypatch, cmake, files, word):
    said = installed(tmp_path, monkeypatch, cmake, files)[1]
    assert len(said) == 1 and word in said[0] and "CMakeLists.txt of own" in said[0] and len(said[0]) < 300


def test_a_file_does_not_take_the_place_of_a_folder(tmp_path, monkeypatch):
    share, _ = installed(tmp_path, monkeypatch, f"install(FILES y/maps {TO})", {"maps/b.yaml": "b", "y/maps": "a file"})
    assert (share / "maps/b.yaml").read_text("utf-8") == "b"


def test_many_lines_about_one_folder_are_laid_once(tmp_path, monkeypatch):
    laid = []
    real = job.lay
    monkeypatch.setattr(job, "lay", lambda *args: laid.append(args) or real(*args))
    installed(tmp_path, monkeypatch, f"install(DIRECTORY big {TO}/x)\n" * 500, {"big/a.yaml": "a"})
    assert len(laid) < 10


def test_a_package_that_installs_nothing_elsewhere_is_one_link(tmp_path):
    (tmp_path / "CMakeLists.txt").write_text("install(DIRECTORY launch DESTINATION share/${PROJECT_NAME}/)", "utf-8")
    (tmp_path / "launch").mkdir()
    assert job.moved(tmp_path, "own") == []


def fake_walks(monkeypatch, needs: dict[str, list[str]], fails: dict[str, str] | None = None) -> list[dict]:
    """A launch file with these arguments without a default, and one more that is true or false. Gives what was asked.
    It fails with the values in `fails`, and with every value of an argument that has none there."""
    asked = []

    def apart(path, arguments):
        asked.append(arguments)
        if missing := [name for name in needs if name not in arguments]:
            return {"why": f"missing required argument '{missing[0]}'", "needs": {missing[0]: needs[missing[0]]}}
        for name, value in (fails or {}).items():
            if arguments[name] == value or not value:
                return {"why": f"{arguments[name]} is broken", "needs": {}}
        return {"hash": str(arguments), "declared": [argument("gui", "true"), *(argument(name, None, *choices) | {"value": arguments[name]}
                                                                               for name, choices in needs.items())]}

    monkeypatch.setattr(job, "apart", apart)
    return asked


def test_an_argument_without_a_default_gives_one_setup_for_each_choice(monkeypatch):
    fake_walks(monkeypatch, {"robot_model": ["crx3ia", "crx5ia"]})
    done = job.compare(Path("up.launch.py"), {})
    assert [one["arguments"] for one in done["sets"]] == [
        {"robot_model": "crx3ia"}, {"robot_model": "crx5ia"}, {"robot_model": "crx3ia", "gui": "false"},
        {"robot_model": "crx5ia", "gui": "false"}]
    assert all(one["hash"] == str(one["arguments"]) for one in done["sets"]) and done["left_out"] == 0


def test_an_argument_whose_value_nobody_knows_is_not_invented(monkeypatch):
    asked = fake_walks(monkeypatch, {"robot_model": ["crx3ia", "crx5ia"], "serial": []})
    with pytest.raises(RuntimeError, match="missing required argument 'serial'"):
        job.compare(Path("up.launch.py"), {})
    assert not any("serial" in one for one in asked)


def test_a_choice_that_fails_does_not_hide_the_others(monkeypatch):
    fake_walks(monkeypatch, {"robot_model": ["crx3ia", "crx5ia"]}, fails={"robot_model": "crx3ia"})
    done = job.compare(Path("up.launch.py"), {})
    assert done["sets"][0] == {"arguments": {"robot_model": "crx5ia"}, "hash": "{'robot_model': 'crx5ia'}"}
    assert {"arguments": {"robot_model": "crx3ia"}, "why": "crx3ia is broken"} in done["sets"]


def test_when_every_choice_fails_the_reason_is_said_and_the_tries_end(monkeypatch):
    many = {name: list("abcdefgh") for name in ("one", "two", "three")}
    asked = fake_walks(monkeypatch, many, fails={"three": ""})
    with pytest.raises(RuntimeError, match="is broken"):
        job.compare(Path("up.launch.py"), {})
    assert len(asked) <= job.MOST + len(many)


@pytest.mark.parametrize("text, more", [("x" * (scripts.LONGEST + 1), False), ("x" * scripts.LONGEST + " ros2 launch a b.launch.py", True)],
                         ids=["a lock file of a web page", "a script"])
def test_only_a_long_file_that_launches_something_can_lack_a_setup(text, more):
    assert scripts.ways(text) == ([], more)
