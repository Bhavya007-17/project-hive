"""A setting that decides whether a topic is there, and that something outside of what was read may still change."""

import pytest

from .test_read_switches import GET, IF, PACKAGE, PY_GET, PY_IF, build, cpp, python, state

OFF = 'declare_parameter<bool>("odom", false);'
CODE = {"own/src/own.cpp": cpp(OFF + GET + IF)}
OTHER = {"other/package.xml": PACKAGE.format("other")}
ON = "{}:\n  ros__parameters:\n    odom: true\n"
NODE = 'Node(package="own", executable="own", {})'


def launched(arguments: str, before: str = "") -> dict:
    return {"own/launch/own.launch.py": "from launch_ros.actions import Node\n" + before + "def generate_launch_description():\n"
            f"    return LaunchDescription([{NODE.format(arguments)}])\n"}


OPEN = {
    "a file outside of the code with the name of another package's file": OTHER | {
        "other/config/params.yaml": "other:\n  ros__parameters:\n    rate: 10\n"} | launched('parameters=["/etc/robot/params.yaml"]'),
    "a file of the code whose name a file outside has too": {
        "own/config/params.yaml": "other:\n  ros__parameters:\n    rate: 10\n"} | launched('parameters=["/etc/robot/params.yaml"]'),
    "arguments that only a run knows": launched("**settings", "settings = read()\n"),
    "settings of the launch file's own words": launched("**settings", 'settings = {"parameters": [{"odom": True}]}\n'),
    "a command in a script with a file": {"own/start.sh": "ros2 run own own --ros-args --params-file /etc/robot/own.yaml\n"},
    "a command in a service with a file": {
        "own/own.service": "[Service]\nExecStart=/opt/ros/jazzy/bin/ros2 run own own --ros-args --params-file /etc/robot/own.yaml\n"},
    "a command in a service with a variable": {"own/own.service": "[Service]\nExecStart=ros2 run own own --ros-args --params-file ${FILE}\n"},
    "a command that renames the node": {
        "own/start.sh": "ros2 run own own --ros-args -r __node:=left\n", "own/config/left.yaml": ON.format("left")},
    "a command over several lines": {"own/start.sh": "ros2 run own own \\\n  --ros-args \\\n  --params-file /etc/robot/own.yaml\n"},
    "a command as a list of words": {
        "own/Dockerfile": 'CMD ["ros2", "run", "own", "own", "--ros-args", "--params-file", "/etc/robot/own.yaml"]\n'},
    "a template that hands on what only a run knows": {
        "start.yml.erb": "- ros2 run own own --ros-args -p rate:=3 <%= sim ? '-p use_sim_time:=True' : more %>\n"},
    "a command in a program": {"own/own/run.py": "import subprocess\ndef on(file):\n    subprocess.Popen(['ros2', 'run', 'own',\n"
                               "        'own', '--ros-args', '--params-file', file])\n"},
    "a command in a launch file": {"own/launch/own.launch.py": "def generate_launch_description():\n    return LaunchDescription(["
                                   "ExecuteProcess(cmd=['ros2', 'run', 'own', 'own', '--ros-args', '--params-file', FILE])])\n"},
    "a program that is started by its path": {"own/start.sh": "install/own/lib/own/own --ros-args --params-file /etc/robot/own.yaml\n"},
    "a command whose package only the shell knows": {"own/start.sh": "ros2 run $PACKAGE $PROGRAM --ros-args --params-file $FILE\n"},
    "a command that hands its words on": {"own/start.sh": 'ros2 run own own --ros-args "$@"\n'},
    "words in a launch file that only a run knows": launched("arguments=words", "words = read()\n"),
    "a new name among the words of a launch file": {"own/config/left.yaml": ON.format("left")} | launched(
        'arguments=["--ros-args", "-r", "__node:=left"]'),
    "a file in the home folder": OTHER | {"other/config/params.yaml": ON.format("other")} | launched(
        'parameters=[os.path.join(os.environ["HOME"], "params.yaml")]'),
    "an override in the code of another program": {
        "own/src/main.cpp": 'int main() { rclcpp::NodeOptions some; some.append_parameter_override("odom", true); }\n'},
    "an override in braces": {"own/src/main.cpp": 'void on() { node->set_parameters({rclcpp::Parameter{"odom", true}}); }\n'},
    "a parameter with names in Python": {
        "own/own/main.py": "def on(node):\n    node.set_parameters([Parameter(name='odom', value=True)])\n"},
    "a parameter file that nobody can read": {"own/config/own.yaml": "own:\n  ros__parameters:\n\t odom: true\n"},
    "a hidden key in a file that stays closed": {"own/config/own.yaml": "\town:\n  ros__parameters:\n    <hidden>\n    rate: 10\n"},
    "a hidden key": {"own/config/own.yaml": "own:\n  ros__parameters:\n    <hidden>: true\n    rate: 10\n"},
    "a hidden value": {"own/config/own.yaml": "own:\n  ros__parameters:\n    odom: <hidden>\n"},
    "a file that the launch file rewrites": {"own/config/own.yaml": "own:\n  ros__parameters:\n    rate: 10\n"} | launched(
        'parameters=[RewrittenYaml(source_file="own.yaml", param_rewrites={"odom": "true"})]'),
}


@pytest.mark.parametrize("more", OPEN.values(), ids=OPEN)
def test_a_setting_that_may_still_be_changed_settles_nothing(tmp_path, more):
    assert state(build(tmp_path, CODE | more)) == "asked"


@pytest.mark.parametrize("more", OPEN.values(), ids=OPEN)
def test_the_same_in_python(tmp_path, more):
    code = python("self.declare_parameter('odom', False)\n" + PY_GET + PY_IF)
    assert state(build(tmp_path, {"own/own/own.py": code} | more)) == "asked"


SETTLED = {
    "nothing more": {},
    "a launch file without settings": launched('name="own"'),
    "a hidden key of another node": {"own/config/own.yaml": "other:\n  ros__parameters:\n    <hidden>: true\n"},
    "a file of the same package that the launch file names": {"own/config/own.yaml": "own:\n  ros__parameters:\n    rate: 10\n"} | launched(
        'parameters=[os.path.join(get_package_share_directory("own"), "config", "own.yaml")]'),
    "a file of the same package behind a variable": {"own/config/own.yaml": ON.format("other")} | launched(
        'parameters=[f"{share}/config/own.yaml"]', "share = find()\n"),
    "a file of the same package by its place on one computer": {"own/config/own.yaml": ON.format("other")} | launched(
        'parameters=["/home/me/ws/src/own/config/own.yaml"]'),
    "a command with a file of the same package": {
        "own/config/own.yaml": ON.format("other"),
        "own/start.sh": "ros2 run own own --ros-args --params-file $(ros2 pkg prefix own)/share/own/config/own.yaml\n"},
    "a command that only says how much it writes": {"own/start.sh": "ros2 run own own --ros-args --log-level debug\n"},
    "a template that chooses between two texts": {
        "start.yml.erb": "- ros2 run own own --ros-args -p rate:=3 <%= sim ? '-p use_sim_time:=True' : '' %> -p side:=left\n"},
    "a command in a comment": {"own/start.sh": "# ros2 run own own --ros-args --params-file /etc/robot/own.yaml\n"},
    "a command that starts another program": OTHER | {
        "own/start.sh": "ros2 run other other --ros-args --params-file /etc/robot/other.yaml\n"},
    "a command without settings": {"own/start.sh": "ros2 run own own\n"},
    "a file of another kind that nobody can read": {"own/.github/ci.yaml": "jobs:\n\t build: [\n"},
}


@pytest.mark.parametrize("more", SETTLED.values(), ids=SETTLED)
def test_a_setting_that_nothing_changes_still_settles_it(tmp_path, more):
    assert state(build(tmp_path, CODE | more)) == "absent"
