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


def started(text: str) -> dict:
    """An XML launch file whose node has this inside."""
    return {"own/launch/own.launch.xml": f'<launch>\n  <node pkg="own" exec="own">{text}</node>\n</launch>\n'}


READ = {"own/config/own.yaml": ON.format("own").replace("true", "false")}  # a file that was read, and that says the same as the code
SHARE = 'os.path.join(get_package_share_directory("{}"), "config", "{}")'
APP = {"app/package.xml": PACKAGE.format("app").replace("</package>", "<depend>own</depend></package>")}


OPEN = {
    "a file that only a run knows behind one that was read": READ | launched(f'parameters=[{SHARE.format("own", "own.yaml")}, LaunchConfiguration("file")]'),
    "a file of a package that is not here behind one that was read": READ | launched(
        f'parameters=[{SHARE.format("own", "own.yaml")}, {SHARE.format("robot_cfg", "site.yaml")}]'),
    "a file of a package that is not here with the same name": READ | launched(f'parameters=[{SHARE.format("robot_cfg", "own.yaml")}]'),
    "the same behind a variable": READ | launched('parameters=[os.path.join(share, "config", "own.yaml")]',
                                                  'share = get_package_share_directory("robot_cfg")\n'),
    "the same in the wrapper of ROS": READ | launched(
        'parameters=[ParameterFile(PathSubstitution(FindPackageShare("robot_cfg")) / "config" / "own.yaml", allow_substs=True)]'),
    "a file with this name in a folder that nobody can read": READ | launched('parameters=[f"{share}/config/own.yaml"]', "share = find()\n"),
    "a copy of the file in /etc": READ | launched('parameters=["/etc/own/own.yaml"]'),
    "a copy of the file in the home folder": READ | launched('parameters=[os.path.expanduser("~/own/own.yaml")]'),
    "a copy of the file in /etc, in XML": READ | started('<param from="/etc/own/own.yaml"/>'),
    "a launch file of a program that has the class of this package": APP | {
        "app/launch/app.launch.py": launched('parameters=[{"odom": True}]')["own/launch/own.launch.py"].replace('"own"', '"app"')},
    "the same with a value that only a run knows": APP | {
        "app/launch/app.launch.py": launched('parameters=[{"odom": LaunchConfiguration("odom")}]')["own/launch/own.launch.py"].replace('"own"', '"app"')},
    "a parameter file on one line that nobody can read": {"own/config/own.yaml": "{own: {ros__parameters: {rate: 3, odom: true}}\n"},
    "an XML launch file that is broken": {"own/launch/own.launch.xml": '<launch>\n  <node pkg="own" exec="own"><param name="odom" value="true"/>\n</launch>\n'},
    "an XML launch file with a DOCTYPE": {"own/launch/own.launch.xml": '<!DOCTYPE launch [<!ENTITY a "b">]>\n' + started(
        '<param name="odom" value="true"/>')["own/launch/own.launch.xml"]},
    "a YAML launch file that is broken": {"own/launch/own.launch.yaml": "launch:\n- node: {pkg: own, exec: own, param: [{name: odom, value: true}]\n"},
    "a setting for a node by its name on the command line": launched('arguments=["--ros-args", "-p", "own:odom:=true"]'),
    "a setting for a node by its name in XML": {
        "own/launch/own.launch.xml": '<launch>\n  <node pkg="own" exec="own" args="--ros-args -p own:odom:=true"/>\n</launch>\n'},
    "a command behind a word on the screen": {"own/start.sh": 'echo "start" && ros2 run own own --ros-args --params-file /etc/robot/own.yaml\n'},
    "a command behind a word on the screen and a semicolon": {"own/start.sh": "echo start; ros2 run own own --ros-args --params-file $FILE\n"},
    "a program by its path in a folder with the name of another package": {
        "base/package.xml": PACKAGE.format("base"), "own/start.sh": "/home/base/ws/install/own/lib/own/own --ros-args --params-file /etc/robot/own.yaml\n"},
    "a second command on the line": OTHER | {
        "own/start.sh": "ros2 run other other & /opt/ws/install/own/lib/own/own --ros-args --params-file /etc/robot/own.yaml\n"},
    "options in the code": {"own/src/main.cpp": 'int main() { auto some = rclcpp::NodeOptions().parameter_overrides({{"rate", 3}, {"odom", true}}); }\n'},
    "a command line in the code": {
        "own/src/main.cpp": 'int main() { auto some = rclcpp::NodeOptions().arguments({"--ros-args", "--params-file", path}); }\n'},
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
    "a folder that the computer may name instead of the one of the launch file": READ | launched(
        'parameters=[os.path.join(os.environ.get("CONFIG", os.path.dirname(__file__)), "config", "own.yaml")]'),
    "a folder that an argument called path names": READ | launched('parameters=[os.path.join(path, "config", "own.yaml")]'),
    "the same as text": READ | launched('parameters=[os.path.join(str(path), "config", "own.yaml")]'),
    "the same in an f-string": READ | launched('parameters=[f"{path}/config/own.yaml"]'),
    "a folder that an argument called parent names": READ | launched('parameters=[str(parent / "config" / "own.yaml")]'),
    "the folder of another module": READ | launched('parameters=[os.path.join(os.path.dirname(os.__file__), "config", "own.yaml")]'),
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
    "a file that was read and says the same": READ | launched(f'parameters=[{SHARE.format("own", "own.yaml")}]'),
    "the same file in XML": READ | started('<param from="$(find-pkg-share own)/config/own.yaml"/>'),
    "the same file by the folder of the launch file": READ | launched('parameters=[os.path.join(os.path.dirname(__file__), "..", "config", "own.yaml")]'),
    "the same file by the folder above the launch file": READ | launched('parameters=[str(Path(__file__).resolve().parents[1] / "config" / "own.yaml")]'),
    "the same file in XML among the words of the node": READ | {"own/launch/own.launch.xml":
        '<launch>\n  <node pkg="own" exec="own" args="--ros-args --params-file $(find-pkg-share own)/config/own.yaml"/>\n</launch>\n'},
    "a file of another package of the code": OTHER | {"other/config/all.yaml": ON.format("other")} | launched(f'parameters=[{SHARE.format("other", "all.yaml")}]'),
    "a launch file of a program that only uses this package": APP | {
        "app/launch/app.launch.py": launched('parameters=[{"rate": 3}]')["own/launch/own.launch.py"].replace('"own"', '"app"')},
    "a launch file of a program that has nothing of this package": {"app/package.xml": PACKAGE.format("app")} | {
        "app/launch/app.launch.py": launched('parameters=[{"odom": True}]')["own/launch/own.launch.py"].replace('"own"', '"app"')},
    "a broken XML launch file that does not name it": {"own/launch/own.launch.xml": '<launch>\n  <node pkg="own" exec="own">\n</launch>\n'},
    "a word on the screen about a command": {"own/start.sh": 'echo "ros2 run own own --ros-args --params-file /etc/robot/own.yaml"\n'},
    "a comment with two commands": {"own/start.sh": "# cd ws; ros2 run own own --ros-args --params-file /etc/robot/own.yaml\n"},
    "a command before one of another program": OTHER | {
        "own/start.sh": "ros2 run own own --ros-args -p rate:=3 & ros2 run other other --ros-args --params-file /etc/robot/other.yaml\n"},
    "nothing more": {},
    "a launch file without settings": launched('name="own"'),
    "a hidden key of another node": {"own/config/own.yaml": "other:\n  ros__parameters:\n    <hidden>: true\n"},
    "a file of the same package that the launch file names": {"own/config/own.yaml": "own:\n  ros__parameters:\n    rate: 10\n"} | launched(
        'parameters=[os.path.join(get_package_share_directory("own"), "config", "own.yaml")]'),
    "a file of the same package behind a variable": {"own/config/own.yaml": ON.format("other")} | launched(
        'parameters=[f"{share}/config/own.yaml"]', 'share = get_package_share_directory("own")\n'),
    "a file of the same package in the wrapper of ROS": {"own/config/own.yaml": ON.format("other")} | launched(
        "parameters=[file]", 'file = ParameterFile(PathSubstitution(FindPackageShare("own")) / "config" / "own.yaml", allow_substs=True)\n'),
    "the same with the name of its argument": {"own/config/own.yaml": ON.format("other")} | launched(
        'parameters=[ParameterFile(allow_substs=True, param_file=[FindPackageShare("own"), "/config/own.yaml"])]'),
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
