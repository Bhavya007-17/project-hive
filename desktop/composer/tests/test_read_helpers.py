"""A function of the code that makes a topic or a setting with a name it is given: each call of it makes one."""

import time

import pytest

from hive_composer.read import parse

PACKAGE = '<package format="3"><name>{}</name><version>1.0.0</version></package>'


def read(folder, **files):
    """`own__a_cpp` is the file a.cpp of the package own."""
    for name, text in files.items():
        package, _, file = name.partition("__")
        place = folder / package
        place.mkdir(exist_ok=True)
        (place / "package.xml").write_text(PACKAGE.format(package), encoding="utf-8")
        (place / file.replace("_cpp", ".cpp").replace("_hpp", ".hpp")).write_text(text, encoding="utf-8")
    return parse.read_folder(folder)


def short(found):
    return [(one.channel, one.direction, one.name, one.type, one.default, one.condition) for one in found.interfaces]


SERVICE = """class Driver {
  template<typename ServiceT, typename CallbackT>
  typename rclcpp::Service<ServiceT>::SharedPtr _create_service(const std::string & service_name, CallbackT && callback);
};
template<typename ServiceT, typename CallbackT>
typename rclcpp::Service<ServiceT>::SharedPtr Driver::_create_service(const std::string & service_name, CallbackT && callback)
{
  return node_->create_service<ServiceT>(service_name, callback);
}
"""
DECLARE = """namespace util {
template<typename NodeT>
void declare_if_not_declared(NodeT node, const std::string & name, const rclcpp::ParameterValue & value)
{
  if (!node->has_parameter(name)) {
    node->declare_parameter(name, rclcpp::ParameterValue(value));
  }
}
}
"""


def test_each_call_of_such_a_function_makes_a_service(tmp_path):  # xarm_ros2
    found = read(tmp_path, own__a_hpp=SERVICE, own__b_cpp="""void Driver::init() {
  motion_enable_ = _create_service<xarm_msgs::srv::SetInt16ById>("motion_enable", cb);
  stop_ = this->_create_service<std_srvs::srv::Trigger>("stop", cb);
}
""")
    assert short(found) == [("service", "server", "motion_enable", "xarm_msgs/srv/SetInt16ById", None, ""),
                            ("service", "server", "stop", "std_srvs/srv/Trigger", None, "")]
    assert found.unclear == []
    first = found.interfaces[0]
    assert (first.source["file"], first.source["lines"], first.package) == ("own/b.cpp", [2, 2], "own")
    assert [(one["file"], one["lines"]) for one in first.also] == [("own/a.hpp", [8, 8])]


def test_a_setting_keeps_the_default_of_the_call_also_from_another_package(tmp_path):  # navigation2
    found = read(tmp_path, util__a_hpp=DECLARE, own__b_cpp="""void f() {
  util::declare_if_not_declared(node, name_ + ".max_vel_x", rclcpp::ParameterValue(0.5));
  util::declare_if_not_declared(node, "max_vel_x", rclcpp::ParameterValue(0.5));
  util::declare_if_not_declared(node, "rate", 20.0);
}
""")
    assert short(found) == [("parameter", "declare", "", "", 0.5, ""), ("parameter", "declare", "max_vel_x", "", 0.5, ""),
                            ("parameter", "declare", "rate", "", 20.0, "")]
    assert [(one.what, one.source["file"], one.source["lines"][0]) for one in found.unclear] == [('name_ + ".max_vel_x"', "own/b.cpp", 2)]


def test_what_the_call_leaves_out_comes_from_the_declaration(tmp_path):  # zed-ros2-wrapper
    found = read(tmp_path, own__a_hpp="""namespace sl_tools {
template<typename T>
void getParam(const std::shared_ptr<rclcpp::Node> node, std::string paramName, T & outVal, T defValue = 7, bool dynamic = false);
template<typename T>
void getParam(const std::shared_ptr<rclcpp::Node> node, std::string paramName, T & outVal, T defValue, bool dynamic)
{
  node->declare_parameter(paramName, rclcpp::ParameterValue(defValue), descriptor);
}
}
""", own__b_cpp='void f() { sl_tools::getParam(shared_from_this(), "a.b", out_); sl_tools::getParam(this, "a.c", out_, 8); }\n')
    assert short(found) == [("parameter", "declare", "a.b", "", 7, ""), ("parameter", "declare", "a.c", "", 8, "")]


def test_a_topic_keeps_its_delivery_its_variable_and_a_type_that_the_function_fixes(tmp_path):
    found = read(tmp_path, own__a_cpp="""using geometry_msgs::msg::Twist;
void N::out(const std::string & topic, const rclcpp::QoS & qos) { pub_ = create_publisher<Twist>(topic, qos); }
void N::both(const std::string & topic) {
  a_ = create_publisher<Twist>(topic, 1);
  b_ = create_subscription<Twist>(topic + "/in", 1, cb);
  c_ = create_subscription<Twist>(topic, rclcpp::SensorDataQoS(), cb);
}
void N::init() { out("cmd_vel", rclcpp::SensorDataQoS()); both("odd"); }
""")
    assert [(one.direction, one.name, one.type, one.qos, one.holder) for one in found.interfaces if one.name] == [
        ("publisher", "cmd_vel", "geometry_msgs/msg/Twist", "best_effort", "pub_"),
        ("publisher", "odd", "geometry_msgs/msg/Twist", "reliable", "a_"), ("subscriber", "odd", "geometry_msgs/msg/Twist", "best_effort", "")]
    assert [one.what for one in found.unclear] == ['topic + "/in"']


@pytest.mark.parametrize("inner, outer, condition", [
    ("", "if (use_x) ", "use_x"), ("if (debug_) ", "", "debug_"), ("if (debug_) ", "if (use_x) ", "debug_"),
    ("if (!this->has_parameter(name)) ", "", ""), ("if (has_parameter(name)) { g(); } else ", "", ""),
    ("if (has_parameter(name)) ", "", "has_parameter(name"), ("if (!has_parameter(name) && debug_) ", "", "!has_parameter(name) && debug_"),
])
def test_a_condition_in_the_function_or_around_its_call_stays(tmp_path, inner, outer, condition):
    found = read(tmp_path, own__a_cpp=f'void N::d(const std::string & name) {{ {inner}declare_parameter(name, 1); }}\nvoid N::init() {{ {outer}d("x"); }}\n')
    assert short(found) == [("parameter", "declare", "x", "", 1, condition)]


@pytest.mark.parametrize("code, condition", [('if (!has_parameter("x")) { declare_parameter("x", 1); }', ""),
                                             ('if (!has_parameter("y")) { declare_parameter("x", 1); }', '!has_parameter("y"')])
def test_a_setting_that_is_declared_only_when_it_is_not_there_yet_is_always_there(tmp_path, code, condition):
    assert short(read(tmp_path, own__a_cpp=f"void f() {{ {code} }}\n")) == [("parameter", "declare", "x", "", 1, condition)]


HELPER = "void N::d(const std::string & name, int value) { declare_parameter(name, value); }\n"


@pytest.mark.parametrize("more", [
    "void N::init() { }\n",  # nobody calls it
    'void N::init() { settings_.d("x", 1); }\n',  # of another object
    'void N::init() { d("x"); }\n',  # another function: this one takes two
    'void N::d(std::string_view key, long value) { settings_[key] = value; }\nvoid N::init() { d("x", 1); }\n',  # which of the two?
    'void N::d(const std::string & key, int name) { declare_parameter(key, 5); }\nvoid N::init() { d("x", 1); }\n',
    'template<> void N::d<int>(const std::string & name, int value) { g(name); }\nvoid N::init() { d("x", 1); }\n',
    'void N::init() { enhancer_.d("x", 1); }\n', 'void N::init() { names_->d("x", 1); }\n',
    'void N::init() { moveit::d("x", 1); std::d("x", 1); }\n',
    'class M : public ext::Base { void init() { d("x", 1); } };\n',  # that of the base, which is not in the code
    'void N::init() { auto d = [&](const std::string & name, int value) { log(name); }; d("x", 1); }\n',
    'void N::init(std::function<void(std::string, int)> d) { d("x", 1); }\n',
    '#if 0\nvoid N::init() { d("x", 1); }\n#endif\n',
])
def test_a_call_that_may_be_of_another_function_makes_nothing(tmp_path, more):
    found = read(tmp_path, own__a_cpp=HELPER + more)
    assert {one.name for one in found.interfaces} == {""} and found.unclear


@pytest.mark.parametrize("body", [
    "name = prefix_ + name; declare_parameter(name, value);", "name += suffix_; declare_parameter(name, value);",
    "name.insert(0, prefix_); declare_parameter(name, value);", "clean(name); declare_parameter(name, value);",
    "{ std::string name = other(); declare_parameter(name, value); }", "for (auto name : all_) { declare_parameter(name, value); }",
    "auto f = [&](std::string name) { declare_parameter(name, value); }; f(name + \"_\");",
])
def test_a_function_that_may_change_the_name_first_is_none(tmp_path, body):
    found = read(tmp_path, own__a_cpp=f'void N::d(std::string name, int value) {{ {body} }}\nvoid N::init() {{ d("x", 1); }}\n')
    assert [one.name for one in found.interfaces] == [""] and len(found.unclear) == 1


def test_the_function_of_the_own_package_counts_before_that_of_another(tmp_path):
    found = read(tmp_path, own__a_cpp=HELPER + 'void N::init() { d("x", 1); }\n',
                 other__a_cpp="void d(const std::string & name, int value) { create_publisher<std_msgs::msg::Bool>(name, value); }\n")
    assert [(one.channel, one.name, one.package) for one in found.interfaces if one.name] == [("parameter", "x", "own")]


def test_the_node_of_a_setting_is_that_of_the_call_only_when_the_function_declares_it_there(tmp_path):
    found = read(tmp_path, own__a_cpp="""class N : public rclcpp::Node {
  N() : Node("driver") { d("x", 1); e(this, "y"); e(other_, "z"); }
  void d(const std::string & name, int value) { declare_parameter(name, value); }
  void e(rclcpp::Node * node, const std::string & name) { node->declare_parameter(name, 1); }
};
""")
    assert [(one.name, one.node) for one in found.interfaces] == [("x", "driver"), ("y", "driver"), ("z", "")]


def names(found):
    return [(one.channel, one.name, one.type, one.default) for one in found.interfaces if one.name]


def test_two_classes_with_a_function_of_one_name_each_use_their_own(tmp_path):
    found = read(tmp_path, own__a_hpp="""class A { void d(const std::string & name, int v = 1); };
class B { void d(const std::string & name, int v = 2); };
""", own__a_cpp="""void A::d(const std::string & name, int v) { declare_parameter(name, v); }
void A::init() { d("x"); }
""", own__b_cpp="""void B::d(const std::string & name, int v) { declare_parameter(name, v); }
void B::init() { d("y"); this->d("z", 3); }
class C : public B { void init() { d("c"); } };
""")
    assert names(found) == [("parameter", "x", "", 1), ("parameter", "y", "", 2), ("parameter", "z", "", 3), ("parameter", "c", "", 2)]
    assert found.unclear == []


@pytest.mark.parametrize("one, other", [
    ("#ifdef SIM\n{}\n#else\n{}\n#endif\n", "void N::d(const std::string & name) {{ create_publisher<std_msgs::msg::{}>(name, 1); }}"),
    ("{}\n{}\n", "void d(rclcpp::Node * n, std::string name, int v = k{}) {{ n->declare_parameter(name, v); }}"),
])
def test_two_functions_that_both_fit_and_differ_leave_the_question(tmp_path, one, other):
    call = "void N::init() { d(\"x\"); }" if "create" in other else "void N::init() { d(this, \"x\"); }"
    found = read(tmp_path, own__a_cpp=one.format(other.format("Bool"), other.format("Int32")) + call)
    assert names(found) == [] and found.unclear


def test_the_return_that_gives_the_result_of_the_call_is_no_way_out_before_it(tmp_path):  # ros2_controllers
    found = read(tmp_path, own__a_cpp="""template<typename T>
T A::declare(const std::string & name, const T & given) {
  if (!node_->has_parameter(name)) { return node_->declare_parameter<T>(name, given); } else { return node_->get_parameter(name); }
}
void A::init() { declare<double>("gain", 0.5); }
""")
    assert [(one.name, one.condition) for one in found.interfaces] == [("gain", "")]


def test_two_functions_that_make_the_same_of_a_call_leave_no_question(tmp_path):  # navigation2
    one = "void declare(NodeT node, const std::string & name, const rclcpp::{} & given) {{ node->declare_parameter(name, given); }}\n"
    found = read(tmp_path, own__a_cpp=f"""namespace util {{
template<typename NodeT>
{one.format("ParameterValue")}template<typename NodeT>
{one.format("ParameterType")}}}
void N::init() {{ util::declare(this, "x", rclcpp::ParameterValue(0.5)); util::declare(this, "y", rclcpp::PARAMETER_DOUBLE); }}
""")
    assert names(found) == [("parameter", "x", "", 0.5), ("parameter", "y", "", None)] and found.unclear == []


def test_a_function_that_has_the_name_of_the_ros_call_is_none(tmp_path):
    found = read(tmp_path, own__a_cpp="""void W::create_publisher(const std::string & name, int depth) {
  pub_ = node_->create_publisher<std_msgs::msg::Bool>(name, depth);
}
""", own__b_cpp='void V::init() { p_ = this->create_publisher<std_msgs::msg::Int32>("y", 10); }\n')
    assert names(found) == [("topic", "y", "std_msgs/msg/Int32", None)] and len(found.unclear) == 1


@pytest.mark.parametrize("body", [
    "v = 7; declare_parameter(name, v);", "{ int v = 7; declare_parameter(name, v); }", "for (int v : all_) { declare_parameter(name, v); }",
    "clamp(v); declare_parameter(name, v);", "while (next()) { declare_parameter(name, v); v++; }",
])
def test_a_default_that_the_function_changes_first_is_not_that_of_the_call(tmp_path, body):
    found = read(tmp_path, own__a_cpp=f'void N::d(const std::string & name, int v) {{ {body} }}\nvoid N::init() {{ d("x", 1); }}\n')
    assert names(found) == [("parameter", "x", "", None)]


def test_what_happens_to_a_default_after_it_was_used_changes_nothing(tmp_path):
    found = read(tmp_path, own__a_cpp="""template<typename T>
void N::d(const std::string & name, T v, T & out) { declare_parameter(name, v); get_parameter(name, v); out = v; }
void N::init() { d("x", 1, x_); }
""")
    assert names(found) == [("parameter", "x", "", 1)] and found.unclear == []


def test_a_delivery_that_the_function_changes_is_not_that_of_the_call(tmp_path):
    found = read(tmp_path, own__a_cpp="""void N::d(const std::string & name, rclcpp::QoS qos) { qos.best_effort(); create_publisher<std_msgs::msg::Bool>(name, qos); }
void N::init() { d("x", rclcpp::QoS(10)); }
""")
    assert [(one.name, one.qos) for one in found.interfaces] == [("x", "")]


def test_a_name_that_a_setting_can_replace_is_not_that_of_the_call(tmp_path):
    found = read(tmp_path, own__a_cpp="""void N::d(std::string topic) {
  declare_parameter("topic", topic); get_parameter("topic", topic);
  create_publisher<std_msgs::msg::Bool>(topic, 1);
}
void N::init() { d("x"); }
""")
    assert [one.name for one in found.interfaces if one.channel == "topic"] == [""] and found.unclear


def test_the_code_of_the_own_input_counts(tmp_path):
    helper = '<package format="3"><name>util</name></package>', "void d(rclcpp::Node * n, const std::string & name, int v = {}) {{ n->declare_parameter(name, v); }}\n"
    listed = []
    for number, call in ((1, "one"), (2, "two")):
        folder = tmp_path / str(number)
        folder.mkdir()
        (folder / "package.xml").write_text(helper[0], encoding="utf-8")
        (folder / "a.hpp").write_text(helper[1].format(number), encoding="utf-8")
        (folder / "b.cpp").write_text(f'void N::init() {{ d(this, "{call}"); }}\n', encoding="utf-8")
        listed += [(f"input_{number}", folder, name, "document" if name == "package.xml" else "source")
                   for name in ("package.xml", "a.hpp", "b.cpp")]
    assert names(parse.read_files(listed)) == [("parameter", "one", "", 1), ("parameter", "two", "", 2)]


@pytest.mark.parametrize("helper, call, type_", [
    ("using Twist = geometry_msgs::msg::Twist;\nvoid N::d(const std::string & name) { create_publisher<Twist>(name, 1); }", 'd("x")', "geometry_msgs/msg/Twist"),
    ("template<typename T> class N { void d(const std::string & name) { create_publisher<T>(name, 1); } };", 'd("x")', ""),
    ("template<typename T> void N<T>::d(const std::string & name) { create_publisher<T>(name, 1); }", 'd("x")', ""),
    ("template<typename T> void N::d(const std::string & name) { create_publisher<typename T::Msg>(name, 1); }", 'd<Twist>("x")', ""),
    ("template<typename T> void N::d(const std::string & name) { create_publisher<T>(name, 1); }", 'd<Twist>("x")', "my_msgs/msg/Twist"),
])
def test_a_short_type_means_what_it_means_where_it_is_written(tmp_path, helper, call, type_):
    found = read(tmp_path, own__a_hpp=helper + "\n", own__b_cpp=f"""using Twist = my_msgs::msg::Twist;
using T = my_msgs::msg::Other;
void N::init() {{ {call}; }}
""")
    assert names(found) == [("topic", "x", type_, None)]


def test_a_constant_of_the_function_is_that_of_its_package(tmp_path):
    found = read(tmp_path, util__a_hpp="""static const std::string TOPIC = "of_util";
inline void d(rclcpp::Node * node, const std::string & name = TOPIC) { node->create_publisher<std_msgs::msg::Bool>(name, 1); }
""", own__b_cpp='static const std::string TOPIC = "of_own";\nvoid N::init() { d(this); d(this, TOPIC); }\n')
    assert [one.name for one in found.interfaces] == ["of_util", "of_own"]


def test_another_create_server_is_no_action(tmp_path):
    found = read(tmp_path, own__a_cpp='void N::web(const std::string & name) { srv_ = http::create_server(io_, name); }\nvoid N::init() { web("x"); }\n')
    assert found.interfaces == [] and found.unclear == []


@pytest.mark.parametrize("before, condition", [
    ('if (name != "x") return;', '!(name != "x")'), ("if (ok_) { g(); } else { return; }", "ok_"), ("if (has_parameter(name)) { return; }", ""),
    ("auto f = [&]() { return 1; };", ""), ('if (name.empty()) throw std::runtime_error("no name");', ""),
])
def test_a_function_that_may_end_before_it_makes_something_says_when(tmp_path, before, condition):
    found = read(tmp_path, own__a_cpp=f'void N::d(const std::string & name) {{ {before} declare_parameter(name, 1); }}\nvoid N::init() {{ d("x"); }}\n')
    assert short(found) == [("parameter", "declare", "x", "", 1, condition)]


def test_a_function_that_always_ends_before_it_makes_something_makes_nothing(tmp_path):
    found = read(tmp_path, own__a_cpp='void N::d(const std::string & name) { return; declare_parameter(name, 1); }\nvoid N::init() { d("x"); }\n')
    assert names(found) == []


@pytest.mark.parametrize("code, conditions", [
    ('if (!other_node->has_parameter("x")) { node->declare_parameter("x", 1); }', ['!other_node->has_parameter("x"']),
    ('if (!node->has_parameter("x")) { node->declare_parameter("x", 1); }', [""]),
    ('declare_parameter("x", 5); if (!has_parameter("x")) declare_parameter("x", 1);', ["", '!has_parameter("x"']),
])
def test_only_the_same_node_without_the_setting_makes_it_certain(tmp_path, code, conditions):
    assert [one.condition for one in read(tmp_path, own__a_cpp=f"void f() {{ {code} }}\n").interfaces] == conditions


@pytest.mark.parametrize("code, condition", [
    ("if not self.has_parameter('x'):\n            self.declare_parameter('x', 1)", ""),
    ("if self.has_parameter('x'):\n            pass\n        else:\n            self.declare_parameter('x', 1)", ""),
    ("if not self.has_parameter('x'):\n            pass\n        else:\n            self.declare_parameter('x', 1)", "self.has_parameter('x')"),
    ("if not other.has_parameter('x'):\n            self.declare_parameter('x', 1)", "not other.has_parameter('x'"),
    ("if a == 1:\n            pass\n        else:\n            self.declare_parameter('x', 1)", "not (a == 1)"),
    ("if a:\n            pass\n        elif b:\n            self.declare_parameter('x', 1)", "b"),
    ("if a:\n            pass\n        elif b:\n            pass\n        else:\n            self.declare_parameter('x', 1)", "not b"),
    ("v = 1 if a else self.declare_parameter('x', 1)", "not a"), ("v = self.declare_parameter('x', 1) if a else 1", "a"),
    ("if self.declare_parameter('x', 1).value:\n            pass", ""), ("v = a and self.declare_parameter('x', 1)", ""),
])
def test_it_is_the_same_in_python(tmp_path, code, condition):
    (tmp_path / "package.xml").write_text(PACKAGE.format("own"), encoding="utf-8")
    (tmp_path / "a.py").write_text(f"""from rclpy.node import Node
class N(Node):
    def __init__(self):
        super().__init__('n')
        {code}
""", encoding="utf-8")
    assert short(parse.read_folder(tmp_path)) == [("parameter", "declare", "x", "", 1, condition)]


@pytest.mark.parametrize("type_, value, default", [("int", "2.7", None), ("bool", "0", None), ("int", "true", None), ("size_t", "3", 3),
                                                   ("bool", "true", True), ("double", "2.5", 2.5), ("const int &", "4", 4)])
def test_a_value_that_the_function_would_make_another_one_of_is_not_told(tmp_path, type_, value, default):
    found = read(tmp_path, own__a_cpp=f'void N::d(const std::string & name, {type_} v) {{ declare_parameter(name, v); }}\nvoid N::init() {{ d("x", {value}); }}\n')
    assert names(found) == [("parameter", "x", "", default)]


@pytest.mark.parametrize("more", ['std::thread(&N::d, this, "b");', 'later_ = std::bind(&N::d, this, _1);', 'other_->d("b");'])
def test_a_function_that_is_also_used_in_another_way_stays_a_question(tmp_path, more):
    found = read(tmp_path, own__a_cpp=f"""void N::d(const std::string & name) {{ create_publisher<std_msgs::msg::Bool>(name, 1); }}
void N::init() {{ d("a"); {more} }}
""")
    assert [one.name for one in found.interfaces] == ["", "a"] and len(found.unclear) == 1


def test_a_constructor_is_no_such_function(tmp_path):
    found = read(tmp_path, own__a_cpp="""Pub::Pub(const std::string & name) { p_ = create_publisher<std_msgs::msg::Bool>(name, 1); }
void i() { all_.push_back(Pub("a")); one_ = std::make_shared<Pub>("b"); }
""")
    assert [one.name for one in found.interfaces] == [""] and len(found.unclear) == 1


def test_many_calls_are_read_in_time(tmp_path):
    calls = "".join(f'  d("x{number}", {number});\n' for number in range(3000))
    begins = time.perf_counter()
    found = read(tmp_path, own__a_cpp=HELPER + "void N::init() {\n" + calls + "}\n")
    assert len(names(found)) == 3000 and time.perf_counter() - begins < 20


NODE = "const std::string & name"
BOOL = "{ create_publisher<std_msgs::msg::Bool>(name, 1); }\n"
INT = "{ create_publisher<std_msgs::msg::Int32>(name, 1); }\n"
ON_BOOL, ON_INT = BOOL.replace("{ c", "{ n->c"), INT.replace("{ c", "{ n->c")
ON = "rclcpp::Node * n, const std::string & name"


def test_a_parameter_that_is_left_out_and_has_no_value_leaves_the_question(tmp_path):
    found = read(tmp_path, own__a_cpp='void N::d(const std::string & name = "n", int v) { declare_parameter(name, v); }\nvoid N::i() { d("x"); }\n')
    assert names(found) == [] and len(found.unclear) == 1


def test_a_condition_without_its_words_stops_nothing(tmp_path):
    found = read(tmp_path, own__a_cpp='NO_ROS#endif\nif (!) declare_parameter("x", 1);')
    assert [one.name for one in found.interfaces] == ["x"]


def test_a_name_that_only_ends_like_the_function_is_another_name(tmp_path):
    found = read(tmp_path, own__a_cpp='void N::d(const std::string & name) { declare_parameter(name, 1); }\nvoid N::éd(int v) { g(v); }\nvoid N::i() { éd(1); d("x"); }\n')
    assert names(found) == [("parameter", "x", "", 1)] and not found.unclear


@pytest.mark.parametrize("files", [
    dict(p1__a_hpp=f"class B1 {{ void d({NODE}) {BOOL} }};\nclass Driver : public B1 {{ }};\n",
         p2__a_hpp=f'class B2 {{ void d({NODE}) {INT} }};\nclass Driver : public B2 {{ void i() {{ d("x"); }} }};\n'),
    dict(own__a_cpp=f'void d({ON}) {ON_INT}class N {{ void d({ON}) {ON_BOOL} void i() {{ ::d(this, "x"); }} }};\n'),
    dict(own__a_cpp=f"static void d({ON}) {ON_BOOL}", own__b_cpp='#include "u.hpp"\nvoid f() { d(this, "x"); }\n', u__u_hpp=f"inline void d({ON}) {ON_INT}"),
    dict(own__a_cpp=f"namespace {{ void d({ON}) {ON_BOOL} }}", own__b_cpp='#include "u.hpp"\nvoid f() { d(this, "x"); }\n', u__u_hpp=f"inline void d({ON}) {ON_INT}"),
    dict(own__a_hpp=f"namespace a {{ namespace b {{ inline void d({ON}) {ON_INT} }} }}\n",
         own__b_cpp=f'#include "a.hpp"\nnamespace a {{ void d({ON}) {ON_BOOL} namespace b {{ void f() {{ d(this, "x"); }} }} }}\n'),
    dict(own__a_hpp=f"namespace a {{ namespace util {{ inline void d({ON}) {ON_BOOL} }} }}\n",
         p2__b_hpp=f"namespace b {{ namespace util {{ inline void d({ON}) {ON_INT} }} }}\n",
         own__c_cpp='#include "a.hpp"\n#include "b.hpp"\nnamespace b { void f() { util::d(this, "x"); } }\n'),
    dict(own__a_cpp=f"""class B1 {{ void d({NODE}) {BOOL} }}; class B2 {{ void d({NODE}) {INT} }};
// class A : public B1 {{
class A : public B2 {{ void i() {{ d("x"); }} }};
"""),
    dict(own__a_cpp=f"""class B1 {{ void d({NODE}) {BOOL} }}; class B2 {{ void d({NODE}) {INT} }};
#if 0
class A : public B1 {{ }};
#endif
class A : public B2 {{ void i() {{ d("x"); }} }};
"""),
    dict(own__a_cpp=f"""template<class T> class Base {{ void d({NODE}) {INT} }};
void d({NODE}) {BOOL}class A : public Base<std::vector<int>> {{ void i() {{ d("x"); }} }};
"""),
    dict(own__a_cpp=f"void d({NODE}) {BOOL}class Outer {{ static void d({NODE}) {INT} class In {{ void i() {{ d(\"x\"); }} }}; }};\n"),
    dict(own__a_hpp=f"namespace a {{ class N {{ void i(); void d({NODE}); }}; }}\n",
         own__b_cpp=f'#include "a.hpp"\nusing namespace a;\nvoid N::d({NODE}) {INT}void N::i() {{ d("x"); }}\n'),
    dict(own__a_cpp=f'class N {{ void d({NODE}) {INT} }};\nusing Base = N;\nclass A : public Base {{ void i() {{ d("x"); }} }};\n'),
    dict(own__a_hpp=f"class OWN_PUBLIC Base : public ext::Node {{\npublic:\n  Base();\n  void d({NODE}) {INT}}};\n",
         own__b_cpp='#include "a.hpp"\nclass A : public Base { void i(); };\nvoid A::i() { d("x"); }\n'),
], ids=["a class of one name in two packages", "the global one", "a static one in another file", "one without a name for its namespace",
        "the inner scope first", "the scope around the call", "a class in a comment", "a class in dead code", "a base with brackets in brackets",
        "one of the class around the class", "a class behind a using line", "a base with a short name",
        "a class with a macro in front of its name"])
def test_the_function_is_the_one_that_cpp_looks_up(tmp_path, files):
    found = read(tmp_path, **files)
    assert [(one.name, one.type) for one in found.interfaces if one.name] == [("x", "std_msgs/msg/Int32")]


@pytest.mark.parametrize("files", [
    dict(p1__a_hpp=f"class Driver {{ void d({NODE}) {BOOL} }};\n", p2__a_cpp='class Driver : public ext::Base { void i() { d("x"); } };\n'),
    dict(p1__a_hpp=f"class Driver {{ void d({NODE}) {BOOL} }};\n",
         p2__a_cpp='class Driver : public ext::Base { void d(const std::string & key); void i() { d("x"); } };\n'),
    dict(own__a_cpp=f"""namespace a {{ class N {{ void d({NODE}) {BOOL} }}; }}
namespace b {{ class N : public ext::Node {{ void i() {{ d("x"); }} }}; }}
"""),
    dict(own__a_cpp=f"""class Base {{ void i() {{ d("x"); }} virtual void d({NODE}) {BOOL} }};
class Der : public Base {{ void d({NODE}) override {INT} }};
"""),
    dict(own__a_cpp=f'class Base {{ void i() {{ d("x"); }} virtual void d({NODE}) = 0; }};\nclass Der : public Base {{ void d({NODE}) override {INT} }};\n'),
    dict(own__a_cpp=f'namespace nav {{ namespace util {{ void d({ON}) {ON_BOOL} }} }}\nnamespace other {{ void f() {{ util::d(this, "x"); }} }}\n'),
    dict(own__a_cpp='void d(const std::string & name, int v) { declare_parameter(name, v); }\nvoid d(const std::string & key, const char * text);\n'
                    'void f() { d("x", "hello"); }\n'),
    dict(own__a_hpp=f"namespace util {{ inline void d({ON}) {ON_BOOL} }}\n", own__c_cpp='#include "a.hpp"\nusing namespace util;\n',
         own__b_cpp='#include "a.hpp"\nusing namespace ext;\nvoid f() { d(this, "x"); }\n'),
    dict(own__a_hpp="template<> class N<int> { void i(); void d(const std::string & name, int v = 5) { declare_parameter(name, v); } };\n",
         own__b_cpp='#include "a.hpp"\ntemplate<class T> class N { void d(const std::string & name, int v = 1) { declare_parameter(name, v); } };\n'
                    'void N<int>::i() { d("x"); }\n'),
    dict(p1__a_hpp=f"inline void d({ON}) {ON_BOOL}", own__b_cpp='#include "a.hpp"\nstatic auto d = [](auto n, const std::string & name) { g(name); };\nvoid f() { d(this, "x"); }\n'),
    dict(own__a_cpp=f'void d({NODE}) {BOOL}void f() {{ auto [d, e] = make(); d("x"); }}\n'),
    dict(own__a_cpp=f'void d({NODE}) {BOOL}#define d(x) other(x)\nvoid f() {{ d("x"); }}\n'),
    dict(own__a_cpp=f"""void d({NODE}) {BOOL}class N {{ void i() {{ d("x"); }}
  std::function<void(std::string)> d;
}};
"""),
    dict(own__a_cpp=f'void d({NODE}) {BOOL}void f() {{ struct L {{ void d({NODE}) {INT} void i() {{ d("x"); }} }}; }}\n'),
], ids=["a class of one name in another package", "one that is only declared", "a class of one name in another namespace", "one that another class replaces",
        "one without a body", "a scope that only ends alike", "one of two is only declared", "a using line in another file", "a class for one type alone",
        "a variable of the file", "two variables at once", "a macro", "a variable of the class", "one of a class in a function"])
def test_a_call_that_may_mean_another_function_leaves_the_question(tmp_path, files):
    found = read(tmp_path, **files)
    assert names(found) == [] and found.unclear


def test_a_class_of_one_name_in_another_input_is_another_class(tmp_path):
    listed = []
    for number, code in ((1, f"class Driver {{ void d({NODE}) {BOOL} }};\n"), (2, 'class Driver : public ext::Base { void i() { d("x"); } };\n')):
        folder = tmp_path / str(number)
        folder.mkdir()
        (folder / "package.xml").write_text(PACKAGE.format("own"), encoding="utf-8")
        (folder / "a.hpp").write_text(code, encoding="utf-8")
        listed += [(f"input_{number}", folder, "package.xml", "document"), (f"input_{number}", folder, "a.hpp", "source")]
    found = parse.read_files(listed)
    assert names(found) == [] and found.unclear


@pytest.mark.parametrize("body, default", [
    ('auto & full = name; full = "a/" + full; declare_parameter(name, v);', None), ("int & w = v; w = 9; declare_parameter(name, v);", ("x", None)),
    ("const auto & w = v; g(w); declare_parameter(name, v);", ("x", 1)),
])
def test_a_second_name_for_a_parameter_may_change_it(tmp_path, body, default):
    found = read(tmp_path, own__a_cpp=f'void N::d(std::string name, int v) {{ {body} }}\nvoid N::i() {{ d("x", 1); }}\n')
    assert [(one.name, one.default) for one in found.interfaces if one.name] == ([default] if default else []) and bool(found.unclear) != bool(default)


@pytest.mark.parametrize("more", [
    'template<class T> class A : public T { void i() { this->d("b"); } };', '#define DECL(x) d(x)\nvoid N::j() { DECL("b"); }',
    'void f() { d(util::C{}, "b"); }', 'void N::j() { this->template d<int>("b"); }', 'void f() { ext::N::d("b"); }',
    'class A : public N  // the base\n{\n  void i() { d("b"); }\n};', 'class M : public ext::M { void i() { d("b"); } };',
], ids=["a base that is not known", "a macro", "found by its argument", "template", "an outside scope", "a comment behind the base", "an outside base"])
def test_no_call_vanishes_beside_one_that_is_understood(tmp_path, more):
    found = read(tmp_path, own__a_cpp=f"""class N {{ void i() {{ d("a"); }}
  template<typename T = int> void d({NODE}, int depth = 1) {{ create_publisher<std_msgs::msg::Bool>(name, depth); }}
}};
{more}
""")
    told = [one.name for one in found.interfaces if one.name]
    assert "a" in told and ("b" in told) != (len(found.unclear) == 1)


@pytest.mark.parametrize("helper, calls, told", [
    ("bool use", 'd("x", true); d("y", false); d("z", !use_x);', [("x", ""), ("z", "use")]),
    ("bool use", 'd("x", use_x); d("y", !use_x);', [("x", 'use in d("x", use_x)'), ("y", 'use in d("y", !use_x)')]),
    ("bool use = true", 'd("x"); d("y", false);', [("x", "")]),
    ("int depth", 'd("x", 1); d("y", 2);', [("x", 'use in d("x", 1)'), ("y", 'use in d("y", 2)')]),
])
def test_a_condition_of_the_function_alone_belongs_to_each_call(tmp_path, helper, calls, told):  # xarm_ros2
    own = "" if "use" in helper else "bool use; get(name, use); "
    found = read(tmp_path, own__a_cpp=f"void N::d({NODE}, {helper}) {{ {own}if (use) {BOOL} }}\nvoid N::i() {{ {calls} }}\n")
    assert [(one.name, one.condition) for one in found.interfaces] == told and found.unclear == []


def test_what_stands_around_a_condition_that_the_call_settles_counts(tmp_path):
    found = read(tmp_path, own__a_cpp=f"void N::d({NODE}, bool use) {{ if (on_) {{ if (use) {BOOL} }} }}\nvoid N::i() {{ d(\"x\", true); }}\n")
    assert [(one.name, one.condition) for one in found.interfaces] == [("x", "on_")]


@pytest.mark.parametrize("before, condition", [
    ("if (a_) return; if (b_) return;", "!a_ && !b_"), ("if (a_) { if (b_) return; }", "!(a_ && b_)"),
    ("try { g(); } catch (...) { return; } if (!use_) return;", "use_"), ("if (a_) { g(); } else if (b_) { return; }", "!(!a_ && b_)"),
    ("switch (mode_) { case 1: return; default: break; }", "no return in switch (mode_)"),
    ("\n#ifdef NO_ROS\nreturn;\n#endif\n", "no return in #ifdef NO_ROS"), ("while (a_) { if (b_) return; }", "no return in while (a_)"),
    ("bool set = has_parameter(name); if (set) return;", ""), ("if (a_ || b_) return;", "!(a_ || b_)"),
    ("exit(1);", None), ("if (a_) exit(1);", ""), ("RETURN_IF(a_);", ""),
])
def test_each_return_before_it_counts(tmp_path, before, condition):
    found = read(tmp_path, own__a_cpp=f'void N::d(const std::string & name) {{ {before} declare_parameter(name, 1); }}\nvoid N::i() {{ d("x"); }}\n')
    assert [one.condition for one in found.interfaces if one.name] == ([] if condition is None else [condition])


@pytest.mark.parametrize("body, condition", [
    ("bool set = has_parameter(name); if (!set) declare_parameter(name, 1);", ""),
    ("bool set = has_parameter(name); if (set) declare_parameter(name, 1);", "set"),
    ("bool set = has_parameter(name); set = g(); if (!set) declare_parameter(name, 1);", "!set"),
    ("bool set = has_parameter(other_); if (!set) declare_parameter(name, 1);", "!set"),
])
def test_what_has_parameter_said_may_stand_in_a_variable(tmp_path, body, condition):  # ublox_dgnss
    found = read(tmp_path, own__a_cpp=f'void N::d(const std::string & name) {{ {body} }}\nvoid N::i() {{ d("x"); }}\n')
    assert short(found) == [("parameter", "declare", "x", "", 1, condition)]


def test_a_setting_that_an_earlier_call_declared_does_not_get_a_second_default(tmp_path):
    found = read(tmp_path, own__a_cpp="""void N::d(const std::string & name, int v) { if (!has_parameter(name)) declare_parameter(name, v); }
void N::i() { d("x", 1); d("x", 2); d("y", 3); }
""")
    assert [(one.name, one.default, one.condition) for one in found.interfaces] == [
        ("x", 1, ""), ("x", 2, '!has_parameter("x")'), ("y", 3, "")]


@pytest.mark.parametrize("type_, value, default", [("size_t", "-1", None), ("uint8_t", "300", None), ("std::uint8_t", "255", 255), ("int64_t", "-5", -5),
                                                   ("unsigned int", "-1", None), ("T", "2.7", None), ("T", "2", 2)])
def test_a_value_that_does_not_fit_the_parameter_is_not_told(tmp_path, type_, value, default):
    found = read(tmp_path, own__a_cpp=f"""template<typename T> void N::d(const std::string & name, {type_} v) {{ declare_parameter(name, v); }}
void N::i() {{ d<int>("x", {value}); }}
""")
    assert names(found) == [("parameter", "x", "", default)]


@pytest.mark.parametrize("kinds, body, call", [
    ("typename T", "using M = typename T::Msg; create_publisher<M>(name, 1);", 'd<Twist>("x")'),
    ("typename... M", "(create_publisher<M>(name, 1), ...);", 'd<std_msgs::msg::Bool, std_msgs::msg::Int32>("x")'),
])
def test_a_type_that_the_code_does_not_say_is_not_told(tmp_path, kinds, body, call):
    found = read(tmp_path, own__a_cpp=f"template<{kinds}> void N::d({NODE}) {{ {body} }}\nvoid N::i() {{ {call}; }}\n")
    assert names(found) == [("topic", "x", "", None)]


@pytest.mark.parametrize("helper", [f"Pub make({NODE}) {{ Pub p; p = create_publisher<std_msgs::msg::Bool>(name, 1); return p; }}",
                                    f"Pub make({NODE}) {{ auto p = create_publisher<std_msgs::msg::Bool>(name, 1); return p; }}"])
def test_a_variable_of_the_function_is_not_the_one_that_holds_the_publisher(tmp_path, helper):
    found = read(tmp_path, own__a_cpp=f'{helper}\nvoid f() {{ a_ = make("front"); b_ = make("rear"); }}\n')
    assert [(one.name, one.holder) for one in found.interfaces] == [("front", "a_"), ("rear", "b_")]


@pytest.mark.parametrize("code, condition", [
    ("if (a_) {{ g(); }} else {{ {} }}", "!a_"), ("if (!a_) {{ g(); }} else {{ {} }}", "a_"), ("if (a_ == B) g(); else {}", "!(a_ == B)"),
    ("if (a_) {{ g(); }} else if (b_) {{ {} }}", "b_"), ("if (a_) {{ g(); }} else if (b_) {{ g(); }} else {{ {} }}", "!b_"),
    ("if ({}) {{ g(); }}", ""), ("if (c_) {{ if ({}) g(); }}", "c_"), ("if (a_ && {}) {{ g(); }}", "a_"), ("if (a_ || {}) {{ g(); }}", "!a_"),
    ("if ({} && a_) {{ g(); }}", ""), ("v_ = a_ ? 1 : {};", "!a_"), ("while (a_) {{ {} }}", "a_"), ("for (;;) {{ {} }}", "for_statement"),
    ("\n#ifdef SIM\ng();\n#else\n{}\n#endif\n", "#else of #ifdef SIM"), ("\n#ifdef SIM\n{}\n#endif\n", "#ifdef SIM"),
])
@pytest.mark.parametrize("call", ['declare_parameter("x", 1)', 'd("x")'])
def test_a_condition_reads_as_it_must_be_for_the_call_to_run(tmp_path, code, condition, call):  # zed-ros2-wrapper, tron1
    code = code.format(call if code.endswith(("g(); }}", "g(); }} }}", "{};", ") g(); }}")) else call + ";")
    found = read(tmp_path, own__a_cpp=f"int N::d({NODE}) {{ return declare_parameter(name, 1); }}\nvoid N::i() {{ {code} }}\n")
    assert [one.condition for one in found.interfaces if one.name] == [condition]


HEAD = "void N::d(const std::string & name, int v) { declare_parameter(name, v); }\n"


@pytest.mark.parametrize("code, asked", [
    (HEAD + "void N::i() { " + "if (a) { " * 400 + 'd("x", 1); ' * 20 + "}" * 400 + " }\n", True),
    (HEAD.replace("void", "std::string").replace("v); }", "v); return name; }") + "void N::i() { " + "d(" * 500 + '"x"' + ", 1)" * 500 + "; }\n", True),
    ("".join(HEAD.replace("int v", f"T{one} v") for one in range(800)) + "void N::i() {\n" + 'd("x", 1);\n' * 800 + "}\n", True),
    ("void N::d(const std::string & name, int v) {\n" + "declare_parameter(name, v);\n" * 800 + '}\nvoid N::i() { d("x", 1); }\n', False),
    (HEAD + 'void N::i() { d("x", 1); }\n// ' + "class " * 8000 + "\n", False),
], ids=["deep ifs", "calls in calls", "many of one name", "many in one function", "a word in a comment"])
def test_a_small_file_takes_no_time(tmp_path, code, asked):
    begins = time.perf_counter()
    found = read(tmp_path, own__a_cpp=code)
    assert found.interfaces and bool(found.unclear) == asked and time.perf_counter() - begins < 2.5


@pytest.mark.parametrize("given, names", [("true", ["a"]), ("false", [])])
@pytest.mark.parametrize("body", ["if (!on) return; {}", "if (!on) {{ return; }} {}", "if (!on) {{ log(); }} else {{ {} }}", "if (-size > 2) log(); if (on) {{ {} }}"])
def test_to_ask_a_value_does_not_change_it(tmp_path, body, given, names):
    make = body.format("s_ = create_subscription<std_msgs::msg::Bool>(topic, 1, cb);")
    found = read(tmp_path, own__a_cpp=f"""class A : public rclcpp::Node {{
  void listen(const std::string & topic, bool on, int size) {{ {make} }}
  A() {{ listen("a", {given}, 3); }}
}};""")
    assert [one[2::3] for one in short(found)] == [(name, "") for name in names] and found.unclear == []
