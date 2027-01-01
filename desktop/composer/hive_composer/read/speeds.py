"""Constants that may limit the speed of a base, in the program that takes its command.

The code tells no unit for them, so each is a question to a person: never a fact, and never a limit."""

import re

from tree_sitter import Node

from . import cpp, python, switches, tree, xmlfiles
from .code import File
from .items import Found

COMMANDS = ("geometry_msgs/msg/Twist", "geometry_msgs/msg/TwistStamped")
CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
LIMIT = re.compile(r"(?<![a-z])([vw][xyz]?max|max|limit|(cap|top)(?![a-z0-9]))")
SPEED = re.compile(r"(?:(?<![a-z])|max)(speed|vel(?![a-z])|velocit|linear|angular|turn|yaw|rpm|(omega|v|w|vx|vy|wz|vth)(max)?(?![a-z0-9]))")
# What a clip keeps between two numbers. There yaw alone is an angle, and v alone is a speed.
MOVES = re.compile(r"(?<![a-z])(speed|vel(?![a-z])|velocit|linear|angular|turn|yaw_?rate|twist|omega|(v|w|vx|vy|wz|vth)(?!_?[a-z0-9]))")
NO_SPEED = re.compile(r"(?<![a-z])(acc(el|(?![a-z]))|decel|jerk|pwm|duty|scale|joy|angle|radius|err|tol|time|current|torque|effort|"
                      r"force|volt|pos(?![a-z])|position|count|size|topic|integral)")
CLIPS, LOWEST, HIGHEST = ("clip", "clamp", "constrain"), ("max", "fmax"), ("min", "fmin")
NUMBERS = ("integer", "float", "number_literal")
WRITTEN = re.compile(r"""\s*(["'])\s*[-+]?\.?\d[\d.]*(e[-+]?\d+)?\s*\1\s*""", re.I)  # a number in a text
CASTS = ("float", "int", "double")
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
            for what, value, node in (*_constants(root, trees), *_clips(root, python.is_python(file)), *_cuts(root)):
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
            if not LIMIT.search(said) or not SPEED.search(said) or NO_SPEED.search(said) or "scaling" in said or tree.dead(node):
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
    if node.type == "pair":  # of a dict in Python
        name, value = node.child_by_field_name("key"), node.child_by_field_name("value")
        return [(tree.text(name).strip("\"'"), tree.text(value), False)] if name.type == "string" and _is_number(value) else []
    fixed = tree.function(node).type != "function_definition"
    if node.type in ("assignment", "assignment_expression"):
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        pairs = [(left, right)]
        if left.type == "pattern_list" and right and len(left.named_children) == len(right.named_children):  # A, B = 1, 2
            pairs = list(zip(left.named_children, right.named_children))
    elif node.type == "enumerator":
        pairs, fixed = [(node.child_by_field_name("name"), node.child_by_field_name("value"))], True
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
            if name and value and (_is_number(value) or fixed and any(map(_is_digits, tree.walk(value))))]


def _is_number(node: Node) -> bool:
    while True:
        if node.type == "call" and tree.text(node.child_by_field_name("function")) in CASTS:
            node = node.child_by_field_name("arguments")
        elif node.type in ("parenthesized_expression", "unary_expression", "unary_operator", "initializer_list", "argument_list") and (
                len(node.named_children) == 1):
            node = node.named_children[0]
        else:
            return _is_digits(node)


def _is_digits(node: Node) -> bool:
    return node.type in NUMBERS or node.type == "string" and WRITTEN.fullmatch(tree.text(node)) is not None


def _uses(name: str, trees: list) -> tuple[int, bool]:
    """How often the program reads the name, and whether a parameter of ROS gives it a value or takes it as its default."""
    uses, by_parameter = 0, False
    for _, root in trees:
        for node in switches.words(name, root):
            if node.type not in NAMES and not _is_asked(node) or tree.dead(node):
                continue
            if _of_parameter(node):
                by_parameter = True
            elif not tree.statement(node).type.startswith("import") and not _is_written(node):
                uses += 1
    return uses, by_parameter


def _is_asked(node: Node) -> bool:
    """Whether this text asks a dict: x["max_speed"] or x.get("max_speed")."""
    text = node.parent if node.type == "string_content" else node
    place = text.parent
    return text.type == "string" and (place.type == "subscript" or place.type == "argument_list" and place.parent.type == "call"
                                      and _name(place.parent) == "get")


def _of_parameter(node: Node) -> bool:
    """Whether the name stands in a call about parameters, or gets its value from one. What a text says does not count."""
    whole, held = tree.statement(node), []
    while node != whole:
        node, before = node.parent, node
        if node.type in ("call", "call_expression"):
            held += [node.child_by_field_name("function")] if before.type == "argument_list" else []
        elif before == _set_by(node):
            held += [node.child_by_field_name("right") or node.child_by_field_name("value")]
        elif node.type == "field_initializer":  # max_speed_(declare_parameter("speed", 0.5)) before a constructor's body
            held += [node.named_children[-1]]
    return any(re.search("param", re.sub(r""" "[^"]*"|'[^']*' """, "", tree.text(one), flags=re.X), re.I) for one in held if one)


def _is_written(node: Node) -> bool:
    """Whether the name gets its value here, or is only declared."""
    while node.parent.type == "pattern_list" or node == node.parent.named_children[-1] and (
            node.parent.type in ("attribute", "field_expression", "qualified_identifier")):
        node = node.parent
    return node == _set_by(node.parent) or node.parent.type in ("field_initializer", "parameters")


def _set_by(node: Node) -> Node | None:
    """What gets its value or its meaning in this piece of the code. The left side of a product gets none."""
    left = node.child_by_field_name("left") if "assignment" in node.type or node.type.startswith("for_") else None
    return left or node.child_by_field_name("declarator") or node.child_by_field_name("name")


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


def _cuts(root: Node) -> list[tuple[str, str, Node]]:
    """Each comparison that sets a speed back to a number: if v > 0.05: v = 0.05, or v = 0.05 if v > 0.05 else v. Only the upper
    end, so that a speed with two ends is asked once."""
    result = []
    for node in tree.walk(root):
        test, then, other = _branches(node)
        for one in tree.walk(test) if test and then and not tree.dead(node) else ():
            speed = _above(one)
            said = _said(speed)
            if MOVES.search(said) and not NO_SPEED.search(said) and "factor" not in said and (
                    _is_number(then) and _has_speed(then) and speed in tree.text(other) if other
                    else _sets(then, speed) and _goes_on(speed, node, root)):
                result.append((f"limit of {speed[:60]}", tree.text(one), one))
                break
    return result


def _branches(node: Node) -> tuple[Node | None, Node | None, Node | None]:
    """The test, what counts when it holds, and for a choice between two values the other one."""
    if node.type in ("if_statement", "elif_clause"):
        return node.child_by_field_name("condition"), node.child_by_field_name("consequence"), None
    if node.type != "conditional_expression":
        return None, None, None
    test = node.child_by_field_name("condition")
    if test:  # C++
        return test, node.child_by_field_name("consequence"), node.child_by_field_name("alternative")
    parts = [one for one in node.named_children if one.type != "comment"]  # Python: then if test else other
    return (parts[1], parts[0], parts[2]) if len(parts) == 3 else (None, None, None)


def _above(node: Node) -> str:
    """v of v > 0.05, of 0.05 < v and of abs(v) > 0.05, or ""."""
    if node.type not in ("comparison_operator", "binary_expression") or len(node.children) != 3:
        return ""
    left, sign, right = node.children
    if tree.text(sign) in ("<", "<="):
        left, right = right, left
    elif tree.text(sign) not in (">", ">="):
        return ""
    if left.type in ("call", "call_expression") and _name(left) in ("abs", "fabs") and len(_arguments(left)) == 1:
        left = _arguments(left)[0]
    return tree.text(left) if _is_number(right) and _has_speed(right) and not _is_number(left) else ""


def _has_speed(node: Node | None) -> bool:
    """Whether a number that is not zero stands in it."""
    return any(one.type in NUMBERS and re.search("[1-9]", tree.text(one)) for one in tree.walk(node)) if node else False


def _sets(then: Node, speed: str) -> bool:
    return any(one.type in ("assignment", "assignment_expression") and tree.text(one.child_by_field_name("left")) == speed
               and _has_speed(one.child_by_field_name("right")) for one in tree.walk(then))


def _goes_on(speed: str, cut: Node, root: Node) -> bool:
    """Whether the file reads the speed again below the place that cuts it."""
    name = re.search(r"\w*$", re.sub(r"\[[^]]*\]|\W+$", "", speed))[0]  # speed of self.speed[0]
    return name != "" and any(one.start_byte > cut.end_byte and one.type in NAMES and not _is_written(one)
                              for one in switches.words(name, root))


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
