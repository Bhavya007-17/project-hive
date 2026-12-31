"""One command from what a person handed in to the review bundle of a robot.

    python -m hive_composer.compose <run folder>             as the service starts it (see service/reading.py)
    python -m hive_composer.compose <run folder> --drafts    with bricks and modules that nobody approved, for tests

The folder holds order.json (work.Order); out/ gets the files of service/reading.py. A step that fails stops the run
with one sentence in out/stopped.txt. Nothing is skipped in silence: what this run does not do is a gap.
From the environment: BETTERLEAKS (the secret filter) and HIVE_COMPOSER_NETWORK (a JSON file, robot id to host_name,
ip, ros_domain_id and ros_distro). For the campus models, which see public code only: HIVE_COMPOSER_PUBLIC (a JSON file,
the list of the repositories that are public), HIVE_SLOTS and CREDENTIALS_DIRECTORY as the Executive has them.
"""

from __future__ import annotations

import asyncio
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
from hive_common.model_services import CAMPUS_URL
from hive_common.model_slots import Keys, SlotReader
from hive_common.models import ModelClient
from hive_models.clean_copy import NotClean
from hive_models.code_readers import CHECKER, READER, Stopped
from hive_models.read_robot import NoCode, fetch

from . import level, shapes
from .describe import manifest
from .library import load
from .match import embedding, find, meaning
from .outputs import agent_package, gap_report, join_record, remote_list, stream_cards, test_plan
from .read import fill_gaps, pipeline
from .service import reading
from .service.work import Built, NotRead, Order, hash_of

# Off by the lead's decision of 2027-01-01: the check of the search by meaning found that a name out of a private file can
# reach the models. Turn on when that check (T25) has passed.
CAMPUS_OPEN = False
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
    "compose.models": "No model was asked about unsettled code or documents, and no body prompt was written.",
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
    public: frozenset[str] = frozenset()  # repositories that a person listed as public
    client: ModelClient | None = None
    models: dict[str, str] | None = None  # job: model; None when no models are set up
    embed: Callable = embedding.embed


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
        matches = find.match(facts, library, body, order.intake, ros_distro=network.get("ros_distro"))
        step = "search by meaning"
        matches, unsure = _by_meaning(matches, facts, library, body, read.cleaned.folders, place, settings)
        if not network.get("ros_distro"):
            unsure["compose.ros_distro"] = (
                "The network settings name no ROS distribution for this robot, so no released driver is proven."
            )
        matches = shapes.check_against(confirmed(matches, order.answers), facts)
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
        gaps = [found, remote_gaps, _left_out(unsaid, unsure)]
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
        bundle = _bundle(order, package, graph, plan, matches, read.cleaned.hidden, unsure)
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


def _by_meaning(matches, facts, library, body, folders, place, settings) -> tuple[dict, dict]:
    """Two campus models for the roles that no code fits. When they cannot be asked, one sentence says why."""
    open_roles = sorted({one["role"] for one in matches["matches"] if one["brick"] is None})
    if not open_roles:
        return matches, {}
    if not any(one.get("repository") in settings.public for one in facts["inputs"]):
        why = "the code is not on the list of public code"
    elif settings.client is None or settings.models is None:
        why = "the call of the campus models is switched off or not set up"
    else:
        try:  # the answers are kept beside work/, so that the next reading of the run does not ask again
            found = asyncio.run(
                meaning.add(
                    matches,
                    facts,
                    library,
                    body,
                    folders,
                    settings.public,
                    settings.client,
                    settings.models,
                    settings.embed,
                    place.parent / "meaning",
                )
            )
            return found, {}
        except (Stopped, embedding.NoModel) as error:
            why = str(error)
    said = f"No model was asked for the roles that no code fits, because {why}: {', '.join(open_roles)}."
    return matches, {"compose.meaning": said}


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


def _left_out(sentences: list[str], unsure: dict[str, str]) -> list[dict]:
    """The gaps of what stream cards could not say, and of what this command does not do."""
    said = NOT_DONE | unsure | {f"compose.stream{number}": text for number, text in enumerate(sentences, 1)}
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


def _asks(match: dict) -> str:
    lines = "; ".join(f"{one['file']} line {one['lines'][0]}" for one in match["evidence"] if "lines" in one)
    place = f"{', '.join(match['interface']) or 'the code'} ({lines})"
    return f"Is {place} the {match['role']} of the {match['part']}, as {match['brick']}?"


def _said(answers: tuple) -> dict:
    """What a person said last about each match. The sentence of the question names what was looked at, so an answer
    holds only as long as the files still lead to the same question."""
    return {one["question"]["asks"]: one for one in answers if one["question"]["kind"] == "l2_match"}


def confirmed(matches: dict, answers: tuple) -> dict:
    """The matches with what a person confirmed. Only this binds an L2 match; a rejected one stays unbound."""
    said = _said(answers)
    result = []
    for one in matches["matches"]:
        given = said.get(_asks(one)) if one["level"] == "L2" else None
        if given and given["answer"] == "confirm":
            one = level.confirm(one, given["by"], given["at"])
        result.append(one)
    return matches | {"matches": result}


def questions(matches: dict, answers: tuple) -> list[dict]:
    """The L2 matches that nobody has said anything about."""
    said = _said(answers)
    wanted = [one for one in matches["matches"] if one["level"] == "L2" and _asks(one) not in said]
    return [
        {"item_id": f"q{number}", "kind": "l2_match", "about": one["role"], "skills": [], "asks": _asks(one)}
        for number, one in enumerate(wanted, 1)
    ]


def _bundle(order: Order, package: dict, graph: dict, plan: dict, matches: dict, hidden: tuple, unsure: dict) -> dict:
    """What a person has to settle: today the L2 matches. A conflict stays a gap until its choices can be offered."""
    warnings = [
        {"input_id": one["input"], "line": max(one.get("line", 1), 1), "says": str(one["why"])[:200]} for one in hidden
    ]
    # the bundle has no other place for a sentence about the whole reading; it names the first input
    first = package["inputs"][0]["id"]
    warnings += [{"input_id": first, "line": 1, "says": said[:300]} for said in unsure.values()]
    bundle = {
        "schema": "hive.review_bundle/v1",
        "run_id": order.run_id,
        "robot_id": order.robot_id,
        "version": order.version,
        "package_hash": package["package_hash"],
        "graph_hash": shapes.content_hash(graph),
        "plan_hash": plan["plan_hash"],
        "questions": questions(matches, order.answers),
        "warnings": warnings,
    }
    return pages.check(bundle | {"bundle_hash": hash_of(bundle, "bundle_hash")})


def write(out: Path, built: Built, extra: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    files = {name: getattr(built, part) for part, name in reading.FILES.items()} | extra
    for name, content in files.items():
        (out / name).write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _campus() -> tuple[ModelClient | None, dict | None]:
    """The model client of the Composer. Nothing when the slots, the key or one of the two choices is missing."""
    if not CAMPUS_OPEN:
        return None, None
    slots_file, folder = os.environ.get("HIVE_SLOTS"), os.environ.get("CREDENTIALS_DIRECTORY")
    if not slots_file or not folder:
        return None, None
    slots = SlotReader(Path(slots_file))
    chosen = {job: slots.slot(job) for job in (READER, CHECKER)}
    if not all(chosen.values()):
        return None, None
    client = ModelClient("composer", slots, Keys.load(Path(folder), {"arc": CAMPUS_URL}))
    return client, fill_gaps.models_for(chosen[READER]["model"], chosen[CHECKER]["model"])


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
        public = os.environ.get("HIVE_COMPOSER_PUBLIC")
        client, models = _campus()
        settings = Settings(
            Path(program),
            pages.read(Path(network).read_bytes()),
            drafts=bool(argv[1:]),
            uploads=folder.parent.parent / "uploads",
            public=frozenset(pages.read(Path(public).read_bytes())) if public else frozenset(),
            client=client,
            models=models,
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
