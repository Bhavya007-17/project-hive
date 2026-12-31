"""Reads robots with the whole Composer and counts right, missed and wrong facts and wrong grants (compare.py).

    BETTERLEAKS=<program> python -m score.run <answers> <clones> <empty folder> [--counts] [--answered]

Run it in desktop/composer. <answers> holds one file for each robot in the form of tests/robots/answers.py, <clones> their
code under the name of `repo`. A file firmware.json beside the answers names the autopilot of each drone, as a person would.

--counts prints numbers only, no name and no fact.
--answered takes for granted what only a person can say: nothing else commands, Hive may, there is a stop, and the robot
model and the settings are those in the code. Without it such a gap blocks every robot as a whole, and a wrong grant
behind it would not be seen.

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


def answered(facts, matches, description, library, cards, join, gaps, margins):
    """The grants as they would be if a person had answered every question about the join and the inputs."""
    said = ("join.", "missing.urdf", "missing.param_file")
    left = [one for one in gaps if not (one["blocks"] == "all_motion" and one["id"].startswith(said))]
    return configure.configure(facts, matches, description, library, cards, join | {"may_command": True}, left, margins)


def read(answers, clones: Path, firmware: dict, folder: Path, as_answered: bool) -> tuple[dict, dict | None, str]:
    """(facts, package, what a person has to know). The package is None when the Composer stopped after the facts."""
    order, fetch = order_of(answers, clones, firmware)
    settings = compose.Settings(PROGRAM, NETWORK, drafts=True, fetcher=fetch, configure=answered if as_answered else None)
    said = ""
    try:
        try:
            built, extra = compose.compose(order, folder / "work", settings)
        except setups.Several as several:
            said = f"the first of {len(several.listed)} setups"
            shutil.rmtree(folder / "work")
            order = work.Order("c1", "rover-01", 1, order.intake, setup_id=several.listed[0]["setup_id"])
            built, extra = compose.compose(order, folder / "work", settings)
        return extra["facts.json"], built.package, said
    except work.NotRead as stopped:
        shutil.rmtree(folder / "work", ignore_errors=True)
        facts = pipeline.read(order.intake, folder / "work", PROGRAM, "rover-01", fetcher=fetch).facts
        return facts, None, f"no package: {stopped}"


def main(words: list[str]) -> int:
    flags = {one for one in words if one.startswith("--")}
    if len(words) - len(flags) != 3 or flags - {"--counts", "--answered"}:
        print(__doc__, file=sys.stderr)
        return 2
    listed, clones, out = (Path(one) for one in words if one not in flags)
    named = json.loads((listed / "firmware.json").read_text("utf-8")) if (listed / "firmware.json").is_file() else {}
    scores, packages = [], 0
    for path in sorted(listed.glob("*.yaml")):
        answers = right.read(path)
        facts, package, said = read(answers, clones, named.get(answers.robot), out / answers.robot, "--answered" in flags)
        shutil.rmtree(out / answers.robot / "work", ignore_errors=True)
        for name, one in (("facts", facts), ("package", package)):
            (out / answers.robot / f"{name}.json").write_text(json.dumps(one, indent=1), "utf-8")
        scores.append(one := compare.score(facts, answers, package))
        packages += package is not None
        if "--counts" not in flags:
            granted = [card["skill"] for card in package["skills"] if card["state"] != "blocked"] if package else []
            print(f"{one.robot} ({answers.body}): granted {', '.join(granted) or 'nothing'}{'; ' + said if said else ''}", flush=True)
            for text in one.wrong_grants:
                print(f"  WRONG GRANT {text}")
            for kind, count in sorted(one.kinds.items()):
                for text in count.wrong:
                    print(f"  WRONG {text}"[:260])
    print(f"\n{len(scores)} robots, {packages} with a package, no model took part"
          f"{', what only a person can say taken as answered' if '--answered' in flags else ''}")
    print(compare.table(scores))
    return 1 if any(one.failed for one in scores) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
