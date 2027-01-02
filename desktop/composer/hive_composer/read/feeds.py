"""Which settings may reach a value in the code, through every variable on the way.

Takes too much rather than too little: what stands under one `if`, or in one statement, belongs together. Not followed: a
variable that a function of the robot fills through its arguments, and a file that was not handed in.
"""

import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from tree_sitter import Node

from . import tree
from .parse import CPP_ENDS

# The pieces that hold together are what these nodes consist of: a statement, a member of a class, an entry before a constructor's body.
OPEN = {"translation_unit", "namespace_definition", "declaration_list", "linkage_specification", "template_declaration",
        "class_specifier", "struct_specifier", "field_declaration_list", "function_definition", "compound_statement",
        "field_initializer_list", "preproc_if", "preproc_ifdef", "preproc_else", "preproc_elif",
        "module", "class_definition", "decorated_definition", "block"}
WORDS = {"string_literal", "raw_string_literal", "string"}
CALLS = {"call_expression", "call"}
LISTS = {"initializer_list", "list", "dictionary"}
ENTRIES = {"initializer_list", "call", "pair", "dictionary", "tuple"}
NAMES = {"identifier", "field_identifier"}
MEMBERS = {"field_expression", "attribute"}
TAKES = {"init_declarator": "declarator", "assignment_expression": "left", "for_range_loop": "declarator", "field_declaration": "declarator",
         "assignment": "left", "augmented_assignment": "left", "named_expression": "name", "for_statement": "left",
         "update_expression": "argument", "optional_parameter_declaration": "declarator"}
PATH = re.compile(r"[A-Za-z_]\w*(?:\s*(?:\.|->)\s*[A-Za-z_]\w*)*")


class Piece:
    def __init__(self, node: Node, apart: list[Node]):
        self.lines = range(tree.line(node), tree.last_line(node) + 1)
        self.texts, self.sets, self.reads = set(), set(), set()
        stack = [node]
        while stack:
            one = stack.pop()
            stack += [child for child in one.named_children if child not in apart]
            if one.type in WORDS:
                self.texts.add(tree.text(one).strip("\"'~/"))
            if one.type == "field_initializer":
                self.sets |= _names(one.named_children[0])
            elif one.type in TAKES and (left := one.child_by_field_name(TAKES[one.type])):
                self.sets |= _names(left)
            elif one.type in CALLS and "param" in tree.text(one.child_by_field_name("function")).lower():
                self.reads |= _names(one)  # get_parameter(NAME, variable) fills its variable
        self.names = _names(node, apart) | self.sets


def pieces(path: Path) -> list[Piece]:
    data = path.read_bytes() if path.is_file() else b""
    parser = tree.CPP if path.suffix in CPP_ENDS else tree.PYTHON if path.suffix == ".py" or data.startswith(b"#!") else None
    found, stack = [], [parser.parse(data).root_node] if parser else []
    while stack:
        node = stack.pop()
        if node.type in OPEN or node.type == "try_statement" and not any(
                Piece(one, []).sets for one in node.named_children if one.type not in OPEN):  # no other value when it fails
            stack += node.named_children
        elif node.type != "comment":
            apart = _entries(node)
            stack += apart
            found.append(Piece(node, apart))
    return found


def _entries(top: Node) -> list[Node]:
    """The outermost entries of a list, when each one holds a name and a value of its own, as in `{{"a", 1}, {"b", 2}}`."""
    found, stack = [], [top]
    while stack:
        node = stack.pop()
        inner = [one for one in node.named_children if one.type != "comment"]
        if node.type in LISTS and len(inner) > 1 and all(len(one.named_children) > 1 and one.type in ENTRIES for one in inner):
            found += inner
        else:
            stack += inner
    return found


def settings_behind(code: list[Piece], places: Iterable[Piece], said: str) -> set[str]:
    """The names that a setting behind an answer may have, found by walking back from the answer. `places` are
    the pieces that the models quote. `said` is the expression that was asked about, with the quotes."""
    words = {re.sub(r"\s", "", path).replace("->", ".").removeprefix("this.") for path in PATH.findall(said)}
    wanted, texts = words | {name for one in places for name in one.names}, {word for one in places for word in one.texts}
    left = list(code)
    while True:
        near = {part for name in wanted for part in around(name)}
        gives = [one for one in left if _linked(one.sets | one.reads, wanted, near)]
        for one in gives:
            wanted |= one.names
        left = [one for one in left if one not in gives]
        if not gives:
            break
    for one in code:
        if one.texts and _linked(one.names, wanted, near):
            texts |= one.texts  # get(this, "odom_topic", out_) may fill its variable
    linked = wanted | {name for one in code for name in one.names if _linked({name}, wanted, near)}
    return texts | {part.strip("_").removeprefix("m_") for name in linked for part in (name, *around(name))}


def counts(setting: str, behind: set[str]) -> bool:
    """Also a name that the code puts together, `plugin + ".topic"`."""
    return setting in behind or any(setting.endswith(one) for one in behind if one.startswith("."))


def _linked(names: set[str], wanted: set[str], near: set[str]) -> bool:
    return any(name in near or not wanted.isdisjoint(around(name)) for name in names)


def _names(top: Node, apart: Iterable[Node] = ()) -> set[str]:
    """The variables in a piece of code, each with its way: `config_.dof`. Not the names of functions and what they belong to."""
    found, stack = set(), [(top, True)]
    while stack:
        node, own = stack.pop()
        if node in apart:
            continue
        if node.type in CALLS:
            called = node.child_by_field_name("function")
            stack += [(one, one != called) for one in node.named_children]
        elif node.type in NAMES or node.type in MEMBERS and PATH.fullmatch(tree.text(node)):
            name = re.sub(r"\s", "", tree.text(node)).replace("->", ".").removeprefix("this.")
            if own and name not in ("self", "this"):
                found.add(name)
        elif node.type == "keyword_argument":
            stack.append((node.child_by_field_name("value"), own))
        elif node.type != "type":
            stack += [(one, own) for one in node.named_children]
    return found


@lru_cache(100000)
def around(name: str) -> frozenset[str]:
    """`a.b.c` belongs to `a` and `a.b`, and a member `c` or `b.c` may be it."""
    parts = name.split(".")
    return frozenset([".".join(parts[:end]) for end in range(1, len(parts) + 1) if parts[:end] != ["self"]] + [
        ".".join(parts[start:]) for start in range(1, len(parts))])
