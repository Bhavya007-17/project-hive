"""Small helpers over a tree-sitter tree."""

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


def statement(node: Node) -> Node:
    """The whole statement around a call, so that a quote shows `x = create_subscription(...)`."""
    while node.parent and node.parent.type not in ("block", "compound_statement", "module", "translation_unit",
                                                   "if_statement", "else_clause"):
        node = node.parent
    return node
