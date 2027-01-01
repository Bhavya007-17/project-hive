"""What surely runs in a file of a program, Python and C++ alike, and what a field holds when a call sends it. Nothing is run.

Each answer is the careful one: what is not plain counts as not sure."""

import re
from functools import lru_cache

from tree_sitter import Node

from . import tree

CALL = ("call", "call_expression")
WRITES = ("assignment", "assignment_expression", "augmented_assignment")
EMPTY = re.compile(r"^[\w.:]*\b[A-Z]\w*(\(\)|\{\})$")  # Image()
BLOCKS = ("block", "compound_statement", "module")
CLASSES = ("class_definition", "class_specifier", "struct_specifier")
LAMBDAS = ("lambda", "lambda_expression")
LEAVES = ("return_statement", "raise_statement", "throw_statement")
LEAVING_CALL = re.compile(r"\b(exit|_exit|quit|abort)$")
# What stands in one of these runs only sometimes, beside what tree.condition sees.
MAYBE = ("except_clause", "except_group_clause", "catch_clause", "case_clause", "else_clause", "list_comprehension",
         "set_comprehension", "dictionary_comprehension", "generator_expression")
# The calls that start the function that they get. One that waits for a request, as a service does, may never start it.
STARTS = re.compile(r"timer|subscription|subscriber|\bThread$")


def never(node: Node) -> bool:
    """Whether it stands in `#if 0` or in `if False:`, or behind a `return` or a `raise` of the same block."""
    if tree.dead(node) or any(block and one.end_byte <= node.start_byte and block.start_byte <= node.start_byte < block.end_byte
                              for one, _, block in _leaves(tree.function(node))):
        return True
    while (parent := node.parent) and parent.type != "function_definition":
        decides = parent.child_by_field_name("condition") if parent.type in ("if_statement", "while_statement") else None
        if decides and node == parent.child_by_field_name("consequence") and tree.text(decides).strip("() ") in ("False", "false", "0"):
            return True
        node = parent
    return False


def otherwise(node: Node) -> bool:
    """Whether the nearest `if` around it runs it when its condition does not hold."""
    while (parent := node.parent) and parent.type not in ("for_statement", "while_statement", "switch_statement", "function_definition"):
        if parent.type == "if_statement":
            return node != parent.child_by_field_name("consequence")
        node = parent
    return False


def always(node: Node) -> bool:
    """Whether it runs each time that the function around it does."""
    if never(node) or tree.condition(node) or any(leaving(node)):
        return False
    while (parent := node.parent) and parent.type != "function_definition":
        decides = parent.type == "boolean_operator" or parent.type == "binary_expression"
        if parent.type in MAYBE or decides and node != parent.child_by_field_name("left"):
            return False
        if parent.type in LAMBDAS and not _handed_over(parent):
            return False
        node = parent
    return True


def leaving(node: Node):
    """Each thing in front of it that may leave the function, or the lambda, in which it stands."""
    for one, around, _ in _leaves(tree.function(node)):
        if one.end_byte <= node.start_byte and around.end_byte >= node.end_byte:
            yield one


@lru_cache(maxsize=8)
def _leaves(function: Node) -> list[tuple[Node, Node, Node | None]]:
    """Each thing in it that leaves it: that, the function or the lambda that it leaves, and the block that it always ends."""
    found = []
    for one in tree.walk(function):
        if one.type in LEAVES or one.type in CALL and LEAVING_CALL.search(_called(one)):
            around, whole = one, one.parent if one.parent and one.parent.type == "expression_statement" else one
            while around.parent and around.type not in ("function_definition", *LAMBDAS):
                around = around.parent
            found.append((one, around, whole.parent if whole.parent and whole.parent.type in BLOCKS else None))
    return found


def _called(call: Node) -> str:
    return tree.text(call.child_by_field_name("function")).partition("<")[0]


def _handed_over(node: Node) -> bool:
    """Whether a timer, a subscription or a thread gets this function: then it runs."""
    while (node := node.parent) and node.type not in (*BLOCKS, *LAMBDAS):
        if node.type in CALL and STARTS.search(_called(node)):
            return True
    return False


def class_of(function: Node) -> str:
    """The class of a function: the one around it, or Own of `void Own::tick()`."""
    outside = _declared(function).rpartition("::")[0].rpartition("::")[2]
    while not outside and (function := function.parent):
        if function.type in CLASSES and function.child_by_field_name("name"):
            return tree.text(function.child_by_field_name("name"))
    return outside


def _declared(function: Node) -> str:
    """Own::tick of `void Own::tick()`, and tick of `def tick(self)`."""
    name = function.child_by_field_name("name") or function.child_by_field_name("declarator")
    return tree.text(name).partition("(")[0].strip("*& ") if name else ""


def name_of(function: Node) -> str:
    """The name by which other code starts it. A constructor has that of its class."""
    name = _declared(function).rpartition("::")[2]
    return class_of(function) if name == "__init__" else name


def running(root: Node, beside: list[Node]) -> set[int]:
    """The functions of a file that surely run when those with the nodes `beside` in them do: these, when it is one, the
    constructor of their class, main, and each one that one of these always calls or hands to a timer.

    Two functions with one name are not told apart, so a call of that name starts none of them."""
    functions = [one for one in tree.walk(root) if one.type == "function_definition"]
    named: dict[str, list[Node]] = {}
    for one in functions:
        named.setdefault(name_of(one), []).append(one)
    around = {one.id: one for one in map(tree.function, beside)}
    sure = {root.id, *(around if len(around) == 1 else ())}
    sure |= {one.id for name in ("main", *map(class_of, around.values())) for one in named.get(name, []) if name}
    uses = [one for one in tree.walk(root) if one.type in ("identifier", "field_identifier")
            and len(named.get(tree.text(one), [])) == 1 and _starts(one) and always(one)]
    while more := {named[tree.text(one)][0].id for one in uses if tree.function(one).id in sure} - sure:
        sure |= more
    return sure


def _starts(name: Node) -> bool:
    """Whether the function of this name is called here, or handed over to what calls it."""
    node = name
    while node.parent and node.parent.type not in CALL and node.parent.end_byte == name.end_byte:
        node = node.parent  # self.send, this->send, &Own::send
    called = node.parent and node.parent.type in CALL and node == node.parent.child_by_field_name("function")
    return bool(called) or _handed_over(name)


def last_write(field: str, call: Node, place: Node) -> tuple[Node | None, bool]:
    """What last writes to `message.field` in this place before the call, and whether the field surely holds that then.

    A write to the message, or to its header, writes over the field too."""
    writes = [one for one in writes_to(field, place) if one.end_byte <= call.start_byte]
    return (writes[-1], exact(writes[-1], field) and _surely(writes[-1], call)) if writes else (None, True)


def held(field: str, call: Node, place: Node) -> tuple[list[Node], bool]:
    """The writes of which one may still stand in `message.field` at the call, the last one first, and whether one surely does.

    A message that is made new and empty there holds none of them."""
    could = []
    for write in reversed([one for one in writes_to(field, place) if one.end_byte <= call.start_byte]):
        sure = _surely(write, call)
        if sure and not exact(write, field) and EMPTY.search(tree.text(write.child_by_field_name("right"))):
            return could, False
        could.append(write)
        if sure:
            return could, True
    return could, False


def _surely(write: Node, call: Node) -> bool:
    """Whether each way to the call goes through this write before it."""
    block = _block(write)
    return block is not None and block.start_byte <= call.start_byte < block.end_byte


def member_write(field: str, root: Node) -> Node | None:
    """What a member holds that only one function fills, each time that function runs. None: that is not plain."""
    writes = writes_to(field, root)
    plain = len({tree.function(one).id for one in writes}) == 1 and exact(writes[-1], field) and always(writes[-1])
    return writes[-1] if plain else None


def writes_to(field: str, place: Node) -> list[Node]:
    """The writes to `message.field`, and those to the message or to a part of it that holds the field."""
    return [one for one in tree.walk(place) if one.type in WRITES and one.child_by_field_name("right")
            and any(f"{field}.".startswith(f"{name}.") for name in names(one)) and not never(one)]


def names(write: Node) -> list[str]:
    """The names that it writes: two for `t, u = a, b`."""
    left = write.child_by_field_name("left")
    names = [] if left is None else left.named_children if left.type in ("pattern_list", "tuple_pattern", "list_pattern") else [left]
    return [tree.text(one).replace("->", ".") for one in names]


def exact(write: Node, field: str) -> bool:
    adds = write.child_by_field_name("operator")  # += leaves a word that stands nowhere
    return names(write) == [field] and write.type != "augmented_assignment" and (adds is None or tree.text(adds) == "=")


def _block(write: Node) -> Node | None:
    """The block, or the `#if` block, that this write belongs to: what stands behind it in there runs only after it. None: it
    is a part of something else, such as an `if` without a block."""
    node = write
    while node.parent and node.type not in ("expression_statement", *BLOCKS):
        node = node.parent
    block = node.parent if node.type == "expression_statement" else None
    while block and block.type in BLOCKS and block.parent and block.parent.type in ("with_statement", *BLOCKS):
        block = block.parent if block.parent.type in BLOCKS else block.parent.parent
    return block if block and (block.type in BLOCKS or block.type.startswith("preproc_")) else None
