"""Parameter files: every setting with its name, value and line."""

import math
import re

import yaml
from hive_models.clean_copy import HIDDEN

from .code import File
from .items import Found


class Loader(yaml.SafeLoader):
    """A plain word is a yes or no or a number only where ROS takes it for one: get_value in
    rcl_yaml_param_parser/src/parse.c of ros2/rcl, branch jazzy, commit a8c02c9b. So y and 1e-3 count, and 1:30, 1_000
    and a date, which YAML 1.1 reads otherwise, are text.

    An alias is refused: a few that stand inside each other become millions of entries. ROS refuses it in a parameter
    file too (line 884 of that file). In a launch file ROS takes it, so there the gap names a limit of this reader."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("repeats a part through an alias (*name), which is not followed here. None of it was read.")
        return super().compose_node(parent, index)


def _number(loader, node):
    """strtoll of base 0 takes what fits in 64 bits, and strtod the rest; a word too large for both stays text."""
    word = loader.construct_scalar(node)
    if re.fullmatch(INT, word):
        digits = word.lstrip("+-")
        base = 16 if digits[1:2] in ("x", "X") else 8 if digits.startswith("0") else 10
        value = int(word, base)
        if -2**63 <= value < 2**63:
            return value
    decimal = float.fromhex(word) if "x" in word.lower() else float(word.replace(".", "", 1) if word.lstrip("+-")[:4].lower() in (
        ".inf", ".nan") else word)
    return word if math.isinf(decimal) and "inf" not in word.lower() else decimal


BOOL, INT_TAG, FLOAT = (f"tag:yaml.org,2002:{kind}" for kind in ("bool", "int", "float"))
YES = ("Y", "y", "yes", "Yes", "YES", "true", "True", "TRUE", "on", "On", "ON")
NO = ("N", "n", "no", "No", "NO", "false", "False", "FALSE", "off", "Off", "OFF")
INT = r"[-+]?(0[xX][0-9a-fA-F]+|0[0-7]*|[1-9][0-9]*)"
DECIMAL = r"[-+]?(([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][-+]?[0-9]+)?|(?i:inf|infinity|nan)|\.(inf|Inf|INF))|\.(nan|NaN|NAN)"
Loader.yaml_implicit_resolvers = {
    first: [one for one in found if one[0] not in (BOOL, INT_TAG, FLOAT, "tag:yaml.org,2002:timestamp")]
    for first, found in yaml.SafeLoader.yaml_implicit_resolvers.items()}
Loader.add_implicit_resolver(BOOL, re.compile(f"^({'|'.join(YES + NO)})$"), list("yYnNtTfFoO"))
Loader.add_implicit_resolver(INT_TAG, re.compile(f"^{INT}$"), list("-+0123456789"))
Loader.add_implicit_resolver(FLOAT, re.compile(f"^({DECIMAL})$"), list("-+.0123456789iInN"))
Loader.add_constructor(BOOL, lambda loader, node: loader.construct_scalar(node) in YES)
Loader.add_constructor(INT_TAG, _number)
Loader.add_constructor(FLOAT, _number)


def word(written: str):
    """A value as ROS takes it from a command line, or the text itself when it is no YAML."""
    try:
        return yaml.load(written, Loader=Loader)
    except (yaml.YAMLError, ValueError, RecursionError):
        return written


def unread(file: File, wrong: Exception) -> str:
    """What the gap says. A message of the YAML reader itself would quote the file."""
    return f"{file.name[:150]} {wrong if type(wrong) is yaml.YAMLError else 'is not readable YAML.'}"


def lost(file: File, found: Found, names: str) -> None:
    """Notes the names of settings in a file that nobody can read, so that none of them counts as one that nothing changes."""
    text = file.data.decode("utf-8", errors="replace")
    found.lost.update(re.findall(names, text, re.MULTILINE), [HIDDEN] * (HIDDEN in text))


def read(file: File, found: Found, package: str) -> None:
    loader = Loader(file.data.decode("utf-8", errors="replace"))
    try:
        documents = []
        while loader.check_node():  # all of them first: ROS takes nothing of a file that breaks further down
            documents.append(loader.get_node())
        for document in documents:
            _walk(file, found, package, loader, document, [], set(), "")
    except (yaml.YAMLError, ValueError, RecursionError) as wrong:
        lost(file, found, r"""(?:^[\s-]*|[{,]\s*)["']?[\w./]*?(\w+)["']?\s*:""")
        found.gaps.append({"id": f"{file.input}.yaml{len(found.gaps) + 1}", "kind": "unreadable_source",
                           "about": file.name[:200], "text": unread(file, wrong),
                           "blocks": "nothing", "closed_by": "person"})
    finally:
        loader.dispose()


def _walk(file, found, package, loader, node, path, seen, owner) -> None:
    if id(node) in seen:  # an alias that points back at itself
        return
    seen.add(id(node))
    for key, value in node.value if isinstance(node, yaml.MappingNode) else []:
        if not isinstance(key, yaml.ScalarNode):
            continue
        if key.value == "ros__parameters" and isinstance(value, yaml.MappingNode):
            _walk(file, found, package, loader, value, [], seen, "/".join(path))  # the node stands above, not in the name
            continue
        name = [*path, key.value]
        if isinstance(value, yaml.MappingNode):
            _walk(file, found, package, loader, value, name, seen, owner)
        elif isinstance(value, yaml.ScalarNode) or all(isinstance(one, yaml.ScalarNode) for one in value.value):
            where = file.source(key.start_mark.line + 1, max(value.end_mark.line + (value.end_mark.column > 0), 1),
                                "param_file")
            found.settings.append((".".join(name), loader.construct_object(value, deep=True), package, where, owner))
    seen.discard(id(node))
