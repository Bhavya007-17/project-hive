"""ROS 2 interfaces in C++ code. Nothing is compiled or run."""

import ast
import math
import re

from tree_sitter import Node

from . import node_names, switches, tree
from .code import File
from .items import Found, Interface
from .python import broadcasts, stamps

CALLS = {"create_publisher": ("topic", "publisher"), "create_subscription": ("topic", "subscriber"),
         "create_service": ("service", "server"), "create_client": ("service", "client"),
         "create_server": ("action", "server"), "declare_parameter": ("parameter", "declare"),
         "declare_parameters": ("parameter", "declare")}
TYPE = re.compile(r"(\w+)::(msg|srv|action)::(\w+)")
WHOLE = re.compile(r"(0[xX][0-9a-fA-F]+|0[bB][01]+|0[0-7]*|[1-9]\d*)(?:[uU]?(?:ll?|LL?|[zZ])?|(?:ll?|LL?|[zZ])[uU])")
REAL = re.compile(r"(0[xX](?=\.?[0-9a-fA-F])[0-9a-fA-F]*\.?[0-9a-fA-F]*[pP][+-]?\d+|(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)[fFlL]?")


def literal(node: Node | None):
    """(True, value) for a literal, also inside rclcpp::ParameterValue(x), else (False, None)."""
    if node is None:
        return False, None
    if node.type == "string_literal":
        try:
            return True, ast.literal_eval(tree.text(node))
        except (SyntaxError, ValueError):  # L"wide", or an escape that Python does not know
            return False, None
    if node.type == "number_literal":
        cut = node.next_sibling is not None and node.next_sibling.type == "ERROR"  # the tree makes 0 and an error of 09
        value = None if cut else number(tree.text(node))
        return value is not None, value
    if node.type in ("true", "false"):
        return True, node.type == "true"
    if node.type == "unary_expression" and tree.text(node).startswith("-"):
        ok, value = literal(node.child_by_field_name("argument"))
        return (True, -value) if ok and isinstance(value, (int, float)) else (False, None)
    if node.type == "call_expression" and "ParameterValue" in tree.text(node.child_by_field_name("function")):
        inner = arguments(node)
        return literal(inner[0]) if len(inner) == 1 else (False, None)
    made = node.child_by_field_name("function") or node.child_by_field_name("type")
    if node.type in ("call_expression", "compound_literal_expression") and tree.text(made) == "std::string":
        inner = arguments(node)
        if [one.type for one in inner] == ["string_literal"]:
            return literal(inner[0])
        return (False, None) if inner else (True, "")
    if node.type == "initializer_list":
        values = [literal(one) for one in node.named_children if one.type != "comment"]
        return (True, [v for _, v in values]) if all(ok for ok, _ in values) else (False, None)
    return False, None


def number(word: str) -> int | float | None:
    """The value of a C++ number, whose prefix, suffix and ' between the digits are not those of Python. None: it is none."""
    sign, word = (-1 if word[0] == "-" else 1), re.sub(r"(?<=[0-9a-fA-F])'(?=[0-9a-fA-F])", "", word.lstrip("+-"))
    try:
        if found := WHOLE.fullmatch(word):
            base = {"0x": 16, "0b": 2}.get(found[1][:2].lower(), 8 if word[0] == "0" else 10)
            return sign * int(found[1], base)
        if found := REAL.fullmatch(word):
            value = sign * (float.fromhex(found[1]) if word[:2] in ("0x", "0X") else float(found[1]))
            return value if math.isfinite(value) else None
    except (ValueError, OverflowError):  # more digits than Python or a double takes
        pass
    return None


def arguments(call: Node) -> list[Node]:
    listed = call.child_by_field_name("arguments") or call.child_by_field_name("value")  # f(x), T{x}
    return [one for one in listed.named_children if one.type != "comment"] if listed else []


def function_of(call: Node) -> tuple[str, str, Node]:
    """The name of what is called, its template argument, and the whole function text node."""
    function = call.child_by_field_name("function")
    node = function
    while node is not None and node.type in ("field_expression", "qualified_identifier", "template_function",
                                             "template_method"):
        inner = node.child_by_field_name("field") or node.child_by_field_name("name")
        if node.type in ("template_function", "template_method"):
            args = node.child_by_field_name("arguments")
            name = node.child_by_field_name("name")
            return tree.text(name).rpartition("::")[2], tree.text(args)[1:-1] if args else "", function
        node = inner.named_children[0] if inner is not None and inner.type == "dependent_name" else inner  # node->template f<T>()
    return (tree.text(node) if node is not None else ""), "", function


def aliases(root: Node) -> dict[str, str]:
    """`using Twist = geometry_msgs::msg::Twist;` so that <Twist> is known."""
    found = {}
    for node in tree.walk(root):
        if node.type == "alias_declaration" and (match := TYPE.search(tree.text(node.child_by_field_name("type")))):
            found[tree.text(node.child_by_field_name("name"))] = "/".join(match.groups())
        elif node.type == "using_declaration" and (match := TYPE.search(tree.text(node))):
            found[match[3]] = "/".join(match.groups())
    code = tree.text(root)
    for package, group in re.findall(r"using\s+namespace\s+(\w+)::(msg|srv|action)\s*;", code):
        # <package/msg/offboard_control_mode.hpp> is what brings OffboardControlMode into that namespace.
        for name in re.findall(rf"#include\s*[<\"]{package}/{group}/(\w+)\.h(?:pp)?[>\"]", code):
            found["~" + name.replace("_", "")] = f"{package}/{group}/"
    return found


def message_type(words: str, known: dict[str, str]) -> str:
    if match := TYPE.search(words):
        return "/".join(match.groups())
    words = words.strip()
    if words not in known and (start := known.get("~" + words.lower())):
        return start + words
    return known.get(words, words)


def constants(file: File) -> list[tuple[str, str, dict]]:
    """Name, value and line of every word that a file fixes outside of functions: const, constexpr and #define."""
    result = []
    for node in tree.walk(tree.CPP.parse(file.data).root_node):
        if node.type == "preproc_def":
            words, last = _defined(node), tree.line(node)
        elif node.type == "declaration":
            words, last = _declared(node), tree.last_line(node)
            if words and tree.function(node).type == "function_definition":
                continue
        else:
            continue
        if words and not tree.dead(node):  # function and dead climb to the top of the file, so they are asked last
            result += [(name, value, file.source(tree.line(node), last)) for name, value in words]
    return result


def _defined(node: Node) -> list[tuple[str, str]]:
    """#define NAME "text"."""
    value = node.child_by_field_name("value")
    words = tree.text(value).strip() if value else ""
    plain = words.startswith('"') and words.endswith('"') and words.count('"') == 2
    return [(tree.text(node.child_by_field_name("name")), words[1:-1])] if plain else []


def _declared(node: Node) -> list[tuple[str, str]]:
    """const or constexpr with a plain text as its value."""
    if not any(tree.text(one) in ("const", "constexpr") for one in node.children if one.type == "type_qualifier"):
        return []
    result = []
    for one in (one for one in node.children if one.type == "init_declarator"):
        name = one.child_by_field_name("declarator")
        while name is not None and name.type != "identifier":
            name = name.child_by_field_name("declarator")
        ok, value = literal(one.child_by_field_name("value"))
        if name is not None and ok and isinstance(value, str):
            result.append((tree.text(name), value))
    return result


def read(file: File, package: str, found: Found, fixed: dict | None = None, beside: list[File] | None = None, helpers=None) -> None:
    """`fixed` maps each constant of the package that has one value to (value, source). `beside` holds its C++ files, and
    `helpers` the functions of all code that make something with a name they are given."""
    root = tree.CPP.parse(file.data).root_node
    known = aliases(root)
    stamps(file, package, found, root, literal, "call_expression")
    broadcasts(file, found, root, lambda node: _fixed(node, fixed or {}), "call_expression")
    _cut_in_two(file, package, found)
    for node in tree.walk(root):
        if node.type != "call_expression":
            continue
        name, template, function = function_of(node)
        for made in helpers.made(node, file) if helpers else ():
            what, _, inner = function_of(made.call)
            _call(file, package, found, node, what, *_makes(what, inner), made.type, fixed=fixed, beside=beside, made=made)
        filtered = name in ("make_shared", "make_unique") and template.lstrip().startswith("message_filters::Subscriber<")
        if not filtered and name not in CALLS or tree.dead(node):  # dead climbs to the top of the file: asked last
            continue
        if filtered:
            _call(file, package, found, node, name, "topic", "subscriber",
                  message_type(template.partition("<")[2].rpartition(">")[0], known), 1, fixed, beside)  # the node comes first
            continue
        if name == "create_server" and "action" not in tree.text(function):
            continue
        if helpers and (file.input, file.name, node.start_byte) in helpers.settled:
            continue  # each call of the function around it says what it makes
        _call(file, package, found, node, name, *_makes(name, function), message_type(template, known) if template else "",
              fixed=fixed, beside=beside)


def _makes(name: str, function: Node) -> tuple[str, str]:
    channel, direction = CALLS[name]
    return "action" if name == "create_client" and "action" in tree.text(function) else channel, direction


def _fixed(node: Node | None, fixed: dict):
    """A literal, or a constant of the package that has one value."""
    name = tree.text(node) if node is not None and node.type == "identifier" else ""
    return (True, fixed[name][0]) if name in fixed else literal(node)


def _cut_in_two(file: File, package: str, found: Found) -> None:
    """A declare_parameter with an #if in its arguments is no call in the tree. Nothing would tell of it."""
    for number, line in enumerate(file.lines, 1):
        if "declare_parameter" not in line or line.lstrip().startswith(("//", "*", "#")):
            continue
        rest = file.lines[number - 1:number + 20]
        end = next((place for place, one in enumerate(rest) if ";" in one), len(rest))
        if any(re.match(r"\s*#\s*(if|ifdef|ifndef|elif|else)\b", one) for one in rest[1:end + 1]):
            found.unsettled(line.strip()[:80], "The preprocessor chooses what stands in this declaration.", package,
                            file.source(number))


def _empty(kind: str):
    """What `{}` is as the default of declare_parameter<kind>. None when the type does not say it."""
    word = "".join(kind.split()).removeprefix("std::")
    if re.fullmatch(r"u?int(8|16|32|64)?(_t)?|long|short|unsigned|size_t", word):
        return 0
    if word in ("float", "double"):
        return 0.0
    if word == "vector" or word.startswith("vector<"):
        return []
    return {"bool": False, "string": ""}.get(word)


def _call(file, package, found, node, what, channel, direction, type_, at: int | None = None,
          fixed: dict | None = None, beside: list[File] | None = None, made=None) -> None:
    """`made`: the call is of a function of the code, which makes this with what it is given."""
    given = made.given if made else arguments(node)
    whole = tree.statement(node)
    where = file.source(tree.line(whole), tree.last_line(whole))
    decided, conditional = switches.around(node, file, beside or [], lambda one: _fixed(one, fixed or {}))
    if made and made.condition:
        decided, conditional = (), made.condition
    if what == "declare_parameters":
        found.unsettled(tree.text(node)[:80], "A list of parameters that the parser cannot read.", package, where)
        return
    if at is None:
        at = 1 if channel == "action" else 0  # rclcpp_action takes the node first
    name_node = given[at] if len(given) > at else None
    named = made.fixed if made and len(given) > at and not made.passed[at] else fixed or {}
    ok, value = literal(name_node)
    name = value if ok and isinstance(value, str) else ""
    also: tuple = (made.source,) if made else ()
    if not name and name_node is not None and name_node.type == "identifier" and tree.text(name_node) in named:
        name, also = named[tree.text(name_node)][0], (*also, named[tree.text(name_node)][1])
    written = "" if name else tree.text(name_node) if name_node is not None else what
    default = literal(given[1])[1] if channel == "parameter" and len(given) > 1 else None
    if channel == "parameter" and len(given) > 1 and "".join(tree.text(given[1]).split()) == "{}":
        default = _empty(made.kind if made else function_of(node)[1])
    found.interfaces.append(Interface(channel, direction, name, "" if channel == "parameter" else type_, package,
                                      where, written, default, conditional,
                                      node=node_names.cpp(node) if channel == "parameter" and (not made or not made.on) else "",
                                      holder=(made.holder if made else "") or tree.holder(node)
                                      if direction == "publisher" else "", also=also, switches=decided,
                                      qos=tree.delivery(tree.text(given[1]))
                                      if channel == "topic" and at == 0 and len(given) > 1 else ""))
    if not name:
        found.unsettled(written, "The name is built at run time.", package, where)
