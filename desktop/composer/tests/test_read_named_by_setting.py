"""A topic whose name is the value of a setting, and a setting whose default is a constant of the package."""

import pytest

from hive_composer.read import check_quotes, facts, parse
from hive_composer.read.intake import Intake, Taken

PACKAGE = '<package format="3"><name>own</name><version>1.0.0</version><license>MIT</license></package>\n'
YAML = "own:\n  ros__parameters:\n    speed_topic: {}\n"
LAUNCH = """from launch_ros.actions import Node
def generate_launch_description():
    return LaunchDescription([Node(package="own", executable="own", parameters=[{}])])
"""
DECLARE = 'topic_ = declare_parameter("speed_topic", "/cmd_vel/managed");'
TAKE = "sub_ = create_subscription<geometry_msgs::msg::Twist>(topic_, 1, cb);"
PY_DECLARE = "self.declare_parameter('speed_topic', '/cmd_vel/managed')\n"
PY_GET = "self.topic = self.get_parameter('speed_topic').value\n"
PY_TAKE = "self.create_subscription(Twist, self.topic, self.cb, 1)\n"


def cpp(body: str, members: str = "std::string topic_;", more: str = "") -> str:
    return f'class Own : public rclcpp::Node {{\n public:\n  Own() : Node("own") {{\n    {body}\n  }}\n  {members}\n}};\n{more}\n'


def python(body: str) -> str:
    lines = "".join(f"        {line}\n" for line in body.splitlines())
    return f"from geometry_msgs.msg import Twist\nfrom rclpy.node import Node\nclass Own(Node):\n    def __init__(self):\n        super().__init__('own')\n{lines}"


def read(folder, files):
    for name, content in {"own/package.xml": PACKAGE, **files}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    taken = Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ())
    return check_quotes.verify(facts.build(parse.read_folder(folder), taken, "Rover"), {"code1": folder})


def topics(built) -> list[str]:
    """The names of the topics of type Twist, and "?" for each that is asked."""
    known = [one["value"] for one in built["facts"] if one["kind"] == "topic" and one["message_type"].endswith("/Twist")]
    return known + ["?" for one in built["unclear"] if one["id"].endswith(".topic") and one["message_type"].endswith("/Twist")]


SURE = {
    "what the declaration gives": {"own/src/a.cpp": cpp(DECLARE + TAKE)},
    "with its type": {"own/src/a.cpp": cpp(DECLARE.replace("parameter(", "parameter<std::string>(") + TAKE)},
    "as_string": {"own/src/a.cpp": cpp('declare_parameter("speed_topic", "/cmd_vel/managed"); topic_ = get_parameter("speed_topic").as_string();' + TAKE)},
    "string_value": {"own/src/a.cpp": cpp('declare_parameter("speed_topic", "/cmd_vel/managed"); '
                                          'topic_ = get_parameter("speed_topic").get_parameter_value().string_value;' + TAKE)},
    "get of a text": {"own/src/a.cpp": cpp('declare_parameter("speed_topic", "/cmd_vel/managed"); '
                                           'topic_ = this->get_parameter("speed_topic").get_value<std::string>();' + TAKE)},
    "into the variable": {"own/src/a.cpp": cpp('declare_parameter("speed_topic", "/cmd_vel/managed"); get_parameter("speed_topic", topic_);' + TAKE)},
    "a variable of the function": {"own/src/a.cpp": cpp("auto " + DECLARE + TAKE, members="")},
    "a log line before": {"own/src/a.cpp": cpp(DECLARE + 'RCLCPP_INFO(get_logger(), "on %s", topic_.c_str());' + TAKE)},
    "two calls with the name": {"own/src/a.cpp": cpp(DECLARE + "pub_ = create_publisher<std_msgs::msg::Empty>(topic_, 1);" + TAKE)},
    "a constant as the default": {"own/src/a.cpp": '#include "own/a.hpp"\n' + cpp('topic_ = declare_parameter("speed_topic", SPEED);' + TAKE),
                                  "own/include/own/a.hpp": 'constexpr char SPEED[] = "/cmd_vel/managed";\n'},
    "a constant of the class": {"own/src/a.cpp": cpp('topic_ = declare_parameter("speed_topic", SPEED_);' + TAKE,
                                                     members='std::string topic_;\n  const std::string SPEED_ = "/cmd_vel/managed";')},
    "straight into the call": {"own/src/a.cpp": cpp(TAKE.replace("topic_", 'declare_parameter("speed_topic", "/cmd_vel/managed")'), members="")},
    "a number beside it in the class": {"own/src/a.cpp": cpp(DECLARE + TAKE, members="std::string topic_;\n  int topic_count_ = 3;")},
    "Python, straight into the call": {"own/own/a.py": python(PY_DECLARE + PY_TAKE.replace("self.topic", "self.get_parameter('speed_topic').value"))},
    "a file that says the same": {"own/src/a.cpp": cpp(DECLARE + TAKE), "own/config/a.yaml": YAML.format("/cmd_vel/managed")},
    "Python": {"own/own/a.py": python(PY_DECLARE + PY_GET + PY_TAKE)},
    "Python, get_parameter_value": {"own/own/a.py": python(PY_DECLARE + PY_GET.replace(".value", ".get_parameter_value().string_value") + PY_TAKE)},
    "Python, a log line before": {"own/own/a.py": python(PY_DECLARE + PY_GET + "self.get_logger().info(f'on {self.topic}')\n" + PY_TAKE)},
}


@pytest.mark.parametrize("name", SURE)
def test_a_topic_named_by_a_setting_has_the_value_of_the_setting(tmp_path, name):
    """As in roverrobotics_ros2: the speed comes in on `speed_topic`, and nothing said that this is /cmd_vel/managed."""
    built = read(tmp_path, SURE[name])
    assert topics(built) == ["/cmd_vel/managed"] and built["unclear"] == []


OPEN = {
    "a file that says something else": {"own/src/a.cpp": cpp(DECLARE + TAKE), "own/config/a.yaml": YAML.format("/cmd_vel")},
    "a launch file that says something else": {"own/src/a.cpp": cpp(DECLARE + TAKE), "own/launch/a.launch.py": LAUNCH.format('{"speed_topic": "/cmd_vel"}')},
    "a second value": {"own/src/a.cpp": cpp(DECLARE + 'if (x) { topic_ = "/other"; }' + TAKE)},
    "something is put before it": {"own/src/a.cpp": cpp(DECLARE + 'topic_ = "/base" + topic_;' + TAKE)},
    "something is put behind it": {"own/src/a.cpp": cpp(DECLARE + 'topic_ += "/raw";' + TAKE)},
    "a method that writes it": {"own/src/a.cpp": cpp(DECLARE + 'topic_.append("/raw");' + TAKE)},
    "a function that may write it": {"own/src/a.cpp": cpp(DECLARE + "expand(topic_);" + TAKE)},
    "read after the call": {"own/src/a.cpp": cpp(TAKE + DECLARE)},
    "no default": {"own/src/a.cpp": cpp('topic_ = declare_parameter<std::string>("speed_topic");' + TAKE)},
    "a default that the code works out": {"own/src/a.cpp": cpp('topic_ = declare_parameter("speed_topic", prefix() + "/cmd_vel");' + TAKE)},
    "never declared": {"own/src/a.cpp": cpp('get_parameter("speed_topic", topic_);' + TAKE)},
    "two values for the constant": {"own/src/a.cpp": cpp('topic_ = declare_parameter("speed_topic", SPEED);' + TAKE),
                                    "own/include/own/a.hpp": '#ifdef B\nconstexpr char SPEED[] = "/a";\n#else\nconstexpr char SPEED[] = "/b";\n#endif\n'},
    "an argument with the name of a constant": {"own/src/a.cpp": cpp("", members="void take(std::string SPEED) { " + TAKE.replace("topic_", "SPEED") + " }"),
                                                "own/include/own/a.hpp": 'constexpr char SPEED[] = "/a";\n'},
    "a constant that the constructor gives": {"own/src/a.cpp": cpp('topic_ = declare_parameter("speed_topic", SPEED_);' + TAKE,
                                                                   members='std::string topic_;\n  const std::string SPEED_ = "/a";')
                                              .replace('Node("own")', 'Node("own"), SPEED_("/b")')},
    "declared by another class of the file": {"own/src/a.cpp": cpp(DECLARE) + cpp(
        'topic_ = get_parameter("speed_topic").as_string();' + TAKE).replace("class Own : public rclcpp::Node", "class Other : public Base")
        .replace('Own() : Node("own") {\n    topic_ = get', 'Other() : Base() {\n    topic_ = get')},
    "a variable of the class with the name of a constant elsewhere": {
        "own/src/a.cpp": cpp('topic_ = declare_parameter("speed_topic", SPEED);' + TAKE, members="std::string topic_;\n  std::string SPEED = load();"),
        "own/include/own/a.hpp": 'struct Other { static constexpr char SPEED[] = "/a"; };\n'},
    "a pointer that the code moves": {"own/src/a.cpp": 'const char * SPEED = "/a";\n' + cpp(
        'topic_ = declare_parameter("speed_topic", SPEED);' + TAKE, more="int main(int argc, char ** argv) { SPEED = argv[1]; }")},
    "a loop over names": {"own/src/a.cpp": 'const std::string TOP = "/a";\n' + cpp(
        "for (auto TOP : tops) { " + TAKE.replace("topic_", "TOP") + " }")},
    "Python, straight into the call and never declared": {
        "own/own/a.py": python(PY_TAKE.replace("self.topic", "self.get_parameter('speed_topic').value"))},
    "Python, put together": {"own/own/a.py": python(PY_DECLARE + PY_GET + "self.topic = '/base' + self.topic\n" + PY_TAKE)},
}


@pytest.mark.parametrize("name", OPEN)
def test_a_name_that_something_else_may_give_is_asked(tmp_path, name):
    assert topics(read(tmp_path, OPEN[name])) == ["?"]


def test_the_topic_names_the_line_of_the_setting_too(tmp_path):
    built = read(tmp_path, {"own/src/a.cpp": cpp("\n" + DECLARE + "\n" + TAKE)})
    [topic] = [one for one in built["facts"] if one["kind"] == "topic"]
    assert sorted(one["lines"][0] for one in topic["sources"]) == [5, 6]


@pytest.mark.parametrize("written, value", [("const float", 2.5), ("static constexpr double", 2.5), ("const int", 40), ("constexpr bool", True), ("constexpr bool", False)])
@pytest.mark.parametrize("member", [True, False])
def test_a_constant_gives_a_setting_its_default(tmp_path, written, value, member):
    line = f"{written} TOP_ = {str(value).lower()};"
    code = cpp('declare_parameter("top", TOP_);', members=line) if member else line + "\n" + cpp('declare_parameter("top", TOP_);')
    [top] = [one for one in read(tmp_path, {"own/src/a.cpp": code})["facts"] if one["kind"] == "parameter"]
    assert (top["name"], top["value"], type(top["value"]), len(top["sources"])) == ("top", value, type(value), 2)


OTHER = "constexpr double TOP = 1.0;\n"
DEFAULT = 'declare_parameter("top", TOP);'
NOT_ONE_VALUE = {
    "a variable of the class": {"own/src/a.cpp": cpp(DEFAULT, members="double TOP = 0.5;"), "own/include/own/a.hpp": OTHER},
    "a variable of a class with a macro before its name": {
        "own/src/a.cpp": cpp(DEFAULT, members="double TOP = 0.5;").replace("class Own", "class OWN_PUBLIC Own"), "own/include/own/a.hpp": OTHER},
    "a variable that the constructor sets": {"own/src/a.cpp": "namespace limits { " + OTHER + "}\n" + cpp("TOP = 0.3; " + DEFAULT, members="double TOP;")},
    "a second one that is a formula": {"own/src/a.cpp": "#ifdef B\n" + OTHER + "#else\nconstexpr double TOP = 2 * 0.25;\n#endif\n" + cpp(DEFAULT)},
    "a second macro that is a formula": {"own/src/a.cpp": "#ifdef B\n#define TOP 1.0\n#else\n#define TOP (0.5 * 2.5)\n#endif\n" + cpp(DEFAULT)},
    "a macro that the build may give": {"own/src/a.cpp": "#ifndef TOP\n#define TOP 1.0\n#endif\n" + cpp(DEFAULT),
                                        "own/CMakeLists.txt": "project(own)\nadd_compile_definitions(TOP=0.5)\n"},
    "a value of the class that stands outside of it": {
        "own/src/a.cpp": cpp(DEFAULT, members="static const double TOP;", more="const double Own::TOP = 0.5;"), "own/include/own/a.hpp": OTHER},
    "a word of an enum": {"own/src/a.cpp": cpp(DEFAULT, members="enum Level { LOW, TOP };"), "own/include/own/a.hpp": OTHER},
    "an argument of a template": {"own/src/a.cpp": "template <int TOP>\n" + cpp(DEFAULT), "own/include/own/a.hpp": OTHER},
    "a loop": {"own/src/a.cpp": OTHER + cpp("for (auto TOP : tops) { " + DEFAULT + " }")},
    "a loop over pairs": {"own/src/a.cpp": OTHER + cpp("for (const auto & [name, TOP] : tops) { " + DEFAULT + " }")},
    "a list in the function": {"own/src/a.cpp": OTHER + cpp("double TOP[2] = {1, 2}; " + DEFAULT)},
    "a word that a lambda takes along": {"own/src/a.cpp": OTHER + cpp("auto on = [this, TOP = load()]() { " + DEFAULT + " };")},
    "a number below zero without a sign": {"own/src/a.cpp": "const uint8_t TOP = -1;\n" + cpp(DEFAULT)},
}


@pytest.mark.parametrize("files", NOT_ONE_VALUE.values(), ids=NOT_ONE_VALUE)
def test_a_name_with_more_than_one_value_in_the_package_gives_a_setting_no_default(tmp_path, files):
    """Each of these was stated as 1.0. Another thing of that name stands where the code uses it."""
    if "own/include/own/a.hpp" in files:
        files = files | {"own/src/a.cpp": '#include "own/a.hpp"\n' + files["own/src/a.cpp"]}
    assert not [one for one in read(tmp_path, files)["facts"] if one["kind"] == "parameter"]


@pytest.mark.parametrize("include, value", [('#include "own/limits.hpp"\n', 1.0), ('#include "own/all.hpp"\n', 1.0),
                                            ("#include <library/limits.hpp>\n", None), ("extern const double TOP;\n", None), ("", None)])
def test_a_constant_counts_only_where_the_file_includes_it(tmp_path, include, value):
    """Without the include, TOP is one of a library or of the build, and the file that nobody includes says nothing about it."""
    facts = read(tmp_path, {"own/src/a.cpp": include + cpp(DEFAULT), "own/include/own/limits.hpp": OTHER,
                            "own/include/own/all.hpp": '#include "limits.hpp"\n'})["facts"]
    assert [one["value"] for one in facts if one["kind"] == "parameter"] == ([value] if value else [])


@pytest.mark.parametrize("line, value", [("constexpr double TOP = 2;", 2.0), ("const bool TOP = 1;", True), ("const double TOP = -2;", -2.0)])
def test_a_constant_has_the_type_that_stands_before_it(tmp_path, line, value):
    [top] = [one for one in read(tmp_path, {"own/src/a.cpp": line + "\n" + cpp(DEFAULT)})["facts"] if one["kind"] == "parameter"]
    assert (top["value"], type(top["value"])) == (value, type(value))


@pytest.mark.parametrize("files", [
    {"own/src/a.cpp": cpp(DEFAULT, members="static const double TOP;", more="const double Own::TOP = 2.5;")},
    {"own/src/a.cpp": "constexpr double TOP = 2.5;\n" + cpp(DEFAULT, members="double TOP_SPEED = 1.0;\n  double top() const;")},
    {"own/src/a.cpp": "constexpr double TOP = 2.5;\n" + cpp(DEFAULT, more="void other() { double TOP = 1.0; }")},
    {"own/src/a.cpp": "template <typename T, int = 0>\nclass Any;\nconstexpr double TOP = 2.5;\n" + cpp(DEFAULT)},
    {"own/src/a.cpp": "#if 0\nconstexpr double TOP = 1.0;\n#endif\nconstexpr double TOP = 2.5;\n" + cpp(DEFAULT)},
])
def test_what_gives_no_second_value_changes_nothing(tmp_path, files):
    [top] = [one for one in read(tmp_path, files)["facts"] if one["kind"] == "parameter"]
    assert top["value"] == 2.5


@pytest.mark.parametrize("member", ["double top_ = 2.5;", "static double top_;", "const double top_;", "const double top_ = 2 * 1.25;", "const int top_ = 2.5;"])
def test_a_variable_gives_a_setting_no_default(tmp_path, member):
    """A variable may have got another value before, and nobody works out what a formula gives."""
    built = read(tmp_path, {"own/src/a.cpp": cpp('declare_parameter("top", top_);', members=member)})
    assert not [one for one in built["facts"] if one["kind"] == "parameter"]


def test_a_constexpr_constructor_is_no_constant(tmp_path):
    """As in ouster-ros: the whole repository was not read, because this line has no type."""
    assert topics(read(tmp_path, {"own/src/a.cpp": cpp(DECLARE + TAKE, members="std::string topic_;\n  constexpr Own(const int& bytes);")})) == ["/cmd_vel/managed"]
