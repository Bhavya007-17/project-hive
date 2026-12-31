"""Small helpers over a tree-sitter tree."""

import re

from tree_sitter import Language, Node, Parser

import tree_sitter_cpp
import tree_sitter_python

CPP = Parser(Language(tree_sitter_cpp.language()))
PYTHON = Parser(Language(tree_sitter_python.language()))


def walk(node: Node):
    stack = [node]
    while stack:
        here = stack.pop()
        yield here
        stack.extend(reversed(here.children))


def text(node: Node) -> str:
    return node.text.decode("utf-8", errors="replace")


def line(node: Node) -> int:
    return node.start_point[0] + 1


def last_line(node: Node) -> int:
    return node.end_point[0] + 1


def condition(node: Node) -> str:
    """The condition around it that decides whether it runs at all, or ""."""
    while node := node.parent:
        if node.type in ("function_definition", "class_definition", "class_specifier"):
            return ""
        if node.type in ("if_statement", "conditional_expression", "switch_statement", "while_statement", "for_statement"):
            decides = node.child_by_field_name("condition") or node.child_by_field_name("right")
            return text(decides).strip("() ")[:80] if decides else node.type
    return ""


def function(node: Node) -> Node:
    """The function around a node, or the whole file."""
    while node.parent and node.type != "function_definition":
        node = node.parent
    return node


def last_name(node: Node) -> str:
    """image_pub of self.image_pub or this->image_pub."""
    return text(node).replace("->", ".").rpartition(".")[2]


def holder(call: Node) -> str:
    """The variable that the result of a call is assigned to."""
    node = call.parent
    while node and node.type not in ("block", "compound_statement", "module"):
        if node.type in ("assignment", "assignment_expression"):
            return last_name(node.child_by_field_name("left"))
        if node.type == "field_initializer":  # pub_{create_publisher(...)} before a constructor's body
            return text(node.named_children[0])
        node = node.parent
    return ""


def delivery(words: str) -> str:
    """The delivery setting that the text of a QoS argument says, or "". A plain depth keeps ROS 2's default profile,
    which is reliable."""
    words = "".join(words.split()).removeprefix("qos_profile=").replace("rclcpp::", "").replace("qos.", "")
    if re.fullmatch(r"(SensorDataQoS\(\)|qos_profile_sensor_data|QoSPresetProfiles\.SENSOR_DATA\.value)", words):
        return "best_effort"
    if match := re.fullmatch(r"(?:QoS\()?\d+\)?((?:\.\w+\(\))*)", words):
        chain = match[1]
        return "best_effort" if ".best_effort()" in chain else "reliable"
    return ""


def statement(node: Node) -> Node:
    """The whole statement around a call, so that a quote shows `x = create_subscription(...)`. A member in the list
    before a constructor's body, or in a class, is a statement of its own."""
    while node.parent and node.parent.type not in ("block", "compound_statement", "module", "translation_unit",
                                                   "if_statement", "else_clause", "field_initializer_list",
                                                   "field_declaration_list", "declaration_list"):
        node = node.parent
    return node
