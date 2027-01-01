"""A made-up drone and its network settings for a run of the app by hand against the real Composer service and reader.

    python desktop/composer/tests/app/robot.py <empty folder> [--two-setups]
    . <empty folder>/env.sh && python -m hive_composer.service.main     (with HIVE_COMPOSER and BETTERLEAKS set)

git is told to find https://example.org/made-up/ in that folder, so nothing goes out. No launch file is committed, so no
container starts. With --two-setups it has two launch files, so that a person has to pick one, and the service tries to
expand the picked one in the sandbox. It prints what a person types into the form of the app.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from robots import made_up

NAME = "gray_camera_drone"
ADDRESS = made_up.ADDRESS + "robot"


def main(folder: Path, two_setups: bool) -> None:
    robot, code = made_up.ROBOTS[NAME], folder / "remote/robot"
    shutil.copytree(made_up.HERE / NAME, code, ignore=None if two_setups else shutil.ignore_patterns("launch"))
    if two_setups:
        launch = code / "swift_drone/launch"
        lines = (launch / "swift.launch.py").read_text(encoding="utf-8").splitlines(keepends=True)
        bench = "".join(line for line in lines if "down_camera" not in line)  # two equal setups would be one, and nobody asked
        (launch / "bench.launch.py").write_text(bench, encoding="utf-8", newline="\n")
    who = ["-c", "user.name=Tester", "-c", "user.email=tester@example.org"]
    for words in (["init", "--quiet"], ["add", "-A"], [*who, "commit", "--quiet", "-m", "made-up drone"]):
        subprocess.run(["git", "-C", str(code), *words], check=True)
    commit = subprocess.run(
        ["git", "-C", str(code), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout
    network = folder / "network.json"
    address = {"host_name": "robot.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11, "ros_distro": "jazzy"}
    network.write_text(json.dumps({robot["robot_id"]: address}), encoding="utf-8")
    (folder / "env.sh").write_text(
        f"export HIVE_COMPOSER_NETWORK='{network}' GIT_CONFIG_COUNT=1 "
        f"GIT_CONFIG_KEY_0='url.file://{folder}/remote/.insteadOf' GIT_CONFIG_VALUE_0='{made_up.ADDRESS}'\n",
        encoding="utf-8",
    )
    typed = {
        "robot_id": robot["robot_id"],
        "repo": ADDRESS,
        "commit": commit.strip(),
        "urdf": robot["urdf"],
        "command_entry": robot["command_entry"],
        "firmware": robot["firmware"],
        "upload": str(made_up.DRONE_PARAMS),
    }
    print(json.dumps(typed, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), "--two-setups" in sys.argv[2:])
