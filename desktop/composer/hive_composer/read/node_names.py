"""The name that the code itself gives the node on which a parameter is declared, when it stands there as plain text.

Only the sure cases: the constructor of the same class, or the variable that the same function made the node into. A helper
that gets the node, a name in a variable, a namespace or a rename in the code and two different names all give "". A launch file
can still give the node another name. Each class, function and file is walked once, however many parameters stand in it."""

import re
from functools import lru_cache

from tree_sitter import Node

from . import tree

BASES = ("Node", "LifecycleNode")
MAKERS = ("create_node", *BASES)
OWN = ("self", "this")
RENAMES = (b"__node:=", b"__name:=", b"__ns:=")
CLASSES = ("class_definition", "class_specifier", "struct_specifier")


def _plain(node: Node | None) -> str:
    """The word of a string literal, or "" for anything else."""
    if node is None or node.type not in ("string", "string_literal"):
        return ""
    words = tree.text(node)
    word = words[1:-1] if len(words) > 2 and words[0] == words[-1] and words[0] in "\"'" else ""
    return word if re.fullmatch(r"\w+", word) else ""


def _given(arguments: Node | None) -> str:
    """The node name of Node("own") or super().__init__('own'). "" when a namespace may be given with it."""
    found = [one for one in arguments.named_children if one.type != "comment"] if arguments else []
    if not found or any(one.type in ("dictionary_splat", "list_splat") for one in found):
        return ""
    named = {tree.text(one.child_by_field_name("name")): one.child_by_field_name("value")
             for one in found if one.type == "keyword_argument"}
    plain = [one for one in found if one.type != "keyword_argument"]
    # In C++ the second word is the namespace or the options, and only the options say so by their name.
    if "namespace" in named or len(plain) > 1 and "option" not in tree.text(plain[1]).lower():
        return ""
    return _plain(plain[0] if plain else named.get("node_name"))


def _one(words) -> str:
    return words[0] if words and len(set(words)) == 1 else ""


def _own_of(scope: Node, closed=(*CLASSES, "function_definition")):
    """Everything in this class, function or file, without what stands inside one of the `closed` kinds in it."""
    left = list(scope.children)
    while left:
        node = left.pop()
        yield node
        if node.type not in closed:
            left.extend(node.children)


@lru_cache(maxsize=4)
def _renames(root: Node) -> bool:
    """Whether the file holds a rule that gives a node another name than its constructor does."""
    return any(one in root.text for one in RENAMES)


@lru_cache(maxsize=64)
def _class_python(around: Node) -> str:
    bases = tree.text(around.child_by_field_name("superclasses")).strip("()").split(",")
    if not any(one.strip().rpartition(".")[2] in BASES for one in bases):
        return ""  # what a base of another kind does with its first word is not known
    words = []
    for one in _own_of(around, CLASSES):
        function = tree.text(one.child_by_field_name("function")) if one.type == "call" else ""
        if function.startswith("super(") and function.endswith(".__init__"):
            words.append(_given(one.child_by_field_name("arguments")))
    return _one(words)


@lru_cache(maxsize=64)
def _variables_python(scope: Node) -> dict:
    """Each word that this function or file assigns, with the node names it gets. An argument of the function has ""."""
    found: dict[str, list[str]] = {}
    given = scope.child_by_field_name("parameters")
    for one in tree.walk(given) if given else ():
        if one.type == "identifier":
            found.setdefault(tree.text(one), []).append("")
    for one in _own_of(scope):
        left = one.child_by_field_name("left") or one.child_by_field_name("name")
        if one.type == "as_pattern_target" or one.type != "assignment" and one.type in (
                "for_statement", "for_in_clause", "augmented_assignment", "named_expression") or (
                one.type == "assignment" and left.type != "identifier"):
            target = one if one.type == "as_pattern_target" else left
            for name in tree.walk(target):
                if name.type == "identifier":
                    found.setdefault(tree.text(name), []).append("")
            continue
        if one.type != "assignment":
            continue
        made = one.child_by_field_name("right")
        node = made is not None and made.type == "call" and tree.text(
            made.child_by_field_name("function")).rpartition(".")[2] in MAKERS
        word = _given(made.child_by_field_name("arguments")) if node else ""
        found.setdefault(tree.text(one.child_by_field_name("left")), []).append(word)
    return found


def python(call: Node) -> str:
    function = call.child_by_field_name("function")
    receiver = function.child_by_field_name("object") if function and function.type == "attribute" else None
    if receiver is None or receiver.type != "identifier":
        return ""
    own, around = tree.text(receiver) == "self", call
    while around.parent:
        around = around.parent
        if around.type == ("class_definition" if own else "function_definition"):
            break
    root = around
    while root.parent:
        root = root.parent
    if _renames(root):
        return ""
    if own:
        return _class_python(around) if around.type == "class_definition" else ""
    return _one(_variables_python(around).get(tree.text(receiver)))


def _class_of(function: Node) -> str:
    """Own of `void Own::setup()`."""
    declarator = function.child_by_field_name("declarator")
    while declarator is not None and declarator.type != "qualified_identifier":
        declarator = declarator.child_by_field_name("declarator")
    scope = declarator.child_by_field_name("scope") if declarator is not None else None
    return tree.text(scope) if scope else ""


def _initialized(inside: Node) -> list[str]:
    """The name of each `: Node("x")` in here, "" where it is not sure."""
    return [_given(one.named_children[-1]) for one in _own_of(inside, CLASSES)
            if one.type == "field_initializer" and one.named_children
            and tree.text(one.named_children[0]).rpartition("::")[2] in BASES]


@lru_cache(maxsize=64)
def _class_cpp(inside: Node) -> str:
    return _one(_initialized(inside))


@lru_cache(maxsize=4)
def _methods(root: Node) -> dict:
    """The names for each class whose methods stand outside it."""
    found: dict[str, list[str]] = {}
    for one in tree.walk(root):
        if one.type == "function_definition" and (name := _class_of(one)):
            found.setdefault(name, []).extend(_initialized(one))
    return found


@lru_cache(maxsize=64)
def _variables_cpp(scope: Node) -> dict:
    found: dict[str, list[str]] = {}
    for one in tree.walk(scope):
        if one.type in ("assignment_expression", "for_range_loop"):
            bound = one.child_by_field_name("left" if one.type == "assignment_expression" else "declarator")
            found.setdefault(tree.text(bound).lstrip("*& "), []).append("")
        if one.type != "init_declarator":
            continue
        value = one.child_by_field_name("value")
        words = tree.text(value.child_by_field_name("function")) if value and value.type == "call_expression" else ""
        node = words.endswith(tuple(f"make_shared<rclcpp::{base}>" for base in BASES)) or words == "rclcpp::Node::make_shared"
        word = _given(value.child_by_field_name("arguments")) if node else ""
        found.setdefault(tree.text(one.child_by_field_name("declarator")).lstrip("*& "), []).append(word)
    return found


def cpp(call: Node) -> str:
    function = call.child_by_field_name("function")
    receiver = function.child_by_field_name("argument") if function and function.type == "field_expression" else None
    own = receiver is None or tree.text(receiver) in OWN
    root, method, inside = call, None, None
    while root.parent:
        root = root.parent
        if inside is None and root.type in CLASSES:
            inside = root
        if root.type == "function_definition" and inside is None:
            method = root
    if _renames(root):
        return ""
    if own and inside is not None:
        return _class_cpp(inside)
    if own:
        name = _class_of(method) if method else ""
        return _one(_methods(root).get(name)) if name else ""
    return _one(_variables_cpp(method or root).get(tree.text(receiver)))
