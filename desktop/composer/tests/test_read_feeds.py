"""Which settings may stand behind a value in the code."""

import pytest

from hive_composer.read import feeds


def behind(tmp_path, code, quoted, asked="out_", name="node.cpp"):
    (tmp_path / name).write_text(code, "utf-8")
    line = next(number for number, one in enumerate(code.split("\n"), 1) if quoted in one)
    pieces = feeds.pieces(tmp_path / name)
    return feeds.settings_behind(pieces, [one for one in pieces if line in one.lines], f"{asked} {quoted}")


IN_A_FUNCTION = "void Node::start() {\n%s\n}\n"


@pytest.mark.parametrize("code, quoted", [
    ('get_parameter("a_topic", out_);\nlog();\nout_ = "odom";', '"odom"'),
    ('name = get("a_topic");\nlong_name = prefix + name;\nout_ = long_name;', "out_ ="),
    ('if (sim_) {\n  log();\n  out_ = "odom";\n}\nsim_ = get("a_topic");', '"odom"'),
    ('const char * kName = "a_topic";\nget_parameter(kName, out_);\nout_ = "odom";', '"odom"'),
    ('config_.out = "odom";\nload(config_, get("a_topic"));', '"odom"'),
    ('params_->get(kTopic, out_);\nout_ = "odom";\nkTopic = "a_topic";', '= "odom"'),
    ('try { out_ = get("a_topic"); } catch (...) {\n  out_ = "odom";\n}', '"odom"'),
    ('switch (get("a_topic")) {\n  case 1: log(); break;\n  default: out_ = "odom";\n}', '"odom"')])
def test_a_setting_is_found_through_every_variable_on_the_way(tmp_path, code, quoted):
    assert feeds.counts("a_topic", behind(tmp_path, IN_A_FUNCTION % code, quoted))


@pytest.mark.parametrize("code, quoted", [
    ('try:\n    self.out = self.get_parameter("a_topic").value\nexcept Exception:\n    self.out = "odom"', '"odom"'),
    ('self.out = self.get_parameter("a_topic").value or \\\n    "odom"', "    \"odom\""),
    ('if not self.has_parameter("a_topic"):\n    self.out = "odom"', '"odom"'),
    ('self.out = "odom"\nself.out = self.read(name="a_topic")', '= "odom"'),
    ('with open(self.get("a_topic")) as file:\n    self.out = file.name', "file.name")])
def test_the_same_holds_in_python(tmp_path, code, quoted):
    body = "".join(f"        {one}\n" for one in code.split("\n"))
    assert feeds.counts("a_topic", behind(tmp_path, f"class Node:\n    def start(self):\n{body}", quoted, "self.out", "node.py"))


@pytest.mark.parametrize("code, quoted", [
    ('speed_ = get("a_topic");\nout_ = "odom";', '"odom"'),
    ('config_.speed = get("a_topic");\nconfig_.out = "odom";', '"odom"'),
    ('this->speed_ = this->get("a_topic");\nthis->out_ = "odom";', '"odom"'),
    ('RCLCPP_INFO(log(), "a_topic of %s", out_.c_str());\nout_ = "odom";', '= "odom"'),
    ('try {\n  speed_ = get("a_topic");\n  out_ = "odom";\n} catch (...) {\n  return;\n}', '"odom"'),
    ('set_all({{"a_topic", 1},\n {"b", "odom"}});', '"odom"')])
def test_a_setting_of_something_else_stays_out(tmp_path, code, quoted):
    assert not feeds.counts("a_topic", behind(tmp_path, IN_A_FUNCTION % code, quoted, "nothing_else"))


@pytest.mark.parametrize("function, call", [
    ("std::string Node::withPrefix(const std::string & name) {\n  return prefix_ + name;\n}", 'withPrefix("odom")'),
    ('std::string topicName() {\n  if (prefix_ == "ekf") return "filtered";\n  return "odom";\n}', "this->topicName()"),
    ("auto join = [this](std::string name) { return prefix_ + name; };", 'join("odom")')])
def test_a_function_that_gives_the_value_is_followed(tmp_path, function, call):
    lines = f'prefix_ = get("a_topic");\nout_ = {call};\nname = get("another");'
    code = f"{function}\n{IN_A_FUNCTION % lines}" if "auto" not in function else IN_A_FUNCTION % f"{function}\n{lines}"
    found = behind(tmp_path, code, "out_ =")
    assert feeds.counts("a_topic", found) and not feeds.counts("another", found)


def test_a_function_that_stands_in_the_question_is_followed(tmp_path):
    code = 'std::string topicName() {\n  return mode_ ? "filtered" : "odom";\n}\n' + IN_A_FUNCTION % 'mode_ = get("a_topic");'
    (tmp_path / "node.cpp").write_text(code, "utf-8")
    assert feeds.counts("a_topic", feeds.settings_behind(feeds.pieces(tmp_path / "node.cpp"), [], "topicName()"))


def test_a_function_is_followed_in_python_too(tmp_path):
    code = ('class Node:\n    def full(self, name):\n        return f"{self.prefix}/{name}"\n\n    def start(self):\n'
            '        self.prefix = self.get_parameter("a_topic").value\n        self.out = self.full("odom")\n')
    assert feeds.counts("a_topic", behind(tmp_path, code, "self.out =", "self.out", "node.py"))


def test_the_node_that_declares_a_setting_is_no_variable_on_the_way(tmp_path):
    """As Nav2 writes it. Where the first argument is the name of the setting, it stays one."""
    declared = 'declare_parameter_if_not_declared(node, "%s", rclcpp::ParameterValue(%s));\nnode->get_parameter("%s", %s);'
    both = IN_A_FUNCTION % "\n".join([declared % ("a_topic", "1.0", "a_topic", "speed_"), declared % ("b_topic", '"odom"', "b_topic", "out_")])
    found = behind(tmp_path, both, '"odom"', "nothing_else")
    assert feeds.counts("b_topic", found) and not feeds.counts("a_topic", found)
    named = 'const char * kName = "a_topic";\nget_parameter_or(kName, out_, std::string("odom"));'
    assert feeds.counts("a_topic", behind(tmp_path, IN_A_FUNCTION % named, '"odom"'))


def test_a_struct_that_is_only_declared_sets_nothing(tmp_path):
    code = 'struct Config {\n  double speed;\n  std::string out;\n};\nclass Node {\n  Config config_;\n};\n' + IN_A_FUNCTION % (
        'config_.speed = get("a_topic");\nconfig_.out = "odom";')
    assert not feeds.counts("a_topic", behind(tmp_path, code, '"odom"', "config_.out"))


@pytest.mark.parametrize("name, code, quoted", [
    ("node.cpp", 'void start() {\n  get_parameter(name_ + "." + "odom_topic", out_);\n  out_ = "odom";\n}', '= "odom"'),
    ("node.py", 'def start(self):\n    out_ = self.get_parameter(f"{self.name}.odom_topic").value\n', "out_ =")])
def test_a_name_that_the_code_puts_together_counts_with_every_beginning(tmp_path, name, code, quoted):
    found = behind(tmp_path, code, quoted, name=name)
    assert feeds.counts("front.odom_topic", found) and not feeds.counts("front.scan_topic", found)


def test_only_a_whole_name_counts_or_the_end_that_the_code_puts_behind_a_name(tmp_path):
    found = behind(tmp_path, IN_A_FUNCTION % 'out_ = get(plugin + ".topic", "odom", type);', "out_ =")
    assert feeds.counts("sensor.topic", found)
    assert not feeds.counts("sensor.type", found) and not feeds.counts("other_topic", found)
