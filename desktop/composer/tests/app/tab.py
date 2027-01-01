"""The Composer tab in one command: a headless Chromium goes from "Add a robot" to Approve, against the real service.

    <Python with Playwright and its Chromium> desktop/composer/tests/app/tab.py <empty folder>

Needs `pip install playwright` and `playwright install chromium` in an environment of its own (1.62.0 was used), node, the
built app (npm run build in desktop/app) and BETTERLEAKS. The Composer runs with the Python in UV_PROJECT_ENVIRONMENT.

Unchanged: the app, the service, the reader, the filter, git. Made up: the drone of robot.py, its parameter file and the
person "Tester" who approves it, in an empty folder. The page is loaded again while the robot is read, and Approve gets
two clicks. Pictures and logs stay in the folder. The last line is "PASSED: ..."; without the browser it is "NOT RUN: ...".
"""

import contextlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
APP, SERVICE = "http://127.0.0.1:8780", "http://127.0.0.1:8789"
READ_MS = 300_000  # the time that a reading of the made-up drone gets
PYTHON = str(Path(os.environ.get("UV_PROJECT_ENVIRONMENT") or REPO / ".venv") / "bin/python")


def get(path: str):
    with urllib.request.urlopen(SERVICE + path, timeout=10) as answer:
        return json.loads(answer.read())


def answers(address: str) -> bool:
    try:
        urllib.request.urlopen(address, timeout=2).close()
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False
    return True


@contextlib.contextmanager
def started(folder: Path):
    """The service and the app, for as long as the block runs. Gives what a person types into the form."""
    if taken := [address for address in (APP, SERVICE) if answers(address)]:
        sys.exit(f"NOT RUN: {taken[0]} is taken already.")
    (folder / "service").mkdir(parents=True)
    (folder / "robot").mkdir()
    made = [PYTHON, str(HERE / "robot.py"), str(folder / "robot"), "--two-setups"]
    typed = json.loads(subprocess.run(made, check=True, stdout=subprocess.PIPE).stdout)
    words = re.findall(r"(\w+)=(?:'([^']*)'|(\S+))", (folder / "robot/env.sh").read_text("utf-8"))
    env = os.environ | {"HIVE_COMPOSER": str(folder / "service")} | {name: a or b for name, a, b in words}
    running = []
    try:
        for name, command, address in (
            ("service", [PYTHON, "-m", "hive_composer.service.main"], SERVICE),
            ("app", ["node", str(HERE / "front.mjs")], APP),
        ):
            log = (folder / f"{name}.log").open("w")
            running.append(subprocess.Popen(command, cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT))
            end = time.monotonic() + 60
            while not answers(address):
                if running[-1].poll() is not None or time.monotonic() > end:
                    sys.exit(f"FAILED: {address} does not answer, see {folder / name}.log")
                time.sleep(0.5)
        yield typed
    finally:
        for process in reversed(running):
            process.terminate()
            process.wait(30)


def opened(browser):
    """A window of its own with the app. The app asks once for a name, before anything else."""
    page = browser.new_page()
    page.goto(f"{APP}/#/composer")
    page.get_by_label("Your name").fill("Tester")
    page.get_by_role("button", name="Go on").click()
    return page


def add(page, typed: dict) -> str:
    """Fills in the form and starts the reading. The id of the run."""
    page.goto(f"{APP}/#/composer/add")
    page.get_by_label("Robot id").fill(typed["robot_id"])
    page.get_by_label("Repository", exact=True).fill(typed["repo"])
    page.get_by_label("Commit", exact=True).fill(typed["commit"])
    for number, (kind, where) in enumerate((("code", "."), ("urdf", typed["urdf"]), ("param_file", None)), 1):
        if number > 1:
            page.get_by_role("button", name="Add a file").click()
        row = page.get_by_role("listitem", name=f"File {number}")
        row.get_by_label("What is it?").select_option(kind)
        if where:
            row.get_by_label("Path in the repository").fill(where)
        else:
            row.get_by_label("Where is it?").select_option("computer")
            row.get_by_label("File", exact=True).set_input_files(typed["upload"])
    page.get_by_label("Autopilot").select_option(typed["firmware"]["autopilot"])
    for name in ("Version", "Build target", "Airframe"):
        page.get_by_label(name, exact=True).fill(typed["firmware"][name.lower().replace(" ", "_")])
    page.get_by_label("Command entry").fill(typed["command_entry"])
    page.get_by_label("The link to the robot uses no security keys").check()
    page.get_by_label("Nothing else can command the robot").check()
    page.get_by_role("button", name="Start reading").click()
    page.wait_for_url(re.compile("composer/run/"))
    return page.url.rpartition("/")[2]


def pick(page) -> str:
    """Picks the first setup. Its title."""
    page.get_by_role("heading", name="Which set-up runs on the robot?").wait_for(timeout=READ_MS)
    first = page.get_by_role("button", name=re.compile(r"\.launch\.py")).first
    title = first.inner_text()
    first.click()
    return title


def read_through(page) -> list[str]:
    """Opens every part of the review. The parts with the number of signs that each shows."""
    page.get_by_role("button", name="Approve").wait_for(timeout=READ_MS)
    found = []
    for part in page.get_by_role("navigation", name="Parts of the review").get_by_role("button").all():
        part.click()
        name = re.sub(r"\s*\d*$", "", part.inner_text().split("\n")[0])
        shown = page.get_by_role("region", name=name).inner_text()
        assert shown.strip(), f"the part {name} shows nothing"
        found.append(f"{name} {len(shown)}")
    return found


def approve(page, robot_id: str) -> str:
    """Two clicks on Approve. The state of the robot afterwards."""
    page.get_by_role("button", name="Approve").dblclick()
    end = time.monotonic() + 60
    while time.monotonic() < end and get(f"/api/composer/robots/{robot_id}")["state"] != "reviewed":
        time.sleep(1)
    return get(f"/api/composer/robots/{robot_id}")["state"]


def main(folder: Path) -> int:
    try:
        from playwright.sync_api import Error, sync_playwright
    except ModuleNotFoundError:
        print("NOT RUN: this Python has no Playwright, so nothing was shown about the Composer tab.")
        return 2
    with sync_playwright() as play:
        try:
            browser = play.chromium.launch()
        except Error as error:
            print(f"NOT RUN: Playwright has no Chromium here, so nothing was shown about the Composer tab. {error}"[:300])
            return 2
        with started(folder) as typed:
            page = opened(browser)
            said = []
            page.on("console", lambda line: said.append(f"{line.text} {line.location['url']}") if line.type == "error" else None)
            try:
                run_id = add(page, typed)
                page.reload()
                print(f"added {typed['robot_id']}, run {run_id}, page loaded again while it was read")
                print("picked:", pick(page))
                print("read:", ", ".join(read_through(page)))
                page.screenshot(path=folder / "review.png", full_page=True)
                state = approve(page, typed["robot_id"])
                page.goto(f"{APP}/#/composer/robot/{typed['robot_id']}")
                page.get_by_text("reviewed").first.wait_for()
            finally:
                page.screenshot(path=folder / "last.png", full_page=True)
                print("errors in the console of the browser:", said or "none")
            approvals = [one for one in get("/api/composer/approvals") if one["robot_id"] == typed["robot_id"]]
    good = state == "reviewed" and [one["by"] for one in approvals] == ["Tester"]
    print(f"{'PASSED' if good else 'FAILED'}: the robot is {state}, approvals: {[one['by'] for one in approvals]}")
    return not good


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
