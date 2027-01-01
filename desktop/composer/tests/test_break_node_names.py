"""Ways to name a node in code where the plain word in the constructor is not its name, or is not the word of this node. A wrong
name gives the node the values of another one. None is right wherever it is not sure. Every name is made up."""

import os

import pytest

from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
PY = "from rclpy.node import Node\nimport rclpy\n\n\n"
CPP = "#include <rclcpp/rclcpp.hpp>\n"
D = "        self.declare_parameter('speed', 2.0)\n"
CASES = {
    "struct.cpp": (CPP + 'struct Own : rclcpp::Node {\n  Own() : Node("own") { declare_parameter("speed", 2.0); }\n};\n', {"own", None}),
    "two_spaces.cpp": (CPP + 'namespace a { Own::Own() : Node("first") { declare_parameter("speed", 2.0); } }\nnamespace b { Own::Own() : Node("second") { } }\n', {None}),
    "two_makers.cpp": (CPP + 'Own::Own() : Node("own")\n{\n  declare_parameter("speed", 2.0);\n}\nOwn::Own(const std::string & name) : Node(name)\n{\n}\n', {None}),
    "joined.cpp": (CPP + 'Own::Own() : Node("own" "_left")\n{\n  declare_parameter("speed", 2.0);\n}\n', {None}),
    "escape.cpp": (CPP + 'Own::Own() : Node("ow\\x6e")\n{\n  declare_parameter("speed", 2.0);\n}\n', {None}),
    "macro.cpp": (CPP + 'Own::Own() : Node(OWN_NAME)\n{\n  declare_parameter("speed", 2.0);\n}\n', {None}),
    "brace.cpp": (CPP + 'Own::Own() : Node{"own"}\n{\n  declare_parameter("speed", 2.0);\n}\n', {"own", None}),
    "rename_options.cpp": (CPP + 'Own::Own() : Node("own", rclcpp::NodeOptions().arguments({"--ros-args", "-r", "__node:=other"}))\n{\n  declare_parameter("speed", 2.0);\n}\n', {None}),
    "inner.py": (PY + "class Own(Node):\n    def __init__(self, name):\n        Node.__init__(self, name)\n" + D + "\n    class Inner(Node):\n        def __init__(self):\n            super().__init__('inner')\n", {None}),
    "cli.py": (PY + "class Own(Node):\n    def __init__(self):\n        super().__init__('own', cli_args=['--ros-args', '-r', '__node:=other'])\n" + D, {None}),
    "either.py": (PY + "class Own(Node):\n    def __init__(self, left):\n        super().__init__('a' if left else 'b')\n" + D, {None}),
    "fstring.py": (PY + "class Own(Node):\n    def __init__(self, n):\n        super().__init__(f'own{n}')\n" + D, {None}),
    "joined.py": (PY + "class Own(Node):\n    def __init__(self):\n        super().__init__('own' '_left')\n" + D, {None}),
    "triple.py": (PY + "class Own(Node):\n    def __init__(self):\n        super().__init__('''own''')\n" + D, {"own", None}),
    "raw.py": (PY + "class Own(Node):\n    def __init__(self):\n        super().__init__(r'own')\n" + D, {"own", None}),
    "rcl_args.py": (PY + "def main():\n    rclpy.init(args=['--ros-args', '-r', '__node:=other'])\n    node = rclpy.create_node('own')\n    node.declare_parameter('speed', 2.0)\n", {None}),
    "over.py": (PY + "def main():\n    node = rclpy.create_node('own')\n    for node in others():\n        node.declare_parameter('speed', 2.0)\n", {None}),
    "with.py": (PY + "def main():\n    node = rclpy.create_node('own')\n    with make() as node:\n        node.declare_parameter('speed', 2.0)\n", {None}),
    "pair.py": (PY + "def main():\n    node = rclpy.create_node('own')\n    node, other = make()\n    node.declare_parameter('speed', 2.0)\n", {None}),
}


@pytest.mark.parametrize("name", CASES)
def test_only_a_sure_name_counts(tmp_path, name):
    text, right = CASES[name]
    folder = "own/src" if name.endswith(".cpp") else "own/own"
    facts = facts_of({f"{folder}/{name}": text}, tmp_path)
    got = [one.get("node") for one in facts["facts"] if one["kind"] == "parameter"]
    assert got and set(got) <= right, got
