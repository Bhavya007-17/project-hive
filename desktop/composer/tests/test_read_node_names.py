"""A parameter of the code carries the name that the code gives its node, only where that name is plain text and sure."""

import os
import time

import pytest

from hive_composer.read import parse

from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
PY = "from rclpy.node import Node\nimport rclpy\n\n\n"
CPP = "#include <rclcpp/rclcpp.hpp>\n"


@pytest.mark.parametrize(("name", "text", "node"), [
    ("a.py", PY + "class Own(Node):\n    def __init__(self):\n        super().__init__('own')\n        self.declare_parameter('speed', 2.0)\n", "own"),
    ("b.py", PY + "class Own(Node):\n    def __init__(self):\n        super(Own, self).__init__(node_name='own')\n        self.declare_parameter('speed', 2.0)\n", "own"),
    ("c.py", PY + "def main():\n    node = rclpy.create_node('own')\n    node.declare_parameter('speed', 2.0)\n", "own"),
    ("d.py", PY + "class Own(Node):\n    def __init__(self, name):\n        super().__init__(name)\n        self.declare_parameter('speed', 2.0)\n", None),
    ("e.py", PY + "def declare(node):\n    node.declare_parameter('speed', 2.0)\n", None),
    ("k.py", PY + "class Own(Base):\n    def __init__(self):\n        super().__init__('own')\n        self.declare_parameter('speed', 2.0)\n", None),
    ("l.py", PY + "class Own(Node):\n    def __init__(self):\n        super().__init__('own')\n        self.declare_parameters('', [('speed', 2.0)])\n", "own"),
    ("m.py", PY + "def declare(node):\n    node.declare_parameter('speed', 2.0)\n\n\ndef main():\n    first = rclpy.create_node('first')\n    declare(first)\n    node = rclpy.create_node('second')\n", None),
    ("n.py", PY + "node = rclpy.create_node('own')\nnode.declare_parameter('speed', 2.0)\n\n\ndef other():\n    node = rclpy.create_node('other')\n", "own"),
    ("o.py", PY + "class Own(Node):\n    def __init__(self):\n        super().__init__('own', namespace='left')\n        self.declare_parameter('speed', 2.0)\n", None),
    ("p.cpp", CPP + 'Own::Own() : Node("own", "left")\n{\n  declare_parameter("speed", 2.0);\n}\n', None),
    ("q.cpp", CPP + 'int main()\n{\n  auto node = rclcpp::Node::make_shared("own", "left");\n  node->declare_parameter("speed", 2.0);\n}\n', None),
    ("r.cpp", CPP + 'Own::Own(const rclcpp::NodeOptions & options) : Node("own", options)\n{\n  declare_parameter("speed", 2.0);\n}\n', "own"),
    ("f.cpp", CPP + 'class Own : public rclcpp::Node {\n  Own() : Node("own") { declare_parameter("speed", 2.0); }\n};\n', "own"),
    ("g.cpp", CPP + 'Own::Own() : rclcpp::Node("own")\n{\n}\nvoid Own::setup()\n{\n  this->declare_parameter("speed", 2.0);\n}\n', "own"),
    ("h.cpp", CPP + 'int main()\n{\n  auto node = std::make_shared<rclcpp::Node>("own");\n  node->declare_parameter("speed", 2.0);\n}\n', "own"),
    ("i.cpp", CPP + 'Own::Own(const std::string & name) : Node(name)\n{\n  declare_parameter("speed", 2.0);\n}\n', None),
    ("j.cpp", CPP + 'Own::Own() : Node("own")\n{\n}\nvoid helper(rclcpp::Node * other)\n{\n  other->declare_parameter("speed", 2.0);\n}\n', None),
    ("s.cpp", CPP + 'void ::setup()\n{\n  declare_parameter("speed", 2.0);\n}\n', None),
])
def test_the_name_of_the_node_in_the_code(tmp_path, name, text, node):
    folder = "own/src" if name.endswith(".cpp") else "own/own"
    facts = facts_of({f"{folder}/{name}": text}, tmp_path)
    assert [one.get("node") for one in facts["facts"] if one["kind"] == "parameter"] == [node]


@pytest.mark.parametrize("suffix", ["py", "cpp"])
def test_many_parameters_of_one_class_do_not_walk_the_class_each_time(tmp_path, suffix):
    """Each call walked the whole class again: 800 parameters took 6 seconds, 1600 four times that."""
    took = []
    for many in (800, 1600):
        if suffix == "py":
            text = PY + "class Own(Node):\n    def __init__(self):\n        super().__init__('own')\n" + "".join(
                f"        self.declare_parameter('p{n}', {n}.5)\n" for n in range(many))
        else:
            text = CPP + 'Own::Own() : Node("own")\n{\n' + "".join(f'  declare_parameter("p{n}", {n}.5);\n' for n in range(many)) + "}\n"
        folder = tmp_path / str(many)
        (folder / "own").mkdir(parents=True)
        (folder / "own" / f"own.{suffix}").write_text(text, encoding="utf-8")
        began = time.process_time()
        parse.read_folder(folder)
        took.append(time.process_time() - began)
    assert took[1] < 3 * took[0] + 0.5, took
