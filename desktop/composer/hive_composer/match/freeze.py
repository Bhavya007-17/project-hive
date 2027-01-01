"""One hash over the files that decide a fact, a level, a value or a grant, in the same form as that of the library.

    uv run python -m hive_composer.match.freeze

The prompt texts and the thresholds stand in these files. Not in it: the library, which has its own hash, the filter in
desktop/models, the formats in contracts/, and the models themselves, which a person picks in the settings.
"""

from pathlib import Path

from ..library import freeze

PACKAGE = Path(__file__).parents[1]
FROZEN = (
    "read/",
    "describe/",
    "match/",
    "outputs/",
    "sandbox/",
    "level.py",
    "configure.py",
    "shapes.py",
    "compose.py",
    "written.py",
)
LEFT_OUT = {"library", "service", "__init__.py"}


def files(package: Path = PACKAGE) -> dict[str, str]:
    return {name: content for name, content in freeze.files(package).items() if name.startswith(FROZEN)}


def main() -> None:
    found = files()
    for name, content in found.items():
        print(f"{content}  {name}")
    print(f"matcher ({len(found)} files): sha256:{freeze.whole(found)}")


if __name__ == "__main__":
    main()
