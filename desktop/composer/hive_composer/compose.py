"""One command from what a person handed in to the review bundle of a robot.

    python -m hive_composer.compose <run folder>             as the service starts it (see service/reading.py)
    python -m hive_composer.compose <run folder> --drafts    with bricks and modules that nobody approved, for tests

The folder holds order.json (work.Order); out/ gets the files of service/reading.py. A step that fails stops the run
with one sentence in out/stopped.txt. Nothing is skipped in silence: what this run does not do is a gap.
From the environment: BETTERLEAKS (the secret filter) and HIVE_COMPOSER_NETWORK (a JSON file, robot id to address).
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import signal
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hive_common import pages
from hive_models.clean_copy import NotClean
from hive_models.read_robot import NoCode, fetch

from . import shapes
from .describe import manifest
from .library import load
from .match import find
from .outputs import agent_package, gap_report, join_record, remote_list, stream_cards, test_plan
from .read import pipeline
from .service import reading
from .service.work import Built, NotRead, Order, hash_of

# What a step raises when the robot's files or the settings do not allow it to go on. Any other error is a mistake.
STOPS = (
    pages.BadMessage,
    NotClean,
    NoCode,
    manifest.NotSaved,
    join_record.NoRecord,
    agent_package.BadPackage,
    gap_report.NoGap,
    OSError,
    ValueError,
)
NOT_DONE = {  # what this command leaves out today; each is a gap of every run
    "compose.launch_files": "Launch and xacro files were not expanded: nothing ran them. What hangs on them is unsure.",
    "compose.models": "No model was asked about code, documents or matches, and no body prompt was written.",
}


@dataclass(frozen=True)
class Settings:
    program: Path  # Betterleaks
    network: dict  # robot id: host_name, ip, ros_domain_id
    drafts: bool = False
    uploads: Path | None = None
    fetcher: Callable = fetch
    configure: Callable | None = None
    now: Callable[[], float] = time.time


def compose(order: Order, place: Path, settings: Settings) -> tuple[Built, dict]:
    """(the five files that the service checks, the further files by name). NotRead with the step that stopped."""
    step = "start"
    try:
        configure = settings.configure or _configure()
        if order.setup_id:
            raise NotRead(
                "A picked setup needs the launch files to be expanded, and this command does not do that yet."
            )
        network = settings.network.get(order.robot_id)
        if network is None:
            raise NotRead(f"The network settings have no address for {order.robot_id}.")
        step = "read"
        read = pipeline.read(order.intake, place, settings.program, order.robot_id, settings.uploads, settings.fetcher)
        facts = read.facts
        step = "match"
        library = load(drafts=settings.drafts)
        body = body_of(facts, order.intake, library)
        matches = find.match(facts, library, body, order.intake)
        step = "describe"
        description = manifest.describe(facts, matches, library, order.robot_id, body)
        step = "stream cards"
        cards, unsaid = stream_cards.build(order.robot_id, facts, matches)
        step = "configure"
        made = configure(facts, matches, description, library, order.robot_id, body, order.margins)
        step = "join record"
        join, join_gaps = join_record.build(order.intake, body, network, facts, description, matches, library)
        step = "remote list"
        found = [*description["gaps"], *made["gaps"], *join_gaps]
        stated = [row["source"].get("stated_at", 0) for row in made["limits"]]
        remote, remote_gaps = remote_list.build(
            join, description, made["limits"], found, max(stated, default=0) or settings.now()
        )
        gaps = [found, remote_gaps, _left_out(unsaid)]
        step = "gap report"
        report = gap_report.build(order.robot_id, order.version, made["skills"], *gaps)
        step = "package"
        parent = {} if order.parent_version is None else {"parent_version": order.parent_version}
        package = agent_package.build(
            robot_id=order.robot_id,
            body=body,
            version=order.version,
            created_at=round(settings.now(), 3),
            inputs=description["inputs"],
            software=_software(matches),
            parts=made["parts"],
            facts=description["facts"],
            streams=cards,
            skills=made["skills"],
            limits=made["limits"],
            remote_control=remote,
            join=join,
            gaps=report["gaps"],
            cannot=made["cannot"],
            **parent,
        )
        step = "test plan"
        plan, graph, untested = test_plan.build(order.run_id, package, facts)
        step = "review bundle"
        bundle = _bundle(order, package, graph, plan, matches, read.cleaned.hidden)
    except (NotRead, *_several()):
        raise
    except STOPS as error:
        raise NotRead(f"The step '{step}' stopped: {str(error)[:300]}") from error
    extra = {"join-record.json": join, "gap-report.json": report, "facts.json": facts, "not-tested.json": untested}
    return Built(package, graph, plan, bundle, matches), extra


def _configure() -> Callable:
    try:
        return importlib.import_module("hive_composer.configure").configure
    except ModuleNotFoundError as error:
        raise NotRead("The step that sets up the skills (configure) is not built yet.") from error


def _several() -> tuple[type[Exception], ...]:
    """What the setups step raises when a person has to pick one. Nothing while that step is not there."""
    try:
        return (importlib.import_module("hive_composer.sandbox.setups").Several,)
    except ModuleNotFoundError as error:
        if error.name != "hive_composer.sandbox.setups":
            raise
        return ()


def body_of(facts: dict, intake: dict, library) -> str:
    """The kind of body, from what the files show: a firmware means it flies, otherwise the roles that a brick names."""
    if "firmware" in intake:
        return "multirotor"
    found = find.match(facts, library, "wheeled_base_with_arm", intake)["matches"]
    parts = {one["role"].partition(".")[0] for one in found if one["level"] != "L0"}
    if "base" in parts:
        return "wheeled_base_with_arm" if "arm" in parts else "wheeled_base"
    if "arm" in parts:
        return "fixed_arm"
    raise NotRead("The files show neither a base nor an arm, and no firmware was named: the kind of body is unknown.")


def _left_out(sentences: list[str]) -> list[dict]:
    """The gaps of what stream cards could not say, and of what this command does not do."""
    said = NOT_DONE | {f"compose.stream{number}": text for number, text in enumerate(sentences, 1)}
    return [
        {
            "id": ident,
            "kind": "unreadable_source",
            "about": ident,
            "text": text[:300],
            "blocks": "nothing",
            "closed_by": "person",
        }  # fmt: skip
        for ident, text in said.items()
    ]


def _software(matches: dict) -> list[dict]:
    """The released packages that a match proved, each with its version."""
    found = {one["release"]["package"]: one["release"]["version"] for one in matches["matches"] if "release" in one}
    return [{"name": name, "version": version} for name, version in sorted(found.items())]


def _bundle(order: Order, package: dict, graph: dict, plan: dict, matches: dict, hidden: tuple) -> dict:
    """What a person has to settle: today the L2 matches. A conflict stays a gap until its choices can be offered."""
    questions = [
        {
            "item_id": f"q{number}",
            "kind": "l2_match",
            "about": one["role"],
            "skills": [],
            "asks": f"Is {', '.join(one['interface']) or one['brick']} the {one['role']} of the {one['part']}?",
        }  # fmt: skip
        for number, one in enumerate((m for m in matches["matches"] if m["level"] == "L2"), 1)
    ]
    warnings = [
        {"input_id": one["input"], "line": max(one.get("line", 1), 1), "says": str(one["why"])[:200]} for one in hidden
    ]
    bundle = {
        "schema": "hive.review_bundle/v1",
        "run_id": order.run_id,
        "robot_id": order.robot_id,
        "version": order.version,
        "package_hash": package["package_hash"],
        "graph_hash": shapes.content_hash(graph),
        "plan_hash": plan["plan_hash"],
        "questions": questions,
        "warnings": warnings,
    }
    return pages.check(bundle | {"bundle_hash": hash_of(bundle, "bundle_hash")})


def write(out: Path, built: Built, extra: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    files = {name: getattr(built, part) for part, name in reading.FILES.items()} | extra
    for name, content in files.items():
        (out / name).write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) not in (1, 2) or argv[1:] not in ([], ["--drafts"]):
        print(__doc__, file=sys.stderr)
        return 2
    folder = Path(argv[0])
    out = folder / "out"
    out.mkdir(parents=True, exist_ok=True)
    # a closed run is ended with SIGTERM; as an exit it still passes the finally blocks, which remove the sandbox
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    if (folder / "work").exists():
        shutil.rmtree(folder / "work")  # left by the reading before; the service empties only out/
    try:
        order = Order(**pages.read((folder / "order.json").read_bytes()))
        program, network = os.environ.get("BETTERLEAKS"), os.environ.get("HIVE_COMPOSER_NETWORK")
        if not program or not network:
            raise NotRead("BETTERLEAKS and HIVE_COMPOSER_NETWORK have to be set before a robot can be read.")
        settings = Settings(
            Path(program),
            pages.read(Path(network).read_bytes()),
            drafts=bool(argv[1:]),
            uploads=folder.parent.parent / "uploads",
        )
        built, extra = compose(order, folder / "work", settings)
    except NotRead as stopped:
        (out / reading.SAID).write_text(f"{stopped}\n", encoding="utf-8")
        print(stopped, file=sys.stderr)
        return reading.STOPPED
    except _several() as found:
        (out / reading.SETUPS).write_text(json.dumps(found.listed, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    write(out, built, extra)
    return 0


if __name__ == "__main__":
    sys.exit(main())
