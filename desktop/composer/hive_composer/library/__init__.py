"""The brick library and the module library: what known robot code means.

`load()` gives only what a person approved. `load(drafts=True)` gives everything and says so in `drafts`;
the service refuses a package made that way.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from hive_composer import shapes

HERE = Path(__file__).parent


class BadLibrary(Exception):
    pass


@dataclass(frozen=True)
class Library:
    roles: dict  # id to role
    bricks: dict  # id to brick
    modules: dict  # id to module
    drafts: bool
    hash: str  # over everything loaded


def _read(path: Path) -> list:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def _collect(shape: str, paths) -> dict:
    found: dict = {}
    for path in paths:
        for thing in _read(path):
            try:
                shapes.check(shape, thing)
            except shapes.BadShape as error:
                raise BadLibrary(f"{path.name}: {thing.get('id')}: {error}") from error
            if thing["id"] in found:
                raise BadLibrary(f"{path.name}: the {shape} {thing['id']} stands there twice")
            found[thing["id"]] = thing
    return found


def _links(roles: dict, bricks: dict, modules: dict):
    """What a brick or module names has to be in the library."""
    for brick in bricks.values():
        if brick["role"] not in roles:
            yield f"brick {brick['id']}: there is no role {brick['role']}"
        for module in brick["modules"]:
            if module not in modules:
                yield f"brick {brick['id']}: there is no module {module}"
    for module in modules.values():
        for need in module["roles"]:
            for role in shapes.roles_of(need):
                if role not in roles:
                    yield f"module {module['id']}: there is no role {role}"
    for role in roles.values():
        for other in role["needs"]:
            if other not in roles:
                yield f"role {role['id']}: there is no role {other}"


def load(drafts: bool = False, folder: Path = HERE) -> Library:
    roles = _collect("role", [folder / "roles.yaml"] if (folder / "roles.yaml").is_file() else [])
    bricks = _collect("brick", sorted((folder / "bricks").glob("*.yaml")))
    modules = _collect("module", sorted((folder / "modules").glob("*.yaml")))
    if problem := next(_links(roles, bricks, modules), None):
        raise BadLibrary(problem)
    if not drafts:
        bricks = {k: v for k, v in bricks.items() if shapes.is_approved(v)}
        modules = {k: v for k, v in modules.items() if shapes.is_approved(v)}
    everything = [sorted(part.items()) for part in (roles, bricks, modules)]
    return Library(roles, bricks, modules, drafts, shapes.content_hash(everything))
