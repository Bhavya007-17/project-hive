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


def message_type(words: str) -> str:
    """The type that is written out in full, or ""."""
    return "/".join(match.groups()) if (match := TYPE.search(words)) else ""


def used(file: File) -> set[str]:
    """Every word in a call that makes something of ROS."""
    return {word.decode() for call in re.findall(rb"\b(?:declare_parameter|create_)[^;]*", file.data) for word in re.findall(rb"[A-Za-z_]\w*", call)}


def constants(file: File, used: frozenset | set = frozenset()) -> list[tuple[str, object, dict | None]]:
    """Name, value and line of everything that a file names outside of functions.

    The value is None for all but a const, a constexpr or a #define with a plain value: where the code says that name, this one may
    be meant. `used` holds the words that stand in the calls of the package. A number counts only when it is one of them: a
    generated header has a hundred thousand."""
    result = []
    for node in _outside(tree.CPP.parse(file.data).root_node):
        for name, value in _names(node):
            if not isinstance(value, str) and name not in used:
                result.append((name, None, None))
            elif not tree.dead(node):  # dead climbs to the top of the file, so it is asked last
                result.append((name, None if _may_be_given(node, name) else value, file.source(tree.line(node), tree.last_line(node))))
    return result


def _outside(root: Node):
    """All of a file but what stands in its functions. A macro and what a constructor gives a member count in there too."""
    stack = [(root, False)]
    while stack:
        node, inside = stack.pop()
        if not inside or node.type in ("preproc_def", "field_initializer"):
            yield node
        inside = inside or node.type == "function_definition" and b"(" in node.child_by_field_name("declarator").text
        stack.extend((one, inside) for one in reversed(node.children))


def _names(node: Node) -> list[tuple[str, object]]:
    """What is named here, each with its plain value or None."""
    if node.type == "preproc_def":
        return [(tree.text(node.child_by_field_name("name")), _defined(node))]
    if node.type in ("declaration", "field_declaration"):
        return _declared(node)
    if node.type == "field_initializer":
        return [(tree.text(node.named_children[0]), None)]
    if node.type == "enumerator":
        return [(tree.text(node.child_by_field_name("name")), None)]
    if node.type == "template_parameter_list":
        return [(name, None) for one in node.named_children for name, _ in _declared(one)]
    return []


def _may_be_given(node: Node, name: str) -> bool:
    """A #define behind `#ifndef` of its own name: the build may give another value."""
    around = node.parent
    if node.type != "preproc_def" or around.type not in ("preproc_ifdef", "preproc_if"):
        return False
    if around.type == "preproc_ifdef":
        return tree.text(around.children[0]).endswith("ifndef") and tree.text(around.child_by_field_name("name")) == name
    return bool(re.match(rf"!\s*defined\s*\(?\s*{re.escape(name)}\b", tree.text(around.child_by_field_name("condition"))))


def _defined(node: Node) -> object:
    """"text" or the number of #define NAME."""
    value = node.child_by_field_name("value")
    words = tree.text(value).strip() if value else ""
    plain = words.startswith('"') and words.endswith('"') and words.count('"') == 2
    return words[1:-1] if plain else number(words) if words else None


def _declared(node: Node) -> list[tuple[str, object]]:
    """Each name of a declaration that is no function. Only a const or constexpr with a plain text, number, or yes or no has a value."""
    words = {tree.text(one) for one in node.children if one.type in ("type_qualifier", "storage_class_specifier")}
    given: list = []
    for place, one in enumerate(node.children):
        field = node.field_name_for_child(place)
        if field == "declarator":
            first = one.type == "init_declarator"
            given.append((one.child_by_field_name("declarator"), one.child_by_field_name("value")) if first else (one, None))
        elif field == "default_value" and given:  # `template <int = 0>` has no name
            given[-1] = given[-1][0], one
    result = []
    for name, fixed in given:
        still = bool(words & {"const", "constexpr"})
        while name is not None and name.type not in ("identifier", "field_identifier", "function_declarator"):
            if name.type == "pointer_declarator":  # const char * can point to another text, const char * const cannot
                still = "constexpr" in words or any(tree.text(one) == "const" for one in name.children)
            name = name.child_by_field_name("name" if name.type == "qualified_identifier" else "declarator") or (
                name.named_children[-1] if name.type == "reference_declarator" else None)
        elsewhere = still and fixed is None and words & {"extern", "static"}  # its value stands at another place
        if name is not None and name.type != "function_declarator" and not elsewhere:
            result.append((tree.text(name), _typed(tree.text(node.child_by_field_name("type") or node), literal(fixed)[1]) if still else None))
    return result


def _typed(kind: str, value):
    """The value that a constant of this type has when this stands behind it, or None when nobody can say."""
    if not isinstance(value, (int, float)):
        return value if isinstance(value, str) else None
    if re.search(r"\b(float|double)\b", kind):
        return None if isinstance(value, bool) else float(value)
    if re.search(r"\bbool\b", kind):
        return bool(value)
    if re.search(r"\b(int|long|short|unsigned|size_t|u?int\d+_t)\b", kind):
        below = value < 0 and re.search(r"\b(unsigned|size_t|uint\d+_t)\b", kind)
        return None if type(value) is not int or below else value
    return value


def read(file: File, package: str, found: Found, fixed: dict, beside: list[File], helpers) -> None:
    """`fixed` maps each constant of the package that has one value to (value, source). `beside` holds its C++ files, and
    `helpers` the functions of all code that make something with a name they are given."""
    root = tree.CPP.parse(file.data).root_node
    stamps(file, package, found, root, literal, "call_expression")
    broadcasts(file, found, root, lambda node: _fixed(node, fixed), "call_expression")
    _cut_in_two(file, package, found)
    for node in tree.walk(root):
        if node.type != "call_expression":
            continue
        name, template, function = function_of(node)
        for made in helpers.made(node, file):
            what, _, inner = function_of(made.call)
            _call(file, package, found, node, what, *_makes(what, inner), made.type, fixed=fixed, beside=beside, made=made)
        filtered = name in ("make_shared", "make_unique") and template.lstrip().startswith("message_filters::Subscriber<")
        if not filtered and name not in CALLS or tree.dead(node):  # dead climbs to the top of the file: asked last
            continue
        if filtered:
            _call(file, package, found, node, name, "topic", "subscriber",
                  helpers.type_of(template.partition("<")[2].rpartition(">")[0], node, file), 1, fixed, beside)  # the node comes first
            continue
        if name == "create_server" and "action" not in tree.text(function):
            continue
        if (file.input, file.name, node.start_byte) in helpers.settled:
            continue  # each call of the function around it says what it makes
        _call(file, package, found, node, name, *_makes(name, function), helpers.type_of(template, node, file) if template else "",
              fixed=fixed, beside=beside)


def _makes(name: str, function: Node) -> tuple[str, str]:
    channel, direction = CALLS[name]
    return "action" if name == "create_client" and "action" in tree.text(function) else channel, direction


def _fixed(node: Node | None, fixed: dict):
    """A literal, or a constant of the package that has one value."""
    known = _constant(node, fixed)
    return (True, known[0]) if known else literal(node)


def _constant(node: Node | None, fixed: dict) -> tuple | None:
    """The value and the line of the constant that stands here. A variable or an argument of the function hides one of its name."""
    name = tree.text(node) if node is not None and node.type == "identifier" else ""
    if name not in fixed:
        return None
    hidden = any(one.parent.type in ("reference_declarator", "structured_binding_declarator") or one in (
        *one.parent.children_by_field_name("declarator"), one.parent.type == "lambda_capture_initializer" and one.parent.named_children[0])
        for one in switches.words(name, tree.function(node)))
    return None if hidden else fixed[name]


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
    of = [fixed or {} if not made or made.passed[place] else made.fixed for place in range(len(given))]  # for each, its constants
    ok, value = literal(name_node)
    name = value if ok and isinstance(value, str) else ""
    also: tuple = (made.source,) if made else ()
    if not name and name_node is not None and (known := _constant(name_node, of[at])) and isinstance(known[0], str):
        name, also = known[0], (*also, known[1])
    written = "" if name else tree.text(name_node) if name_node is not None else what
    named_by = switches.names(name_node, node, file, beside or [], lambda one: _fixed(one, fixed or {})) if (
        written and name_node is not None and channel != "parameter" and (not made or made.passed[at])) else ""
    default = literal(given[1])[1] if channel == "parameter" and len(given) > 1 else None
    if channel == "parameter" and len(given) > 1 and (known := _constant(given[1], of[1])):
        default, also = known[0], (*also, known[1])
    if channel == "parameter" and len(given) > 1 and "".join(tree.text(given[1]).split()) == "{}":
        default = _empty(made.kind if made else function_of(node)[1])
    found.interfaces.append(Interface(channel, direction, name, "" if channel == "parameter" else type_, package,
                                      where, written, default, conditional,
                                      node=node_names.cpp(node) if channel == "parameter" and (not made or not made.on) else "",
                                      holder=(made.holder if made else "") or tree.holder(node)
                                      if direction == "publisher" else "", also=also, switches=decided, named_by=named_by,
                                      qos=tree.delivery(tree.text(given[1]))
                                      if channel == "topic" and at == 0 and len(given) > 1 else ""))
    if not name:
        found.unsettled(written, "The name is built at run time.", package, where)
