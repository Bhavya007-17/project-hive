"""Reads robots with the whole Composer and counts right, missed and wrong facts and wrong grants (compare.py).

    BETTERLEAKS=<program> python -m score.run <answers> <clones> <empty folder> [--counts]

Run it in desktop/composer. <answers> holds one file for each robot in the form of tests/robots/answers.py, <clones> their
code under the name of `repo`. A file firmware.json beside the answers names the autopilot of each drone, as a person would.

--counts prints numbers only, no name and no fact.

The grants are counted twice: as they are, and as they would be if a person had said what only a person can say: nothing
else commands, Hive may, there is a stop, and the robot model and the settings are those in the code. Without these answers
one such gap blocks every robot as a whole, and "no wrong grant" would only mean that nobody looked behind it.

It loads draft bricks, which nobody approved, and calls no model. The robot's distribution is said to be jazzy for all,
because only then a released driver can be proven: the hardest case for a wrong grant.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from hive_composer import compose, configure
from hive_composer.outputs.gap_report import stops
from hive_composer.read import pipeline
from hive_composer.sandbox import setups
from hive_composer.service import work
from tests.robots import answers as right

from . import compare

NETWORK = {"rover-01": {"host_name": "rover-01.hive.lan", "ip": "10.42.0.20", "ros_domain_id": 20, "ros_distro": "jazzy"}}
PROGRAM = Path(os.environ.get("BETTERLEAKS", "betterleaks"))


def commit_of(clone: Path) -> str:
    return subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def order_of(answers, clones: Path, firmware: dict) -> tuple[work.Order, compose.Callable]:
    clone = clones / answers.repo
    if commit_of(clone) != answers.commit:
        raise ValueError(f"The clone of {answers.robot} is not at the commit of its answers.")

    def fetch(repo, commit, target):
        shutil.copytree(clone, target, symlinks=True, ignore=shutil.ignore_patterns(".git"))

    message = {"schema": "hive.intake/v1", "robot_id": "rover-01", "by": "Tester", "security": "none", "other_command_sources": [],
               "not_provided": ["deploy_config", "param_file", "urdf"],
               "inputs": [{"kind": "code", "repo": "https://example.org/robot", "commit": answers.commit, "path": "."}]}
    return work.Order("c1", "rover-01", 1, message | ({"firmware": firmware} if firmware else {})), fetch


def asking(answered: list):
    """configure as it is. It leaves in `answered` the skills and gaps as they would be with the answers of a person."""

    def both(facts, matches, description, library, cards, join, gaps, margins):
        said = ("join.", "missing.urdf", "missing.param_file")
        left = [one for one in gaps if not (one["blocks"] == "all_motion" and one["id"].startswith(said))]
        may = join | {"may_command": True}
        answered[:] = [configure.configure(facts, matches, description, library, cards, may, left, margins)]
        return configure.configure(facts, matches, description, library, cards, join, gaps, margins)

    return both


def read(answers, clones: Path, firmware: dict, folder: Path) -> tuple[dict, dict | None, dict | None, str]:
    """(facts, package, skills and gaps with the answers of a person, what one has to know about the run).

    The package is None when the Composer stopped after the facts."""
    order, fetch = order_of(answers, clones, firmware)
    settings = compose.Settings(PROGRAM, NETWORK, drafts=True, fetcher=fetch, configure=asking(answered := []))
    said = ""
    try:
        try:
            built, extra = compose.compose(order, folder / "work", settings)
        except setups.Several as several:
            said = f"the first of {len(several.listed)} setups"
            shutil.rmtree(folder / "work")
            order = work.Order("c1", "rover-01", 1, order.intake, setup_id=several.listed[0]["setup_id"])
            built, extra = compose.compose(order, folder / "work", settings)
        return extra["facts.json"], built.package, answered[0], said
    except work.NotRead as stopped:
        shutil.rmtree(folder / "work", ignore_errors=True)
        facts = pipeline.read(order.intake, folder / "work", PROGRAM, "rover-01", fetcher=fetch).facts
        return facts, None, None, f"no package: {stopped}"


def why_not(made: dict, skill: str) -> str:
    """The gaps that keep one skill away."""
    card = next((one for one in made["skills"] if one["skill"] == skill), None)
    return ", ".join(gap["id"] for gap in made["gaps"] if card and stops(gap, card)) or "the body has no such skill"


def main(words: list[str]) -> int:
    flags = {one for one in words if one.startswith("--")}
    if len(words) - len(flags) != 3 or flags - {"--counts"}:
        print(__doc__, file=sys.stderr)
        return 2
    listed, clones, out = (Path(one) for one in words if one not in flags)
    named = json.loads((listed / "firmware.json").read_text("utf-8")) if (listed / "firmware.json").is_file() else {}
    scores, with_answers = [], []
    for path in sorted(listed.glob("*.yaml")):
        answers = right.read(path)
        folder = out / answers.robot
        facts, package, answered, said = read(answers, clones, named.get(answers.robot), folder)
        shutil.rmtree(folder / "work", ignore_errors=True)
        for name, one in (("facts", facts), ("package", package), ("answered", answered)):
            (folder / f"{name}.json").write_text(json.dumps(one, indent=1), "utf-8")
        scores.append(one := compare.score(facts, answers, package))
        if package:
            with_answers.append(asked := compare.score(facts, answers, package | {"skills": answered["skills"]}))
        if "--counts" in flags:
            continue
        print(f"{one.robot} ({answers.body}){': ' + said if said else ''}", flush=True)
        if package:
            print(f"  granted: {granted(package)}; with the answers of a person: {granted(answered)}")
            for skill in asked.missed_grants:
                print(f"  missed {skill}: {why_not(answered, skill.split(':')[0])}"[:400])
        for text in dict.fromkeys(one.wrong_grants + (asked.wrong_grants if package else [])):
            print(f"  WRONG GRANT {text}")
        for kind, count in sorted(one.kinds.items()):
            for text in count.wrong:
                print(f"  WRONG {text}"[:260])
    print(f"\n{len(scores)} robots, {len(with_answers)} with a package. No model took part, no launch or xacro file was "
          f"expanded unless the sandbox runs here.\n{compare.table(scores)}")
    print("with the answers of a person, " + compare.table(with_answers).splitlines()[-1])
    return 1 if any(one.failed for one in scores + with_answers) else 0


def granted(made: dict) -> str:
    return ", ".join(card["skill"] for card in made["skills"] if card["state"] != "blocked") or "nothing"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
