"""An `if` that only one setting decides: the files answer it when everything they say about that setting agrees."""

import re

import pytest

from hive_composer.read import check_quotes, facts, parse
from hive_composer.read.intake import Intake, Taken

PACKAGE = '<package format="3"><name>{}</name><version>1.0.0</version><license>MIT</license></package>\n'
YAML = "own:\n  ros__parameters:\n    odom: {}\n"
LAUNCH = """from launch_ros.actions import Node
def generate_launch_description():
    return LaunchDescription([Node(package="{}", executable="own", parameters=[{}])])
"""
MAKE = 'pub_ = create_publisher<nav_msgs::msg::Odometry>("odom", 1);'
DECLARE = 'declare_parameter<bool>("odom", true);'
GET = 'get_parameter("odom", odom_);'
IF = "if (odom_) { " + MAKE + " }"


def cpp(body: str, members: str = "", more: str = "", start: str = "") -> str:
    """One node with its constructor, further members of the class, and code behind the class."""
    return (f'class Own : public rclcpp::Node {{\n public:\n  Own() : Node("own"){start} {{\n    {body}\n  }}\n  {members}\n'
            f"  bool odom_;\n}};\n{more}\n")


def python(body: str, more: str = "") -> str:
    return ("from nav_msgs.msg import Odometry\nfrom rclpy.node import Node\nclass Own(Node):\n    def __init__(self):\n"
            f"        super().__init__('own')\n{indented(body, 8)}\n{indented(more, 4)}\n")


def indented(text: str, by: int) -> str:
    return "\n".join(" " * by + line for line in text.splitlines())


PY_DECLARE = "self.declare_parameter('odom', True)\n"
PY_GET = "self.odom = self.get_parameter('odom').value\n"
PY_IF = "if self.odom:\n    self.pub = self.create_publisher(Odometry, 'odom', 1)\n"


def build(folder, files):
    for name, content in {"own/package.xml": PACKAGE.format("own"), **files}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    taken = Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ())
    return check_quotes.verify(facts.build(parse.read_folder(folder), taken, "Rover"), {"code1": folder})


def state(built) -> str:
    """What the facts say about the topic odom: sure, asked, or nothing at all."""
    topics = [one for one in built["facts"] if one["kind"] == "topic" and one["value"] == "odom"]
    hangs = {bool(one.get("hangs_on")) for one in topics} or {None}
    asked = any(re.fullmatch(r"(!|not )?(self\.|this->)?odom_?", one["name"]) for one in built["unclear"] if one["why"] == "condition")
    assert len(hangs) == 1 and (not asked or hangs == {True}), "a question about something that is settled or not there"
    return {True: "asked", False: "sure", None: "absent"}[hangs.pop()]


CPP_SURE = {
    "the value goes into the variable": cpp(DECLARE + GET + IF),
    "as_bool": cpp(DECLARE + 'odom_ = this->get_parameter("odom").as_bool();' + IF),
    "get_value": cpp(DECLARE + 'odom_ = get_parameter("odom").get_value<bool>();' + IF),
    "bool_value": cpp(DECLARE + 'odom_ = get_parameter("odom").get_parameter_value().bool_value;' + IF),
    "get of the value": cpp(DECLARE + 'this->odom_ = get_parameter("odom").get_parameter_value().get<bool>();' + IF),
    "what the declaration gives": cpp('odom_ = declare_parameter<bool>("odom", true);' + IF),
    "without the type": cpp('odom_ = this->declare_parameter("odom", true);' + IF),
    "in the list of the constructor": cpp(IF, start=', odom_(declare_parameter<bool>("odom", true))'),
    "with braces in that list": cpp(IF, start=', odom_{declare_parameter<bool>("odom", true)}'),
    "a start value in the list": cpp(DECLARE + GET + IF, start=", odom_(false)"),
    "a start value in the class": cpp(DECLARE + GET + IF).replace("bool odom_;", "bool odom_{false};"),
    "a start value with =": cpp(DECLARE + GET + IF).replace("bool odom_;", "bool odom_ = false;"),
    "the read is checked": cpp(DECLARE + 'if (!get_parameter("odom", odom_)) { warn(); }' + IF),
    "this": cpp(DECLARE + GET + "if (this->odom_) { " + MAKE + " }"),
    "not, and the else": cpp(DECLARE + GET + "if (!odom_) { stop(); } else { " + MAKE + " }"),
    "a variable of the function": cpp(DECLARE + 'bool odom = get_parameter("odom").as_bool(); if (odom) { ' + MAKE + " }"),
    "a variable with a start value": cpp(DECLARE + 'bool odom = false; get_parameter("odom", odom); if (odom) { ' + MAKE + " }"),
    "const auto": cpp('const auto odom = declare_parameter<bool>("odom", true); if (odom) { ' + MAKE + " }"),
    "one function after the other": cpp("declare(); load(); make();",
                                        f"void declare() {{ {DECLARE} }} void load() {{ {GET} }} void make() {{ {IF} }}"),
    "methods behind the class": cpp("load(); make();", "void load(); void make();",
                                    f"void Own::load() {{ {DECLARE} {GET} }}\nvoid Own::make() {{ {IF} }}"),
    "a method that others call later": cpp("load();", "void load(); void make();",
                                           f"void Own::load() {{ {DECLARE} {GET} }}\nvoid Own::make() {{ {IF} }}"),
    "one that loads it itself": cpp(DECLARE, "void load(); void make();",
                                    f"void Own::load() {{ {GET} }}\nvoid Own::make() {{ load(); {IF} }}"),
    "it is shown in a log": cpp(DECLARE + GET + 'RCLCPP_INFO(get_logger(), "%d %s", odom_, odom_ ? "a" : "b");' + IF),
    "another class has one of the same name": cpp(DECLARE + GET + IF, more="class Other { void f() { odom_ = false; } bool odom_; };"),
    "it is read again in a branch": cpp(DECLARE + GET + IF + "if (again) { " + GET + " }"),
    "it is declared only when it is not there": cpp('if (!has_parameter("odom")) { ' + DECLARE + " }" + GET + IF),
    "a callback that only looks": cpp(DECLARE + GET + IF + "timer_ = create_wall_timer(1s, [this]() { if (odom_) { go(); } });"),
}
CPP_ASKED = {
    "two writes": cpp(DECLARE + GET + "odom_ = false;" + IF),
    "two settings": cpp(DECLARE + 'declare_parameter<bool>("other", true); get_parameter("other", odom_);' + GET + IF),
    "read only in a branch": cpp(DECLARE + "if (given) { " + GET + " }" + IF),
    "a branch without a block": cpp(DECLARE + "if (given) " + GET + IF),
    "read in the other half of an or": cpp(DECLARE + "given || " + GET + IF),
    "read behind a way out": cpp("declare(); load(); make();",
                                 f"void declare() {{ {DECLARE} }} void load() {{ if (given) return; {GET} }} void make() {{ {IF} }}"),
    "read after it": cpp(DECLARE + IF + GET),
    "read in a function that runs later": cpp("make(); load();", f"void load() {{ {DECLARE} {GET} }} void make() {{ {IF} }}"),
    "read in a function that nothing surely calls": cpp("make();", f"void load() {{ {DECLARE} {GET} }} void make() {{ {IF} }}"),
    "read in a timer": cpp(DECLARE + "timer_ = create_wall_timer(1s, [this]() { " + GET + " });" + IF),
    "a parameter callback": cpp(DECLARE + GET + IF, "void changed(const rclcpp::Parameter & p) { odom_ = p.as_bool(); }"),
    "a pointer": cpp(DECLARE + GET + "fill(&odom_);" + IF),
    "a reference": cpp(DECLARE + GET + "auto & same = odom_; same = false;" + IF),
    "a helper may write it": cpp(DECLARE + GET + "load(config, odom_);" + IF),
    "a helper reads it": cpp(DECLARE + 'load("odom", odom_);' + IF),
    "a stream writes it": cpp(DECLARE + GET + "words >> odom_;" + IF),
    "or": cpp(DECLARE + GET + "odom_ |= forced;" + IF),
    "a write from outside": cpp(DECLARE + GET + IF, more="int main() { node->odom_ = false; }"),
    "another default": cpp(DECLARE + 'get_parameter_or("odom", odom_, false);' + IF),
    "two words in the condition": cpp(DECLARE + GET + "if (odom_ && ready_) { " + MAKE + " }"),
    "no default": cpp('declare_parameter<bool>("odom");' + GET + IF),
    "a default from elsewhere": cpp('declare_parameter<bool>("odom", preset);' + GET + IF),
    "a number": cpp('declare_parameter("odom", 1);' + GET + IF),
    "it is never declared here": cpp(GET + IF),
    "another node has the setting": cpp(DECLARE + 'odom_ = other_->get_parameter("odom").as_bool();' + IF),
    "only built for one board": cpp(DECLARE + "\n#ifdef BOARD\n" + GET + "\n#endif\n" + IF),
    "the read stands in an else if": cpp(DECLARE + 'if (given) { } else if (!get_parameter("odom", odom_)) { warn(); }' + IF),
    "the read is the second half of a check": cpp(DECLARE + 'if (given && !get_parameter("odom", odom_)) { warn(); }' + IF),
    "no setting at all": cpp("odom_ = true;" + IF),
    "a while": cpp(DECLARE + GET + "while (odom_) { " + MAKE + " }"),
}
PY_SURE = {
    "value": python(PY_DECLARE + PY_GET + PY_IF),
    "bool_value": python(PY_DECLARE + "self.odom = self.get_parameter('odom').get_parameter_value().bool_value\n" + PY_IF),
    "what the declaration gives": python("self.odom = self.declare_parameter('odom', True).value\n" + PY_IF),
    "bool": python(PY_DECLARE + "self.odom = bool(self.get_parameter('odom').value)\n" + PY_IF),
    "with its type": python(PY_DECLARE + "self.odom: bool = self.get_parameter('odom').value\n" + PY_IF),
    "a list of settings": python("self.declare_parameters('', [('rate', 1), ('odom', True)])\n" + PY_GET + PY_IF),
    "a variable of the function": python(PY_DECLARE + "odom = self.get_parameter('odom').value\n"
                                         "if odom:\n    self.pub = self.create_publisher(Odometry, 'odom', 1)"),
    "not, and the else": python(PY_DECLARE + PY_GET + "if not self.odom:\n    pass\nelse:\n"
                                "    self.pub = self.create_publisher(Odometry, 'odom', 1)"),
    "one function after the other": python("self.load()\nself.make()", "def load(self):\n" + indented(PY_DECLARE + PY_GET, 4)
                                           + "\ndef make(self):\n" + indented(PY_IF, 4)),
    "it goes to a helper": python(PY_DECLARE + PY_GET + "show(self.odom)\n" + PY_IF),
    "another class has one of the same name": python(PY_DECLARE + PY_GET + PY_IF)
    + "class Other:\n    def f(self):\n        self.odom = False\n",
    "a variable of another function": python(PY_DECLARE + PY_GET + PY_IF, "def f(self):\n    odom = False"),
}
PY_ASKED = {
    "a property of that name": python(PY_DECLARE + PY_GET + PY_IF, "@property\ndef odom(self):\n    return False\n"),
    "two writes": python(PY_DECLARE + PY_GET + "self.odom = False\n" + PY_IF),
    "a start value as a write": python(PY_DECLARE + "self.odom = False\nif given:\n" + indented(PY_GET, 4) + "\n" + PY_IF),
    "read in try": python(PY_DECLARE + "try:\n" + indented(PY_GET, 4) + "\nexcept Exception:\n    pass\n" + PY_IF),
    "two in one line": python(PY_DECLARE + PY_GET + "self.a, self.odom = 1, False\n" + PY_IF),
    "a parameter callback": python(PY_DECLARE + PY_GET + PY_IF, "def changed(self, given):\n    self.odom = given[0].value"),
    "set by its name": python(PY_DECLARE + PY_GET + "setattr(self, 'odom', False)\n" + PY_IF),
    "set from outside": python(PY_DECLARE + PY_GET + PY_IF) + "def main():\n    node.odom = False\n",
    "the setting itself and not its value": python(PY_DECLARE + "self.odom = self.get_parameter('odom')\n" + PY_IF),
    "an elif": python(PY_DECLARE + PY_GET + "if given:\n    pass\nelif self.odom:\n"
                      "    self.pub = self.create_publisher(Odometry, 'odom', 1)"),
    "a way before the else": python(PY_DECLARE.replace("True", "False") + PY_GET + "if self.odom:\n    pass\nelif given:\n    pass\nelse:\n"
                                    "    self.pub = self.create_publisher(Odometry, 'odom', 1)"),
    "a loop": python(PY_DECLARE + PY_GET + "for self.odom in given:\n    pass\n" + PY_IF),
    "read after it": python(PY_DECLARE + PY_IF + PY_GET),
    "no default": python("self.declare_parameter('odom')\n" + PY_GET + PY_IF),
}


@pytest.mark.parametrize("code, name", [(CPP_SURE, one) for one in CPP_SURE] + [(PY_SURE, one) for one in PY_SURE])
def test_a_setting_settles_the_if_that_it_alone_decides(tmp_path, code, name):
    file = "own/src/own.cpp" if code is CPP_SURE else "own/own/own.py"
    assert state(build(tmp_path / "on", {file: code[name]})) == "sure"
    off = code[name]
    for on in ('"odom", true', "'odom', True"):
        off = off.replace(on, on.replace("true", "false").replace("True", "False"))
    assert state(build(tmp_path / "off", {file: off})) == "absent"


@pytest.mark.parametrize("code, name", [(CPP_ASKED, one) for one in CPP_ASKED] + [(PY_ASKED, one) for one in PY_ASKED])
def test_what_something_else_may_decide_stays_a_question(tmp_path, code, name):
    assert state(build(tmp_path, {"own/src/own.cpp" if code is CPP_ASKED else "own/own/own.py": code[name]})) == "asked"


PLAIN = {"own/src/own.cpp": cpp(DECLARE + GET + IF)}


@pytest.mark.parametrize("more, expected", [
    ({"own/config/own.yaml": YAML.format("true")}, "sure"),
    ({"own/config/own.yaml": YAML.format("false")}, "asked"),
    ({"own/config/own.yaml": YAML.format("'true'")}, "asked"),
    ({"own/config/own.yaml": YAML.format("<hidden>")}, "asked"),
    ({"own/config/own.yaml": YAML.format("false").replace("own:", "/**:")}, "asked"),
    ({"own/config/own.yaml": YAML.format("false").replace("own:", "/left/own:")}, "asked"),
    ({"own/config/own.yaml": YAML.format("false").replace("own:", "camera:")}, "sure"),
    ({"robot/package.xml": PACKAGE.format("robot"), "robot/config/all.yaml": YAML.format("false")}, "asked"),
    ({"other/package.xml": PACKAGE.format("other"), "other/src/b.cpp": PLAIN["own/src/own.cpp"].replace("true", "false")
      .replace("create_publisher", "make").replace('"own"', '"other"')}, "sure"),
    ({"own/src/b.cpp": "void f() { node->declare_parameter(\"odom\", false); }"}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", '{"odom": True}')}, "sure"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", '{"odom": False}')}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("other", '{"odom": False}')}, "sure"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", '{"odom": LaunchConfiguration("odom")}')}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", '{"rate": LaunchConfiguration("rate")}')}, "sure"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", 'LaunchConfiguration("file")')}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", 'LaunchConfiguration("file")'), "own/config/own.yaml": YAML.format("true")}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", '"/etc/own.yaml"')}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", "").replace("parameters=[]", 'name="left"'),
      "own/config/own.yaml": YAML.format("false").replace("own:", "left:")}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", "").replace("parameters=[]", 'arguments=["--ros-args", "-p", "odom:=false"]')}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", "").replace("[Node", "[SetParameter(name='odom', value=False), Node")}, "asked"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", "").replace("[Node", "[SetParameter('use_sim_time', True), Node")}, "sure"),
    ({"own/launch/a.launch.xml": '<launch><set_parameter name="odom" value="false"/></launch>'}, "asked"),
    ({"start.sh": "#!/bin/sh\nros2 run own own --ros-args -r __ns:=/a -p odom:=$ODOM\n"}, "asked"),
    ({"start.yml.erb": "- ros2 run own own --ros-args <% if on %>-p odom:=false<% end %>\n"}, "asked"),
    ({"start.sh": "#!/bin/sh\nros2 run own own --ros-args -p odometry:=false -p odom.rate:=3\n"}, "sure"),
    ({"own/src/main.cpp": 'void f() { options.parameter_overrides({rclcpp::Parameter("odom", false)}); }'}, "asked"),
    ({"own/src/main.cpp": 'void f() { options.parameter_overrides({rclcpp::Parameter("rate", 3)}); }'}, "sure"),
    ({"own/launch/a.launch.py": LAUNCH.format("own", "").replace(
        "[Node", "[ExecuteProcess(cmd=['ros2', 'run', 'own', 'own', '--ros-args', '-p', 'odom:=false']), Node")}, "asked"),
    ({"README.md": "ros2 run own own --ros-args -p odom:=false\n"}, "sure"),
    ({"own/include/own.hpp": "class Own { void set(bool on) { odom_ = on; } };"}, "asked"),
    ({"own/include/own.hpp": "class Own { bool odom_ = false; };"}, "sure"),
    ({"own/include/own.hpp": "class More : public Own { void set(bool on) { odom_ = on; } };"}, "asked"),
    ({"own/include/own.hpp": "class More : public Node { void set(bool on) { odom_ = on; } };"}, "sure"),
    ({"other/package.xml": PACKAGE.format("other"), "other/src/b.cpp": "class Own { void set(bool on) { odom_ = on; } };"}, "sure"),
])
def test_everything_that_the_files_say_about_the_setting_has_to_agree(tmp_path, more, expected):
    assert state(build(tmp_path, PLAIN | more)) == expected


def test_the_lines_that_settle_it_stand_beside_the_topic(tmp_path):
    built = build(tmp_path, PLAIN | {"own/config/own.yaml": YAML.format("true")})
    topic, = [one for one in built["facts"] if one["kind"] == "topic"]
    assert [one["file"] for one in topic["sources"]] == ["own/src/own.cpp", "own/src/own.cpp", "own/config/own.yaml"]
    assert "create_publisher" in topic["sources"][0]["quote"] and topic["status"] == "confirmed"


@pytest.mark.parametrize("outside, off, expected", [
    ("if (ready_) {", False, ["ready_"]), ("if (ready_) {", True, []), ("#ifdef BOARD", False, ["#ifdef BOARD"]),
])
def test_the_if_around_it_is_asked_then(tmp_path, outside, off, expected):
    end = "\n}\n" if outside.endswith("{") else "\n#endif\n"
    code = cpp(f"{DECLARE} {GET}\n{outside}\n{IF}{end}")
    built = build(tmp_path, {"own/src/own.cpp": code.replace("true", "false") if off else code})
    assert [one["name"] for one in built["unclear"] if one["why"] == "condition"] == expected


def test_a_name_that_is_built_at_run_time_is_not_asked_when_it_never_runs(tmp_path):
    code = cpp(DECLARE + GET + IF.replace('"odom"', 'side + "/odom"')).replace("true", "false")
    assert build(tmp_path, {"own/src/own.cpp": code})["unclear"] == []
