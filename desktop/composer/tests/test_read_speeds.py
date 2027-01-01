"""A constant that may limit the speed of a base is asked, so Hive does not take its own creep speed for the lower one."""

import pytest

from hive_composer import configure
from hive_composer.describe import manifest
from hive_composer.library import load
from hive_composer.match import find
from hive_composer.read import check_quotes, facts, parse
from hive_composer.read.intake import Intake, Taken

PACKAGE = ('<package format="3"><name>{}</name><version>1.0.0</version><license>MIT</license>'
           "<depend>geometry_msgs</depend><depend>nav_msgs</depend></package>\n")
LAUNCH = """from launch import LaunchDescription
from launch_ros.actions import Node
def generate_launch_description():
    return LaunchDescription([Node(package="base", executable="drive", name="drive")])
"""
SETUP = "setup(name='base', entry_points={'console_scripts': ['drive = base.drive:main']})\n"
CMAKE = "add_executable(drive src/drive.cpp)\ninstall(TARGETS drive DESTINATION lib/base)\n"
COMMON = {"base/package.xml": PACKAGE.format("base"), "base/launch/drive.launch.py": LAUNCH}


def python(top: str = "", body: str = "", start: str = "", member: str = "", **more) -> dict:
    """A driver in Python: lines above the class, in its callback, in its constructor and in the class itself."""
    def lines(text, by):
        return "".join(" " * by + one + "\n" for one in text.splitlines())

    code = (f"import rclpy\nfrom geometry_msgs.msg import Twist\nfrom nav_msgs.msg import Odometry\nfrom rclpy.node import Node\n{top}\n"
            f"class Drive(Node):\n{lines(member, 4)}    def __init__(self):\n        super().__init__('drive')\n{lines(start, 8)}"
            "        self.create_subscription(Twist, 'cmd_vel', self.take, 1)\n"
            "        self.pub = self.create_publisher(Odometry, 'odom', 1)\n"
            f"    def take(self, msg):\n        v, w = msg.linear.x, msg.angular.z\n{lines(body, 8)}        self.send(v, w)\n"
            "def main():\n    rclpy.init()\n    rclpy.spin(Drive())\n")
    return COMMON | {"base/setup.py": SETUP, "base/base/__init__.py": "", "base/base/drive.py": code, **more}


def cpp(top: str = "", body: str = "", member: str = "", start: str = "", **more) -> dict:
    code = (f"#include <rclcpp/rclcpp.hpp>\n#include <geometry_msgs/msg/twist.hpp>\n#include \"more.hpp\"\n{top}\n"
            f"class Drive : public rclcpp::Node {{\n public:\n  Drive() : Node(\"drive\"){start} {{\n"
            "    sub_ = create_subscription<geometry_msgs::msg::Twist>(\"cmd_vel\", 1, [this](const geometry_msgs::msg::Twist & msg) { take(msg); });\n"
            "    pub_ = create_publisher<nav_msgs::msg::Odometry>(\"odom\", 1);\n  }\n"
            f"  void take(const geometry_msgs::msg::Twist & msg) {{\n    double v = msg.linear.x;\n{body}\n    send(v);\n  }}\n"
            f"{member}\n}};\nint main() {{ rclcpp::spin(std::make_shared<Drive>()); }}\n")
    return COMMON | {"base/CMakeLists.txt": CMAKE, "base/src/drive.cpp": code, **{name: text for name, text in more.items()}}


def build(folder, files):
    for name, content in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    taken = Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ())
    return check_quotes.verify(facts.build(parse.read_folder(folder), taken, "Rover"), {"code1": folder})


def asked(built) -> list[str]:
    return [one["name"] for one in built["unclear"] if one["why"] == "other"]


V = "v = max(-LIMIT, min(LIMIT, v))"
FIRES = {
    "a module": (python("MAX_SPEED = 0.05", V.replace("LIMIT", "MAX_SPEED")), "MAX_SPEED", "0.05"),
    "a module, with a type": (python("MAX_SPEED: float = 0.05", V.replace("LIMIT", "MAX_SPEED")), "MAX_SPEED", "0.05"),
    "a product": (python("WHEEL = 0.03\nMAX_SPEED = 2 * WHEEL", V.replace("LIMIT", "MAX_SPEED")), "MAX_SPEED", "2 * WHEEL"),
    "a class": (python(member="max_angular = 0.3", body="w = min(w, self.max_angular)"), "max_angular", "0.3"),
    "a member": (python(start="self.linear_limit = 0.05", body="v = min(v, self.linear_limit)"), "linear_limit", "0.05"),
    "a start value that a message changes": (python(start="self.max_speed = 0.05", body="self.max_speed = msg.linear.y\nv = min(v, self.max_speed)"),
                                             "max_speed", "0.05"),
    "a module beside it": (python("from .limits import TURN_CAP", "w = min(w, TURN_CAP)", **{"base/base/limits.py": "TURN_CAP = 0.2\n"}),
                           "TURN_CAP", "0.2"),
    "clip": (python("import numpy as np", "v = np.clip(v, -0.05, 0.05)"), "limit of v", "np.clip(v, -0.05, 0.05)"),
    "clip of the message": (python("import numpy as np", "self.go(np.clip(msg.linear.x, -0.05, 0.05))"), "limit of msg.linear.x",
                            "np.clip(msg.linear.x, -0.05, 0.05)"),
    "min and max": (python(body="v = max(-0.05, min(0.05, v))"), "limit of v", "max(-0.05, min(0.05, v))"),
    "define": (cpp("#define MAX_SPEED 0.05", "v = std::min(v, MAX_SPEED);"), "MAX_SPEED", "0.05"),
    "define in brackets": (cpp("#define MAX_YAW_RATE (0.3)  // rad/s", "v = std::min(v, MAX_YAW_RATE);"), "MAX_YAW_RATE", "(0.3)"),
    "define of a product": (cpp("#define MAX_SPEED 0.1 * (1 - 0.5)", "v = std::min(v, MAX_SPEED);"), "MAX_SPEED", "0.1 * (1 - 0.5)"),
    "constexpr": (cpp("constexpr double kMaxLinearSpeed = 0.05;", "v = std::min(v, kMaxLinearSpeed);"), "kMaxLinearSpeed", "0.05"),
    "const in the function": (cpp(body="const double max_vel = 0.05;\n v = std::min(v, max_vel);"), "max_vel", "0.05"),
    "static member": (cpp(member="static constexpr double kMaxTurn = 0.3;", body="v = std::min(v, kMaxTurn);"), "kMaxTurn", "0.3"),
    "start value of a member": (cpp(member="double max_speed_{0.05};", body="v = std::min(v, max_speed_);"), "max_speed_", "{0.05}"),
    "constructor list": (cpp(start=", max_speed_(0.05)", member="double max_speed_;", body="v = std::min(v, max_speed_);"), "max_speed_", "(0.05)"),
    "a struct in a header": (cpp(body="v = std::min(v, Limits::max_speed);", **{
        "base/include/more.hpp": "struct Limits { static constexpr double max_speed = 0.05; };\n"}), "max_speed", "0.05"),
    "std::clamp": (cpp(body="v = std::clamp(v, -0.05, 0.05);"), "limit of v", "std::clamp(v, -0.05, 0.05)"),
    "clamp of a type": (cpp(body="speed_ = std::clamp<double>(v, -0.05, 0.05);"), "limit of v", "std::clamp<double>(v, -0.05, 0.05)"),
}
SILENT = {
    "no limit": python(),
    "nothing uses it": python("MAX_SPEED = 0.05"),
    "only its import": python("from .limits import MAX_SPEED", **{"base/base/limits.py": "MAX_SPEED = 0.2\n"}),
    "only the default of a parameter": python("MAX_SPEED = 0.05", start="self.declare_parameter('speed', MAX_SPEED)"),
    "a comment speaks of it": python("MAX_SPEED = 0.05", "pass  # MAX_SPEED"),
    "a pwm": python("MAX_PWM = 255\nMAX_SPEED_PWM = 255", "self.go(min(MAX_PWM, MAX_SPEED_PWM))"),
    "an acceleration": python("MAX_LINEAR_ACCEL = 0.05\nmaxAngularAcceleration = 1", "self.go(MAX_LINEAR_ACCEL, maxAngularAcceleration)"),
    "a joystick": python("MAX_LINEAR_SCALE = 0.5\nJOY_MAX_TURN = 1", "self.go(MAX_LINEAR_SCALE, JOY_MAX_TURN)"),
    "a speed that is no limit": python("SPEED_OF_SOUND = 343", "self.go(SPEED_OF_SOUND)"),
    "other words in the name": python("LEVEL_MAX = 3\nRETURN_LIMIT = 2", "self.go(LEVEL_MAX, RETURN_LIMIT)"),
    "a text": python("MAX_SPEED_TOPIC = 'max_speed'\nMAX_SPEED = 'fast'", "self.go(MAX_SPEED_TOPIC, MAX_SPEED)"),
    "a parameter": python(start="self.max_speed = self.declare_parameter('speed', 0.05).value", body="v = min(v, self.max_speed)"),
    "clip of a pwm": python("import numpy as np", "self.pwm = np.clip(v * 255, -255, 255)"),
    "clip of a picture": python("import numpy as np", "self.image = np.clip(self.image, 0, 255)"),
    "clip of a time": python(body="dt = max(self.dt, 0.001)"),
    "a floor": python(body="v = max(v, 0.05)"),
    "a floor at zero": python(body="v = max(v, 0.0)"),
    "clip between names": python("LOW, HIGH = self.range", "v = max(LOW, min(HIGH, v))"),
    "another package": python(**{"other/package.xml": PACKAGE.format("other"), "other/other/a.py": "MAX_SPEED = 0.05\nprint(MAX_SPEED)\n"}),
    "another program": python(**{"base/base/arm.py": "MAX_SPEED = 0.05\nprint(MAX_SPEED)\n"}),
    "no program takes the command": {name: text.replace("Twist", "Pose") for name, text in python("MAX_SPEED = 0.05", "min(v, MAX_SPEED)").items()},
    "define of a pwm": cpp("#define MAX_PWM 255", "v = std::min(v, MAX_PWM);"),
    "define that nothing uses": cpp("#define MAX_SPEED 0.05"),
    "define without a value": cpp("#define MAX_SPEED_2", "#ifdef MAX_SPEED_2\nv = half(MAX_SPEED_2);\n#endif"),
    "code that is not built": cpp("#if 0\n#define MAX_SPEED 0.05\n#endif", "#if 0\nv = std::min(v, MAX_SPEED);\n#endif"),
    "a parameter in C++": cpp(start=", max_speed_(0.05)", member="double max_speed_;",
                              body='get_parameter("speed", max_speed_);\nv = std::min(v, max_speed_);'),
    "clamp of an angle": cpp(body="steer_angle_ = std::clamp(v, -0.5, 0.5);"),
}


@pytest.mark.parametrize("files, name, number", FIRES.values(), ids=FIRES)
def test_a_constant_that_may_limit_the_speed_is_asked_once(tmp_path, files, name, number):
    built = build(tmp_path, files)
    (one,) = [one for one in built["unclear"] if one["why"] == "other"]
    assert one["name"] == name and one["package"] == "base" and one["type"] == "text"
    assert f"`{number}`" in one["question"] and f"`{name}`" in one["question"]
    assert number in one["source"]["quote"] and one["source"]["file"].startswith("base/") and one["source"]["lines"][0] == one["source"]["lines"][1]
    assert not [fact for fact in built["facts"] if fact["kind"] in ("parameter", "velocity_limit")]


@pytest.mark.parametrize("files", SILENT.values(), ids=SILENT)
def test_what_is_no_limit_of_this_base_is_not_asked(tmp_path, files):
    assert asked(build(tmp_path, files)) == []


CONTROL = """<robot name="r"><link name="a"/><link name="b"/>
<joint name="left_wheel" type="continuous"><parent link="a"/><child link="b"/></joint>
<ros2_control name="r" type="system"><hardware><plugin>base/Motors</plugin></hardware>
<joint name="{}"><command_interface name="{}">
  <param name="min">-1.5</param>
  <param name="max">1.5</param>
</command_interface></joint></ros2_control></robot>
"""
WHEELS = {"base/package.xml": PACKAGE.format("base"), "model/package.xml": PACKAGE.format("model"), "base/config/control.yaml": (
    "controller_manager:\n  ros__parameters:\n    base:\n      type: diff_drive_controller/DiffDriveController\n"
    "base:\n  ros__parameters:\n    left_wheel_names: [left_wheel]\n")}


@pytest.mark.parametrize("joint, interface, expected", [
    ("left_wheel", "velocity", ["max of left_wheel"]), ("${side}_wheel", "velocity", ["max of ${side}_wheel"]),
    ("left_wheel", "position", []), ("shoulder", "velocity", [])])
def test_the_highest_command_of_a_wheel_is_asked_in_the_package_of_its_controller(tmp_path, joint, interface, expected):
    built = build(tmp_path, WHEELS | {"model/urdf/r.urdf.xacro": CONTROL.format(joint, interface)})
    found = [one for one in built["unclear"] if one["name"].startswith("max of")]
    assert [one["name"] for one in found] == expected
    for one in found:
        assert one["package"] == "base" and one["source"]["file"] == "model/urdf/r.urdf.xacro" and "`1.5`" in one["question"]
        assert one["source"]["lines"] == [6, 6]


@pytest.mark.parametrize("right, expected", [("1.5", ["max of left_wheel"]), ("2.5", ["max of left_wheel", "max of right_wheel"])])
def test_wheels_and_models_with_the_same_highest_command_are_one_question(tmp_path, right, expected):
    model = CONTROL.format("left_wheel", "velocity")
    joint = model[model.index('<joint name="left_wheel"><command'):model.index("</ros2_control>")]
    model = model.replace("</ros2_control>", joint.replace("left", "right").replace('"max">1.5', f'"max">{right}') + "</ros2_control>")
    control = {"base/config/control.yaml": WHEELS["base/config/control.yaml"] + "    right_wheel_names: [right_wheel]\n"}
    built = build(tmp_path, WHEELS | control | {"model/urdf/one.urdf.xacro": model, "model/urdf/two.urdf.xacro": model})
    assert [one["name"] for one in built["unclear"] if one["name"].startswith("max of")] == expected


@pytest.mark.parametrize("joint, expected", [("left_wheel", ["max of left_wheel"]), ("shoulder", [])])
def test_wheels_on_a_controller_for_any_joint_are_asked_in_the_package_that_takes_the_command(tmp_path, joint, expected):
    control = ("controller_manager:\n  ros__parameters:\n    wheels:\n      type: velocity_controllers/JointGroupVelocityController\n"
               f"wheels:\n  ros__parameters:\n    joints: [{joint}]\n")
    built = build(tmp_path, python(**{"model/package.xml": WHEELS["model/package.xml"], "model/config/control.yaml": control,
                                      "model/urdf/r.urdf.xacro": CONTROL.format(joint, "velocity")}))
    assert asked(built) == expected
    assert all(one["package"] == "base" for one in built["unclear"] if one["why"] == "other")
    assert creeps(built) == (not expected)


LIBRARY = load(drafts=True)


def creeps(built) -> bool:
    """Whether configure.py gives this base Hive's own creep speed."""
    matches = find.match(built, LIBRARY, "wheeled_base", {})
    description = manifest.describe(built, matches, LIBRARY, "rover-01", "wheeled_base")
    robot = configure._Robot(built, matches, description, LIBRARY, [], {"may_command": {}}, configure._Gaps([]))
    assert "base.velocity_command" in robot.bound
    return robot.creep("base.speed_limit") is not None


@pytest.mark.parametrize("files", [python(), cpp(), SILENT["nothing uses it"], SILENT["a pwm"]])
def test_a_base_without_such_a_constant_keeps_to_the_creep_speed(tmp_path, files):
    assert creeps(build(tmp_path, files))


@pytest.mark.parametrize("files", [one[0] for one in FIRES.values()], ids=FIRES)
def test_a_base_with_such_a_constant_gets_no_creep_speed(tmp_path, files):
    assert not creeps(build(tmp_path, files))
