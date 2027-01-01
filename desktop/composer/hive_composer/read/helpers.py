"""Functions of the code that make a topic, a service, an action or a setting with a name that they are given. Each call of
one is read as if what it makes stood at that place. C++ only, and nothing is run.

A call means the function that C++ finds for it: one that its file sees, which is the file itself and all that it includes,
looked up by its full scope from the inside out. Where that leaves two functions that would make different things, or one
without its body, it makes nothing here, and the place in the function stays a question."""

import math
import posixpath
import re
from collections import Counter
from dataclasses import dataclass, field, replace

from tree_sitter import Node, Query, QueryCursor

from . import cpp, runs, switches, tree
from .code import File

INCLUDE = re.compile(rb'^[ \t]*#[ \t]*include[ \t]*[<"]([^>"\n]+)[>"]', re.M)
RENAMED = re.compile(rb"\bnamespace\s+(\w+)\s*=")
BRINGS = re.compile(rb'^[ \t]*#[ \t]*include[ \t]*[<"](\w+)/(msg|srv|action)/(\w+)\.h(?:pp)?[>"]', re.M)
GROUPS = ("msg", "srv", "action")
EXPORT = re.compile(rb"\b((?:class|struct)\s+)([A-Z][A-Z0-9_]*)(?=\s+\w+\s*(?:final\s*)?[:{])")  # OWN_PUBLIC of `class OWN_PUBLIC N {`
SCOPES = Query(tree.CPP.language, """[(class_specifier body: (_)) (struct_specifier body: (_)) (alias_declaration)
                                      (type_definition type: (qualified_identifier)) (using_declaration)
                                      (namespace_definition) (namespace_alias_definition)] @scope""")
CLASSES = ("class_specifier", "struct_specifier")
TYPES = ("type_identifier", "qualified_identifier", "template_type")
DEFINES = ("function_definition", "declaration", "field_declaration")
GIVEN = ("parameter_declaration", "optional_parameter_declaration")
VARIABLES = (*GIVEN, "init_declarator", "declaration", "reference_declarator", "pointer_declarator", "for_range_loop",
             "structured_binding_declarator", "field_declaration")
HANDED = ("pointer_expression", "argument_list", "init_declarator", "assignment_expression", "initializer_list")
MACRO = ("#",)  # the place of a macro
DEEP = 300  # levels of the tree. Each look around a call costs more the deeper it stands
KEPT = 8  # trees
MANY = 20  # functions of one name in one place
WHOLE = re.compile(r"(unsigned|signed)?(?:(u)?int(8|16|32|64)?(?:_t)?|(long|longlong|size_t)(?:int)?|(short)(?:int)?|)")
# What only reads a text that is not const.
READS = re.compile(r"(has|get|set)_parameters?\w*|ParameterValue|Parameter|string|c_str|empty|size|length|find|compare|substr")
SETS = {"init_declarator": "declarator", "for_range_loop": "declarator", "assignment_expression": "left"}
READ_IN = ("return_statement", "conditional_expression", "lambda_capture_specifier", "subscript_argument_list",
           "initializer_list", "condition_clause", "parenthesized_expression", "field_initializer", "unary_expression")


@dataclass(frozen=True)
class Takes:
    """A parameter of a function."""

    name: str
    type: str
    default: Node | None
    const: bool


@dataclass(frozen=True)
class Makes:
    """A call in a function that makes something with a name that the function is given."""

    call: Node
    kind: str  # its template argument, as it is written
    changed: frozenset[str]  # the parameters that may have another value by then
    around: list[str]  # the conditions around it, from the inside out
    returns: list[str]  # that no `return` in front of it happened
    own: frozenset[str]  # the names of the parameters and variables of the function
    source: dict


@dataclass(frozen=True)
class Class:
    """A class, or a short name for one, which counts as a class that is made from it."""

    file: tuple[str, str]  # its input and its name, as everywhere here
    place: tuple[str, ...]  # its full name
    bases: tuple[tuple[str, ...], ...]
    unsure: bool = field(compare=False)  # it is for one type alone, or one of several


@dataclass(frozen=True)
class Function:
    """A function with its body, a line that only declares one, or something else of that name."""

    file: tuple[str, str]
    place: tuple[str, ...]  # the namespaces and classes that it belongs to
    of: Class | None = None
    takes: tuple[Takes, ...] | None = None  # None: any number
    kinds: tuple[str, ...] = ()  # the names of its template parameters
    makes: tuple[Makes, ...] = ()
    body: bool = False
    virtual: bool = False

    def fits(self, count: int) -> bool:
        return self.takes is None or count <= len(self.takes) and all(one.default for one in self.takes[count:])

    def types(self) -> list[str] | None:
        """The types that it takes, without their scopes and without the names of its template parameters."""
        return self.takes and [str(self.kinds.index(one.type)) if one.type in self.kinds else re.sub(r"\w+::|\s", "", one.type)
                               for one in self.takes]


@dataclass(frozen=True)
class Made:
    """One thing that a call of such a function makes, with what the call gives in place of the parameters."""

    call: Node  # in the function
    given: list[Node]
    passed: list[bool]  # which of them stand in the call, and not in the function
    kind: str
    type: str
    source: dict
    condition: str
    each: bool  # the condition is about this call alone
    on: str  # the node that it is made on, or "" for the one that the call stands in
    holder: str  # the member that the function keeps it in
    fixed: dict  # the constants of the package of the function

    def says(self) -> tuple:
        return (cpp.function_of(self.call)[0], [tree.text(one) for one in self.given[:2]], self.passed[:2], self.kind, self.type,
                self.condition, not self.on)


class Helpers:
    """`files` are the C++ files, each with its package. `fixed` has the places of the constants of each package."""

    def __init__(self, files: list[tuple[File, str]], fixed: dict):
        self.fixed = fixed
        self.known: dict[tuple, dict] = {}  # by file: its constants
        self.settled: set[tuple] = set()  # the places in such functions that their calls speak for
        self.calls: dict[tuple, list[Made]] = {}  # (input, file, begin, end): what this call makes
        self.functions: dict[str, list[Function]] = {}
        self.classes: dict[tuple, list[Class]] = {}  # by the full name
        self.spaces: dict[tuple, set] = {(): set()}  # the files that open a namespace
        # The `using` lines of a namespace, a class or one function, and the one name that each brings, or "" for all of them.
        self.uses: dict[tuple, list[tuple]] = {}
        self.variables: set[tuple] = set()  # (input, file, where a function begins, name) of each variable with such a name
        self.open: dict[tuple, int] = {}  # (name, whether of an object): the fewest arguments of a call that is not understood
        self.files = {(file.input, file.name): file for file, _ in files}
        self.packages = {(file.input, file.name): package for file, package in files}
        self.ends: dict[str, list[tuple]] = {}  # the files with this last name
        self.sight: dict[tuple, set | dict] = {}
        self.brings: dict[tuple, set] = {}  # the message types that the #include lines of a file bring
        self.renamed = {name.decode() for file in self.files.values() for name in RENAMED.findall(file.data)}
        self.roots: dict[tuple, Node] = {}
        self.meant: dict[tuple, list[Function]] = {}
        roots, makes = {}, {}
        for key, file in self.files.items():
            self.ends.setdefault(posixpath.basename(file.name), []).append(key)
            if any(word.encode() in file.data for word in cpp.CALLS):
                root = _parse(file)
                if found := _makes(file, root):
                    roots[key], makes[key] = root, found
        self.functions = {name: [] for found in makes.values() for name, _ in found.values()}
        names = {name.encode() for name in self.functions}
        places = {key: found for key, file in self.files.items() if names and (
            found := [one.start() for one in re.finditer(rb"[A-Za-z_]\w*", file.data) if one[0] in names])}
        for key in {other: None for one in places for other in self._sees(one)}:
            root = roots.get(key) or _parse(self.files[key])
            self._scopes(key, root)
            if key in places:
                roots[key] = root
        calls: list[tuple] = []
        for key, found in places.items():
            for at in found:
                self._word(key, roots[key], roots[key].descendant_for_byte_range(at, at), makes.get(key, {}), calls)
        self._settle(calls)

    def made(self, call: Node, file: File) -> list[Made]:
        """What a call makes through a function of the code."""
        return self.calls.get((file.input, file.name, call.start_byte, call.end_byte), [])

    def type_of(self, written: str, call: Node, file: File) -> str:
        """The message type that a call writes in full, or with a short name that the code settles. "" for any other."""
        type_, words = cpp.message_type(written), tuple(re.findall(r"\w+", written))
        if type_ and words[0] not in self.renamed or not words:
            return type_
        key = file.input, file.name
        root = self._root(key)
        above = _above(root, root.descendant_for_byte_range(call.start_byte, call.end_byte))
        if len(above) > DEEP or any(words[0] in _template(one) for one in above):
            return ""
        for other in self._alone(key) - self.brings.keys():
            self._scopes(other, self._root(other))
        inside = _inside(above)
        return self._short(words, self._place(above, key), key, (*key, inside.start_byte) if inside else ())

    def _short(self, words: tuple, place: tuple, key: tuple, begins: tuple = (), deep: int = 0) -> str:
        """The message type that these words mean there. C++ looks from the inside out, and the first place that has them counts."""
        full = "/".join(words) if len(words) == 3 and words[1] in GROUPS else ""
        if full and words[0] not in self.renamed:
            return full
        for level in range(len(place), -1, -1) if words and deep < 5 else ():
            here = place[:level]
            of = self._class(here, key)
            for scope in [one.place for one in self._line(of)] if of else [here]:
                found = {self._short(*one, deep=deep + 1) for one in self._meanings(words, scope, key, begins if level == len(place) else ())}
                if found:
                    return found.pop() if len(found) == 1 else ""
        return full

    def _meanings(self, words: tuple, here: tuple, key: tuple, begins: tuple) -> list[tuple]:
        """What the words stand for in one place alone: other words, and the place and the file in which to look those up."""
        sees = self._alone(key)
        uses = [one for where in (here, begins) for one in self.uses.get(where, ()) if one[0] in sees]
        full = [(*scope, *words) for scope in [here, *(name for _, name, called in uses if not called)]]
        return [(one, (), key) for one in full if any(one[:2] + (one[-1].lower(),) in self.brings[other] for other in sees) and len(one) == 3] + [
            ((*name, *words[1:]), (), file) for file, name, called in uses if called == words[0]] + [
            (one.bases[0] if len(one.bases) == 1 else (), one.place[:-1], one.file)
            for name in full for one in self.classes.get(name, ()) if one.file in sees]

    def _root(self, key: tuple) -> Node:
        """The tree of a file. Only the last few are kept."""
        if key not in self.roots:
            self.roots[key] = _parse(self.files[key])
            if len(self.roots) > KEPT:
                del self.roots[next(iter(self.roots))]
        return self.roots[key]

    def constants(self, key: tuple) -> dict:
        """The constants of the package that stand in this file or in one that it includes, each as (value, source). One that
        only stands somewhere else may be another one of this name, such as one of a library or of the build."""
        if key not in self.files:
            return {}
        if key not in self.known:
            sees = self._alone(key)
            near = {name: [one for one in places if (one[1]["input"], one[1]["file"]) in sees]
                    for name, places in self.fixed.get((key[0], self.packages[key]), {}).items()}
            self.known[key] = {name: places[0] for name, places in near.items() if places}
        return self.known[key]

    def _alone(self, key: tuple) -> set:
        """Like `_sees`, but a file without an #include is taken alone: which file it is a piece of, nobody says."""
        return sees if isinstance(sees := self._sees(key), set) else {key}

    def _sees(self, key: tuple) -> set | dict:
        """The files that count for a file: itself and all that it includes. One without an #include is a piece of another
        file, so for that one all of them count."""
        if key not in self.sight:
            seen, new = {key}, [key]
            while new:
                new = [other for other in dict.fromkeys(other for one in new for other in self._includes(one)) if other not in seen]
                seen.update(new)
            self.sight[key] = seen if INCLUDE.search(self.files[key].data) else self.files
        return self.sight[key]

    def _includes(self, key: tuple) -> list[tuple]:
        found = []
        for name in (one.decode("utf-8", errors="replace") for one in INCLUDE.findall(self.files[key].data)):
            beside = key[0], posixpath.normpath(posixpath.join(posixpath.dirname(key[1]), name))
            ends = [one for one in self.ends.get(posixpath.basename(name), []) if f"/{one[1]}".endswith(f"/{name}")]
            own = [one for one in ends if one[0] == key[0]]
            found += [beside] if beside in self.files else [one for one in own if self.packages[one] == self.packages[key]] or own or ends
        return found

    def _scopes(self, key: tuple, root: Node) -> None:
        """The classes, the namespaces and the `using` lines of a file, and the messages that it includes."""
        self.brings[key] = {(package, group, name.replace("_", "")) for package, group, name in (
            [one.decode() for one in found] for found in BRINGS.findall(self.files[key].data))}
        for node in QueryCursor(SCOPES).captures(root).get("scope", []):
            above = _above(root, node)
            if _dead(above):
                continue
            place, inside, name = self._place(above[:-1], key), _inside(above), node.child_by_field_name("name")
            if node.type in ("using_declaration", "namespace_alias_definition"):
                words = _words(node.named_children[-1])
                called = tree.text(name) if name else "" if any(one.type == "namespace" for one in node.children) else words[-1]
                self.uses.setdefault((*key, inside.start_byte) if inside else place, []).append((key, words, called))
            elif node.type == "namespace_definition":
                self.spaces.setdefault((*place, *_words(name)), set()).add(key)
            elif name := name or node.child_by_field_name("declarator"):
                given = node.child_by_field_name("type")
                made_from = [given.child_by_field_name("type") if node.type == "alias_declaration" else given] if given else [
                    one for clause in node.children if clause.type == "base_class_clause" for one in clause.named_children]
                place = *place, *_words(name)
                self.classes.setdefault(place, []).append(Class(
                    key, place, tuple(_words(one) for one in made_from if one.type in TYPES), "<" in tree.text(name)))

    def _word(self, key: tuple, root: Node, node: Node, makes: dict, calls: list) -> None:
        """A place where such a name stands: a function, a variable, a call or something else."""
        name, whole = tree.text(node), _whole(node)
        if node.type == "preproc_arg":  # a macro may call each of these with any name
            self.open |= {(one, False): 0 for one in re.findall(r"\w+", name) if one in self.functions}
        if node.type not in ("identifier", "field_identifier") or whole is None or name not in self.functions:
            return
        around = whole.parent
        if around.type == "call_expression" and whole == around.child_by_field_name("function"):
            calls.append((around, name, key, root))
        elif around.type in ("preproc_def", "preproc_function_def"):
            self.functions[name].append(Function(key, MACRO))
        elif around.type == "function_declarator" or around.type in VARIABLES and _is_new(whole):
            above = _above(root, node)
            at = max(place for place, one in enumerate(above) if one.type in DEFINES or one == root)
            given = any(one.type in GIVEN for one in above[at:])
            inside = _inside(above if given or around.type != "function_declarator" else above[:at])
            if inside:
                self.variables.add((*key, inside.start_byte, name))
            elif not given and not _dead(above) and above[at - 1].type != "friend_declaration":
                self.functions[name].append(self._function(key, above[:at + 1], makes))
        elif around.type in HANDED and (*key, getattr(_inside(_above(root, node)), "start_byte", -1), name) not in self.variables:
            self.open[(name, False)] = 0  # whoever gets it may call it with any name

    def _function(self, key: tuple, above: list[Node], makes: dict) -> Function:
        """What the last of these nodes defines or declares."""
        node, place = above[-1], self._place(above, key)
        one = Function(key, place, self._class(place, key))
        if (made := _declarator(node)) is None:
            return one
        _, takes, special = _definition(node)
        body = node.type == "function_definition"
        return replace(one, takes=takes, kinds=_kinds(node), body=body, makes=makes[node.start_byte][1]
                       if body and not special and node.start_byte in makes else (), virtual=any(
                           one.type in ("virtual", "virtual_specifier") for one in (*node.children, *made.children)))

    def _place(self, above: list[Node], key: tuple) -> tuple[str, ...]:
        """The namespaces and classes around the last of these nodes, from the outside in. N of `void N::tick()` is looked up."""
        place = ()
        for node in above:
            if node.type == "function_definition" and (made := _declarator(node)):
                words = _scope(made.child_by_field_name("declarator"))[0]
                found = self._find(words, place, key) if words else place
                place = (*place, *words) if found is None else found.place if isinstance(found, Class) else found
            elif node.type in (*CLASSES, "namespace_definition"):
                place = *place, *_words(node.child_by_field_name("name"))
        return place

    def _class(self, place: tuple, key: tuple) -> Class | None:
        """The class with this full name that a file sees."""
        found = near = [one for one in self.classes.get(place, ()) if one.file in self._sees(key)]
        for own in (lambda one: one.file[0] == key[0], lambda one: self.packages[one.file] == self.packages[key], lambda one: one.file == key):
            near = list(filter(own, near)) or near
        return replace(near[0], unsure=len(near) > 1 or any(one.unsure for one in found)) if near else None

    def _find(self, words: tuple, place: tuple, key: tuple) -> Class | tuple | None:
        """The class or the namespace that these words name in a place."""
        sees = self._sees(key)
        for level in range(len(place), -1, -1):
            used = [(*place[:up], *more) for other, more, called in self.uses.get(place[:level], ()) if not called and other in sees
                    for up in range(level, -1, -1)]
            for start in (place[:level], *used):
                if found := self._class((*start, *words), key):
                    return found
                if any(other in sees for other in self.spaces.get((*start, *words), ())):
                    return *start, *words
        return None

    def _line(self, of: Class) -> list[Class]:
        """The class and those that it is made from, the nearest first."""
        line = [of]
        for one in line:
            found = [self._find(words, one.place[:-1], one.file) for words in one.bases]
            line += [other for other in found if isinstance(other, Class) and other not in line]
        return line

    def _in(self, of: Class | tuple | None, name: str, key: tuple) -> list[Function]:
        """The functions of this name that a class or a namespace has."""
        sees = self._sees(key)
        if isinstance(of, Class):
            for base in self._line(of):
                found = [one for one in self.functions[name] if one.place == base.place and (
                    one.of == base or one.of is None and one.file in sees)]
                if found or base.unsure:
                    return [Function(key, base.place, base)] if base.unsure else found
        here = [one for one in self.functions[name] if one.place == of and one.of is None]
        here = [one for one in here if one.file[0] == key[0]] or here
        seen = [one for one in here if one.file in sees]
        lines = [one.file for one in seen if not one.body]
        return seen + [one for one in here if one.body and one not in seen and any(other in self._sees(one.file) for other in lines)]

    def _used(self, name: str, place: tuple, begins: tuple) -> dict[int, list[Function]]:
        """What the `using` lines add for a function that begins there, by the level of the place at which it counts."""
        found: dict[int, list[Function]] = {}
        key = begins[:2]
        for level, where in [*((level, place[:level]) for level in range(len(place) + 1)), (len(place) + 1, begins)]:
            for other, words, called in self.uses.get(where, ()):
                if other not in self._sees(key) or called not in ("", name):
                    continue
                scope = words[:-1] if called else words
                of = self._find(scope, place[:level], key) if scope else ()
                if called:
                    found.setdefault(level, []).extend(self._in(of, name, key) or [Function(key, words)])
                elif isinstance(of, tuple):
                    found.setdefault(len(posixpath.commonprefix([place, of])), []).extend(self._in(of, name, key))
        return found

    def _meant(self, call: Node, name: str, above: list[Node], key: tuple) -> list[Function]:
        """The functions that a call can mean, or none when the code does not settle that."""
        function = call.child_by_field_name("function")
        inside = [one.start_byte for one in above if one.type == "function_definition"]
        on = tree.text(function.child_by_field_name("argument")) if function.type == "field_expression" else ""
        scope, top = _scope(function)
        if on not in ("", "this") or not (on or scope or top) and any((*key, one, name) in self.variables for one in inside):
            return []
        asked = (*key, inside[-1] if inside else -1), () if top else self._place(above, key), name, on, scope, len(cpp.arguments(call))
        if asked not in self.meant:
            self.meant[asked] = self._look(*asked)
        return self.meant[asked]

    def _look(self, begins: tuple, place: tuple, name: str, on: str, scope: tuple, count: int) -> list[Function]:
        key = begins[:2]
        if any(one.place == MACRO and one.file in self._sees(key) for one in self.functions[name]):
            return []
        if scope:
            return _fitting(self._in(self._find(scope, place, key), name, key), count)
        used = self._used(name, place, begins)
        for level in range(len(place) + 1, -1, -1):
            inner = level > len(place)  # in the function itself
            of = None if inner else self._class(place[:level], key)
            found = used.get(level, []) + ([] if inner else self._in(of or place[:level], name, key))
            if found:
                fits = _fitting(found, count)
                return self._with_others(fits, of, name, count) if of and any(one.virtual for one in found) else fits
            if on and not inner and place[:level] not in self.spaces:
                break  # this->name is of this class or of none
        return []

    def _with_others(self, fits: list[Function], of: Class, name: str, count: int) -> list[Function]:
        """A virtual function, and each one that may run in its place because a class made from this one has its own."""
        lengths = {len(one.takes) for one in fits if one.takes is not None}
        others: dict[tuple, list[Function]] = {}
        for one in self.functions[name]:
            if one.of and one.of != of and one.takes is not None and len(one.takes) in lengths and of in self._line(one.of):
                others.setdefault((one.of.file, one.place), []).append(one)
        found = [_fitting(one, count) for one in others.values()]
        return fits + [one for more in found for one in more] if all(found) else []

    def _settle(self, calls: list[tuple]) -> None:
        told, spoken = [], {}
        for call, name, key, root in calls:
            above = _above(root, call)
            if _dead(above):
                continue
            meant = self._meant(call, name, above, key) if len(above) < DEEP else []
            made = [self._through(one, call, self.files[key]) for one in meant]
            if not made or any([one.says() for one in other] != [one.says() for one in made[0]] for other in made[1:]):
                asked = name, call.child_by_field_name("function").type == "field_expression"
                self.open[asked] = min(self.open.get(asked, math.inf), len(cpp.arguments(call)))
                continue
            spoken |= {(*one.file, makes.call.start_byte): (name, one) for one in meant for makes in one.makes}
            told.append((call, key, _inside(above), made[0]))
        self._tell_apart(told)
        self._only_the_first(told)
        self.calls = {(*key, call.start_byte, call.end_byte): made for call, key, _, made in told}
        for place, (name, one) in spoken.items():
            of_object = self.open.get((name, True), math.inf) if one.of or one.place not in self.spaces else math.inf
            if len(one.takes) < min(self.open.get((name, False), math.inf), of_object):
                self.settled.add(place)

    def _tell_apart(self, told: list[tuple]) -> None:
        """A condition about the values of one call is another question for each call."""
        for more in (lambda call, key: tree.text(call)[:80], lambda call, key: f"line {tree.line(call)} of {key[1]}"):
            count = Counter(one for _, key, _, made in told for one in {(self.packages[key], one.condition) for one in made if one.each})
            for call, key, _, made in told:
                made[:] = [replace(one, condition=f"{one.condition} in {more(call, key)}")
                           if one.each and count[(self.packages[key], one.condition)] > 1 else one for one in made]

    def _only_the_first(self, told: list[tuple]) -> None:
        """Of two calls that each declare a setting when it is not there yet, the second does nothing after the first."""
        before = set()
        for _, key, inside, made in told:
            for place, one in enumerate(made):
                if inside and cpp.function_of(one.call)[0] == "declare_parameter" and b"has_parameter" in tree.function(one.call).text:
                    name = tree.text(one.given[0])
                    setting = *key, inside.start_byte, one.on, name
                    if setting in before:
                        made[place] = replace(one, condition=f"!has_parameter({name})")
                    before.add(setting)

    def _through(self, function: Function, call: Node, file: File) -> list[Made]:
        given, result = cpp.arguments(call), []
        kinds = dict(zip(function.kinds, _split(cpp.function_of(call)[1]), strict=False))
        for one in function.makes:
            stands = {takes.name: (given[place], True) if place < len(given) else (takes.default, False)
                      for place, takes in enumerate(function.takes) if takes.name not in one.changed
                      and (place >= len(given) or _keeps(kinds.get(takes.type) or takes.type, given[place]))}
            around, returns = ([(words, _holds(words, stands)) for words in found] for found in (one.around, one.returns))
            if any(holds is False for _, holds in around + returns):
                continue
            needs = list(dict.fromkeys([words for words, holds in around if holds is None][:1] + [words for words, holds in returns if holds is None]))
            words = [stands.get(tree.text(_bare(word)), (word, False)) for word in cpp.arguments(one.call)]
            kind = kinds.get(one.kind, "") if one.kind in function.kinds else one.kind
            type_ = self.type_of(kind, call, file) if one.kind in function.kinds else self.type_of(one.kind, one.call, self.files[function.file])
            made_by, held = one.call.child_by_field_name("function"), tree.holder(one.call)
            on = tree.text(made_by.child_by_field_name("argument")) if made_by.type == "field_expression" else "this"
            on = tree.text(stands[on][0]) if on in stands else on
            result.append(Made(
                one.call, [word for word, _ in words], [passed for _, passed in words], kind, type_, one.source,
                " && ".join(f"({words})" if "||" in words and needs[1:] else words for words in needs),
                any(len(words) >= switches.LONG or one.own & set(re.findall(r"\w+", words)) for words in needs),
                "" if on in ("this", "*this", "shared_from_this()") else on, "" if held in one.own else held,
                self.constants(function.file)))
        return result


def _parse(file: File) -> Node:
    """The tree of a file. The parser takes a class with a macro in front of its name for a function, so the macro is blanked."""
    return tree.CPP.parse(EXPORT.sub(lambda found: found[1] + b" " * len(found[2]), file.data)).root_node


def _above(root: Node, node: Node) -> list[Node]:
    """The nodes from the top of the file down to this one."""
    found = [root]
    while found[-1] != node and (below := found[-1].child_with_descendant(node)):
        found.append(below)
    return found


def _inside(above: list[Node]) -> Node | None:
    """The function that the last of these nodes stands in."""
    return next((one for one in reversed(above) if one.type == "function_definition"), None)


def _dead(above: list[Node]) -> bool:
    return any(one.type == "preproc_if" for one in above) and tree.dead(above[-1])


def _is_new(word: Node) -> bool:
    """Whether a variable gets this name here."""
    around = word.parent
    return around.type in VARIABLES and word not in [around.child_by_field_name(one) for one in ("value", "default_value", "right")]


def _bare(given: Node) -> Node:
    """x of rclcpp::ParameterValue(x)."""
    inner = cpp.arguments(given) if given.type == "call_expression" and cpp.function_of(given)[0] == "ParameterValue" else []
    return inner[0] if len(inner) == 1 else given


def _whole(node: Node) -> Node | None:
    """util::declare<int> or node->declare of `declare`. None when the word is only a part of another name."""
    while node.parent and node.parent.type in ("qualified_identifier", "template_function", "template_method", "field_expression",
                                               "dependent_name"):
        if node.parent.type != "dependent_name" and node != (
                node.parent.child_by_field_name("name") or node.parent.child_by_field_name("field")):
            return None if node.parent.type != "field_expression" else node
        node = node.parent
    return node


def _words(name: Node | None) -> tuple[str, ...]:
    """a, b and N of a::b::N<int>."""
    words = tree.text(name) if name else ""
    while words != (words := re.sub(r"<[^<>]*>", "", words)):
        pass
    return tuple(one.strip() for one in words.split("::") if one.strip())


def _scope(name: Node | None) -> tuple[tuple[str, ...], bool]:
    """a and b of a::b::name, and whether it begins with ::."""
    words, top = (), name is not None and name.type == "qualified_identifier" and name.child_by_field_name("scope") is None
    while name is not None and name.type == "qualified_identifier":
        words, name = (*words, *_words(name.child_by_field_name("scope"))), name.child_by_field_name("name")
    return words, top


def _declarator(node: Node) -> Node | None:
    """The part of a function that holds its name and its parameters."""
    made = node.child_by_field_name("declarator")
    while made is not None and made.type != "function_declarator":
        made = made.child_by_field_name("declarator") or next((one for one in made.named_children if one.type.endswith("declarator")), None)
    return made


def _makes(file: File, root: Node) -> dict[int, tuple[str, tuple[Makes, ...]]]:
    """The functions that make something with a name that they are given and do not change: where each begins, its name and
    what it makes."""
    functions, found = {}, {}
    for call in tree.walk(root):
        if call.type != "call_expression" or (what := cpp.function_of(call))[0] not in cpp.CALLS or what[0] == "declare_parameters":
            continue
        action = "action" in tree.text(what[2])
        if what[0] == "create_server" and not action:
            continue
        given = cpp.arguments(call)
        name = next(iter(given[what[0] == "create_server" or what[0] == "create_client" and action:]), None)
        above = _above(root, call)
        function = next((one for one in reversed(above) if one.type in ("function_definition", "lambda_expression")), None)
        if name is None or name.type != "identifier" or function is None or function.type == "lambda_expression" or len(above) > DEEP:
            continue
        if function.id not in functions:
            functions[function.id] = *_definition(function), _first_writes(function), frozenset(
                tree.text(one) for one in tree.walk(function) if one.type == "identifier" and _is_new(one))
        called, _, special, writes, own = functions[function.id]
        looped = any(one.type in switches.LOOPS for one in above[above.index(function):])
        changed = frozenset(one for one, at in writes.items() if at < (function.end_byte if looped else call.start_byte))
        if (tree.text(name) not in writes or tree.text(name) in changed or special or called in cpp.CALLS
                or called == runs.class_of(function) or runs.never(call)):
            continue
        whole = tree.statement(call)
        makes = Makes(call, what[1].strip(), changed,
                      *switches.needs(call), own, file.source(tree.line(whole), tree.last_line(whole)))
        found[function.start_byte] = called, (*found.get(function.start_byte, ("", ()))[1], makes)
    return found


def _definition(node: Node) -> tuple[str, tuple[Takes, ...] | None, bool]:
    """The name and the parameters of a function that is defined or declared here, and whether it is for one type alone."""
    made = _declarator(node)
    if made is None:
        return "", (), False
    name = made.child_by_field_name("declarator")
    while name is not None and name.type == "qualified_identifier":
        name = name.child_by_field_name("name")
    special = name is not None and name.type == "template_function"
    name = tree.text(name.child_by_field_name("name") if special else name) if name is not None else ""
    takes = []
    for one in made.child_by_field_name("parameters").named_children:
        if one.type == "comment" or tree.text(one) == "void":
            continue
        if one.type not in GIVEN:
            return name, None, special
        word = one.child_by_field_name("declarator")
        while word is not None and word.type != "identifier":
            word = word.child_by_field_name("declarator") or next(iter(word.named_children), None)
        takes.append(Takes(tree.text(word) if word else "", tree.text(one.child_by_field_name("type")), one.child_by_field_name("default_value"),
                           _const(one)))
    return name, tuple(takes), special


def _const(node: Node) -> bool:
    return any(one.type == "type_qualifier" and tree.text(one) == "const" for one in node.children)


def _fitting(found: list[Function], count: int) -> list[Function]:
    """Those that take so many arguments, each with the defaults of the lines that declare it. None at all when one of them
    has no body in the code, or when two lines give different defaults."""
    if len(found) > MANY:
        return []
    bodies, lines = [one for one in found if one.body], [one for one in found if not one.body]
    fits = [one for one in lines if one.types() not in [other.types() for other in bodies]]
    for one in bodies:
        declared = [other.takes for other in lines if other.types() == one.types()] if one.takes else []
        if len({tuple(takes.default and tree.text(takes.default) for takes in other) for other in declared}) > 1:
            return []
        fits.append(replace(one, takes=tuple(replace(takes, default=takes.default or other.default) for takes, other
                                             in zip(one.takes, declared[0], strict=True))) if declared else one)
    fits = [one for one in fits if one.fits(count)]
    return fits if all(one.body for one in fits) else []


def _template(node: Node) -> set[str]:
    """The names of the parameters of a template."""
    return {tree.text(one) for one in tree.walk(node.child_by_field_name("parameters")) if one.type == "type_identifier"
            } if node.type == "template_declaration" else set()


def _kinds(function: Node) -> tuple[str, ...]:
    """The names of its template parameters by their place, where one that takes any number has none."""
    own, node = [], function.parent
    while node and node.type == "template_declaration":
        own.append([("variadic" in one.type, next((tree.text(word) for word in one.named_children if word.type == "type_identifier"), ""))
                    for one in node.child_by_field_name("parameters").named_children if one.type != "comment"])
        node = node.parent
    made = _declarator(function)
    of_class = made is not None and "<" in tree.text(made).partition("(")[0].rpartition("::")[0]  # void Own<T>::tick()
    own = own[:-1] if of_class else own
    return tuple("" if any_ else name for any_, name in own[0]) if own else ()


def _split(words: str) -> list[str]:
    """The template arguments, cut at the commas that stand in no other brackets."""
    found, depth = [""], 0
    for one in words:
        depth += (one in "<([{") - (one in ">)]}")
        if one == "," and depth == 0:
            found.append("")
        else:
            found[-1] += one
    return [one.strip() for one in found]


def _keeps(type_: str, given: Node) -> bool:
    """Whether a parameter of this type holds the same value as the call gives. An int makes 2 of 2.7."""
    known, value = cpp.literal(given)
    type_ = "".join(type_.split()).removeprefix("std::")
    if not known or not type_:
        return True
    if type_ == "bool" or not (whole := WHOLE.fullmatch(type_)):
        return type_ != "bool" or isinstance(value, bool)
    sign, u, bits, long, short = whole.groups()
    low, bits = not (sign == "unsigned" or u or long == "size_t"), int(bits or (64 if long else 16 if short else 32))
    return type(value) is int and -low * 2 ** (bits - 1) <= value < 2 ** (bits - low)


def _holds(words: str, stands: dict) -> bool | None:
    """Whether a condition of a function holds for a call that gives true or false for it. None: the call does not say it."""
    said = switches.ALONE.fullmatch(words)
    known, value = cpp.literal(stands[said[3]][0]) if said and not said[2] and said[3] in stands else (False, None)
    return value != bool(said[1]) if known and isinstance(value, bool) else None


def _first_writes(function: Node) -> dict[str, float]:
    """Each parameter of a function, and where it may first get another value, or its name another meaning."""
    begins = function.child_by_field_name("declarator").end_byte
    return {one.name: min((word.start_byte for word in switches.words(one.name, function) if begins <= word.start_byte and _written(word, one.const)),
                          default=math.inf) for one in _definition(function)[1] or () if one.name}


def _written(word: Node, const: bool) -> bool:
    """Whether the name may be changed here, or is another one from here on."""
    around = word.parent
    if word.type != "identifier":
        return False  # a member or a type of the same name
    if around.type in SETS:
        new = around.child_by_field_name(SETS[around.type])  # `auto & other = name` may change the name too
        return word == new or new.type == "reference_declarator" and not const and not _const(
            around.parent if around.type == "init_declarator" else around)
    if around.type == "argument_list" and around.parent.type == "call_expression":
        called = cpp.function_of(around.parent)[0]
        if called.startswith("get_parameter"):
            return not const and cpp.arguments(around.parent)[1:2] == [word]  # where it puts the value of the setting
        return not (const or called in cpp.CALLS or READS.fullmatch(called) or switches.LOGS.match(called))
    if around.type == "field_expression":
        return not (const or READS.fullmatch(tree.text(around.child_by_field_name("field"))))
    if around.type == "binary_expression":
        return tree.text(around.child_by_field_name("operator")) == ">>"
    return around.type not in READ_IN
