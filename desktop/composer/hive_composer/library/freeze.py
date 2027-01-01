"""One hash over all files of the library, to see that nothing changed between two moments, such as before and after a score.

    uv run python -m hive_composer.library.freeze

It prints one line for each file and one for the whole. Line ends do not count, so Windows and Linux give the same hash.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from hive_composer.library import HERE


def files(folder: Path = HERE) -> dict[str, str]:
    """Path under the folder: hash of the content. Everything in the folder counts, except what Python writes itself."""
    found = {}
    for path in folder.rglob("*"):
        name = path.relative_to(folder)
        if path.is_file() and "__pycache__" not in name.parts:
            found[name.as_posix()] = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return dict(sorted(found.items()))


def whole(found: dict[str, str]) -> str:
    return hashlib.sha256("".join(f"{content}  {name}\n" for name, content in found.items()).encode()).hexdigest()


def main() -> None:
    found = files()
    for name, content in found.items():
        print(f"{content}  {name}")
    print(f"library ({len(found)} files): sha256:{whole(found)}")


if __name__ == "__main__":
    main()
