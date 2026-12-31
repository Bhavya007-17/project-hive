"""One command for each of the four robots of finish line point 3, from its code to a bundle.

    BETTERLEAKS=<program> python desktop/composer/tests/run_robot.py <bunker|jpl_rover|so101|px4_drone> <empty folder>

The three robots of task s3 need their clones in ~/composer-work/repos. The PX4 1.18.0 drone is made up, its code and its
parameter file: no drone or simulator gave them. It runs compose with draft bricks (nobody approved them), so the service
would refuse the package. Where a person has to pick a setup, the first one is taken and named: nobody chose it.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import os

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hive_composer import compose
from hive_composer.sandbox import setups
from hive_composer.service import reading, work
from robots import made_up
from test_same_twice import CLONES, ROBOTS


def message_of(name: str, uploads: Path) -> tuple[dict, object]:
    clone = ROBOTS[name][0]
    if clone is None:
        return made_up.message("gray_camera_drone", uploads), made_up.fetcher
    commit = subprocess.run(
        ["git", "-C", str(CLONES / clone), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()

    def fetch(repo, commit, target):
        shutil.copytree(CLONES / clone, target, symlinks=True, ignore=shutil.ignore_patterns(".git"))

    return {
        "schema": "hive.intake/v1",
        "robot_id": "rover-01",
        "not_provided": ["deploy_config", "param_file", "urdf"],
        "by": "Tester",
        "inputs": [{"kind": "code", "repo": "https://example.org/made-up/" + clone, "commit": commit, "path": "."}],
    }, fetch


def main(name: str, folder: Path) -> int:
    uploads = folder / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    message, fetch = message_of(name, uploads)
    robot = message["robot_id"]
    network = {
        robot: {"host_name": f"{robot}.hive.lan", "ip": "10.42.0.20", "ros_domain_id": 20, "ros_distro": "jazzy"}
    }
    settings = compose.Settings(Path(os.environ["BETTERLEAKS"]), network, drafts=True, uploads=uploads, fetcher=fetch)
    order = work.Order("c1", robot, 1, message)
    try:
        try:
            built, extra = compose.compose(order, folder / "work", settings)
        except setups.Several as several:
            picked = several.listed[0]
            print(f"{len(several.listed)} setups; taken for this check: {picked['title']}")
            shutil.rmtree(folder / "work")
            order = work.Order("c1", robot, 1, message, setup_id=picked["setup_id"])
            built, extra = compose.compose(order, folder / "work", settings)
    except work.NotRead as stopped:
        print(stopped, file=sys.stderr)
        return reading.STOPPED
    compose.write(folder / "out", built, extra)
    package = built.package
    closed = {name for gap in package["gaps"] if gap["blocks"] == "skills" for name in gap.get("skills", [])}
    moving = any(gap["blocks"] == "all_motion" for gap in package["gaps"])
    states = [card["state"] for card in package["skills"]]
    unexplained = [
        card["skill"]
        for card in package["skills"]
        if card["state"] == "blocked" and card["skill"] not in closed and not moving
    ]
    print(
        f"{name}: {package['body']}, {states.count('granted_pending_test')} granted_pending_test, "
        f"{states.count('blocked')} blocked, blocked without a gap: {unexplained or 'none'}"
    )
    print(f"{package['package_hash']} -> {folder / 'out'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
