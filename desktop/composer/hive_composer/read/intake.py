"""Takes the inputs of a robot as they are: every file gets a kind and a hash, and nothing is run.

The originals are only hashed. What Hive stores and reads is the clean copy (redact.py), so no secret is kept.
"""

import hashlib
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from hive_common import pages
from hive_models.read_robot import NoCode, fetch

REPOSITORY = re.compile(r"(https://|ssh://|git@[\w.-]+:)[^\s]+")  # no other form: git reads "-..." and "ext::..." as orders
REQUIRED = ("code", "urdf", "param_file", "deploy_config")
BLOCKS_MOTION = ("code", "urdf", "param_file")  # without them nothing may move
SOURCES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".py"}
CONFIG = {".yaml", ".yml", ".json", ".toml", ".conf", ".ini", ".cfg", ".service", ".env", ".sh"}
DOCUMENTS = {".md", ".txt", ".rst", ".pdf"}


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
    folder: Path | None = None  # where its files stand: the top of the repository, or the folder of one upload
    files: dict[str, dict] = field(default_factory=dict)

    def record(self) -> dict:
        """The entry of hive.package/v1 `inputs`."""
        entry = {"id": self.id, "kind": self.kind, "path": self.path, "content_hash": self.content_hash}
        return entry | ({"commit": self.commit} if self.commit else {})


@dataclass(frozen=True)
class Intake:
    robot_id: str
    taken: tuple[Taken, ...]
    missing: tuple[str, ...]  # the kinds a person marked "not provided"
    gaps: tuple[dict, ...]
    left_out: tuple[dict, ...]  # file and why


def take(message: dict, place: Path, uploads: Path | None = None, fetcher=fetch) -> Intake:
    """Fetches the code at its commit, hashes every input and lists what is missing. BadIntake with the first error."""
    if wrong := pages.errors(message, "hive.intake/v1"):
        raise BadIntake(wrong[0])
    taken, gaps, left_out, repos, numbers = [], [], [], {}, {}
    for entry in message["inputs"]:
        kind = entry["kind"]
        numbers[kind] = numbers.get(kind, 0) + 1
        ident = f"{kind}{numbers[kind]}"
        if "repo" in entry and "commit" in entry:
            folder = _checkout(entry["repo"], entry["commit"], place, repos, fetcher)
            path = _inside(folder, entry["path"])
        elif "content_hash" in entry:
            folder, path = _upload(uploads, entry, place / ident)
        else:
            raise BadIntake(f"{entry['path']}: an input needs repo and commit, or content_hash.")
        files, skipped = _files(folder, path)
        left_out += [{"file": one["file"], "why": one["why"], "input": ident} for one in skipped]
        if not files:
            gaps.append(_gap(f"{ident}.empty", "unreadable_source", kind, f"{entry['path']} holds no readable file.", kind))
        content = entry.get("content_hash") or _tree_hash(files, path, folder)
        taken.append(Taken(ident, kind, entry["path"], content, entry.get("commit", ""), folder, files))
    for kind in message["not_provided"]:
        if kind in REQUIRED:
            gaps.append(_gap(f"missing.{kind}", "unreadable_source", kind, f"The input {kind} was not provided.", kind))
    flies = "firmware" in message
    given = {one.kind for one in taken} | set(message["not_provided"])
    for kind in ("code", "param_file") if flies else ("code", "urdf"):
        if kind not in given:
            gaps.append(_gap(f"missing.{kind}", "unreadable_source", kind, f"The input {kind} was not provided.", kind))
    for one in taken:
        gaps += _unreadable(one, left_out)
    return Intake(message["robot_id"], tuple(taken), tuple(message["not_provided"]), tuple(gaps), tuple(left_out))


def file_hash(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def kind_of(name: str, content: bytes) -> str:
    """source, launch, parameter, urdf, deploy_config, document, binary or other."""
    path = Path(name)
    end = path.suffix.lower()
    if end == ".pdf":
        return "document"
    if b"\0" in content:
        return "binary"
    if ".launch" in path.name or path.name.endswith("_launch.py") or "launch" in path.parts[:-1] and end in {".py", ".xml", ".yaml"}:
        return "launch"
    if end in {".urdf", ".xacro", ".srdf", ".sdf"}:
        return "urdf"
    if end in SOURCES:
        return "source"
    if end in {".params", ".parm"} or end in {".yaml", ".yml"}:
        return "parameter"
    if path.name.startswith(("Dockerfile", "docker-compose", "compose.")) or end in CONFIG:
        return "deploy_config"
    return "document" if end in DOCUMENTS else "other"


def freeze(folder: Path) -> None:
    """Makes every file of a copy read-only, so that nobody changes what was hashed."""
    for path in folder.rglob("*"):
        if path.is_file() and not path.is_symlink():
            path.chmod(path.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def _checkout(repo: str, commit: str, place: Path, repos: dict, fetcher) -> Path:
    if not REPOSITORY.fullmatch(repo):
        raise BadIntake(f"{repo!r} is not a repository address: it starts with https://, ssh:// or git@host:.")
    if (repo, commit) not in repos:
        folder = place / f"repo{len(repos) + 1}"
        try:
            fetcher(repo, commit, folder)
        except NoCode as wrong:
            raise BadIntake(str(wrong)) from wrong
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
    path = folder / Path(entry["path"]).name
    folder.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return folder, path


def _files(folder: Path, path: Path) -> tuple[dict, list]:
    """Every file under `path`, named from the top of `folder`. Links and `.git` are not followed."""
    files, skipped = {}, []
    for here in _walk(path, folder, skipped):
        name = here.relative_to(folder).as_posix()
        try:
            content = here.read_bytes()
        except OSError:
            skipped.append({"file": name, "why": "It cannot be read."})
            continue
        files[name] = {"content_hash": file_hash(content), "kind": kind_of(name, content)}
    return files, skipped


def _walk(path: Path, top: Path, skipped: list):
    if path.is_symlink() or path.is_junction():
        skipped.append({"file": path.relative_to(top).as_posix(), "why": "It is a link."})
    elif path.is_dir():
        for child in sorted(path.iterdir()):
            if child.name != ".git":
                yield from _walk(child, top, skipped)
    else:
        yield path


def _tree_hash(files: dict, path: Path, folder: Path) -> str:
    """One file has its own hash. A folder has the hash of the list of its hashes and names."""
    if path.is_file() and files:
        return next(iter(files.values()))["content_hash"]
    lines = "".join(f"{one['content_hash']}  {name}\n" for name, one in sorted(files.items()))
    return file_hash(lines.encode())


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
