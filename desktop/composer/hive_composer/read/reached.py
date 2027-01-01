"""Whether something that a launch file builds also gets to what the file gives back. Read from the text, nothing is run.

Seen: it stands in a `return` of a function that gets there itself, is handed to `add_action`, or is put into a variable
from which it gets there. Names count within one function. Anything else, such as an action that is only stored, held by a name that is
set again or by a list that something is taken out of, or built by a function that is called twice, is not seen, and what is not seen is asked about and never taken as started."""

from tree_sitter import Node

from . import tree

START = "generate_launch_description"
ADDS = ("add_action", "add_entity")
COLLECTS = ("append", "extend", "insert")
TAKES = ("remove", "pop", "clear")
MODULE = (0, "")


class Reached:
    def __init__(self, root: Node):
        self.functions = {tree.text(node.child_by_field_name("name")) for node in tree.walk(root)
                          if node.type == "function_definition"}
        # a file without this function is a piece of one, and what it gives back cannot be told from it
        self.judged = START in self.functions
        self.own: set = set()  # (function, name) of each variable that a function sets itself
        self.lost: set = set()  # start of each value that a later one replaces before it is used
        self._variables(root)
        into: dict = {}  # a variable or function: those that get there when it does
        cut: set = set()  # variables of which not everything is used
        calls: dict = {}
        for node in tree.walk(root):
            if node.type != "identifier" or _is_target(node) or _names_a_function(node):
                continue
            name = tree.text(node)
            source = ("fn", name) if name in self.functions else self._key(node, name)
            if name in self.functions and node.parent.type == "call":
                calls[name] = calls.get(name, 0) + 1
            if _takes_a_part(node):
                cut.add(source)
            targets = self._goes(node)
            if name in self.functions and node.parent.type == "call":  # it can put things into what it is handed
                targets = targets | {self._key(one, tree.text(one)) for one in
                                     tree.walk(node.parent.child_by_field_name("arguments")) if one.type == "identifier"}
            for target in targets:
                into.setdefault(target, []).append(source)
        self.twice = {name for name, count in calls.items() if count > 1}
        self.live: set = set()
        live = [("fn", START), ("always", "")]
        while live:
            key = live.pop()
            if key not in self.live and key not in cut:
                self.live.add(key)
                live += into.get(key, [])

    def __call__(self, node: Node) -> bool:
        if _around(node)[1] in self.twice:
            return False
        return not self.judged or bool(self.live.intersection(self._goes(node)))

    def _variables(self, root: Node) -> None:
        values: dict = {}  # variable: (value, block) it is given outside of a loop, in the order of the file
        for node in tree.walk(root):
            if node.type == "identifier" and _is_target(node) or node.type == "identifier" and node.parent.type == "parameters":
                self.own.add((_function(node), tree.text(node)))
            if node.type == "assignment" and node.child_by_field_name("left").type == "identifier" and not _in_loop(node):
                right = node.child_by_field_name("right")
                if right is not None:
                    name = tree.text(node.child_by_field_name("left"))
                    values.setdefault((_function(node), name), []).append((right, _block(node)))
        for (_, name), given in values.items():
            for place, (value, block) in enumerate(given[:-1]):
                later = given[place + 1:]
                # only a value set in the same block, or around it, surely replaces it: if and else both stay
                if not any(_inside(block, one) for _, one in later):
                    continue
                if not any(one.type == "identifier" and tree.text(one) == name for part, _ in later for one in tree.walk(part)):
                    self.lost.add(value.start_byte)

    def _key(self, node: Node, name: str) -> tuple:
        around = node
        while scope := _function(around):  # a function inside another one sees its names
            if (scope, name) in self.own:
                return (scope, name)
            while around.type != "function_definition":
                around = around.parent
            around = around.parent
        return (MODULE[0], name)

    def _goes(self, node: Node) -> set:
        """What it gets into: a function that gives it back or adds it, or a variable."""
        here = node
        while parent := here.parent:
            if parent.type in ("return_statement", "yield"):
                return {_around(parent)}
            if parent.type == "call" and here == parent.child_by_field_name("arguments"):
                function = parent.child_by_field_name("function")
                if function.type == "attribute":
                    method = tree.text(function.child_by_field_name("attribute"))
                    if method in ADDS:
                        return {_around(parent)}
                    if method in COLLECTS:
                        return {self._key(parent, name) for name in _names(function.child_by_field_name("object"))}
            if parent.type in ("assignment", "augmented_assignment", "for_statement") and here == parent.child_by_field_name("right"):
                if here.start_byte in self.lost:
                    return set()
                return {self._key(parent, name) for name in _names(parent.child_by_field_name("left"))}
            here = parent
        return set()


def _function(node: Node) -> int:
    """Where the function around a node starts, or 0 for the file itself."""
    while node := node.parent:
        if node.type == "function_definition":
            return node.start_byte + 1
    return MODULE[0]


def _block(node: Node) -> Node:
    while node.type not in ("block", "module") and node.parent:  # a file that is no Python has no module
        node = node.parent
    return node


def _inside(inner: Node, outer: Node) -> bool:
    return outer.start_byte <= inner.start_byte and inner.end_byte <= outer.end_byte


def _around(node: Node) -> tuple:
    while node := node.parent:
        if node.type == "function_definition":
            return ("fn", tree.text(node.child_by_field_name("name")))
    return ("always", "")


def _in_loop(node: Node) -> bool:
    while node := node.parent:
        if node.type in ("for_statement", "while_statement"):
            return True
    return False


def _is_target(node: Node) -> bool:
    parent = node.parent
    return parent.type in ("assignment", "for_statement") and parent.child_by_field_name("left") == node


def _takes_a_part(node: Node) -> bool:
    """`nodes[:1]`, `nodes['a']`, `nodes.pop()` or `del nodes`."""
    parent = node.parent
    if parent.type == "subscript":
        return parent.child_by_field_name("value") == node and not _is_target(parent)
    if parent.type == "attribute" and parent.child_by_field_name("object") == node:
        return tree.text(parent.child_by_field_name("attribute")) in TAKES
    return parent.type == "delete_statement"


def _names_a_function(node: Node) -> bool:
    return node.parent.type == "function_definition" and node.parent.child_by_field_name("name") == node


def _names(node: Node) -> set:
    """nodes of `nodes`, `nodes["a"]` or `a, nodes`."""
    if node.type == "identifier":
        return {tree.text(node)}
    if node.type in ("subscript", "attribute"):
        return _names(node.named_children[0])
    return {name for one in node.named_children for name in _names(one)}
