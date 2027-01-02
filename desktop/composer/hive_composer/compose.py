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
import json
import math
import os
import shutil
import signal
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

from hive_common import pages
from hive_common.model_services import CAMPUS_URL
from hive_common.model_slots import Keys, SlotReader
from hive_common.models import ModelClient
from hive_models.body_prompt import WRITER
from hive_models.clean_copy import NotClean
from hive_models.code_readers import CHECKER, READER, Stopped
from hive_models.read_robot import NoCode, fetch

from . import level, shapes
from .configure import configure as set_up_skills
from .describe import body as body_rule
from .describe import manifest
from .library import load
from .match import embedding, find, meaning, released
from . import written
from .outputs import agent_package, gap_report, join_record, remote_list, stream_cards, test_plan
from .read import fill_gaps, pipeline
from .read.intake import BadIntake
from .sandbox import setups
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
    BadIntake,
    OSError,
)


@dataclass(frozen=True)
class Settings:
    program: Path  # Betterleaks
    network: dict  # robot id: host_name, ip, ros_domain_id; skill_test_time_s once a person has set it
    drafts: bool = False
    uploads: Path | None = None
    fetcher: Callable = fetch
    configure: Callable | None = None
    now: Callable[[], float] = time.time
    public: frozenset[str] = frozenset()  # repositories that a person listed as public
    client: ModelClient | None = None
    models: dict[str, str] | None = None  # job: model; None when no models are set up
    embed: Callable = embedding.embed
    setups: Callable = setups.jobs  # which launch and xacro files the sandbox expands


def compose(order: Order, place: Path, settings: Settings) -> tuple[Built, dict]:
    """(the five files that the service checks, the further files by name). NotRead with the step that stopped."""
    step = "start"
    campus = asyncio.Runner()  # one event loop for all model calls: the client keeps its connections to it
    try:
        configure = settings.configure or set_up_skills
        network = settings.network.get(order.robot_id)
        if network is None:
            raise NotRead(f"The network settings have no address for {order.robot_id}.")
        test_time_s = _test_time(order.robot_id, network)
        step = "read"
        known = place.parent / "setups.json"  # beside work/, which the next reading of the run empties

        def jobs(taken, cleaned):
            return settings.setups(cleaned.hide(order.intake), taken, cleaned, order.setup_id, known)

        read = pipeline.read(
            order.intake, place, settings.program, order.robot_id, settings.uploads, settings.fetcher, jobs=jobs
        )
        hide = read.cleaned.hide  # a person can have typed what the filter found in the code
        order = replace(order, intake=hide(order.intake), answers=hide(order.answers), margins=hide(order.margins))
        step = "fill gaps"
        found = read.facts | ({"picked": True} if order.setup_id else {})  # only a person picks
        facts, unsure, orders, to_choose = _fill_gaps(found, read.cleaned.folders, place, settings, campus)
        facts = fill_gaps.decided(facts, to_choose, order.answers)
        step = "match"
        library = load(drafts=settings.drafts)
        body = body_of(facts, order.intake, library)
        matches = find.match(facts, library, body, order.intake, ros_distro=network.get("ros_distro"))
        step = "search by meaning"
        matches, said = _by_meaning(matches, facts, library, body, read.cleaned.folders, place, settings, campus)
        unsure |= said
        if not network.get("ros_distro"):
            unsure["compose.ros_distro"] = (
                "The network settings name no ROS distribution for this robot, so no released driver is proven."
            )
        if not library.bricks:  # a drone gets this far: its firmware names the body
            unsure["compose.library"] = _nothing_approved()
        matches = shapes.check_against(confirmed(matches, order.answers), facts)
        step = "describe"
        description = manifest.describe(facts, matches, library, order.robot_id, body, told="body" in order.intake)
        unsure |= body_rule.on_a_word(facts, order.intake, body)
        step = "stream cards"
        cards, unsaid = stream_cards.build(order.robot_id, facts, matches)
        step = "join record"
        join, join_gaps = join_record.build(order.intake, body, network, facts, description, matches, cards, library)
        step = "configure"  # after the join record: a skill is granted only when Hive may command the robot
        handed = [*body_rule.airframe(facts, order.intake), *description["gaps"], *join_gaps]
        made = configure(facts, matches, description, library, cards, join, handed, order.margins)
        step = "document hints"
        why = _no_model(facts, settings)
        hinted = []
        if not why:
            hinted, why = written.hints(
                facts, read.cleaned, settings.public, settings.client, settings.models, place.parent / "hints", campus
            )
        if why and read.cleaned.documents:
            unsure["compose.hints"] = f"No model read the documents for things to check, because {why}."
        step = "remote list"
        stated = [row["source"].get("stated_at", 0) for row in made["limits"]]
        remote, remote_gaps = remote_list.build(
            join, description, made["limits"], made["gaps"], max(stated, default=0) or settings.now()
        )
        step = "body prompt"
        text, why = written.prompt(
            description["facts"], made["limits"], settings.client, settings.models, place.parent / "prompt", campus
        )
        if why:
            unsure["compose.prompt"] = f"No body prompt was written, because {why}."
        elif _said(order.answers, "body_prompt").get(written.asks(text), {}).get("answer") == "reject":
            unsure["compose.prompt"] = "A person rejected the body prompt, so the package has none."
            text = None
        gaps = [made["gaps"], remote_gaps, hinted, _left_out(unsaid, unsure)]
        step = "gap report"
        report = gap_report.build(order.robot_id, order.version, made["skills"], *gaps)
        step = "package"
        parent = {} if order.parent_version is None else {"parent_version": order.parent_version}
        packaged = partial(
            agent_package.build,
            prompt=text,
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
            cannot=made["cannot"],
            **parent,
        )
        package = packaged(gaps=report["gaps"])
        step = "test plan"
        firmware = order.intake.get("firmware", {}).get("version")
        plan, graph, untested = test_plan.build(order.run_id, package, facts, test_time_s, firmware)
        if untested:  # a person sees at the review what no test will show; it is for him, so the plan stays
            report = gap_report.build(order.robot_id, order.version, made["skills"], *gaps, _untested(untested))
            package = packaged(gaps=report["gaps"])
        step = "review bundle"
        choices = fill_gaps.questions(to_choose, order.answers)
        bundle = _bundle(order, package, graph, plan, matches, read.cleaned.hidden, unsure, orders, choices)
    except (NotRead, setups.Several):
        raise
    except STOPS as error:
        raise NotRead(f"The step '{step}' stopped: {str(error)[:300]}") from error
    finally:
        campus.close()
    extra = {"join-record.json": join, "gap-report.json": report, "facts.json": facts, "not-tested.json": untested}
    return Built(package, graph, plan, bundle, matches), extra


def _no_model(facts: dict, settings) -> str:
    """Why no campus model may or can be asked about this robot, or ""."""
    if not any(one.get("repository") in settings.public for one in facts["inputs"]):
        return "the code is not on the list of public code"
    if settings.client is None or settings.models is None:
        return "the call of the campus models is switched off or not set up"
    return ""


def _fill_gaps(facts, folders, place, settings, campus) -> tuple[dict, dict, list, list]:
    """Two campus models read the spots that the parsers could not settle.
    (facts, why not, orders found in the code, what a person has to choose)"""
    if not facts["unclear"]:
        return facts, {}, [], []
    why = _no_model(facts, settings)
    if not why:
        try:
            found = campus.run(
                fill_gaps.fill(
                    facts, folders, settings.public, settings.client, settings.models, place.parent / "fill"
                )  # fmt: skip
            )
            orders = [one for one in found.orders_in_the_code if one.get("stands_there")]
            return found.facts, {}, orders, found.to_choose
        except Stopped as error:
            why = str(error)
    said = f"No model read the {len(facts['unclear'])} unclear spots of the code, because {why}. They stay open."
    return facts, {"compose.fill_gaps": said}, [], []


def _by_meaning(matches, facts, library, body, folders, place, settings, campus) -> tuple[dict, dict]:
    """Two campus models for the roles that no code fits. When they cannot be asked, one sentence says why."""
    open_roles = sorted({one["role"] for one in matches["matches"] if one["brick"] is None})
    if not open_roles:
        return matches, {}
    why = _no_model(facts, settings)
    if not why:
        try:  # the answers are kept beside work/, so that the next reading of the run does not ask again
            found = campus.run(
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
    return matches, {"compose.meaning": _open_roles(open_roles, why)}


def _open_roles(roles: list[str], why: str) -> str:
    """One sentence of at most 300 signs. It gives the number of the roles first and says how many it does not name."""
    why = why if len(why) <= 150 else f"{why[:147]}..."
    head = f"No model was asked for {len(roles)} roles that no code fits, because {why}: "
    for shown in range(len(roles), -1, -1):
        rest = f"{' and ' if shown else ''}{len(roles) - shown} more" if shown < len(roles) else ""
        said = f"{head}{', '.join(roles[:shown])}{rest}."
        if len(said) <= 300:
            break
    return said


def body_of(facts: dict, intake: dict, library) -> str:
    """The kind of body. Stops the run when the signs in the files do not agree or are too few."""
    if "firmware" not in intake and not library.bricks:
        raise NotRead(_nothing_approved())
    found = find.match(facts, library, "wheeled_base_with_arm", intake)["matches"]
    body, why = body_rule.kind(facts, intake, found)
    if body is None:
        raise NotRead(why + (_for_ros_1(facts["packages"]) or _not_opened(facts["gaps"]) + _not_here(facts)))
    return body


def _for_ros_1(packages: list[dict]) -> str:
    asked = [{one["name"] for one in package["depends"]} for package in packages]
    old = sum("catkin" in names for names in asked)
    if not old or any(name.startswith("ament_") or name in ("rclcpp", "rclpy") for names in asked for name in names):
        return ""
    return f" The code is for ROS 1, which Hive does not read: catkin builds its packages ({old}), and none asks for ROS 2."


def _not_opened(gaps: list[dict]) -> str:
    """The launch or model file of the picked setup that did not open. What it lacks is often what would tell the body."""
    texts = [gap["text"] for gap in gaps if gap["id"].startswith("setup") and "could not be expanded" in gap["text"]]
    return f" One file that may tell it did not open: {texts[0]}" if texts else ""


def _not_here(facts: dict) -> str:
    """Code that would tell the body and that nobody handed in: submodules, and packages that the launch files start programs of."""
    own = {one["name"] for one in facts["packages"]}
    gone = sorted({node["package"] for node in facts["launch_nodes"] if node.get("package")} - own)
    gone = [name for name in gone if released.version_of(name) is None]
    said = [gap["text"] for gap in facts["gaps"] if gap["id"].startswith("submodule")][:3]
    if gone:
        said.append(f"The launch files start programs of {', '.join(gone[:5])}{' and others' if gone[5:] else ''}, "
                    "whose code is not here. Hand in its repository too.")
    return "".join(f" {one}" for one in said)


def _nothing_approved() -> str:
    """Said when no brick was loaded: without --drafts only approved ones are."""
    waiting = len(load(drafts=True).bricks)
    return (
        f"No brick of the library is approved yet ({waiting} wait), so nothing in the files can be recognised. "
        "A person is asked about them with: python -m hive_composer.library.review approve"
    )


def _test_time(robot_id: str, network: dict) -> float | None:
    """The longest that a skill test may run on this robot. Only a person sets it; no number stands in for it."""
    seconds = network.get("skill_test_time_s")
    if seconds is None or (type(seconds) in (int, float) and 0 < seconds < math.inf):
        return seconds
    raise NotRead(f"skill_test_time_s of {robot_id} in the network settings is no number of seconds above 0.")


def _untested(sentences: list[tuple[str, list[str]]]) -> list[dict]:
    """One gap for each test that the plan could not write, with the skills that it is about."""
    return [
        {
            "id": f"compose.test{number}",
            "kind": "calibration_required",
            "about": skills[0] if skills else f"compose.test{number}",
            "text": text[:300],
            "blocks": "nothing",
            "closed_by": "person",
        }
        | ({"skills": sorted(set(skills))} if skills else {})
        for number, (text, skills) in enumerate(sentences, 1)
    ]


def _left_out(sentences: list[str], unsure: dict[str, str]) -> list[dict]:
    """The gaps of what stream cards could not say, and of what this run could not do."""
    said = unsure | {f"compose.stream{number}": text for number, text in enumerate(sentences, 1)}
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


def _said(answers: tuple, kind: str = "l2_match") -> dict:
    """What a person said last about each question of this kind. The sentence of the question names what was looked at, so an answer
    holds only as long as the files still lead to the same question."""
    return {one["question"]["asks"]: one for one in answers if one["question"]["kind"] == kind}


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


def _bundle(
    order: Order, package: dict, graph: dict, plan: dict, matches: dict, hidden: tuple, unsure: dict, orders: list,
    choices: list,
) -> dict:
    """What a person has to settle: today the L2 matches. A conflict stays a gap until its choices can be offered."""
    warnings = [
        {"input_id": one["input"], "line": max(one.get("line", 1), 1), "says": str(one["why"])[:200]} for one in hidden
    ]
    # the bundle has no other place for a sentence about the whole reading; it names the first input
    first = package["inputs"][0]["id"]
    warnings += [{"input_id": first, "line": 1, "says": said[:300]} for said in unsure.values()]
    warnings += [
        {
            "input_id": first,
            "line": 1,
            "says": f"Text that speaks to an AI model: {one['file']} line {one['line']}."[:300],
        }
        for one in orders
    ]
    asked = questions(matches, order.answers)
    if "body_prompt" in package:
        prompt_asks = written.asks(package["body_prompt"])
        if prompt_asks not in _said(order.answers, "body_prompt"):
            asked.append(
                {
                    "item_id": f"q{len(asked) + 1}",
                    "kind": "body_prompt",
                    "about": "body_prompt",
                    "skills": [],
                    "asks": prompt_asks,
                }
            )
    asked += [{"item_id": f"q{number}"} | one for number, one in enumerate(choices, len(asked) + 1)]
    bundle = {
        "schema": "hive.review_bundle/v1",
        "run_id": order.run_id,
        "robot_id": order.robot_id,
        "version": order.version,
        "package_hash": package["package_hash"],
        "graph_hash": shapes.content_hash(graph),
        "plan_hash": plan["plan_hash"],
        "questions": asked,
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
    slots_file, folder = os.environ.get("HIVE_SLOTS"), os.environ.get("CREDENTIALS_DIRECTORY")
    if not slots_file or not folder:
        return None, None
    slots = SlotReader(Path(slots_file))
    chosen = {job: slots.slot(job) for job in (READER, CHECKER)}
    if not all(chosen.values()):
        return None, None
    client = ModelClient("composer", slots, Keys.load(Path(folder), {"arc": CAMPUS_URL}))
    models = fill_gaps.models_for(chosen[READER]["model_id"], chosen[CHECKER]["model_id"])
    if writer := slots.slot(WRITER):  # without one the run says that no body prompt was written
        models[WRITER] = writer["model_id"]
    return client, models


def _kept(variable: str, path: str, shape: type, entries: type):
    """A settings file that a person keeps: a table of tables, or a list of texts."""
    try:
        kept = pages.read(Path(path).read_bytes())
        parts = kept.values() if isinstance(kept, dict) else kept
        if isinstance(kept, shape) and all(isinstance(one, entries) for one in parts):
            return kept
    except (OSError, ValueError, TypeError):
        pass
    wanted = "a table of robot ids" if shape is dict else "a list of addresses"
    raise NotRead(f"The file {Path(path).name} of {variable} cannot be read as {wanted}.")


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
        networks = _kept("HIVE_COMPOSER_NETWORK", network, dict, dict)
        public = frozenset(_kept("HIVE_COMPOSER_PUBLIC", public, list, str)) if public else frozenset()
        client, models = _campus()
        settings = Settings(
            Path(program),
            networks,
            drafts=bool(argv[1:]),
            uploads=folder.parent.parent / "uploads",
            public=public,
            client=client,
            models=models,
        )
        built, extra = compose(order, folder / "work", settings)
    except NotRead as stopped:
        (out / reading.SAID).write_text(f"{stopped}\n", encoding="utf-8")
        print(stopped, file=sys.stderr)
        return reading.STOPPED
    except setups.Several as found:
        (out / reading.SETUPS).write_text(json.dumps(found.listed, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    write(out, built, extra)
    return 0


if __name__ == "__main__":
    sys.exit(main())
