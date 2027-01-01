"""Tiny made-up files. The last test compares three real robots, when their clones are on this computer."""

from collections import Counter
from pathlib import Path

import pytest

from hive_composer.read import facts, parse
from hive_composer.read.intake import Intake, Taken

REPOS = Path.home() / "composer-work/repos"

CPP = '''#include <rclcpp/rclcpp.hpp>
using Twist = geometry_msgs::msg::Twist;
void f(rclcpp::Node * node) {
  node->declare_parameter("rate", rclcpp::ParameterValue(50));
  pub_ = node->create_publisher<nav_msgs::msg::Odometry>(topic_name_, 50);
  sub_ = node->create_subscription<Twist>(
      "/cmd_vel", 5, callback);
  // old_ = node->create_publisher<Twist>("/light_control", 5);
  if (with_tf) srv_ = node->create_service<std_srvs::srv::Trigger>("reset", cb);
}
'''
PYTHON = '''from geometry_msgs.msg import Twist
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionServer

class N(Node):
    def __init__(self):
        self.declare_parameters(namespace="drive", parameters=[("radius", 0.1), (name, 2)])
        self.pub = self.create_publisher(Twist, f"/{side}/cmd", 1)
        self.server = ActionServer(self, NavigateToPose, "go", self.run)
'''
LAUNCH = '''from launch_ros.actions import Node

def generate_launch_description():
    remaps = [("/cmd_vel", "/cmd_vel_safe")]
    return [Node(package="p", executable="drive", remappings=remaps,
                 parameters=[{"rate": LaunchConfiguration("rate"), "size": 2}], condition=IfCondition(x))]
'''
URDF = '''<robot name="r" xmlns:xacro="http://www.ros.org/wiki/xacro">
  <link name="base"/>
  <joint name="${prefix}a" type="revolute">
    <parent link="base"/><child link="b"/>
    <limit lower="-1.5" upper="1.5" effort="10"
           velocity="2"/>
  </joint>
  <transmission name="t"><joint name="${prefix}a"/></transmission>
</robot>
'''
FILES = {"pkg/package.xml": "<package><name>pkg</name><version>1.0.0</version><depend>rclcpp</depend></package>\n",
         "pkg/src/n.cpp": CPP, "pkg/pkg/n.py": PYTHON, "pkg/launch/a.launch.py": LAUNCH, "pkg/urdf/r.urdf.xacro": URDF,
         "pkg/config/p.yaml": "node:\n  ros__parameters:\n    timeout_s: 2.0\n    ids: [1, 2]\n",
         "pkg/test/t.py": 'x.create_publisher(Twist, "/only_in_a_test", 1)\n'}


@pytest.fixture
def found(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(text.encode())
    return parse.read_folder(tmp_path)


def interfaces(found, ending):
    return [i for i in found.interfaces if i.source["file"].endswith(ending)]


def test_cpp(found):
    rate, odometry, twist, reset = interfaces(found, ".cpp")
    assert (rate.name, rate.default, rate.direction) == ("rate", 50, "declare")
    assert (odometry.name, odometry.written, odometry.type) == ("", "topic_name_", "nav_msgs/msg/Odometry")
    assert (twist.name, twist.type, twist.source["lines"]) == ("/cmd_vel", "geometry_msgs/msg/Twist", [6, 7])
    assert (reset.channel, reset.name, reset.condition) == ("service", "reset", "with_tf")


def test_python(found):
    radius, unknown, publisher, action = interfaces(found, "n.py")
    assert (radius.name, radius.default) == ("drive.radius", 0.1)
    assert unknown.name == "" and unknown.written == "(name, 2)"
    assert publisher.name == "" and publisher.written == 'f"/{side}/cmd"'
    assert (action.channel, action.name, action.type) == ("action", "go", "nav2_msgs/action/NavigateToPose")


def test_a_name_built_at_run_time_is_unclear(found):
    assert {"topic_name_", "(name, 2)", 'f"/{side}/cmd"', "${prefix}a", "rate"} <= {u.what for u in found.unclear}


def test_launch_file(found):
    node, = found.launch
    assert (node.package, node.executable, node.condition) == ("p", "drive", "IfCondition(x)")
    assert [(a, b) for a, b, _ in node.remaps] == [("/cmd_vel", "/cmd_vel_safe")]
    assert [(name, value) for name, value, _ in node.parameters if name] == [("rate", None), ("size", 2)]


def test_body(found):
    joint, = found.joints
    assert joint.name == "${prefix}a" and joint.limits == {"lower": "-1.5", "upper": "1.5", "velocity": "2", "effort": "10"}
    assert joint.limit_source["lines"] == [5, 6] and joint.limit_source["ref"] == "joint[@name='${prefix}a']/limit"
    assert found.skipped_joint_tags == 1 and [name for name, _ in found.links] == ["base"]


def test_parameter_file_and_packages(found):
    assert [(name, value, source["lines"]) for name, value, _, source, _ in found.settings] == [
        ("timeout_s", 2.0, [3, 3]), ("ids", [1, 2], [4, 4])]
    package, = found.packages
    assert (package.name, package.version, [name for name, _, _ in package.dependencies]) == ("pkg", "1.0.0", ["rclcpp"])
    assert not [i for i in found.interfaces if i.name == "/only_in_a_test"]


def test_the_same_files_give_the_same_findings(found, tmp_path):
    assert parse.read_folder(tmp_path) == found


def counts(found):
    return Counter((i.channel, i.direction) for i in found.interfaces)


@pytest.mark.skipif(not REPOS.is_dir(), reason="NOT RUN: the clones of the three robots are not on this computer")
def test_the_three_robots_of_task_s3():
    bunker = parse.read_folder(REPOS / "agilexrobotics__bunker_ros2")
    assert len(bunker.packages) == 2
    assert counts(bunker) == {("topic", "publisher"): 2, ("topic", "subscriber"): 1, ("parameter", "declare"): 7}
    speed, = [i for i in bunker.interfaces if i.name == "/cmd_vel"]
    assert (speed.type, speed.source["lines"]) == ("geometry_msgs/msg/Twist", [52, 55])
    assert any(u.what == "odom_topic_name_" and 47 in range(u.source["lines"][0], u.source["lines"][1] + 1)
               for u in bunker.unclear)
    assert not [i for i in bunker.interfaces if i.name == "/light_control"]

    rover = parse.read_folder(REPOS / "nasa-jpl__osr-rover-code", under="ROS/osr_control/")
    assert counts(rover) == {("topic", "publisher"): 9, ("topic", "subscriber"): 8, ("service", "client"): 1,
                             ("parameter", "declare"): 45}
    speed, = [i for i in rover.interfaces if i.name == "/cmd_vel"]
    assert (speed.type, speed.source["lines"]) == ("geometry_msgs/msg/Twist", [76, 77])
    whole = parse.read_folder(REPOS / "nasa-jpl__osr-rover-code")
    nodes = [n for n in whole.launch if n.launch_file.endswith("/osr_launch.py")]
    assert len(nodes) == 7
    (old, new, where), = [r for n in nodes for r in n.remaps]
    assert (old, new, where["lines"]) == ("/cmd_vel", "/cmd_vel_intuitive", [105, 105])
    assert {(u.what, u.source["lines"][0]) for u in whole.unclear if u.source["file"].endswith("/osr_launch.py")} == {
        ("enable_odometry", 77), ("publish_transform", 78)}
    timeout = [s for s in whole.settings if s[0] == "velocity_timeout" and "roboclaw" in s[3]["file"]]
    assert (timeout[0][1], timeout[0][3]["lines"]) == (2.0, [5, 5])
    assert sum(1 for s in whole.settings if s[0].endswith("gear_ratio")) == 6

    arm = parse.read_folder(REPOS / "ros-physical-ai__ros2_so_arm", under="so_arm101_description/")
    macro = [j for j in arm.joints if j.source["file"].endswith("so_arm101_macro.xacro")]
    assert Counter(j.type for j in macro) == {"revolute": 6, "fixed": 2}
    first = next(j for j in macro if j.name == "${prefix}shoulder_pan_joint")
    assert (first.limits["lower"], first.limits["upper"], first.limit_source["lines"]) == ("-1.91986", "1.91986", [540, 540])


def test_a_program_is_made_of_what_it_includes_links_and_registers(tmp_path):
    files = {
        "p/package.xml": "<package><name>p</name><version>1</version></package>\n",
        "p/CMakeLists.txt": ("add_executable(drive src/main.cpp)\ntarget_link_libraries(drive core)\n"
                             "add_library(core src/core.cpp)\n"
                             "add_library(cam src/cam.cpp)\n"
                             "rclcpp_components_register_node(cam PLUGIN \"p::Cam\" EXECUTABLE camera)\n"),
        "p/src/main.cpp": '#include "p/messenger.hpp"\n', "p/include/p/messenger.hpp": "#include <p/deep.hpp>\n",
        "p/include/p/deep.hpp": "int a;\n", "p/src/core.cpp": "int b;\n", "p/src/cam.cpp": "int c;\n",
        "p/src/other.cpp": "int d;\n"}
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(text.encode())
    programs = {name: set(listed) for _, name, listed, _ in parse.read_folder(tmp_path).programs}
    assert programs == {"drive": {"p/src/main.cpp", "p/include/p/messenger.hpp", "p/include/p/deep.hpp", "p/src/core.cpp"},
                        "camera": {"p/src/cam.cpp"}, "p::Cam": {"p/src/cam.cpp"}}


def write(folder, name, content):
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(content, encoding="utf-8")


def test_a_comment_in_a_launch_or_body_file_is_no_element(tmp_path):
    write(tmp_path, "a.launch.xml", '<launch><!-- x --><node pkg="p" exec="e"><!-- y --></node></launch>')
    write(tmp_path, "r.urdf", '<robot name="r"><!-- z --><link name="l"/><?pi a?></robot>')
    found = parse.read_folder(tmp_path)
    assert [node.executable for node in found.launch] == ["e"]


def test_a_word_of_a_launch_entry_that_nobody_can_read_stays_in_braces(tmp_path):
    write(tmp_path, "a.launch.py", 'Node(package="controller_manager", executable="spawner", namespace=ns,\n'
          '     arguments=[chosen, "--inactive"], remappings=[("cmd_vel", topic)])\n')
    write(tmp_path, "b.launch.xml", '<launch><node pkg="p" exec="e" name="$(var n)" args="-c \'/a b\'">'
          '<remap from="scan" to="/$(var ns)/scan"/></node></launch>')
    first, second = parse.read_folder(tmp_path).launch
    assert (first.namespace, first.arguments) == ("{ns}", ("{chosen}", "--inactive"))
    assert first.remaps[0][:2] == ("cmd_vel", "{topic}")
    assert (second.name, second.arguments) == ("{var n}", ("-c", "/a b"))
    assert second.remaps[0][:2] == ("scan", "/{var ns}/scan")


def test_an_example_folder_is_read_only_when_a_program_comes_from_it(tmp_path):
    write(tmp_path, "package.xml", "<package><name>p</name><version>1</version></package>")
    write(tmp_path, "CMakeLists.txt", "add_executable(drive src/examples/drive/drive.cpp)\n")
    code = 'auto p = create_publisher<std_msgs::msg::String>("{}", 1);\n'
    write(tmp_path, "src/examples/drive/drive.cpp", "void f() { " + code.format("used") + " }")
    write(tmp_path, "examples/unused.cpp", "void f() { " + code.format("unused") + " }")
    assert [one.name for one in parse.read_folder(tmp_path).interfaces] == ["used"]


def test_a_message_filters_subscriber_and_an_empty_std_string(tmp_path):
    write(tmp_path, "n.cpp", 'void f() {\n  s_ = std::make_shared<message_filters::Subscriber<sensor_msgs::msg::Imu>>('
          'nh_, "imu", qos);\n  declare_parameter<std::string>("mode", std::string());\n}\n')
    imu, mode = parse.read_folder(tmp_path).interfaces
    assert (imu.direction, imu.name, imu.type) == ("subscriber", "imu", "sensor_msgs/msg/Imu")
    assert mode.default == ""


def test_a_name_from_a_constant_of_the_package_is_read_with_both_lines(tmp_path):
    write(tmp_path, "p/package.xml", "<package><name>p</name><version>1</version></package>")
    write(tmp_path, "p/include/t.hpp", 'const char TWIST[] = "cmd_vel";\n#define ARM "arm"\nconst char TWO[] = "a";\n')
    write(tmp_path, "p/src/other.hpp", 'constexpr char TWO[] = "b";\n')
    write(tmp_path, "p/src/n.cpp", '#include "t.hpp"\nvoid f() {\n' + "".join(
        f"  create_publisher<std_msgs::msg::String>({name}, 1);\n" for name in ("TWIST", "ARM", "TWO")) + "}\n")
    first, second, third = parse.read_folder(tmp_path).interfaces
    assert (first.name, second.name, third.name) == ("cmd_vel", "arm", "")  # two values: nobody knows which
    assert [one["file"] for one in first.also] == ["p/include/t.hpp"]


def test_the_settings_of_a_node_stay_in_the_order_of_the_launch_file(tmp_path):
    write(tmp_path, "a.launch.py", 'Node(package="p", executable="e", parameters=["base.yaml", {"max_speed": 2.0}])\n')
    write(tmp_path, "b.launch.xml", '<launch><node pkg="p" exec="f"><param from="base.yaml"/>'
          '<param name="max_speed" value="2.0"/></node></launch>')
    taken = Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ())
    nodes = facts.build(parse.read_folder(tmp_path), taken, "Rover")["launch_nodes"]
    assert [[one.get("file") or one.get("name") for one in node["settings"]] for node in nodes] == [
        ["base.yaml", "max_speed"]] * 2


def test_a_type_from_using_namespace_and_the_include_of_its_message(tmp_path):
    write(tmp_path, "n.cpp", '#include <px4_msgs/msg/offboard_control_mode.hpp>\nusing namespace px4_msgs::msg;\n'
          'class N { rclcpp::Publisher<OffboardControlMode>::SharedPtr p_ =\n'
          '  create_publisher<OffboardControlMode>("/mode", 10);\n  int other_; };\n')
    one, = parse.read_folder(tmp_path).interfaces
    assert one.type == "px4_msgs/msg/OffboardControlMode" and "int other_" not in one.source["quote"]


def test_the_delivery_setting_of_a_topic_is_read_only_when_the_call_says_it(tmp_path):
    write(tmp_path, "a.py", 'from std_msgs.msg import Bool\nnode.create_publisher(Bool, "a", 10)\n'
          'node.create_publisher(Bool, "b", qos_profile_sensor_data)\nnode.create_publisher(Bool, "c", self.qos)\n'
          'node.create_subscription(Bool, "d", self.on_d, 5)\n')
    write(tmp_path, "n.cpp", 'void f() {\n  create_publisher<std_msgs::msg::Bool>("e", rclcpp::SensorDataQoS());\n'
          '  create_publisher<std_msgs::msg::Bool>("g", rclcpp::QoS(10).best_effort());\n'
          '  create_subscription<std_msgs::msg::Bool>("h", 1, cb);\n  create_publisher<std_msgs::msg::Bool>("i", q);\n}\n')
    taken = Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ())
    built = facts.build(parse.read_folder(tmp_path), taken, "Rover")["facts"]
    topics = {one["id"]: one["value"] for one in built if one["kind"] == "topic"}
    assert {topics[one["of"]]: one["value"] for one in built if one["kind"] == "qos"} == {
        "a": "reliable", "b": "best_effort", "d": "reliable", "e": "best_effort", "g": "best_effort", "h": "reliable"}


@pytest.mark.parametrize("name", ["own/srdf/own_arm.xacro", "own/config/own.semantic.xml", "own/urdf/own.urdf.xacro"])
def test_a_link_that_a_group_of_moveit_names_is_no_part_of_the_body(tmp_path, name):
    write(tmp_path, name, """<robot name="own" xmlns:xacro="http://www.ros.org/wiki/xacro"><link name="real"/>
<xacro:macro name="arm"><group name="arm"><joint name="j1"/><link name="ghost_tcp"/></group></xacro:macro>
<group name="hand"><link name="ghost_finger"/></group></robot>""")
    found = parse.read_folder(tmp_path)
    assert {one[0] for one in found.links} <= {"real"} and not found.joints


@pytest.mark.parametrize("name", ["own/config/arm.srdf", "own/config/Arm.srdf.xacro"])
def test_a_file_with_arm_groups_gives_no_link_and_counts_as_not_read_with_a_reason_of_its_own(tmp_path, name):
    write(tmp_path, name, '<robot name="own">\n  <group name="arm"><link name="ghost"/><joint name="a"/></group>\n'
                          '  <end_effector name="hand" parent_link="tool0" group="arm"/>\n</robot>\n')
    write(tmp_path, "own/urdf/own.urdf.xacro", URDF)  # a look-alike: the body of the robot is read
    found = parse.read_folder(tmp_path)
    assert [one[0] for one in found.links] == ["base"]
    gap, = [one for one in found.gaps if "not_read" in one["id"]]
    assert gap["id"] == "code1.not_read_srdf" and gap["text"].endswith(f"(SRDF): 1, such as {name}.")
    assert (gap["kind"], gap["blocks"]) == ("unreadable_source", "nothing")


def by_command(tmp_path):
    return [(gap["about"], gap["text"]) for gap in parse.read_folder(tmp_path).gaps if gap["id"].endswith("by_command")]


@pytest.mark.parametrize("name", ["aircraft.yml.erb", "start.sh", "docker-compose.yaml", "robot.service", "Dockerfile", "tmux/session.yml"])
def test_a_program_that_a_command_starts_and_no_launch_file_is_named(tmp_path, name):
    """A drone started all its nodes from a file for tmux. Every role said "no code that surely starts", and nothing said why."""
    write(tmp_path, name, "# ros2 run my_robot not_this\n  - ros2 run my_robot pilot --ros-args -r __ns:=/Drone1\n  - ros2 run mavros mavros_node\n")
    ((about, text),) = by_command(tmp_path)
    assert about == "code1" and text.startswith("2 programs start by `ros2 run` and not from a launch file") and "my_robot pilot" in text and name in text


def test_a_command_as_a_list_of_words_and_one_with_a_prefix_are_named(tmp_path):
    write(tmp_path, "Dockerfile", 'CMD ["ros2", "run", "my_robot", "pilot"]\nCMD ros2 run --prefix "nice -n 5" my_robot driver\n')
    ((_, text),) = by_command(tmp_path)
    assert text.startswith("2 programs") and "my_robot pilot (Dockerfile)" in text and "my_robot driver (Dockerfile)" in text


def test_the_same_program_in_several_places_counts_once_and_the_own_ones_come_first(tmp_path):
    (tmp_path / "package.xml").write_text("<package format='3'><name>my_robot</name><version>1.0.0</version></package>", encoding="utf-8")
    write(tmp_path, "a.sh", "ros2 run another tool\nros2 run my_robot pilot\n")
    write(tmp_path, "b.sh", "ros2 run my_robot pilot -p a:=1\n")
    ((_, text),) = by_command(tmp_path)
    assert text.startswith("2 programs") and text.index("my_robot pilot") < text.index("another tool")


@pytest.mark.parametrize(("name", "text"), [("README.md", "ros2 run my_robot pilot\n"), ("start.sh", 'echo "now type ros2 run my_robot pilot"\n'),
                                            ("start.sh", "ros2 launch my_robot all.launch.py\n"), ("pilot.py", '"""ros2 run my_robot pilot"""\n'),
                                            ("pilot.cpp", "// ros2 run my_robot pilot\n"), ("docs/start.sh", "ros2 run my_robot pilot\n")])
def test_a_command_that_nothing_runs_is_not_named(tmp_path, name, text):
    write(tmp_path, name, text)
    assert by_command(tmp_path) == []


def test_many_programs_of_commands_stay_one_short_sentence(tmp_path):
    write(tmp_path, "start.sh", "".join(f"ros2 run my_robot a_program_with_a_long_name_{number}\n" for number in range(40)))
    ((_, text),) = by_command(tmp_path)
    assert text.startswith("40 programs") and len(text) <= 300
