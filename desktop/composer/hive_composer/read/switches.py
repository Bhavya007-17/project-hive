"""The `if`s that one setting of the node decides alone, and the names that one gives alone, Python and C++ alike. What the
files say about that setting then answers them, and nobody is asked. Nothing is run.

Each answer is the careful one: a variable that something else may write, or that may still hold its start value, settles
nothing."""

import re
from functools import lru_cache

from tree_sitter import Node

from . import runs, tree
from .code import File
from .items import Switch

ALONE = re.compile(r"(!\s*|not\s+)?(?:(this\s*->|self\.)\s*)?([A-Za-z_]\w*)")
DECIDES = ("if_statement", "elif_clause", "conditional_expression", "switch_statement", "while_statement", "for_statement")
LOOPS = ("for_statement", "for_range_loop", "while_statement", "do_statement")
BUILT = ("preproc_if", "preproc_ifdef")
WRAPS = ("condition_clause", "parenthesized_expression")
LONG = 80  # characters of a condition
# How the code takes yes or no, or a text, out of what get_parameter and declare_parameter give.
VALUES = (".as_bool()", ".get_value<bool>()", ".get_parameter_value().bool_value", ".get_parameter_value().get<bool>()",
          ".get<bool>()", ".value", ".as_string()", ".get_value<std::string>()", ".get_parameter_value().string_value",
          ".get_parameter_value().get<std::string>()", ".get<std::string>()")
OWN = ("", "this", "self")
LOGS = re.compile(r"(RCLCPP|RCUTILS|ROS)_(DEBUG|INFO|WARN|ERROR|FATAL)|(std\.)?(to_string|printf)$"
                  r"|create_(publisher|subscription|service|client|server)$")  # what ROS makes only reads its name
LOOKS = ("c_str", "empty", "size", "length")  # methods of a C++ text that write nothing
# Where a variable stands and nothing can write it. A word that stands anywhere else may be written there.
READS = ("condition_clause", "unary_expression", "binary_expression", "conditional_expression", "return_statement", "declaration",
         "field_declaration", "assignment", "assignment_expression", "lambda_capture_specifier", "if_statement", "elif_clause",
         "while_statement", "not_operator", "boolean_operator", "comparison_operator", "keyword_argument", "interpolation",
         "list", "tuple", "pair", "expression_list")
# Ways to write a member of a Python object without its name in the code.
BY_NAME = re.compile(rb"\bsetattr\(\s*self\b|\bself\.__dict__|\bvars\(self\)")
# A setting that a command in a script or other code gives. Which node gets it is not worked out.
GIVEN = re.compile(rb"""[\s"'>](?:-p|--param)["'\s,]+(?:[\w/]+:)?([\w.]+):=|"""
                   rb"""\b(?:Parameter\s*\w*|append_parameter_override)\s*[({]\s*(?:name\s*=\s*)?["']([\w.]+)["']\s*,""")
OVERRIDES = re.compile(rb"\bparameter_overrides\s*\(([^;]*)")
CLASS = re.compile(rb"\b(?:class|struct)\s+([^;{}()]*?:[^;{}]*?)\{|\bclass\s+(\w+\s*\([^)]*\))\s*:")
# What a statement may be made of and still run each time that its block does.
PLAIN = ("expression_statement", "assignment", "assignment_expression", "declaration", "init_declarator", "call",
         "call_expression", "argument_list", "initializer_list", "field_expression", "attribute", "field_initializer",
         "field_initializer_list", "condition_clause", "parenthesized_expression", "unary_expression", "not_operator")


def around(call: Node, file: File, beside: list[File], read_literal) -> tuple[tuple[Switch, ...], str]:
    """The `if`s around a call that a setting decides alone, from the inside out, and the next condition around them.

    `beside` holds the files of the same package and language."""
    found, node = [], call
    while near := _near(node, call):
        words, node, asked, holds = near
        written = tree.text(asked).strip("() ")[:LONG] if asked else ""
        said = ALONE.fullmatch(written)
        setting = _setting(said[3], bool(said[2]), node, file, beside, read_literal) if said else ""
        if not setting:
            return tuple(found), words
        found.append(Switch(written, setting, holds != bool(said[1])))
    return tuple(found), ""


def needs(call: Node) -> tuple[list[str], list[str]]:
    """What must hold inside its function for a call to run: the conditions around it, from the inside out, and that each
    `return` in front of it did not happen. What ends the whole program counts for nothing: then nobody asks."""
    near, node, returns = [], call, []
    while node and (found := _near(node, call)):
        near.append(found[0])
        node = found[1]
    for one in runs.leaving(call):
        words, asked, holds = _returned(one) if one.type == "return_statement" else ("", None, False)
        if words and words not in returns and not (asked and _not_there_yet(asked, holds, call)):
            returns.append(words)
    return near, returns


def _near(node: Node, call: Node) -> tuple[str, Node | None, Node | None, bool] | None:
    """The nearest thing around it that decides whether the call runs: that in words, where to look for the next one, and for
    a plain `if` also its condition and whether the call runs when that holds."""
    while words := tree.condition(node):
        if words.startswith("#"):
            return f"#else of {words}" if _in_else(node, words) else words, None, None, True
        inside = node
        while node.parent.type not in DECIDES:
            node = node.parent
        part, node = node, node.parent
        asked, holds = _side(node, part)
        if holds is None:  # in the condition itself: only what stands left of it there decides
            if words := _left(inside, node):
                return words, node, None, True
        elif asked is None or not _not_there_yet(asked, holds, call):
            plain = node.type == "if_statement" and (holds or not any(one.type == "elif_clause" for one in node.children))
            known = asked is None or holds and node.type not in ("elif_clause", "conditional_expression")
            return words if known else _says(asked, holds), node, asked if plain else None, holds
    return None


def _side(fork: Node, part: Node) -> tuple[Node | None, bool | None]:
    """The condition of an `if` or a loop, and whether this part of it runs when that holds. None: it is no such part."""
    asked, other = fork.child_by_field_name("condition"), fork.child_by_field_name("alternative")
    if fork.type == "conditional_expression" and asked is None:  # `a if b else c` of Python
        first, asked, _ = fork.named_children
        return asked, None if part == asked else part == first
    if part.type == "else_clause" and (others := [one for one in fork.children if one.type == "elif_clause"]):
        return others[-1].child_by_field_name("condition"), False
    if part in (fork.child_by_field_name("consequence"), fork.child_by_field_name("body")):
        return asked, True
    return asked, False if asked and (part.type in ("else_clause", "elif_clause") or part == other) else None


def _left(node: Node, fork: Node) -> str:
    """a of `if (a && call())`, and !a of `if (a || call())`."""
    while node != fork:
        around = node.parent
        if around.type in ("binary_expression", "boolean_operator") and node == around.child_by_field_name("right"):
            sign = tree.text(around.child_by_field_name("operator"))
            if sign in ("&&", "and", "||", "or"):
                return _says(around.child_by_field_name("left"), sign in ("&&", "and"))
        node = around
    return ""


def _says(asked: Node, holds: bool) -> str:
    """A condition in words, or that it does not hold."""
    while asked.type in WRAPS and len(asked.named_children) == 1:
        asked = asked.named_children[0]
    if holds:
        return tree.text(asked)[:LONG]
    if _turned(asked):
        return _says(asked.named_children[-1], True)
    words, no = tree.text(asked)[:LONG], "not " if _root(asked).type == "module" else "!"
    return f"{no}({words})" if asked.type in ("binary_expression", "boolean_operator", "comparison_operator", "assignment_expression",
                                              "condition_clause", "conditional_expression") else no + words


def _turned(asked: Node) -> bool:
    return asked.type == "not_operator" or asked.type == "unary_expression" and tree.text(asked).startswith("!")


def _in_else(node: Node, words: str) -> bool:
    """Whether it stands in the #else of the block that begins with these words."""
    while node.parent:
        if node.parent.type in BUILT and "".join(tree.text(node.parent).partition("\n")[0].split()).startswith("".join(words.split())):
            return node.type in ("preproc_else", "preproc_elif")
        node = node.parent
    return False


@lru_cache(maxsize=1024)
def _returned(one: Node) -> tuple[str, Node | None, bool]:
    """How it reads that this `return` did not happen. When one condition decides that alone, also that, and what it is then."""
    asked, node = [], one
    while (around := node.parent) and around.type not in ("function_definition", *runs.LAMBDAS):
        if around.type == "catch_clause" or around.type in BUILT and tree.dead(one):
            return "", None, False
        if around.type in (*LOOPS, *BUILT, "switch_statement"):
            return f"no return in {tree.text(around).partition(chr(10))[0].partition('{')[0].strip()[:LONG]}", None, False
        if around.type in DECIDES:
            words, holds = _side(around, node)
            asked += [(words, holds)] if holds is not None else []
        node = around
    if len(asked) == 1:
        words, holds = asked[0]
        return _says(words, not holds), words, not holds
    said = [f"({words})" if "||" in words else words for words in (_says(*one) for one in reversed(asked))]
    return f"!({' && '.join(said)})" if said else "", None, False


def _not_there_yet(asked: Node, holds: bool, call: Node) -> bool:
    """`if (!has_parameter("x")) declare_parameter("x", 1)`: after it the setting is there either way."""
    if _called(call)[1] != "declare_parameter":
        return False
    while asked.type in (*WRAPS, "unary_expression", "not_operator", "identifier") and (asked.named_children or asked.type == "identifier"):
        holds ^= _turned(asked)
        asked = _once(asked) if asked.type == "identifier" else asked.named_children[0]
        if asked is None or not asked.text:  # `if (!)` of broken code
            return False
    what = _first(call)
    if holds or asked.type not in runs.CALL or _first(asked) != (what[0], "has_parameter", what[2]):
        return False
    function = tree.function(call)
    for at in re.finditer(re.escape(what[2].encode()), function.text[:call.start_byte - function.start_byte]):
        one = function.descendant_for_byte_range(function.start_byte + at.start(), function.start_byte + at.end())
        while one and one.type not in runs.CALL:
            one = one.parent
        if one and _first(one) == what:
            return False
    return True


@lru_cache(maxsize=1024)
def _once(variable: Node) -> Node | None:
    """What a variable of a C++ function holds when nothing writes it after that."""
    name, function = tree.text(variable), tree.function(variable)
    made = [one.parent.child_by_field_name("value") for one in words(name, function)
            if one.parent.type == "init_declarator" and one == one.parent.child_by_field_name("declarator")]
    return made[0] if len(made) == 1 and not _uses(name, set(), function, lambda one: (False, None)) else None


def _first(call: Node) -> tuple[str, str, str]:
    """The object, the name and the first argument of a call."""
    listed = call.child_by_field_name("arguments")
    given = [one for one in listed.named_children if one.type != "comment"] if listed else []
    return *_called(call), tree.text(given[0]) if given else ""


def names(name: Node, call: Node, file: File, beside: list[File], read_literal) -> str:
    """The setting of this node whose value the name in a call surely is, or ""."""
    if direct := _value(name, read_literal):
        return direct[1] if _declared(call, file, *direct, read_literal) else ""
    said = ALONE.fullmatch(tree.text(name))
    return _setting(said[3], bool(said[2]), call, file, beside, read_literal) if said and not said[1] else ""


def given(files: list[tuple[File, str]]) -> list[str]:
    """The names of all settings that a command or a piece of code gives to some node."""
    return sorted({(one[0] or one[1]).decode() for file, kind in files if kind not in ("launch", "document", "binary")
                   or kind == "launch" and b"ExecuteProcess" in file.data for one in (*GIVEN.findall(file.data), *(
                       (name, b"") for words in OVERRIDES.findall(file.data) for name in re.findall(rb'\{\s*"([\w.]+)"\s*,', words)))})


def _setting(variable: str, member: bool, fork: Node, file: File, beside: list[File], read_literal) -> str:
    """The setting that gives this variable every value it has at this `if` or call, or ""."""
    method, root = tree.function(fork), _root(fork)
    member = member or root.type != "module" and not any(
        one.parent.type in ("init_declarator", "declaration") for one in words(variable, method))
    own = runs.class_of(method) if member else ""
    places, family = [method], set()
    if member:
        others = [one for one in beside if one is not file and variable.encode() in one.data]
        if not own or any(BY_NAME.search(one.data) for one in (file, *others)):
            return ""
        parser = tree.PYTHON if root.type == "module" else tree.CPP
        places, family = [root, *(parser.parse(one.data).root_node for one in others)], _family(own, [file, *beside])
    uses = [use for place in places for use in _uses(variable, family, place, read_literal)]
    settings = {setting for setting, _ in uses}
    if len(settings) != 1 or None in settings or not _declared(fork, file, *min(settings), read_literal):
        return ""
    order = _Order(root, own)
    return min(settings)[1] if any(order.before(node, fork) for _, node in uses if _root(node) == root) else ""


def words(word: str, place: Node):
    """The smallest piece of the code at each place where the word stands."""
    for one in re.finditer(rb"\b%b\b" % word.encode(), place.text):
        yield place.descendant_for_byte_range(place.start_byte + one.start(), place.start_byte + one.end())


def _root(node: Node) -> Node:
    while node.parent:
        node = node.parent
    return node


def _family(own: str, files: list[File]) -> set[str]:
    """The class itself, those it is made from and those made from it: each may write its members."""
    found = {own}
    for file in files:
        for words in CLASS.findall(file.data):
            names = re.findall(r"\w+", b" ".join(words).decode("utf-8", errors="replace"))
            found.update(names if own in names else ())
    return found


def _uses(variable: str, family: set[str], place: Node, read_literal) -> list[tuple]:
    """Each place that writes the variable: (the node object and the name of the setting it gets there, where), and (None, where)
    for a place where it may get anything else. With a family it is a member of a class, and without one it is of a function."""
    found, python = [], _root(place).type == "module"
    for at in words(variable, place):
        if at.type not in ("identifier", "field_identifier"):
            continue
        of = {"attribute": "object", "field_expression": "argument"}.get(at.parent.type)
        owner = at.parent.child_by_field_name(of) if of else None
        bare = owner is None or owner == at
        named = bare and at.type == "identifier" and python and at.parent.type != "function_definition"
        if family and named or not family and not bare:
            continue  # another variable of the same name
        mine = bare or tree.text(owner) in OWN
        setting = _given(at if bare else at.parent, read_literal)
        if setting != () and not (family and mine and _class_at(at) not in family):
            found.append((setting if mine else None, at))
    return found


def _class_at(node: Node) -> str:
    function = tree.function(node)
    if function.type == "function_definition":
        return runs.class_of(function)
    while node and node.type not in runs.CLASSES:
        node = node.parent
    return tree.text(node.child_by_field_name("name")) if node and node.child_by_field_name("name") else ""


def _given(variable: Node, read_literal) -> tuple | None:
    """The setting whose value the variable gets here, () when it gets a start value or is only read, None for anything else."""
    while variable.parent.type == "parenthesized_expression":
        variable = variable.parent
    parent = variable.parent
    if parent.type in ("assignment", "assignment_expression") and variable == parent.child_by_field_name("left"):
        plain = tree.text(parent.child_by_field_name("operator") or parent.children[1]) in ("=", ":")
        value = parent.child_by_field_name("right")
        return _value(value, read_literal) if plain and value else () if plain else None
    if parent.type == "init_declarator":
        if variable == parent.child_by_field_name("declarator"):
            return _value(parent.child_by_field_name("value"), read_literal) or ()
        return () if parent.child_by_field_name("declarator").type == "identifier" else None  # a reference may write it
    if parent.type == "field_initializer":
        return _value(parent.named_children[-1], read_literal) or ()
    if parent.type == "argument_list":
        return _handed(variable, parent, read_literal)
    if parent.type == "attribute":  # a text and a yes or no of Python cannot be changed in place
        return ()
    if parent.type == "field_expression" and tree.text(parent.child_by_field_name("field")) in LOOKS:
        return ()
    if parent.type == "binary_expression" and tree.text(parent.child_by_field_name("operator")) == ">>":
        return None
    if parent.type == "return_statement" and (made := tree.function(parent).child_by_field_name("declarator")):
        return () if made.type != "reference_declarator" else None
    return () if parent.type in READS else None


def _handed(variable: Node, listed: Node, read_literal) -> tuple | None:
    """A variable among the arguments of a call. In Python a call cannot write it, and in C++ it can."""
    call = listed.parent
    if call.type == "call":
        return ()
    if call.type != "call_expression":
        return None
    given = [one for one in listed.named_children if one.type != "comment"]
    if _called(call)[1] == "get_parameter" and len(given) == 2 and variable == given[1]:
        return _named(call, read_literal)
    return () if LOGS.match(_called(call)[1]) else None


def _value(value: Node | None, read_literal) -> tuple | None:
    """The setting whose value this is: get_parameter("x").as_bool(), declare_parameter("x", true)."""
    if value and value.type in ("initializer_list", "argument_list") and len(value.named_children) == 1:
        value = value.named_children[0]
    if value and value.type == "call" and _called(value) == ("", "bool"):
        value = value.child_by_field_name("arguments").named_children[0]
    call = value
    while call and not (call.type in runs.CALL and _called(call)[1] in ("get_parameter", "declare_parameter")):
        call = call.children[0] if call.children else None
    if not call:
        return None
    rest = "".join(tree.text(value)[len(tree.text(call)):].split())
    whole = not rest and call.type == "call_expression" and _called(call)[1] == "declare_parameter"
    return _named(call, read_literal) if whole or rest in VALUES else None


def _called(call: Node) -> tuple[str, str]:
    """The object and the name of what is called. "" is the node itself."""
    words = "".join(tree.text(call.child_by_field_name("function")).split()).partition("<")[0]
    owner, _, name = words.replace("->", ".").replace("::", ".").rpartition(".")
    return "" if owner in OWN else owner, name


def _named(call: Node, read_literal) -> tuple | None:
    given = [one for one in call.child_by_field_name("arguments").named_children if one.type != "comment"]
    name = read_literal(given[0])[1] if given else None
    return (_called(call)[0], name) if isinstance(name, str) and name else None


def _declared(place: Node, file: File, owner: str, name: str, read_literal) -> bool:
    """Whether this file declares the setting on the same node. Without that, its default is not the one in the facts."""
    family = _family(_class(place), [file])
    return any(one.type in runs.CALL and _called(one)[0] == owner and _called(one)[1] in ("declare_parameter", "declare_parameters")
               and any(read_literal(word)[1] == name for word in tree.walk(one.child_by_field_name("arguments")))
               and (owner or _class(one) in family) for one in tree.walk(_root(place)))


def _class(place: Node) -> str:
    """The class in whose code a place stands, or ""."""
    function = tree.function(place)
    return runs.class_of(function if function.parent else place)


class _Order:
    """What surely ran before a place of a class. `own` is "" for a variable of a function: then only that function counts."""

    def __init__(self, root: Node, own: str):
        self.own = own
        methods = [one for one in tree.walk(root) if own and one.type == "function_definition" and runs.class_of(one) == own]
        names = [runs.name_of(one) for one in methods]
        self.named = {name: one for name, one in zip(names, methods) if names.count(name) == 1}
        self.mentions = [one for one in tree.walk(root) if one.type in ("identifier", "field_identifier")
                         and tree.text(one) in self.named and tree.function(one) in methods
                         and one.parent.type not in ("function_declarator", "qualified_identifier", "function_definition")]

    def before(self, write: Node, place: Node, seen: tuple = ()) -> bool:
        """Whether each way to the place goes through this write first."""
        function = tree.function(place)
        for step in self._steps(write, function, ()):
            block = _block(step)
            if block and step.end_byte <= place.start_byte and block.start_byte <= place.start_byte < block.end_byte:
                return True
        name = runs.name_of(function) if self.own else ""
        if name not in self.named or name == self.own or name in seen:
            return False
        calls = [one for one in self.mentions if tree.text(one) == name]
        if calls:
            return all(self.before(write, one, (*seen, name)) for one in calls)
        return self._does(write, self.named.get(self.own), ())  # something outside calls it, and the constructor ran by then

    def _does(self, write: Node, function: Node | None, seen: tuple) -> bool:
        """Whether the write has surely run when this function is through."""
        return function is not None and any(
            _block(step) == function.child_by_field_name("body") and not any(runs.leaving(step))
            for step in self._steps(write, function, seen))

    def _steps(self, write: Node, function: Node, seen: tuple) -> list[Node]:
        """The write itself, and each call in the function that surely does it."""
        name = runs.name_of(function) if self.own else ""
        return [one for one in (write, *self.mentions) if tree.function(one) == function and (
            one == write or _is_called(one) and name not in seen and self._does(write, self.named[tree.text(one)], (*seen, name)))]


def _is_called(name: Node) -> bool:
    node = name.parent if name.parent.type in ("attribute", "field_expression") else name
    return node.parent.type in runs.CALL and node == node.parent.child_by_field_name("function") and (
        node == name or tree.text(node.named_children[0]) in OWN)


def _block(node: Node) -> Node | None:
    """The block in which this runs each time that the block does. None: something else decides it too."""
    while (parent := node.parent) and (
            parent.type in PLAIN or parent.type == "if_statement" and node == parent.child_by_field_name("condition")):
        node = parent
    if node.parent and node.parent.type == "function_definition":  # the list in front of the body of a constructor
        return node.parent.child_by_field_name("body")
    return node.parent if node.parent and node.parent.type in runs.BLOCKS else None
