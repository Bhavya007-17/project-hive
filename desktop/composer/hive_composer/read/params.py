"""Parameter files: every setting with its name, value and line."""

import re

import yaml

from .code import File
from .items import Found


class _Loader(yaml.SafeLoader):
    """ROS reads 1e-3 as a number. PyYAML wants a dot."""


_Loader.add_implicit_resolver("tag:yaml.org,2002:float", re.compile(r"^[-+]?(\.\d+|\d+(\.\d*)?)[eE][-+]?\d+$"),
                              list("-+.0123456789"))


def read(file: File, found: Found, package: str) -> None:
    loader = _Loader(file.data.decode("utf-8", errors="replace"))
    try:
        while loader.check_node():
            _walk(file, found, package, loader, loader.get_node(), [], set(), "")
    except (yaml.YAMLError, ValueError, RecursionError):
        found.gaps.append({"id": f"{file.input}.yaml{len(found.gaps) + 1}", "kind": "unreadable_source",
                           "about": file.name[:200], "text": f"{file.name} is not readable YAML."[:300],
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
