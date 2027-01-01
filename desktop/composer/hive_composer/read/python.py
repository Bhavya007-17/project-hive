"""ROS 2 interfaces in Python code. Nothing is run."""

import ast
import re

from tree_sitter import Node

from . import node_names, runs, switches, tree
from .code import File
from .items import Broadcast, Found, Interface, Stamp

CALLS = {"create_publisher": ("topic", "publisher"), "create_subscription": ("topic", "subscriber"),
         "create_service": ("service", "server"), "create_client": ("service", "client"),
         "ActionServer": ("action", "server"), "ActionClient": ("action", "client"),
         "declare_parameter": ("parameter", "declare"), "declare_parameters": ("parameter", "declare")}


def is_python(file: File) -> bool:
    return file.name.lower().endswith(".py") or file.data.startswith(b"#!")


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


def read(file: File, package: str, found: Found, beside: list[File] | None = None) -> None:
    """`beside` holds the Python files of the package."""
    root = tree.PYTHON.parse(file.data).root_node
    known = imports(root)
    stamps(file, package, found, root, literal, "call")
    broadcasts(file, found, root, literal, "call")
    for node in tree.walk(root):
        if node.type == "call" and (kind := CALLS.get(called(node))):
            _call(file, package, found, node, called(node), kind, known, beside or [])


def stamps(file: File, package: str, found: Found, root: Node, read_literal, call_type: str) -> None:
    """`message.header.frame_id = "x"` and `message.encoding = "x"`: what `message` holds when a publisher sends it."""
    endings = {".header.frame_id": "frame", ".encoding": "encoding"}
    writes = [one for one in tree.walk(root) if one.type in runs.WRITES and "".join(runs.names(one)).endswith(tuple(endings))]
    for call in tree.walk(root) if writes else ():
        sent = call.child_by_field_name("arguments") if call.type == call_type else None
        function = tree.text(call.child_by_field_name("function")).replace("->", ".") if sent else ""
        if not function.endswith(".publish") or runs.never(call):
            continue
        for message in _messages(sent):
            for ending, kind in endings.items():
                if any(runs.exact(one, message + ending) for one in writes):
                    for value, words, write in _stamped(message + ending, call, read_literal):
                        stamp = Stamp(kind, value, words, function.removesuffix(".publish").rpartition(".")[2], package,
                                      file.source(tree.line(write), tree.last_line(write)))
                        if stamp not in found.stamps:  # one publisher sends it in two places
                            found.stamps.append(stamp)


def _stamped(field: str, call: Node, read_literal) -> list[tuple[str, str, Node]]:
    """The value or the words of each write that decides what the field holds at the call.

    One value that it holds only under a condition is asked. Of two it is one, so both are told and a person sees them."""
    could, sure = runs.held(field, call, tree.function(call))
    known = {one.id: value for one in could if runs.exact(one, field)
             and isinstance(value := read_literal(one.child_by_field_name("right"))[1], str) and value}
    if could and len(known) == len(could) and (sure or len(set(known.values())) > 1):
        return [(known[one.id], "", one) for one in reversed(could)]
    unread = [one for one in could if runs.exact(one, field) and one.id not in known]
    alive = [one for one in runs.writes_to(field, tree.function(call)) if runs.exact(one, field)]
    asked = unread or could[:1] or alive[-1:]
    return [("", _words(one, one.id in known), one) for one in asked]


def _words(write: Node, known: bool) -> str:
    """`"bgr8" if color_` for a value that is known and only its condition is not."""
    decides = tree.condition(write) if known else ""
    return tree.text(write.child_by_field_name("right"))[:80] + (f" if {'not ' * runs.otherwise(write)}{decides}" if decides else "")


def broadcasts(file: File, found: Found, root: Node, read_literal, call_type: str) -> None:
    """`message.child_frame_id = "x"`, followed to the sendTransform that sends `message`.

    Only one that surely runs when the code sends a picture, or something else, with this frame."""
    for call in tree.walk(root):
        sent = call.child_by_field_name("arguments") if call.type == call_type else None
        if not sent or not re.search(r"\bsendTransform$", tree.text(call.child_by_field_name("function"))) or not runs.always(call):
            continue
        for message in _messages(sent):
            places = [_written_for(f"{message}.{field}", call, root) for field in ("child_frame_id", "header.frame_id")]
            (child, sure), (parent, parent_sure) = places
            if child is None or not sure or not parent_sure:
                continue
            (_, name), (_, above) = read_literal(child), read_literal(parent)
            running = runs.running(root, _framed(file, found, root, name, tree.text(child)))
            if name and name == above or not {tree.function(call).id, tree.function(child).id} <= running:
                continue
            found.broadcasts.append(Broadcast(
                name if isinstance(name, str) else "", tree.text(child),
                above if isinstance(above, str) and above else f"{{{tree.text(parent) if parent else f'{message}.header.frame_id'}}}",
                file.source(tree.line(call), tree.last_line(call))))


def _messages(sent: Node) -> list[str]:
    """The names of the messages among the arguments: t, self.t, *t, std::move(t), and each one of a list."""
    found = []
    for one in sent.named_children:
        if one.type in ("list", "tuple", "initializer_list"):
            found += _messages(one)
        elif match := re.fullmatch(r"(?:std::move\()?\*?([\w.]+)\)?", tree.text(one).replace("->", ".")):
            found.append(match[1])
    return found


def _framed(file: File, found: Found, root: Node, name: str | None, words: str) -> list[Node]:
    """Where this file writes the frame of this name, or of these words, into what it publishes."""
    lines = [one.source["lines"] for one in found.stamps if one.kind == "frame" and one.source["file"] == file.name
             and (one.written == words or name and one.value == name)]
    return [one for one in tree.walk(root) if one.type in runs.WRITES and [tree.line(one), tree.last_line(one)] in lines]


def _written_for(field: str, call: Node, root: Node) -> tuple[Node | None, bool]:
    """What the field holds when the call sends it, and whether that is sure. A member may be filled in another function."""
    write, sure = runs.last_write(field, call, tree.function(call))
    if write is None and re.match(r"(self|this)\.|\w+_\.", field) and runs.writes_to(field, root):
        write = runs.member_write(field, root)
        sure = write is not None
    return write and write.child_by_field_name("right"), sure


def _delivery(node: Node, channel: str, direction: str) -> str:
    """create_publisher(type, name, qos) and create_subscription(type, name, callback, qos)."""
    plain, named = arguments(node)
    at = 2 if direction == "publisher" else 3
    given = named.get("qos_profile", plain[at] if len(plain) > at else None)
    return tree.delivery(tree.text(given)) if channel == "topic" and given is not None else ""


def _call(file, package, found, node, what, kind, known, beside) -> None:
    channel, direction = kind
    plain, named = arguments(node)
    where = file.source(tree.line(tree.statement(node)), tree.last_line(tree.statement(node)))
    decided, conditional = switches.around(node, file, beside, literal)

    def pick(position, *names):
        for name in names:
            if name in named:
                return named[name]
        return plain[position] if len(plain) > position else None

    def add(name_node, type_="", default=None):
        ok, value = literal(name_node)
        name = value if ok and isinstance(value, str) else ""
        written = "" if name else tree.text(name_node) if name_node else ""
        named_by = switches.names(name_node, node, file, beside or [], literal) if written and channel != "parameter" else ""
        found.interfaces.append(Interface(channel, direction, name, type_, package, where, written, default, conditional,
                                          node=node_names.python(node) if channel == "parameter" else "",
                                          holder=tree.holder(node) if direction == "publisher" else "",
                                          qos=_delivery(node, channel, direction), switches=decided, named_by=named_by))
        if not name:
            found.unsettled(written or what, "The name is built at run time.", package, where)

    if what == "declare_parameters":
        _declare_many(file, package, found, node, pick(1, "parameters"), pick(0, "namespace"), conditional, decided)
    elif channel == "parameter":
        value = pick(1, "value")
        add(pick(0, "name"), default=literal(value)[1])
    elif what.startswith("Action"):
        add(pick(2, "action_name"), message_type(pick(1, "action_type"), known))
    else:
        type_at = pick(0, "msg_type", "srv_type")
        name_names = ("topic",) if channel == "topic" else ("srv_name",)
        add(pick(1, *name_names), message_type(type_at, known))


def _declare_many(file, package, found, node, listed, space, conditional, decided) -> None:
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
                                              node=node_names.python(node), switches=decided))
        else:
            found.interfaces.append(Interface("parameter", "declare", "", "", package, where, tree.text(entry)[:80],
                                              None, conditional, switches=decided))
            found.unsettled(tree.text(entry)[:80], "The name is built at run time.", package, where)
