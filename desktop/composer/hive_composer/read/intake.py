"""Takes the inputs of a robot as they are: every file gets a kind and a hash, and nothing is run.

The originals are only hashed. What Hive stores and reads is the clean copy (redact.py), so no secret is kept.
"""

import hashlib
import os
import re
import shutil
import stat
from dataclasses import dataclass, field
from pathlib import Path

import rfc8785
from hive_common import pages
from hive_models.read_robot import NoCode, fetch

# No other form: git reads "-..." and "ext::..." as orders. A login in the address would be kept with the facts.
REPOSITORY = re.compile(  # no "?", "#", "@" or second ":" after the host: a token can stand there
    r"(https://[\w.-]+(:\d+)?(/[^\s?#@]*)?|ssh://([\w.-]+@)?[\w.-]+(:\d+)?/[^\s?#@]*|git@[\w.-]+:[^\s?#@:]+)")
REQUIRED = ("code", "urdf", "param_file", "deploy_config")
BLOCKS_MOTION = ("code", "urdf", "param_file")  # without them nothing may move
SOURCES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".ipp", ".tpp", ".ino", ".py"}
CONFIG = {".yaml", ".yml", ".json", ".toml", ".conf", ".ini", ".cfg", ".service", ".env", ".sh", ".bash"}
DOCUMENTS = {".md", ".txt", ".rst", ".pdf"}
SHAPES = (".dae", ".obj", ".ply", ".step", ".stl", ".stp")  # 3-D shapes of parts, often as text of many megabytes


class BadIntake(ValueError):
    """The inputs cannot be taken. The text says why."""


@dataclass(frozen=True)
class Taken:
    """One input. `files` maps each path from the top of its folder to its hash and kind."""

    id: str
    kind: str
    path: str
    content_hash: str
    commit: str = ""
    repository: str = ""
    folder: Path | None = None  # where its files stand: the top of the repository, or the folder of one upload
    files: dict[str, dict] = field(default_factory=dict)
    recipe: dict | None = None  # of expanded files: how the sandbox made them

    def record(self) -> dict:
        """The entry of hive.package/v1 `inputs`."""
        entry = {"id": self.id, "kind": self.kind, "path": self.path, "content_hash": self.content_hash}
        entry |= {"commit": self.commit} if self.commit else {}
        return entry | ({"recipe": self.recipe} if self.recipe else {})


@dataclass(frozen=True)
class Intake:
    robot_id: str
    taken: tuple[Taken, ...]
    missing: tuple[str, ...]  # the kinds a person marked "not provided"
    gaps: tuple[dict, ...]
    left_out: tuple[dict, ...]  # file and why


def take(message: dict, place: Path, uploads: Path | None = None, fetcher=fetch) -> Intake:
    """Fetches the code at its commit, hashes every input and lists what is missing. BadIntake with the first error.

    When it stops, what it had already fetched or written goes away again: no filter has seen it."""
    made: list[Path] = []
    try:
        return _take(message, place, uploads, fetcher, made)
    except BaseException:
        for folder in made:
            remove_original(folder, place)
        raise


def _take(message: dict, place: Path, uploads: Path | None, fetcher, made: list) -> Intake:
    if wrong := pages.errors(message, "hive.intake/v1"):
        raise BadIntake(wrong[0])
    given = {one["kind"] for one in message["inputs"]}
    if both := sorted(given & set(message["not_provided"])):
        raise BadIntake(f"The input {both[0]} is handed in and marked as not provided.")
    taken, gaps, left_out, repos, numbers = [], [], [], {}, {}
    for entry in message["inputs"]:
        kind = entry["kind"]
        numbers[kind] = numbers.get(kind, 0) + 1
        ident = f"{kind}{numbers[kind]}"
        if "repo" in entry and "commit" in entry:
            folder = _checkout(entry["repo"], entry["commit"], place, repos, fetcher, made)
            path = _inside(folder, entry["path"])
        elif "content_hash" in entry:
            made.append(place / ident)
            folder, path = _upload(uploads, entry, place / ident)
        else:
            raise BadIntake(f"{entry['path']}: an input needs repo and commit, or content_hash.")
        files, skipped, odd = _files(folder, path)
        if odd:  # the name goes into no page as it is, and the file is not read
            shown = _shown(min(odd)[0])
            gaps.append(_gap(f"{ident}.odd_names", "unreadable_source", kind,
                             f"Files not read, with names that are no UTF-8 text: {len(odd)}, such as {shown}.", None))
        left_out += [{"file": one["file"], "why": one["why"], "input": ident} for one in skipped]
        if all(file["kind"] == "binary" for file in files.values()):  # an archive is as good as nothing
            gaps.append(_gap(f"{ident}.empty", "unreadable_source", kind, f"{entry['path']} holds no readable file.", kind))
        content = entry.get("content_hash") or _tree_hash(files, path, folder, odd)
        taken.append(Taken(ident, kind, entry["path"], content, entry.get("commit", ""), entry.get("repo", ""), folder, files))
    flies = "firmware" in message
    for kind in REQUIRED:
        if kind not in given and not (flies and kind == "urdf"):
            gaps.append(_gap(f"missing.{kind}", "unreadable_source", kind, f"The input {kind} was not provided.", kind))
    for folder in sorted({one.folder for one in taken if one.commit}):
        gaps += _submodules(folder, len(gaps))
    for one in taken:
        gaps += _unreadable(one, left_out)
    return Intake(message["robot_id"], tuple(taken), tuple(message["not_provided"]), tuple(gaps), tuple(left_out))


def file_hash(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def kind_of(name: str, content: bytes) -> str:
    """source, launch, parameter, urdf, deploy_config, document, binary or other."""
    path = Path(name)
    end = path.suffix.lower()
    if is_pdf(name, content):
        return "document"
    if b"\0" in content:
        return "binary"
    first = content.partition(b"\n")[0]
    if not end and first.startswith(b"#!"):
        return "source" if b"python" in first else "deploy_config"
    named_launch = ".launch" in path.name or path.name.endswith("_launch.py")
    if end in {".yaml", ".yml"} and not named_launch and b"ros__parameters" in content:
        return "parameter"
    if path.name.startswith(".env") or end in {".yaml", ".yml"} and path.name.startswith(("docker-compose", "compose.")):
        return "deploy_config"
    starts = end in {".xml", ".yaml"} or end == ".py" and b"generate_launch_description" in content  # not a helper beside it
    if named_launch or "launch" in path.parts[:-1] and starts:
        return "launch"
    if end in {".urdf", ".xacro", ".srdf", ".sdf"}:
        return "urdf"
    if end in SOURCES:
        return "source"
    if end in {".params", ".parm"} or end in {".yaml", ".yml"}:
        return "parameter"
    if path.name.startswith("Dockerfile") or end in CONFIG:
        return "deploy_config"
    return "document" if end in DOCUMENTS else "other"


def is_pdf(name: str, content: bytes) -> bool:
    """A PDF with another ending still has its mark in the first bytes, and no filter can read its streams."""
    return name.lower().endswith(".pdf") or b"%PDF-" in content[:1024]


def remove_original(folder: Path, place: Path) -> None:
    """Deletes a folder that stands right under `place`, and nothing else."""
    if folder.parent.resolve() != place.resolve() or not folder.exists():
        return

    def writable(function, path, _):
        os.chmod(path, stat.S_IWRITE)  # git writes its files read-only, which Windows does not delete
        function(path)

    shutil.rmtree(folder, onexc=writable)


def freeze(folder: Path) -> None:
    """Makes every file of a copy read-only, so that nobody changes what was hashed."""
    for path in folder.rglob("*"):
        if path.is_file() and not path.is_symlink():
            path.chmod(path.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def _checkout(repo: str, commit: str, place: Path, repos: dict, fetcher, made: list) -> Path:
    if not REPOSITORY.fullmatch(repo):
        raise BadIntake("This is not a repository address: it starts with https://, ssh:// or git@host:, without a password.")
    if (repo, commit) not in repos:
        folder = place / f"repo{len(repos) + 1}"
        made.append(folder)
        try:
            fetcher(repo, commit, folder)
        except NoCode as wrong:
            raise BadIntake(str(wrong).replace(repo, "the repository")) from None
        repos[repo, commit] = folder
    return repos[repo, commit]


def _inside(folder: Path, name: str) -> Path:
    path = folder / name
    if not path.resolve().is_relative_to(folder.resolve()):
        raise BadIntake(f"{name} leads out of the copy.")
    if not path.exists():
        raise BadIntake(f"{name} is not in the code at that commit.")
    return path


def _upload(uploads: Path | None, entry: dict, folder: Path) -> tuple[Path, Path]:
    """An uploaded file stands in `uploads` under the 64 signs of its hash. It is read into `folder` under its name."""
    name = entry["content_hash"].removeprefix("sha256:")
    sent = uploads / name if uploads else None
    if sent is None or not sent.is_file() or sent.is_symlink():
        raise BadIntake(f"{entry['path']}: no file with its hash was sent.")
    content = sent.read_bytes()
    if file_hash(content) != entry["content_hash"]:
        raise BadIntake(f"{entry['path']}: the file does not have the hash it was sent under.")
    last = Path(entry["path"]).name
    if last in ("", ".", ".."):
        raise BadIntake("An uploaded file needs a name, not a folder.")
    path = folder / last
    folder.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return folder, path


def is_text(name: str) -> bool:
    """Whether a file name is UTF-8 text. Linux takes any bytes, and such a name can stand in no page."""
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _shown(name: str) -> str:
    return os.fsencode(name).decode("utf-8", "backslashreplace")[:120]


def _files(folder: Path, path: Path) -> tuple[dict, list, list]:
    """Every file under `path`, named from the top of `folder`. Links and `.git` are not followed.
    (files, skipped, (name, hash) of each file whose name is no UTF-8 text)"""
    files, skipped, odd = {}, [], []
    for here in _walk(path, folder, skipped):
        name = here.relative_to(folder).as_posix()
        try:
            content = here.read_bytes()
        except OSError:
            skipped.append({"file": _shown(name), "why": "It cannot be read."})
            continue
        if not is_text(name):
            odd.append((name, file_hash(content)))
            continue
        files[name] = {"content_hash": file_hash(content), "kind": kind_of(name, content)}
    return files, skipped, odd


def _walk(path: Path, top: Path, skipped: list):
    if path.is_symlink() or path.is_junction():
        skipped.append({"file": _shown(path.relative_to(top).as_posix()), "why": "It is a link."})
    elif path.is_dir():
        for child in sorted(path.iterdir()):
            if child.name != ".git":
                yield from _walk(child, top, skipped)
    else:
        yield path


def _tree_hash(files: dict, path: Path, folder: Path, odd: tuple | list = ()) -> str:
    """One file has its own hash. A folder has the hash of the list of its names and hashes."""
    if path.is_file() and files:
        return next(iter(files.values()))["content_hash"]
    listed = [[name, one["content_hash"]] for name, one in sorted(files.items())]
    # a name that is no text is listed as its bytes: no two names, odd or not, give the same entry
    listed += [[{"bytes": raw}, found] for raw, found in sorted((os.fsencode(name).hex(), found) for name, found in odd)]
    return file_hash(rfc8785.dumps(listed))  # as JSON, so that no name can pass for two


def _submodules(folder: Path, number: int) -> list[dict]:
    """Git brings the folder of a submodule empty. Without a gap nobody learns that code is missing."""
    listing = folder / ".gitmodules"
    if not listing.is_file() or listing.is_symlink():
        return []
    paths = re.findall(r"^\s*path\s*=\s*(.+?)\s*$", listing.read_text("utf-8", errors="replace"), re.MULTILINE)
    empty = [name for name in paths if not ((folder / name).is_dir() and any((folder / name).iterdir()))]
    return [_gap(f"submodule{number + place}", "unreadable_source", "code",
                 f"The code of the submodule {name} is not in the copy.", None) for place, name in enumerate(empty, 1)]


def _unreadable(one: Taken, left_out: list) -> list[dict]:
    """Binaries and files that could not be read: one gap for each kind of trouble, not one for each mesh."""
    lists = {"binary": [name for name, file in one.files.items() if file["kind"] == "binary"],
             "unread": [entry["file"] for entry in left_out if entry["input"] == one.id]}
    words = {"binary": "are no text files and were not read", "unread": "are links or could not be read"}
    return [_gap(f"{one.id}.{key}", "unreadable_source", one.kind,
                 f"{len(names)} files {words[key]}, such as {names[0]}.", None) for key, names in lists.items() if names]


def _gap(ident: str, kind: str, about: str, text: str, input_kind: str | None) -> dict:
    motion = input_kind in BLOCKS_MOTION
    return {"id": ident, "kind": kind, "about": about, "text": text[:300],
            "blocks": "all_motion" if motion else "nothing", "closed_by": "person"}
