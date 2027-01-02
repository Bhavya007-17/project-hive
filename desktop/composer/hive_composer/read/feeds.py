"""Which settings may reach a value in the code, through every variable on the way.

Takes too much rather than too little: what stands under one `if`, or in one statement, belongs together, and a file that
cannot be parsed is one piece. Not followed: a variable that a function of the robot fills through its arguments, a name from a
`#define`, and a file that was not handed in. `fill_gaps` asks for those that the code includes.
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
SUMS = {"binary_expression", "binary_operator"}
LISTS = {"initializer_list", "list", "dictionary"}
ENTRIES = {"initializer_list", "call", "pair", "dictionary", "tuple"}
NAMES = {"identifier", "field_identifier"}
MEMBERS = {"field_expression", "attribute"}
TAKES = {"init_declarator": "declarator", "assignment_expression": "left", "for_range_loop": "declarator", "field_declaration": "declarator",
         "assignment": "left", "augmented_assignment": "left", "named_expression": "name", "for_statement": "left",
         "update_expression": "argument", "optional_parameter_declaration": "declarator"}
NAV2 = "declare_parameter_if_not_declared"  # (node, name, value): the node is no variable on the way
PATH = re.compile(r"(?<!\bstd::)\b(?!(?:if|else|for|while|return)\b)[A-Za-z_]\w*(?:\s*(?:\.|->)\s*[A-Za-z_]\w*)*\b(?!\s*::)")


class Piece:
    def __init__(self, node: Node, apart: list[Node], function: Node | None = None):
        self.lines = range(tree.line(node), tree.last_line(node) + 1)
        self.texts, self.sets, self.reads, self.calls, self.returns = set(), set(), set(), set(), ""
        stack = [node]
        while stack:
            one = stack.pop()
            stack += [child for child in one.named_children if child not in apart]
            if one.type in WORDS:
                text = tree.text(one).strip("\"'~/").rpartition("}")[2]  # the end of f"{name}.topic"
                self.texts |= {text, "." + text.lstrip(".")} if one.parent.type in SUMS else {text}
            if one.type == "field_initializer":
                self.sets |= _names(one.named_children[0])
            elif one.type == "field_declaration" and not one.child_by_field_name("default_value"):
                pass
            elif one.type in TAKES and (left := one.child_by_field_name(TAKES[one.type])):
                self.sets |= _names(left)
            elif one.type in CALLS:
                self.calls.add(_called(one.child_by_field_name("function")))
                if "param" in tree.text(one.child_by_field_name("function")).lower():
                    self.reads |= _names(one)  # get_parameter(NAME, variable) fills its variable
            elif one.type == "return_statement" and one.named_children and function:
                self.returns = _called(_head(function))
        self.names = _names(node, apart) | self.sets
        if self.returns:
            self.names -= _names(function.child_by_field_name("parameters") or _head(function).parent.child_by_field_name("parameters"))


def pieces(path: Path) -> list[Piece]:
    data = path.read_bytes() if path.is_file() else b""
    parser = tree.CPP if path.suffix in CPP_ENDS else tree.PYTHON if path.suffix == ".py" or data.startswith(b"#!") else None
    found, stack = [], [(parser.parse(data).root_node, None)] if parser else []
    while stack:
        node, function = stack.pop()
        if node.type in OPEN or node.type == "try_statement" and not any(
                Piece(one, []).sets for one in node.named_children if one.type not in OPEN):  # no other value when it fails
            inside = node if node.type == "function_definition" and _head(node) else function
            stack += [(one, inside) for one in node.named_children]
        elif node.type != "comment":
            apart = _entries(node)
            stack += [(one, function) for one in apart]
            found.append(Piece(node, apart, function))
    return found


def _head(function: Node) -> Node | None:
    """The node with the name of a function."""
    if name := function.child_by_field_name("name"):
        return name
    node = function.child_by_field_name("declarator")
    while node and node.type != "function_declarator":
        node = node.child_by_field_name("declarator") or next((one for one in node.named_children if "declarator" in one.type), None)
    return node and node.child_by_field_name("declarator")


def _called(name: Node) -> str:
    """`node->get<std::string>` is `get`."""
    return (re.findall(r"\w+", tree.text(name).partition("<")[0]) or [""])[-1]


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
    calls = {name for one in places for name in one.calls} | set(re.findall(r"(\w+)\s*\(", said))
    left = list(code)
    while True:
        near = {part for name in wanted for part in around(name)}
        gives = [one for one in left if one.returns and one.returns in calls or not calls.isdisjoint(one.sets) or _linked(one.sets | one.reads, wanted, near)]
        for one in gives:
            wanted |= one.names
            calls |= one.calls
        left = [one for one in left if one not in gives]
        if not gives:
            break
    for one in code:
        if one.texts and _linked(one.names, wanted, near):
            texts |= one.texts  # get(this, "odom_topic", out_) may fill its variable
    linked = wanted | {name for one in code for name in one.names if _linked({name}, wanted, near)}
    return texts | plain(linked)


def plain(names: Iterable[str]) -> set[str]:
    """The names as a setting would have them: `config_.topic_` is `topic`, too."""
    return {part.strip("_").removeprefix("m_") for name in names for part in (name, *around(name))}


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
            stack.append((called, False))
            given = node.child_by_field_name("arguments").named_children
            stack += [(one, True) for one in given[_called(called) == NAV2 and len(given) > 2:]]
        elif node.type == "lambda_expression" and (head := node.child_by_field_name("declarator")):
            found |= _names(node.child_by_field_name("body")) - _names(head)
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
