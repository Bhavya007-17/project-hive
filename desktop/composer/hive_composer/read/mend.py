"""Lets a file be opened again in which the filter of hive_models hid a secret.

The filter hides a secret and often the rest of its line, with brackets, quotes and tags. Then Python, XML and YAML cannot
open the file, and the sandbox loses every node of it. Here the signs of the code come back, and never a word that was hidden: each
text and number stands there as "<hidden>", and a name as hidden_1, unless the clean file shows that same name at another
place or Python or ROS gave it. True, False and None are no secret and stay. A file in which a hidden value decides
something gets a name that does not exist for its hidden values: it can be read, and it stops when it is launched, because
nobody knows which way the real value goes. This holds for launch files in Python and YAML; a model or a launch file in XML of
that kind stays closed. So does a file in XML or YAML that lost a tag or a key: what it said would be missing without a word. What
still cannot be opened stays as the filter left it, and the reading says so.
"""

import ast
import builtins
import io
import json
import keyword
import re
import tokenize
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from html import escape
from itertools import accumulate
from pathlib import Path
from string import whitespace

import yaml
from hive_models.clean_copy import HIDDEN, field_values
from lxml import etree

XML = (".xml", ".launch", ".xacro", ".urdf", ".srdf", ".sdf")
OPEN, CLOSE = "([{", ")]}"
TEXT = f'"{HIDDEN}"'
UNKNOWN = "value_that_the_filter_hid"
PLAIN = ("True", "False", "None")
ASKS = {"IfCondition", "UnlessCondition", "LaunchConfigurationEquals", "LaunchConfigurationNotEquals", "PythonExpression",
        "IfElseSubstitution", "EqualsSubstitution", "NotEqualsSubstitution", "NotSubstitution", "AndSubstitution",
        "OrSubstitution", "AnySubstitution", "AllSubstitution", "bool", "any", "all"}  # what these get decides something
GOES_THROUGH = {"len", "list", "tuple", "set", "map", "filter", "zip", "enumerate", "sorted", "reversed", "iter"}  # one entry after the other
# The names of ROS for what a launch file gives to a node or an argument. Without one, a value would be lost unseen.
KEPT = {"package", "executable", "name", "namespace", "parameters", "remappings", "arguments", "ros_arguments", "condition",
        "output", "default_value", "description", "choices"}
# Steps of a launch file that hold a name and a value. As a text, one of them would stop the whole file.
STEPS = {"DeclareLaunchArgument", "SetLaunchConfiguration", "SetEnvironmentVariable", "SetParameter"}
KNOWN = {*KEPT, *keyword.kwlist, *dir(builtins)}
# The texts below have one character for each byte. Python takes some bytes of "à" and "Å" for a blank, so the patterns count
# every byte outside of ASCII as a letter, and only the blanks of ASCII as blanks.
LETTER = r"\w\x80-\xff"
# The signs of XML, what stands between them, and the names and values inside a tag. \Z: what never ends is looked at only once.
XML_PARTS = re.compile(r"""(?as)(<!--)(.*?)(-->|\Z)|(<!\[CDATA\[)(.*?)(\]\]>|\Z)|(<\?)(.*?)(\?>|\Z)|(<!)(.*?)(>|\Z)|([^<]++)|"""
                       rf"""(</?)([{LETTER}:.-]++)((?:[^<>"']|"[^"]*+"|'[^']*+')*+)(>)""")
IN_TAG = re.compile(rf"""(?as)([{LETTER}:.-]++)|(["'])(.*?)(\2)|([\s=/]++)""")
# One parameter of a macro: the stars of a block, its name, the signs in front of its default, and the default.
PARAMETER = re.compile(r"""(?a)(\**+)([^\s:=*]++)(\s*+:?=\s*+(?:\^\|?)?)?((?:'[^']*+'|[^\s'])*+)""")
NAMED = {"arg", "let", "xacro:arg", "xacro:property", "xacro:macro"}  # the tags whose name="..." is used at other places
XML_NAMES = set("""name value default type arg param node pkg exec launch include file group let remap from to if unless robot link joint parent
child origin xyz rpy axis limit lower upper effort velocity mesh filename scale geometry visual collision inertial mass inertia plugin hardware
ros2_control command_interface state_interface xacro:arg xacro:property xacro:macro xacro:include xacro:if xacro:unless params""".split())
# The keys of a launch file in YAML, as the ROS 2 Jazzy packages launch, launch_ros and launch_yaml read them, and the one of a settings file.
YAML_NAMES = set("""launch arg let node node_container composable_node load_composable_node lifecycle_node executable group include set_env unset_env
append_env set_parameter set_parameters_from_file set_remap set_use_sim_time push_ros_namespace push-ros-namespace timer ros_timer log shutdown name
value default description choice if unless pkg exec plugin namespace param remap from to args ros_args extra_arg allow_substs children file filename
scoped forwarding cmd cwd env shell output respawn respawn_delay launch-prefix on_exit emulate_tty period ros__parameters""".split())
NOTE = re.compile(r"(#[ \t]*+)(.*)")
BLOCK = re.compile(r"[|>][-+\d]*+(?:[ \t]++\#[ \t]*+)?")  # how a text over several lines begins
STRUCTURE = {"true", "false", "null", "~"}  # a value that is no secret
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
CLOSES = {"xml": b"<", "yaml": b"\t", "yml": b"\t"}  # no file can begin with it
# What an expression of xacro may do with a hidden value: write it down, join it, calculate with it. Anything else can decide.
CALCULATES = (ast.Expression, ast.Name, ast.Attribute, ast.Constant, ast.expr_context, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult,
              ast.Div, ast.UAdd, ast.USub)
# The $(...) of a launch file that only pass a value on. Any other one can decide, such as eval, equals and not.
PASSES = {"arg", "var", "env", "optenv", "find", "find-pkg-share", "find-pkg-prefix", "find-exec", "exec-in-pkg", "dirname", "filename", "anon",
          "param", "command"}
OF_XACRO = {"property", "arg", "macro", "include", "if", "unless", "insert_block", "element", "attribute"}  # no macro of the file
LIST = re.compile(r"(?:\[|\((?=[^,]*+,))[\[\](),x-]*+(?<=[\])])")  # the signs of a list, with an x for each text and number
SELF = ("self", "cls")
LOOP = ast.For | ast.AsyncFor | ast.comprehension
FUNCTION = ast.FunctionDef | ast.AsyncFunctionDef
KINDS = {tokenize.NAME: "name", tokenize.NUMBER: "number", tokenize.STRING: "text", tokenize.OP: "sign",
         tokenize.NEWLINE: "end", tokenize.COMMENT: "comment"}


@dataclass(frozen=True)
class Word:
    kind: str  # name, number, text, sign, comment, or the end of a line of code
    text: str
    start: tuple[int, int]
    end: tuple[int, int]
    inside: tuple[tokenize.TokenInfo, ...] = ()  # the parts of a text with values in it

    def closes(self, at: tuple[int, int]) -> str:
        """What closes the value {...} of this text, when the text is cut at this place."""
        open_, cut = [], ""
        for one in self.inside:
            if one.start >= at:
                break
            if one.type == tokenize.FSTRING_START:
                open_.append(one.string.lstrip("fFrR"))
            elif one.type == tokenize.FSTRING_END or one.type == tokenize.OP and one.string in CLOSE:
                open_.pop()
            elif one.type == tokenize.OP and one.string in OPEN:
                open_.append(CLOSE[OPEN.index(one.string)])
            elif one.end > at:
                cut = {tokenize.NAME: "_hidden", tokenize.STRING: one.string[-1]}.get(one.type, "")
        return cut + "".join(reversed(open_))

    @property
    def quote(self) -> str:
        """What ends this text."""
        return self.text[-3:] if re.fullmatch(r"(?s)\w*(\"\"\"|\'\'\').*\1", self.text) else self.text[-1]


def mend(stage: Path, target: Path) -> None:
    """`stage` holds the originals, `target` the clean copy. Every line keeps its number."""
    for path in sorted(target.rglob("*")):
        if not path.is_file() or HIDDEN.encode() not in (marked := path.read_bytes()):
            continue
        before = (stage / path.relative_to(target)).read_bytes()
        if (now := _without_empty_places(before, marked)) != marked:
            path.write_bytes(now)
        kind = "xml" if path.suffix in XML else path.suffix[1:]
        if kind not in WAYS:
            continue
        opens, ways = WAYS[kind]
        if not (had := opens(before)):
            continue
        new = next((one for one in (now, *(way(before, now) for way in ways)) if opens(one) == had), None)
        if not new or kind == "xml" and _model_decides(new):
            if kind in CLOSES and (lost := [one for one in (now, *(way(before, now) for way in ways)) if opens(one)]):
                path.write_bytes(CLOSES[kind] + lost[-1])  # it must not open: a part is missing, or a hidden value decides
            continue
        if kind == "py" and _decides(new):
            new = _stopped(new)
        elif kind in ("yaml", "yml") and _launch_decides(new):
            new = new.replace(HIDDEN.encode(), f"$({UNKNOWN})".encode())
        path.write_bytes(new)


def _without_empty_places(before: bytes, now: bytes) -> bytes:
    """The filter also marks a place where nothing or only spaces stood, as in password = "". There the line is the one of
    the original."""
    return b"\n".join(was if HIDDEN.encode() in line and b"".join(line.replace(HIDDEN.encode(), b"").split()) == b"".join(was.split())
                      else line for was, line in zip(before.split(b"\n"), now.split(b"\n"), strict=True))


def _python_opens(data: bytes) -> bool:
    try:
        ast.parse(data)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return True


def _json_opens(data: bytes) -> bool:
    try:
        json.loads(data)
    except (ValueError, RecursionError):
        return False
    return True


def _json(before: bytes, now: bytes) -> bytes:
    """For a file with one value in a line, as the sandbox writes its results. A value with a hidden part is hidden whole,
    and so is a hidden key that stands nowhere else."""
    text = now.decode("latin-1")
    lines = text.split("\n")
    for at, was in enumerate(before.decode("latin-1").split("\n")):
        if HIDDEN in lines[at] and (parts := re.fullmatch(r'([ \t]*)("[^"\\]*": )?(.*?)(,?)', was)):
            space, key, value, comma = parts.groups("")
            key = key if not key or lines[at].startswith(space + key) or key in text else f"{TEXT}: "
            lines[at] = space + key + (value if value in ("true", "false", "null", "[", "{") else TEXT) + comma
    return "\n".join(lines).encode("latin-1")


def _xml_opens(data: bytes) -> list | None:
    """Its tags, which the mended file must have too. None when it cannot be opened."""
    try:
        return [one.tag for one in etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)).iter()]
    except etree.XMLSyntaxError:
        return None


def _yaml_opens(data: bytes) -> list | None:
    """Its keys and the number of its entries, which the mended file must have too, without what belongs to the name of a secret.
    None when it cannot be opened."""
    top = ["list"]
    around, nodes = [top], set()  # the parts in which the settings of a node stand
    try:
        for one in yaml.parse(data.decode("utf-8", errors="replace"), LOADER):
            if isinstance(one, yaml.CollectionEndEvent):
                done = around.pop()
                if id(done) in nodes or "ros__parameters" in done[1::2]:
                    nodes |= {id(done), id(around[-1])}
            elif isinstance(one, yaml.NodeEvent):
                part = getattr(one, "value", "")
                if isinstance(one, yaml.CollectionStartEvent):
                    part = ["table" if isinstance(one, yaml.MappingStartEvent) else "list"]
                around[-1].append(part)
                around += [part] if isinstance(part, list) else []
    except (yaml.YAMLError, ValueError, RecursionError):
        return None
    found, todo = [], [top]
    while todo:
        kind, *parts = todo.pop()
        keys, values = (parts[::2], parts[1::2]) if kind == "table" else ([""] * len(parts), parts)
        for key, value in zip(keys, values, strict=True):
            counts = isinstance(value, list) and (id(value) in nodes or not field_values(f"{key}: x"))  # a node can be called so
            found.append((key if isinstance(key, str) else "", counts))
            todo += [value] * counts + [key] * isinstance(key, list)
        found.append(kind)
    return found


def _xml(before: bytes, now: bytes) -> bytes:
    def parts(text):
        kinds = dict.fromkeys((2, 5, 8, 11, 13), "text") | {15: "name"}  # the group of the pattern: what it holds, if no sign
        for one in XML_PARTS.finditer(text):
            yield from ((one.span(at), kinds.get(at, "sign")) for at in range(1, 18) if at != 16)
            said = ""  # the name of the value that comes next
            for inner in IN_TAG.finditer(text, *one.span(16)) if one[16] else ():
                said = inner[1] or said
                yield from ((inner.span(at), kind) for at, kind in ((1, "name"), (2, "sign"), (4, "sign"), (5, "sign")))
                if said == "params" and one[15] == "xacro:macro" and inner[3]:
                    for each in PARAMETER.finditer(text, *inner.span(3)):
                        yield from ((each.span(at), kind) for at, kind in ((1, "sign"), (2, "name"), (3, "sign"), (4, "text")))
                else:
                    yield inner.span(3), "name" if said == "name" and one[15] in NAMED else "text"

    return _by_part(before, now, parts, escape(HIDDEN), XML_NAMES)


def _yaml(before: bytes, now: bytes) -> bytes:
    def parts(text):
        top = len(text) - len(text.removeprefix("\xef\xbb\xbf"))
        last, key = top, False
        for one in yaml.scan(re.sub(r"[^\0-\x7f]", "x", text[top:].replace("\r\n", " \n")), LOADER):  # one letter for each byte
            start, end = top + one.start_mark.index, top + one.end_mark.index
            for note in NOTE.finditer(text, last, start):  # only blanks and comments stand between two words
                yield from ((note.span(1), "sign"), (note.span(2), "text"))
            last, kind = max(last, end), "name" if key else "text"
            if not isinstance(one, yaml.ScalarToken):
                hides = isinstance(one, yaml.AnchorToken | yaml.AliasToken | yaml.TagToken | yaml.DirectiveToken)
                key = isinstance(one, yaml.KeyToken) or key and hides
                yield (start, end), "text" if hides else "sign"
                continue
            if one.style:
                first = BLOCK.match(text, start).end() if one.style in "|>" else start + 1
                yield from (((start, first), "sign"), ((end - 1, end), "sign")) if one.style in "'\"" else (((start, first), "sign"),)
                start, end = first, end - (one.style in "'\"")
            elif not key and text[start:end].lower() in STRUCTURE:
                kind = "sign"
            yield (start, end), kind
            key = False

    try:
        return _by_part(before, now, parts, HIDDEN, YAML_NAMES)
    except yaml.YAMLError:  # a letter outside of ASCII ends a line in it
        return now


def _by_part(before: bytes, now: bytes, parts, mark: str, known: set[str]) -> bytes:
    """The clean text with the signs of the original. `parts` gives the place of each part of it with its kind: a sign comes
    back, a name only when the clean text shows it elsewhere, and a text not at all. What is no part counts as a text."""
    original, lines = before.decode("latin-1"), now.decode("latin-1").split("\n")
    clean = now.decode("latin-1").replace(HIDDEN, " ")
    shown = known | {word for form in (rf"[{LETTER}:.-]+", rf"[{LETTER}.-]+") for word in re.findall(form, clean)}
    rows = original.split("\n")
    begins = [0, *accumulate(len(row) + 1 for row in rows)]
    every = sorted((span, kind) for span, kind in parts(original) if span[0] < span[1])
    edges = [0, *(edge for span, _ in every for edge in span), len(original)]
    every = sorted([*every, *((hole, "text") for hole in zip(edges[::2], edges[1::2], strict=True) if hole[0] < hole[1])])
    ends, fills = [span[1] for span, _ in every], {}
    for row, start, end in (one for place in _places(rows, lines) for one in place):
        start, end, filled = begins[row] + start, begins[row] + end, ""
        for at in range(bisect_right(ends, start), len(every)):
            (first, last), kind = every[at]
            if first >= end:
                break
            part, whole = original[max(first, start):min(last, end)], original[first:last]
            plain = kind == "sign" or kind == "name" and whole.strip("\"'") in shown or whole.lower() in ("true", "false")
            inner = part.strip(whitespace)
            filled += part if plain or not inner else part.replace(inner, mark, 1)
        fills.setdefault(row, []).append(filled)
    for row, texts in fills.items():
        first, *rest = lines[row].split(HIDDEN)
        lines[row] = first + "".join(text + part for text, part in zip(texts, rest, strict=True))
    return "\n".join(lines).encode("latin-1")


def _model_decides(data: bytes) -> bool:
    """Does a hidden value, or something that was made of one, decide something in this model or XML launch file?"""
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False))
    tags = [(one, etree.QName(one).localname) for one in root.iter() if isinstance(one.tag, str)]
    every = [dict(one.attrib) for one, _ in tags] + [{"": text} for text in root.xpath("//text()")]
    every += [{"if": one.get("value", "")} for one, name in tags if name in ("if", "unless")]
    every += [{"name": name, "value": default} for one, _ in tags for _, name, _, default in PARAMETER.findall(one.get("params", ""))]
    every += [{"name": name, "value": value} for one, tag in tags if one.prefix == "xacro" and tag not in OF_XACRO
              for name, value in one.attrib.items()]  # what a macro is called with
    return _one_decides(every)


def _launch_decides(data: bytes) -> bool:
    """The same for a launch file in YAML."""
    if not re.search(rb"""\blaunch["']?[ \t]*:""", data):
        return False
    try:
        root = yaml.compose(data.decode("utf-8", errors="replace"), yaml.SafeLoader)
    except (yaml.YAMLError, ValueError, RecursionError):
        return False  # ROS cannot open it either
    if not isinstance(root, yaml.MappingNode) or "launch" not in [key.value for key, _ in root.value]:
        return False
    every, todo, seen = [], [root], set()
    while todo:
        one = todo.pop()
        if id(one) in seen:  # a part can stand at many places
            continue
        seen.add(id(one))
        if isinstance(one, yaml.ScalarNode):
            every.append({"": one.value})
        elif isinstance(one, yaml.SequenceNode):
            todo += one.value
        else:
            every.append({key.value: value.value for key, value in one.value
                          if isinstance(key, yaml.ScalarNode) and isinstance(value, yaml.ScalarNode)})
            todo += [value for _, value in one.value]
    return _one_decides(every)


def _one_decides(every: list[dict[str, str]]) -> bool:
    """`every` holds the names and values of each element. Does one of them ask for a hidden value, or for what was made of one?"""
    def words(value: str) -> set[str]:
        return {*re.findall(r"[\w.-]+", value), *re.findall(r"\w+", value), *[HIDDEN] * (HIDDEN in value)}

    leads_to: dict = {}  # word: the names of what is made of it
    for one in every:
        for word in words(f"{one.get('default', '')} {one.get('value', '')}") if one.get("name") else ():
            leads_to.setdefault(word, set()).add(one["name"])
    made, todo = set(), [HIDDEN]
    while todo:
        if (word := todo.pop()) not in made:
            made.add(word)
            todo += leads_to.get(word, ())

    def asks(name: str, value: str) -> bool:
        if made.isdisjoint(words(value)):
            return False
        expressions = [one for one, end in re.findall(r"\$\{([^}]*)(\}|\Z)", value) if end]  # xacro stops at one that is cut
        return name in ("if", "unless") or not PASSES.issuperset(re.findall(r"\$\(\s*([\w-]+)", value)) or any(
            not made.isdisjoint(words(one)) and not _only_calculates(one) for one in expressions)

    return any(asks(name, value) for one in every for name, value in one.items())


def _only_calculates(expression: str) -> bool:
    """Does this expression of xacro do nothing that CALCULATES does not name? What is no Python may do anything."""
    try:
        every = ast.walk(ast.parse(re.sub(r"\$\([^)]*\)", "0", expression).strip(), mode="eval"))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return all(isinstance(one, CALCULATES) for one in every)


def _python(before: bytes, now: bytes, whole: bool = True) -> bytes:
    """The clean text with the signs of the code. With `whole`, a value becomes one text, whatever it is made of."""
    original, lines = before.decode("latin-1"), now.decode("latin-1").split("\n")
    try:
        words = _words(original)
    except (tokenize.TokenError, SyntaxError):
        return now
    shown, fills = KNOWN | set(re.findall(f"[{LETTER}]+", now.decode("latin-1").replace(HIDDEN, " "))), {}
    names: dict = {}  # hidden name: what stands for it

    def named(word: str) -> str:
        return word if word in shown else names.setdefault(word, f"hidden_{len(names) + 1}")

    rows, starts = original.split("\n"), [one.start for one in words]
    for place in _places(rows, lines):
        row, start, _ = place[0]
        in_front = rows[row][:start].rstrip(whitespace)
        near = words[max(0, bisect_left(starts, (row + 1, start)) - 1):bisect_right(starts, (place[-1][0] + 1, place[-1][2]))]
        begins = whole and in_front.endswith((*OPEN, ",", "=", ":", "return"))
        for at, text in zip((one[0] for one in place), _filled(near, place, begins, named), strict=True):
            fills.setdefault(at, []).append(text)
    for at, texts in fills.items():
        first, *rest = lines[at].split(HIDDEN)
        lines[at] = (first + "".join(text + part for text, part in zip(texts, rest, strict=True))).rstrip(" ")
    return "\n".join(lines).encode("latin-1")


WAYS = {"py": (_python_opens, (_python, lambda before, now: _python(before, now, False))), "json": (_json_opens, (_json,)),
        "xml": (_xml_opens, (_xml,)), "yaml": (_yaml_opens, (_yaml,)), "yml": (_yaml_opens, (_yaml,))}


def _decides(code: bytes) -> bool:
    """Is there a condition or a comparison in which a hidden value stands, or something that was made of one?"""
    try:
        every = list(ast.walk(ast.parse(code)))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    takes = {}  # the arguments of each function, and of each class under the name of the class
    for one in every:
        for part in [one] if isinstance(one, FUNCTION) else one.body if isinstance(one, ast.ClassDef) else []:
            if isinstance(part, FUNCTION) and (part is one or part.name == "__init__"):
                takes.setdefault(one.name, []).append(part.args)
    flows = [flow for one in every for flow in _flows(one, takes)]
    made, whole = _made(flows, False), _made(flows, True)
    asks = ASKS | {part.asname for one in every if isinstance(one, ast.ImportFrom) for part in one.names if part.name in ASKS}
    tests = [part for one in every for part in
             ([one.test] if isinstance(one, ast.If | ast.IfExp | ast.While | ast.Assert) else
              one.ifs if isinstance(one, ast.comprehension) else
              [one.subject] if isinstance(one, ast.Match) else
              [one] if isinstance(one, ast.Compare | ast.BoolOp) or isinstance(one, ast.UnaryOp) and isinstance(one.op, ast.Not) else
              [one.slice] if isinstance(one, ast.Subscript) and not isinstance(one.slice, ast.Constant | ast.Slice) else
              [part for line in one.body for part in ast.walk(line) if isinstance(part, ast.Call) and _name(part.func) in ("int", "float")]
              if isinstance(one, ast.Try) else  # the hidden text is no number, and the except would take that for the answer
              [one.value] if isinstance(one, ast.keyword) and one.arg == "condition" else
              [*one.args, *(each.value for each in one.keywords)] if isinstance(one, ast.Call) and _name(one.func) in asks else
              [part for part in one.args[:1] if not isinstance(part, ast.Constant)]
              if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute) and one.func.attr == "get" else [])]
    # A list that became one text has as many entries as the text has letters.
    through = [part for one in every for part in
               ([one.iter] if isinstance(one, LOOP) else
                [one.value] if isinstance(one, ast.Starred | ast.Subscript) else
                one.args if isinstance(one, ast.Call) and _name(one.func) in GOES_THROUGH else [])]
    return any(_holds(one, made) for one in tests) or any(_holds(one, whole, True) for one in through)


def _made(flows: list[tuple[ast.AST, list[str]]], whole: bool) -> set[str]:
    """The names and the texts that lead to a hidden value."""
    leads, made, todo = {}, set(), [HIDDEN]
    for value, names in flows:
        for word in _held(value, whole):
            leads.setdefault(word, []).append(names)
    while todo:
        if (word := todo.pop()) and word not in made:
            made.add(word)
            todo += [name for names in leads.get(word, []) for name in names]
    return made


def _stopped(code: bytes) -> bytes:
    """The same code with a name that does not exist in place of each text with a hidden part. Every line keeps its number."""
    tree, lines = ast.parse(code), code.split(b"\n")
    said = {id(one.value) for one in ast.walk(tree) if isinstance(one, ast.Expr)}  # the text that explains a function
    parts = {id(part) for one in ast.walk(tree) if isinstance(one, ast.JoinedStr) for part in ast.walk(one) if part is not one}
    texts = [one for one in ast.walk(tree) if isinstance(one, ast.Constant | ast.JoinedStr) and id(one) not in said | parts and
             _holds(one, {HIDDEN})]
    for one in sorted(texts, key=lambda one: (one.lineno, one.col_offset), reverse=True):
        first, last = one.lineno - 1, one.end_lineno - 1
        rest = lines[last][one.end_col_offset:]
        lines[first] = lines[first][:one.col_offset] + UNKNOWN.encode() + (b"\\" if last > first else rest)
        for row in range(first + 1, last + 1):
            lines[row] = b"\\" if row < last else b" " + rest
    return b"\n".join(lines)


def _flows(one: ast.AST, takes: dict[str, list[ast.arguments]]) -> Iterator[tuple[ast.AST, list[str]]]:
    """Each value with what it is called from here on: a variable, a field, a function, an argument of one or of the launch file."""
    if isinstance(one, ast.Assign | ast.AnnAssign | ast.AugAssign | ast.NamedExpr | LOOP):
        every = [part for target in (one.targets if isinstance(one, ast.Assign) else [one.target]) for part in ast.walk(target)]
        places = {id(part) for each in every if isinstance(each, ast.Subscript) for part in ast.walk(each.slice)}  # x[place] = value
        names = [_name(part) for part in every if isinstance(part, ast.Name | ast.Attribute) and id(part) not in places]
        yield one.iter if isinstance(one, LOOP) else one.value, [name for name in names if name not in SELF]
    elif isinstance(one, FUNCTION):
        yield from ((part.value, [one.name]) for part in ast.walk(one) if isinstance(part, ast.Return | ast.Yield | ast.YieldFrom))
    elif isinstance(one, ast.arguments):
        places = [*one.posonlyargs, *one.args]
        pairs = [*zip(places[len(places) - len(one.defaults):], one.defaults, strict=True), *zip(one.kwonlyargs, one.kw_defaults, strict=True)]
        yield from ((value, [place.arg]) for place, value in pairs)
    elif isinstance(one, ast.Call):
        if _name(one.func) == "DeclareLaunchArgument" and one.args and isinstance(one.args[0], ast.Constant) and _holds(one, {HIDDEN}):
            yield ast.Constant(HIDDEN), [_name(one.args[0])]
        given = [*enumerate(one.args), *((part.arg, part.value) for part in one.keywords)]
        spread = any(isinstance(part, ast.Starred) for part in one.args)
        for args in takes.get(_name(one.func), []):
            places = [part.arg for part in (*args.posonlyargs, *args.args) if part.arg not in SELF]
            for at, value in given:
                yield value, [at] if at in _all(args) else isinstance(at, int) and not spread and places[at:at + 1] or _all(args)
        # OpaqueFunction(function=start, args=[password])
        called = {name for _, value in given for args in takes.get(_name(value), []) for name in _all(args)}
        yield from ((value, called) for _, value in given if called and _name(value) not in takes)


def _all(args: ast.arguments) -> list[str]:
    every = (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg)
    return [part.arg for part in every if part and part.arg not in SELF]


def _holds(one: ast.AST, made: set[str], whole: bool = False) -> bool:
    """Is there a hidden value in it, or something that was made of one?"""
    return any(word in made for word in _held(one, whole))


def _held(one: ast.AST | None, whole: bool) -> Iterator[str | None]:
    """The names and the texts in it. As a `whole`: without those in a list or a table, because that one still has all its entries."""
    todo = [one] if one else []
    while todo:
        part = todo.pop()
        if whole and isinstance(part, ast.List | ast.Tuple | ast.Set | ast.Dict):
            continue
        name = _name(part)
        yield HIDDEN if isinstance(part, ast.Constant) and name and HIDDEN in name else name
        todo += ast.iter_child_nodes(part)


def _name(one: ast.AST) -> str | None:
    """The word of a variable or a field, or a text."""
    return one.id if isinstance(one, ast.Name) else one.attr if isinstance(one, ast.Attribute) else (
        one.value if isinstance(one, ast.Constant) and isinstance(one.value, str) else None)


def _words(original: str) -> list[Word]:
    """The words of the code. A text with values in it (f"...") is one word."""
    found, around, inside = [], [], []
    for one in tokenize.generate_tokens(io.StringIO(original).readline):
        inside = inside if around else []
        inside += [one] if around else []
        if one.type == tokenize.FSTRING_START:
            around.append(one)
        elif one.type == tokenize.FSTRING_END:
            first = around.pop()
            if not around:
                found.append(Word("text", first.string + one.string, first.start, one.end, tuple(inside[:-1])))
        elif not around and one.type in KINDS:
            found.append(Word(KINDS[one.type], one.string, one.start, one.end))
    return found


def _filled(words: list[Word], place: list[tuple[int, int, int]], begins: bool, named) -> list[str]:
    """What stands for a hidden place, one text for each of its lines. `words` are those of the place and the one before it."""
    first, last = place[0][0] + 1, place[-1][0] + 1
    start, end = (first, place[0][1]), (last, place[-1][2])
    filled = {first + number: "" for number in range(len(place))}
    inside = [one for one in words if start <= one.start and one.end <= end and one.kind != "end" or
              one.kind == "end" and start <= one.start < end]
    cut = next((one for one in words if one.start < start < one.end), None)
    if cut and cut.kind == "text":  # the place begins in a text whose first quote is still there
        rows = cut.text.split("\n")
        for row in range(first, min(last, cut.end[0]) + 1):
            goes_on = row < last and rows[row - cut.start[0]].endswith("\\")
            filled[row] = HIDDEN + "\\" * goes_on
        if cut.end <= end:
            left = cut.end[1] - start[1] if cut.end[0] == start[0] else len(cut.text)
            filled[cut.end[0]] = cut.quote[-left:] if left <= len(cut.quote) else HIDDEN + cut.quote  # all of the text can still be there
            filled[first] = cut.closes(start) + filled[first]
    elif cut and cut.kind == "name":
        filled[first] = cut.text[start[1] - cut.start[1]:] if named(cut.text) == cut.text and cut.end <= end else "_hidden"
    elif cut:
        filled[first] = HIDDEN  # the rest of a number would be another number
    values = [one for one in _values(inside) if [word.text for word in one] not in [[plain] for plain in PLAIN]] if begins and not cut else []
    firsts, held = [one[0] for one in values], [word for one in values for word in one]
    before = {row: one[1] for row, one in zip(filled, place)} | ({cut.end[0]: cut.end[1]} if cut else {})
    for one in inside:
        text = (one.text if one.kind == "sign" else TEXT if one.kind in ("text", "number") else
                named(one.text) if one.kind == "name" else "")
        if one in held:
            text = TEXT if one in firsts else ""
        row = one.start[0]
        filled[row] += " " * (one.start[1] - before[row]) * bool(text) + text
        before[one.end[0]] = one.end[1]
    if open_ := next((one for one in words if start <= one.start < end < one.end), None):  # its end is still there
        gap = " " * (open_.start[1] - before[open_.start[0]])
        filled[open_.start[0]] += gap + {"text": open_.quote + HIDDEN, "name": "hidden_", "comment": "# "}.get(open_.kind, HIDDEN)
    elif not cut or cut.end <= end:
        filled[last] += " " * (end[1] - before[last])
    return list(filled.values())


def _values(inside: list[Word]) -> list[list[Word]]:
    """The value that a place begins with. Of a step of a launch file it is each value in its brackets, but no list. Neither is it a
    list of texts and numbers: its signs come back, so that it keeps the number of its entries."""
    value = _value(inside)
    signs = "".join(one.text if one.kind == "sign" else "x" if one.kind != "name" or one.text in PLAIN else "n" for one in value)
    if LIST.fullmatch(signs) and not re.search(r"[\])][\[(]", signs):
        return []
    if len(value) < 3 or value[0].text not in STEPS or value[1].text != "(":
        return [value] if value else []
    found, rest = [], value[2:]
    while one := _value(rest):
        found += [one] if one[0].text != "[" else []
        rest = rest[rest.index(one[-1]) + 2:]
    return found


def _value(inside: list[Word]) -> list[Word]:
    """The words of the value that a place begins with: up to the next comma or the bracket that closes around it."""
    at, depth = 2 if [one.text for one in inside[1:2]] == ["="] and inside[0].kind == "name" else 0, 0
    found = []
    for one in inside[at:]:
        if depth == 0 and (one.kind == "end" or one.text in (*CLOSE, ",", "=", ":", ";")):
            break
        depth += (one.text in OPEN) - (one.text in CLOSE) if one.kind == "sign" else 0
        found += [one] if one.kind != "comment" else []
    return found


def _places(original: list[str], lines: list[str]) -> list[list[tuple[int, int, int]]]:
    """(line, start, end) in the original of what was hidden. A place that goes on in the next line is one list."""
    found = []
    for row, (before, after) in enumerate(zip(original, lines)):
        match = re.fullmatch("(.*?)".join(map(re.escape, after.split(HIDDEN))), before, re.DOTALL) if HIDDEN in after else None
        for start, end in match.regs[1:] if match else ():
            goes_on = found and found[-1][-1][0] == row - 1 and found[-1][-1][2] == len(original[row - 1]) and not before[:start].strip(whitespace)
            if goes_on:
                found[-1].append((row, start, end))
            else:
                found.append([(row, start, end)])
    return found
