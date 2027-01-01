"""Constants that may limit the speed of a base, in the program that takes its command.

The code tells no unit for them, so each is a question to a person: never a fact, and never a limit."""

import re

from tree_sitter import Node

from . import cpp, python, switches, tree, xmlfiles
from .code import File
from .items import Found

COMMANDS = ("geometry_msgs/msg/Twist", "geometry_msgs/msg/TwistStamped")
CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
LIMIT = re.compile(r"(?<![a-z])(max|limit|cap(?![a-z]))")
SPEED = re.compile(r"(?:(?<![a-z])|max)(speed|vel(?![a-z])|velocit|linear|angular|turn|yaw)")
# What a clip keeps between two numbers. There yaw alone is an angle, and v alone is a speed.
MOVES = re.compile(r"(?<![a-z])(speed|vel(?![a-z])|velocit|linear|angular|turn|yaw_?rate|twist|omega|(v|w|vx|vy|wz|vth)(?!_?[a-z0-9]))")
NO_SPEED = re.compile(r"(?<![a-z])(acc(el|(?![a-z]))|decel|jerk|pwm|duty|scale|joy|angle|radius|err|tol|time|current|torque|effort|"
                      r"force|volt|pos(?![a-z])|position|count|size|topic|integral)")
CLIPS, LOWEST, HIGHEST = ("clip", "clamp", "constrain"), ("max", "fmax"), ("min", "fmin")
NUMBERS = ("integer", "float", "number_literal")
NAMES = ("identifier", "field_identifier", "preproc_arg")
WHEELS = re.compile("wheel|traction")


def read(files: list[tuple[File, str]], found: Found) -> None:
    """One unclear entry for each constant. It needs the programs with all their files."""
    code = {(file.input, file.name): file for file, kind in files if kind == "source"}
    taking = _taking(found)
    for package, names in taking:
        trees = [(one, (tree.PYTHON if python.is_python(one) else tree.CPP).parse(one.data).root_node)
                 for one in map(code.get, names) if one]
        for file, root in trees:
            for what, value, node in (*_constants(root, trees), *_clips(root, python.is_python(file))):
                why = (f"The code that takes the command of the base fixes it: `{value[:80]}`. No unit is known, so a person has to "
                       "say whether this limits the speed.")
                place = file.source(tree.line(node), tree.last_line(node.child_by_field_name("value") or node))  # a #define ends a line later
                if (what, place) not in [(one.what, one.source) for one in found.unclear]:  # two programs can share a file
                    found.unsettled(what, why, package, place)
    _wheels(files, found, {package for package, _ in taking})


def _taking(found: Found) -> list[tuple[str, list[tuple[str, str]]]]:
    """Each package with the files of its programs that take the command of the base."""
    taking: dict = {}
    for one in found.interfaces:
        if (one.channel, one.direction) == ("topic", "subscriber") and one.type in COMMANDS:
            input_id, name = one.source["input"], one.source["file"]
            programs = [listed for package, _, listed, source in found.programs
                        if (package, source["input"]) == (one.package, input_id) and name in listed]
            taking.setdefault(one.package, set()).update((input_id, path) for listed in (*programs, [name]) for path in listed)
    return [(package, sorted(names)) for package, names in sorted(taking.items())]


def _said(name: str) -> str:
    return CAMEL.sub("_", name).lower()


def _constants(root: Node, trees: list) -> list[tuple[str, str, Node]]:
    """Name, value and place of each constant whose name speaks of the limit of a speed and that the program uses."""
    result = []
    for node in tree.walk(root):
        for name, value, anywhere in _given(node):
            said = _said(name)
            if not LIMIT.search(said) or not SPEED.search(said) or NO_SPEED.search(said) or tree.dead(node):
                continue
            uses, by_parameter = _uses(name, trees)
            if uses and (anywhere or not by_parameter):
                result.append((name, value, node))
    return result


def _given(node: Node) -> list[tuple[str, str, bool]]:
    """Each name that gets a number here, its value, and whether it is a constant: fixed in the whole file or class."""
    if node.type == "preproc_def":
        value = node.child_by_field_name("value")
        value = re.sub(r'//.*|/\*.*?\*/|"[^"]*"', "", tree.text(value)).strip() if value else ""
        return [(tree.text(node.child_by_field_name("name")), value, True)] if re.search(r"\d", value) else []
    fixed = tree.function(node).type != "function_definition"
    if node.type in ("assignment", "assignment_expression"):
        pairs = [(node.child_by_field_name("left"), node.child_by_field_name("right"))]
    elif node.type == "declaration":
        fixed = fixed or "constexpr" in tree.text(node).split()
        pairs = [(one.child_by_field_name("declarator"), one.child_by_field_name("value")) for one in node.children if one.type == "init_declarator"]
    elif node.type == "field_declaration":
        pairs = [(node.child_by_field_name("declarator"), node.child_by_field_name("default_value"))]
        fixed = bool({"const", "constexpr"} & set(tree.text(node).split()))
    elif node.type == "field_initializer":
        pairs = [(node.named_children[0], node.named_children[-1])]
    else:
        return []
    return [(tree.last_name(name), tree.text(value), fixed) for name, value in pairs
            if name and value and (_is_number(value) or fixed and any(one.type in NUMBERS for one in tree.walk(value)))]


def _is_number(node: Node) -> bool:
    while node.type in ("parenthesized_expression", "unary_expression", "unary_operator", "initializer_list", "argument_list") and (
            len(node.named_children) == 1):
        node = node.named_children[0]
    return node.type in NUMBERS


def _uses(name: str, trees: list) -> tuple[int, bool]:
    """How often the program reads the name, and whether a parameter of ROS has a part in any place of it."""
    uses, by_parameter = 0, False
    for _, root in trees:
        for node in switches.words(name, root):
            if node.type not in NAMES or tree.dead(node):
                continue
            whole = tree.statement(node)
            if re.search("param", tree.text(whole), re.IGNORECASE):
                by_parameter = True
            elif not whole.type.startswith("import") and not _is_written(node):
                uses += 1
    return uses, by_parameter


def _is_written(node: Node) -> bool:
    """Whether the name gets its value here, or is only declared."""
    while node.parent.type in ("attribute", "field_expression", "qualified_identifier") and node == node.parent.named_children[-1]:
        node = node.parent
    first = node.parent.child_by_field_name("left") or node.parent.child_by_field_name("declarator") or (
        node.parent.child_by_field_name("name"))
    return node == first or node.parent.type in ("field_initializer", "parameters")


def _clips(root: Node, is_python: bool) -> list[tuple[str, str, Node]]:
    """Each call that keeps a speed between numbers: clip(v, -0.05, 0.05), or max(-0.05, min(0.05, v))."""
    result, end = [], 0
    for node in tree.walk(root):
        if node.type not in ("call", "call_expression") or node.start_byte < end or not _keeps(node, is_python):
            continue
        whole, inner = tree.statement(node), _clipped(node)
        before = tree.text(whole)[:len(whole.text[:node.start_byte - whole.start_byte].decode("utf-8", errors="replace"))]
        said = _said(f"{before} {inner}")
        if MOVES.search(said) and not NO_SPEED.search(said) and not tree.dead(node):
            result.append((f"limit of {inner[:60]}", tree.text(node), node))
            end = node.end_byte
    return result


def _name(call: Node) -> str:
    return tree.text(call.child_by_field_name("function")).partition("<")[0].replace("::", ".").rpartition(".")[2]


def _arguments(call: Node) -> list[Node]:
    return [one.child_by_field_name("value") if one.type == "keyword_argument" else one
            for one in call.child_by_field_name("arguments").named_children if one.type != "comment"]


def _keeps(call: Node, is_python: bool) -> bool:
    """Whether a number in the call bounds what it gives. max(v, 0.05) is a floor, and no speed is kept low by it."""
    read_literal = python.literal if is_python else cpp.literal
    numbers = [value for one in _arguments(call) if _is_number(one) and isinstance(value := read_literal(one)[1], (int, float))]
    name = _name(call)
    return (name in CLIPS and any(numbers) or name in LOWEST and any(one < 0 for one in numbers)
            or name in HIGHEST and any(one > 0 for one in numbers))


def _clipped(call: Node) -> str:
    """What stands in the innermost of the calls that bound it."""
    inner = next((one for one in _arguments(call) if not _is_number(one)), None)
    if inner is not None and inner.type in ("call", "call_expression") and _name(inner) in (*CLIPS, *LOWEST, *HIGHEST):
        return _clipped(inner)
    return tree.text(inner) if inner is not None else ""


def _wheels(files: list[tuple[File, str]], found: Found, taking: set[str]) -> None:
    """The highest velocity that ros2_control lets through to a wheel: one question for each value, whatever the number of wheels
    and models. A controller for wheels takes the command itself. One for any joint gets it from the program that does."""
    limits = {}
    for file, kind in files:
        root = xmlfiles.parse(file, Found()) if kind == "urdf" and b"ros2_control" in file.data else None
        for top in root.iterfind(".//ros2_control/joint/command_interface[@name='velocity']/param[@name='max']") if root is not None else ():
            joint, value = top.getparent().getparent().get("name", ""), (top.text or "").strip()
            source = xmlfiles.source_of(file, top, f"ros2_control/joint[@name='{joint}']/command_interface/param[@name='max']")
            for name, given, package, _, _ in found.settings:
                if _names(given, joint) and WHEELS.search(name + joint):
                    for owner in [package] if WHEELS.search(name) else taking:
                        limits.setdefault((owner, value), (joint, source))
    for (package, value), (joint, source) in sorted(limits.items(), key=lambda one: one[0]):
        found.unsettled(f"max of {joint}", f"ros2_control keeps the velocity of this wheel below `{value[:80]}`. A person has to say "
                        "whether this limits the speed.", package, source)


def _names(value, joint: str) -> bool:
    """Whether a setting names this joint. `${side}_wheel` in a model stands for left_wheel."""
    pattern = ".*".join(re.escape(part) for part in re.split(r"\$\{[^}]*\}", joint))
    return any(isinstance(one, str) and re.fullmatch(pattern, one) for one in (value if isinstance(value, list) else [value]))
