"""Small helpers over a tree-sitter tree."""

import re
from functools import lru_cache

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
    """The condition around it that decides whether it runs or is built at all, or ""."""
    inside = True  # still in the same function or class: there an `if` around it counts
    root = node
    while root.parent:
        root = root.parent
    block, opened = _built(root).get(line(node), ("", 0))  # Python has no such block
    while node := node.parent:
        if node.type in ("function_definition", "class_definition", "class_specifier"):
            inside = False
        elif inside and node.type in ("if_statement", "conditional_expression", "switch_statement", "while_statement",
                                      "for_statement"):
            decides = node.child_by_field_name("condition") or node.child_by_field_name("right")
            if block and opened > line(node):  # the #if stands inside it, so it is the nearer of the two
                return block
            return text(decides).strip("() ")[:80] if decides else node.type
    return block


DIRECTIVE = re.compile(r"\s*#\s*(if|ifdef|ifndef|else|elif|endif)\b(.*)")


@lru_cache(maxsize=8)
def _built(root: Node) -> dict[int, tuple[str, int]]:
    """Each line that stands in an #if or #ifdef block, with that block and the line that opens it. An include guard and `#if 0` or `#if 1` are none.

    Read line by line, as the preprocessor does: the tree goes wrong where a block cuts a list or a call in two."""
    rows = text(root).split("\n")
    offset = line(root)
    commented = set()
    for one in walk(root):
        if one.type == "comment":
            row, column = one.start_point[0] + 1 - offset, one.start_point[1]
            alone = 0 <= row < len(rows) and not rows[row][:column].strip()  # Python: `# if x` is a comment
            commented.update(range(line(one) + (not alone), last_line(one) + 1))
    open_blocks: list[tuple[str, int]] = []
    result = {}
    for place, row in enumerate(rows):
        number = offset + place
        found = None if number in commented else DIRECTIVE.match(row)
        if found and found[1] in ("if", "ifdef", "ifndef"):
            open_blocks.append((_label(found[1], found[2], rows[place + 1:place + 4])[:80], number))
        elif found and found[1] == "endif" and open_blocks:
            open_blocks.pop()
        if inner := next((one for one in reversed(open_blocks) if one[0]), None):
            result[number] = inner
    return result


def _label(word: str, rest: str, after: list[str]) -> str:
    said = rest.split("//")[0].split("/*")[0].strip()
    if word == "ifndef" and any(re.match(rf"\s*#\s*define\s+{re.escape(said)}\b", one) for one in after):
        return ""
    return "" if word == "if" and said in ("0", "1") else f"#{word} {said}"


def dead(node: Node) -> bool:
    """Inside `#if 0`, or in the `#else` of `#if 1`: the compiler never sees it."""
    child = node
    while node := child.parent:
        if node.type == "preproc_if":
            decides = text(node.child_by_field_name("condition")).strip()
            other = child == node.child_by_field_name("alternative")
            if decides == "0" and not other or decides == "1" and other:
                return True
        child = node
    return False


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
