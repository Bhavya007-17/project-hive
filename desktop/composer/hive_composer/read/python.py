"""ROS 2 interfaces in Python code. Nothing is run."""

import ast
import re

from tree_sitter import Node

from . import node_names, tree
from .code import File
from .items import Found, Interface, Stamp

CALLS = {"create_publisher": ("topic", "publisher"), "create_subscription": ("topic", "subscriber"),
         "create_service": ("service", "server"), "create_client": ("service", "client"),
         "ActionServer": ("action", "server"), "ActionClient": ("action", "client"),
         "declare_parameter": ("parameter", "declare"), "declare_parameters": ("parameter", "declare")}


def literal(node: Node | None):
    """(True, value) for a literal in the code, else (False, None). An f-string is no literal."""
    if node is None or node.type == "interpolation":
        return False, None
    try:
        return True, ast.literal_eval(tree.text(node))
    except (ValueError, SyntaxError):
        return False, None


def imports(root: Node) -> dict[str, str]:
    """Each imported name and where it comes from, such as Twist: geometry_msgs.msg."""
    found = {}
    for node in tree.walk(root):
        if node.type == "import_from_statement" and (module := node.child_by_field_name("module_name")):
            for name in node.children_by_field_name("name"):
                if name.type == "aliased_import":
                    found[tree.text(name.child_by_field_name("alias"))] = tree.text(module)
                else:
                    found[tree.text(name)] = tree.text(module)
    return found


def message_type(node: Node | None, known: dict[str, str]) -> str:
    if node is None:
        return ""
    words = tree.text(node)
    name = words.rpartition(".")[2]
    module = known.get(words.partition(".")[0], "")
    full = f"{module}.{words}" if module and "." in words else (f"{module}.{words}" if module else words)
    match = re.search(r"(\w+)\.(msg|srv|action)\.(?:\w+\.)*?(\w+)$", full)
    return f"{match[1]}/{match[2]}/{match[3]}" if match else name


def arguments(call: Node) -> tuple[list[Node], dict[str, Node]]:
    listed = call.child_by_field_name("arguments")
    plain, named = [], {}
    for one in listed.named_children if listed else []:
        if one.type == "keyword_argument":
            named[tree.text(one.child_by_field_name("name"))] = one.child_by_field_name("value")
        elif one.type != "comment":
            plain.append(one)
    return plain, named


def called(call: Node) -> str:
    function = call.child_by_field_name("function")
    return tree.text(function).rpartition(".")[2] if function else ""


def read(file: File, package: str, found: Found) -> None:
    root = tree.PYTHON.parse(file.data).root_node
    known = imports(root)
    stamps(file, package, found, root, literal, "call")
    for node in tree.walk(root):
        if node.type == "call" and (kind := CALLS.get(called(node))):
            _call(file, package, found, node, called(node), kind, known)


def stamps(file: File, package: str, found: Found, root: Node, read_literal, call_type: str) -> None:
    """`message.header.frame_id = "x"` and `message.encoding = "x"`, followed to the publisher that sends `message`."""
    for node in tree.walk(root):
        if node.type not in ("assignment", "assignment_expression"):
            continue
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        words = tree.text(left).replace("->", ".") if left else ""
        for ending, kind in ((".header.frame_id", "frame"), (".encoding", "encoding")):
            if right is None or not words.endswith(ending):
                continue
            message = words.removesuffix(ending)
            for call in tree.walk(tree.function(node)):
                sent = call.child_by_field_name("arguments") if call.type == call_type else None
                function = tree.text(call.child_by_field_name("function")).replace("->", ".") if sent else ""
                if function.endswith(".publish") and tree.text(sent).strip("() ").lstrip("*").removeprefix(
                        "std.move(").rstrip(")") in (message, f"std::move({message}"):
                    ok, value = read_literal(right)
                    value = value if ok and isinstance(value, str) else ""
                    found.stamps.append(Stamp(kind, value, "" if value else tree.text(right)[:80],
                                              function.removesuffix(".publish").rpartition(".")[2], package,
                                              file.source(tree.line(node), tree.last_line(node))))
                    break


def _delivery(node: Node, channel: str, direction: str) -> str:
    """create_publisher(type, name, qos) and create_subscription(type, name, callback, qos)."""
    plain, named = arguments(node)
    at = 2 if direction == "publisher" else 3
    given = named.get("qos_profile", plain[at] if len(plain) > at else None)
    return tree.delivery(tree.text(given)) if channel == "topic" and given is not None else ""


def _call(file, package, found, node, what, kind, known) -> None:
    channel, direction = kind
    plain, named = arguments(node)
    where = file.source(tree.line(tree.statement(node)), tree.last_line(tree.statement(node)))
    conditional = tree.condition(node)

    def pick(position, *names):
        for name in names:
            if name in named:
                return named[name]
        return plain[position] if len(plain) > position else None

    def add(name_node, type_="", default=None):
        ok, value = literal(name_node)
        name = value if ok and isinstance(value, str) else ""
        written = "" if name else tree.text(name_node) if name_node else ""
        found.interfaces.append(Interface(channel, direction, name, type_, package, where, written, default, conditional,
                                          node=node_names.python(node) if channel == "parameter" else "",
                                          holder=tree.holder(node) if direction == "publisher" else "",
                                          qos=_delivery(node, channel, direction)))
        if not name:
            found.unsettled(written or what, "The name is built at run time.", package, where)

    if what == "declare_parameters":
        _declare_many(file, package, found, node, pick(1, "parameters"), pick(0, "namespace"), conditional)
    elif channel == "parameter":
        value = pick(1, "value")
        add(pick(0, "name"), default=literal(value)[1])
    elif what.startswith("Action"):
        add(pick(2, "action_name"), message_type(pick(1, "action_type"), known))
    else:
        type_at = pick(0, "msg_type", "srv_type")
        name_names = ("topic",) if channel == "topic" else ("srv_name",)
        add(pick(1, *name_names), message_type(type_at, known))


def _declare_many(file, package, found, node, listed, space, conditional) -> None:
    """declare_parameters("ns", [("a", 1), ("b", 2)]) is one call for a whole list."""
    ok, prefix = literal(space) if space is not None else (True, "")
    if listed is None or listed.type not in ("list", "tuple") or not ok:
        found.unsettled(tree.text(node)[:80], "The list of parameters is built at run time.", package,
                        file.source(tree.line(node), tree.last_line(node)))
        return
    for entry in listed.named_children:
        if entry.type == "comment":
            continue
        parts = [one for one in entry.named_children if one.type != "comment"] if entry.type in ("tuple", "list") else []
        where = file.source(tree.line(entry), tree.last_line(entry))
        good, name = literal(parts[0]) if parts else (False, None)
        if good and isinstance(name, str):
            default = literal(parts[1])[1] if len(parts) > 1 else None
            full = f"{prefix}.{name}" if prefix else name
            found.interfaces.append(Interface("parameter", "declare", full, "", package, where, "", default, conditional,
                                              node=node_names.python(node)))
        else:
            found.interfaces.append(Interface("parameter", "declare", "", "", package, where, tree.text(entry)[:80],
                                              None, conditional))
            found.unsettled(tree.text(entry)[:80], "The name is built at run time.", package, where)
