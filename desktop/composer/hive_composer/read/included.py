"""What belongs to a file of code: the files that it includes or imports, and the other files that may fill their variables."""

import posixpath
import re
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from .programs import includes

SOURCES = (".cpp", ".cc", ".cxx", ".c++")
CLASS = re.compile(r"\b(?:class|struct)\s+(?:(?!\w+\s+final\b)[A-Z_]\w*(?:\([^)\n]*\))?\s+)?(?:\w+::)*(\w+)\s*(?:final\s*)?(?::(?!:)([^{;]*))?\{")
FUNCTION = re.compile(r"\b(\w+)(?:<[^<>;{}()\n]*>)?::~?\w+\s*\(")


class Read(NamedTuple):
    included: list[str]
    classes: dict[str, set[str]]  # each class that the file declares, with the words of what it comes from
    functions: set[str]  # the classes, and other names, in front of a `::` with a function


class Included:
    def __init__(self, folder: Path):
        self.folder = folder
        self.named: dict[str, list[str]] = {}  # the files with this last name
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                self.named.setdefault(path.name, []).append(path.relative_to(folder).as_posix())
        self.sources = [one for name, files in self.named.items() if name.endswith(SOURCES) for one in files]
        self._read, self._all = lru_cache(None)(self._read), lru_cache(None)(self._all)

    def of(self, name: str) -> list[str]:
        """First the files that declare the classes of this one and what these come from, then the other files with their
        functions, which may give their variables a value, too. Then the rest that it includes, the nearest first, and the
        other files of code with it or one of these headers: a function of no class can fill a variable as well."""
        near, comes_from = self._all(name), {}
        for one in near:
            for class_, above in self._read(one).classes.items():
                comes_from.setdefault(class_, set()).update(above)
        own = [one for one in comes_from if one in self._read(name).functions or one in self._read(name).classes]
        for one in own:
            own += [above for above in sorted(comes_from[one]) if above in comes_from and above not in own]
        heads = [one for one in near if not self._read(one).classes.keys().isdisjoint(own)]
        others = [one for one in self.sources if one not in near and not self._read(one).functions.isdisjoint(own)
                  and not set(heads).isdisjoint(self._all(one))]
        users = [one for one in self.sources if not set(near).isdisjoint(self._all(one))]
        return [one for one in dict.fromkeys([*heads, *others, *near, *users]) if one != name]

    def _all(self, name: str) -> list[str]:
        """The file and all that it includes or imports, however far, the nearest first."""
        found = [name]
        for one in found:
            found += [other for other in self._read(one).included if other not in found]
        return found

    def _read(self, name: str) -> Read:
        text, folder, found = (self.folder / name).read_text("utf-8", "replace"), posixpath.dirname(name), {}
        for wanted in includes(name, text):
            beside = posixpath.normpath(posixpath.join(folder, wanted))
            same = self.named.get(posixpath.basename(wanted), [])
            ends = [beside] if beside in same else [one for one in same if f"/{one}".endswith(f"/{wanted}")]
            shared = {one: len(posixpath.commonpath([f"/{one}", f"/{folder}"])) for one in ends}
            found |= {one: None for one in ends if shared[one] == max(shared.values())}
        if name.endswith(".py"):
            return Read(list(found), {}, set())
        return Read(list(found), {one[1]: set(re.findall(r"\w+", one[2] or "")) for one in CLASS.finditer(text)}, set(FUNCTION.findall(text)))
