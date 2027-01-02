"""The review list for a person, and the one command that records a person's approval.

    uv run python -m hive_composer.library.review            prints the list, grouped by role
    uv run python -m hive_composer.library.review approve    asks about each draft and writes your name
    ... approve flight.px4_land land                         asks about these bricks and modules only
    ... approve land@9764134c                                the same, and refuses if the text changed since. The sign is
                                                             the start of its hash; the website's report writes it

The list shows each source line from the pinned clone next to its brick (run `clones` first). `approve` runs only in a
real terminal, because only a person may approve a brick or a module. No program and no AI helper runs it.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Sequence
from pathlib import Path

import yaml

from hive_composer import library, shapes
from hive_composer.library import HERE, clones


class NotAPerson(Exception):
    pass


def source_line(where: dict, work: Path) -> str:
    path = work / clones.folder_name(where["repository"]) / where["file"]
    place = f"{clones.folder_name(where['repository'])}/{where['file']}:{where['lines'][0]} ({where['license']})"
    if not path.is_file() or path.is_symlink():
        return f"{place}\n      (no clone here; run hive_composer.library.clones)"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    text = lines[where["lines"][0] - 1].strip() if where["lines"][0] <= len(lines) else "(no such line)"
    return f"{place}\n      {''.join(c for c in text if c.isprintable())[:160]}"


def about_brick(brick: dict, work: Path) -> str:
    recognizer = brick["recognizer"]
    lines = [
        f"  {brick['id']}{'  [approved]' if shapes.is_approved(brick) else ''}",
        f"    {brick['what']}",
        f"    interface: {recognizer['interface']}",
        f"    context:   {recognizer['context']}",
    ]
    if recognizer.get("never"):
        lines.append(f"    never:     {recognizer['never']}")
    if "endpoint" in brick:
        lines.append(f"    endpoint:  {brick['endpoint']['name']} of {brick['release']['package']}")
        lines.append(f"      {source_line(brick['endpoint']['source'], work)}")
    lines.append(f"    safe test: {brick['safe_test']}")
    lines.append(f"    seen in {len(brick['seen_in'])} repositories, the first:")
    lines.append(f"      {source_line(brick['seen_in'][0], work)}")
    return "\n".join(lines)


def about_module(module: dict) -> str:
    roles = ", ".join(f"{' or '.join(shapes.roles_of(need))} ({need['min_level']})" for need in module["roles"])
    lines = [
        f"  {module['id']}{'  [approved]' if shapes.is_approved(module) else ''}: skill {module['skill']}, "
        f"hazard {module['hazard']}",
        f"    needs:     {roles}",
        *(f"    setting:   {s['name']} [{s['unit']}] = {s['value']}" for s in module["settings"]),
        f"    safe test: tier {module['safe_test']['tier']}, {module['safe_test']['what']}",
    ]
    return "\n".join(lines)


def review_list(folder: Path = HERE, work: Path = clones.WORK) -> str:
    everything = library.load(drafts=True, folder=folder)
    bricks, modules = everything.bricks, everything.modules
    waiting = sum(not shapes.is_approved(b) for b in bricks.values())
    waiting_modules = sum(not shapes.is_approved(m) for m in modules.values())
    out = [f"{waiting} of {len(bricks)} bricks and {waiting_modules} of {len(modules)} modules wait for approval.", ""]
    for role in sorted(everything.roles.values(), key=lambda r: r["id"]):
        mine = sorted((b for b in bricks.values() if b["role"] == role["id"]), key=lambda b: b["id"])
        if mine:
            out.append(f"ROLE {role['id']}: {role['what']}")
            out += [about_brick(brick, work) for brick in mine]
            out.append("")
    empty = sorted(set(everything.roles) - {b["role"] for b in bricks.values()})
    out += [f"Roles that no brick fills yet: {', '.join(empty) or 'none'}", "", "MODULES"]
    out += [about_module(module) for _, module in sorted(modules.items())]
    return "\n".join(out) + "\n"


def everything_hashed(thing: dict, work: Path) -> str:
    """All that the approval's hash covers, and the line of every place a brick was seen. What a person has not seen they
    cannot approve. Characters outside ASCII are written as escapes, so that none can hide or reorder the text."""
    under = {key: value for key, value in thing.items() if key != "approved"}
    text = yaml.safe_dump(under, sort_keys=False, width=120, allow_unicode=False)
    places = [*thing.get("seen_in", []), *([thing["endpoint"]["source"]] if "endpoint" in thing else [])]
    lines = [source_line(where, work) for where in places]
    return "\n".join(["  --- everything your approval covers ---", text.rstrip(), *(f"      {one}" for one in lines)])


def drafts_of(folder: Path):
    """(file, header comment, things) for every brick and module file."""
    for path in sorted([*(folder / "bricks").glob("*.yaml"), *(folder / "modules").glob("*.yaml")]):
        text = path.read_text(encoding="utf-8")
        header = "".join(line for line in text.splitlines(keepends=True) if line.startswith("#"))
        yield path, header, yaml.safe_load(text) or []


def write(path: Path, before: str, header: str, things: list) -> str:
    """The new text of the file. Refuses when somebody else changed it since `before`."""
    if path.read_text(encoding="utf-8") != before:
        raise NotAPerson(f"{path.name} was changed by somebody else meanwhile; start again")
    body = header + yaml.safe_dump(things, sort_keys=False, width=120, allow_unicode=True)
    path.write_text(body, encoding="utf-8", newline="\n")
    return body


def refuse_changed(drafts: dict, signs: list[tuple[str, str]]) -> None:
    """A sign is the first eight characters of the hash of the text that somebody checked."""
    hashes = {name: shapes.content_hash(draft).removeprefix("sha256:")[:8] for name, draft in drafts.items()}
    if changed := {name for name, sign in signs if name in hashes and hashes[name] != sign}:
        raise NotAPerson(f"changed since somebody checked it: {', '.join(sorted(changed))}")


def approve(folder: Path, ask, say, work: Path = clones.WORK, now=time.time, only: Sequence[str] = ()) -> int:
    """Asks about each draft; y writes the name the person typed, the time and the hash of exactly what was shown."""
    everything = library.load(drafts=True, folder=folder)  # a broken library is refused before anybody approves a part of it
    signs = [(name, sign) for name, at, sign in (one.partition("@") for one in only) if at]
    only = [one.partition("@")[0] for one in only]
    drafts = {**everything.bricks, **everything.modules}
    if unknown := set(only) - drafts.keys():
        raise NotAPerson(f"there is no brick or module named {', '.join(sorted(unknown))}")
    refuse_changed(drafts, signs)
    name = ask("Your first name, as it is written next to each approval: ").strip()
    if not name:
        raise NotAPerson("without a name nothing is approved")
    approved = 0
    for path, header, things in drafts_of(folder):
        before = path.read_text(encoding="utf-8")
        things = yaml.safe_load(before) or []
        for thing in things:
            if shapes.is_approved(thing) or only and thing["id"] not in only:
                continue
            refuse_changed({thing["id"]: thing}, signs)  # the file was read again, and the person took their time
            say(about_brick(thing, work) if "recognizer" in thing else about_module(thing))
            say(everything_hashed(thing, work))
            answer = ask("Approve? y = yes, n = no, q = stop: ").strip().lower()
            if answer == "q":
                return approved
            if answer != "y":
                continue
            thing["approved"] = {"by": name, "at": round(now(), 3), "hash": shapes.content_hash(thing)}
            before = write(path, before, header, things)  # after each answer, so that stopping loses nothing
            approved += 1
    return approved


def require_terminal(stdin=None, stdout=None) -> None:
    for stream in (stdin or sys.stdin, stdout or sys.stdout):
        if stream is None or not stream.isatty():
            raise NotAPerson(
                "approve asks a person and needs a real terminal; it does not run from a program or a pipe"
            )


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["approve"]:
        try:
            require_terminal()
            count = approve(HERE, input, print, only=argv[1:])
        except NotAPerson as refusal:
            print(f"REFUSED: {refusal}", file=sys.stderr)
            return 2
        print(f"{count} approved. Commit the changed files to keep them.")
        return 0
    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    print(review_list(), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
