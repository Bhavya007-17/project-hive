"""A planted password on its whole way: the real service, its real reader, the real filter and a real git.

The password is made up. git is told to find https://example.org/made-up/ in a folder of this test, so nothing goes out.
No launch file is handed in here, so no container starts."""

import base64
import hashlib
import html
import json
import shlex
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import httpx
import pytest

from .robots import made_up

from .service import made
from .service.test_main import Program, linux, needs_filter

pytestmark = [linux, needs_filter]
PASSWORD = "Gr8Mule-Kx27vQ"
ADDRESS = "https://example.org/made-up/robot"
MADE_UP = Path(__file__).resolve().parent / "robots/made_up"
PLANTED = {
    "bridge/config/wifi.yaml": f"wifi_ssid: made-up\nwifi_password: {PASSWORD}\n",
    "bridge/config/broken.yaml": f"mqtt:\n  password: {PASSWORD}\n   user: [tern\n",
    "bridge/config/bridge.yaml": f"bridge:\n  ros__parameters:\n    mqtt_password: {PASSWORD}\n    note: 'log in with {PASSWORD}'\n",
    "bridge/src/bridge.cpp": '#include <rclcpp/rclcpp.hpp>\nclass Bridge : public rclcpp::Node {\n public:\n  Bridge() : Node("bridge") {\n'
                                f'    declare_parameter("mqtt_password", "{PASSWORD}");  // {PASSWORD}\n  }}\n}};\n',
    "bridge/scripts/bridge.py": f'import rclpy\npassword = "{PASSWORD}"\nnode.create_publisher(String, "/log/{PASSWORD}", 10)\ndef broken(:\n',
    "bridge/urdf/broken.urdf": f'<robot name="tern" password="{PASSWORD}">\n  <link name="{PASSWORD}">\n</robot>\n',
    "start.sh": f'#!/bin/bash\nexport MQTT_PASSWORD="{PASSWORD}"\nros2 run bridge bridge --ros-args -p mqtt_password:={PASSWORD}\n',
    "README.md": f"The robot's password is {PASSWORD}\n",
}
UPLOADS = {("user_doc", "manual.md"): f"# Tern\nssh pilot@tern, password: {PASSWORD}\n",
           ("deploy_config", "tern.env"): f"MQTT_PASSWORD={PASSWORD}\n"}

# The same two halves, with characters between and behind them that XML, an address, C++ and a shell write in their own way.
ODD = 'Gr8Mule&"Kx27vQ\\/<Zt4'
XML, URL, CODE = html.escape(ODD), urllib.parse.quote(ODD, safe=""), json.dumps(ODD)
SMALL = "".join(one if one.isalnum() else f"%{ord(one):02x}" for one in ODD)
TELLS = {
    "wifi.yaml": f"wifi_ssid: made-up\nwifi_password: '{ODD}'\n",
    "wifi.json": f'{{"wifi_password": {CODE}}}\n',
    "wifi.xml": f'<launch>\n  <param name="wifi_password" value="{XML}"/>\n</launch>\n',
    "wifi.txt": f"tcp://pilot:{URL}@example.org/tern\n",
    "wifi.cpp": f"const char* password = {CODE};\n",
}
TELLS_NOTHING = {  # no word near it says what it is
    "notes/a.yaml": f"bridge:\n  ros__parameters:\n    note: 'try {ODD} first'\n",
    "notes/a.xml": f"<note>type {XML} first</note>\n",
    "notes/numbers.xml": f"<note>type {''.join(one if one.isalnum() else f'&#{ord(one)};' for one in ODD)} first</note>\n",
    "notes/a.md": f"open tcp://example.org/{URL}/x or tcp://example.org/{SMALL}/x\n",
    "notes/a.cpp": f"#include <rclcpp/rclcpp.hpp>\nvoid send() {{\n  write({CODE});\n}}\n",
    "notes/a.py": f"write({ODD!r})  # {ODD}\n",
    "notes/hex.py": f'write("{"".join(one if one.isalnum() else f"{chr(92)}x{ord(one):02x}" for one in ODD)}")\n',
    "notes/a.sh": f"#!/bin/bash\nros2 run bridge bridge {shlex.quote(ODD)}\n",
    "notes/b.sh": f"#!/bin/bash\nros2 run bridge bridge {''.join(one if one.isalnum() else chr(92) + one for one in ODD)}\n",
}


def forms(content: bytes) -> list[str]:
    """In which form the password stands in these bytes."""
    plain = PASSWORD.encode()
    wanted = {"plain": plain, "base64": base64.b64encode(plain)[:-4], "hex": plain.hex().encode(), "utf-16": PASSWORD.encode("utf-16-le"),
              "its first half": b"Gr8Mule", "its second half": b"Kx27vQ"}
    return [name for name, one in wanted.items() if one in content]


def places(folder: Path) -> dict[str, list[str]]:
    return {str(one.relative_to(folder)): found for one in folder.rglob("*") if one.is_file()
            if (found := forms(one.read_bytes()) + forms(str(one.relative_to(folder)).encode()))}


class Whole(Program):
    """The service as it is started for real; only its folders and the way of git to the code are those of the test."""

    def __init__(self, tmp_path: Path, robot: str, planted: dict[str, str]) -> None:
        self.folder, self.log, self.answers = tmp_path / "composer", tmp_path / "log", []
        self.temporary = tmp_path / "tmp"
        self.name, self.sent = robot, tmp_path / "sent"
        for one in (self.folder, self.temporary, self.sent):
            one.mkdir()
        super().__init__(self.folder)
        code = tmp_path / "remote/robot"
        self.robot = made_up.ROBOTS[robot]
        shutil.copytree(MADE_UP / robot, code, ignore=shutil.ignore_patterns("launch"))
        for name, text in planted.items():
            (code / name).parent.mkdir(parents=True, exist_ok=True)
            (code / name).write_text(text, encoding="utf-8")
        who = ["-c", "user.name=Tester", "-c", "user.email=tester@example.org"]
        for words in (["init", "--quiet"], ["add", "-A"], [*who, "commit", "--quiet", "-m", f"password is {PASSWORD}"]):
            subprocess.run(["git", "-C", str(code), *words], check=True)
        self.commit = subprocess.run(["git", "-C", str(code), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        network = tmp_path / "network.json"
        network.write_text(json.dumps({self.robot["robot_id"]: {"host_name": "robot.hive.lan", "ip": "10.42.0.11", "ros_domain_id": 11,
                                                    "ros_distro": "jazzy"}}), encoding="utf-8")
        self.env |= {"HIVE_COMPOSER_NETWORK": str(network), "TMPDIR": str(self.temporary), "GIT_CONFIG_COUNT": "1",
                     "GIT_CONFIG_KEY_0": f"url.file://{tmp_path}/remote/.insteadOf", "GIT_CONFIG_VALUE_0": "https://example.org/made-up/"}
        self.http.event_hooks = {"response": [self._keep]}

    def _keep(self, answer: httpx.Response) -> None:
        self.answers.append(answer.read() + str(answer.headers).encode())

    def running(self):
        return _running(self)

    def intake(self) -> dict:
        message = made_up.message(self.name, self.sent)
        for one in message["inputs"]:
            one |= {"repo": ADDRESS, "commit": self.commit} if "repo" in one else {}
        for (kind, name), text in UPLOADS.items():
            number = hashlib.sha256(text.encode()).hexdigest()
            (self.sent / number).write_text(text, encoding="utf-8")
            message["inputs"].append({"kind": kind, "path": name, "content_hash": f"sha256:{number}"})
        for one in self.sent.iterdir():
            assert self.http.put(f"/files/sha256:{one.name}", content=one.read_bytes()).status_code == 204
        return message | {"not_provided": [one for one in message["not_provided"] if one != "deploy_config"]}

    def read(self, change=lambda message: None) -> dict:
        change(message := self.intake())
        assert (answer := self.http.post("/runs", json=message)).status_code == 200, answer.text
        self.until(lambda: self.state() not in ("intake", "reading"), longest_s=90)
        return self.http.get("/runs/c1").json()

    def everything(self) -> dict[str, list[str]]:
        """Every place where the password can be seen, without the uploads as they came in."""
        found = {name: how for name, how in places(self.folder).items() if not name.startswith("uploads/")}
        found |= {f"tmp/{name}": how for name, how in places(self.temporary).items()}
        found |= {f"answer {number}": how for number, one in enumerate(self.answers) if (how := forms(one))}
        return found | ({"log": how} if (how := forms(self.log.read_bytes())) else {})


class _running:
    def __init__(self, whole: Whole) -> None:
        self.whole = whole

    def __enter__(self):
        self.out = self.whole.log.open("ab")
        self.program = subprocess.Popen([sys.executable, "-m", "hive_composer.service.main"], env=self.whole.env, stdout=self.out,
                                        stderr=self.out)
        self.whole.until(lambda: self.whole.http.get("/runs").status_code == 200)
        return self.program

    def __exit__(self, *_):
        self.program.terminate()
        self.program.wait(20)
        self.out.close()


def test_a_planted_password_is_nowhere(tmp_path):
    whole = Whole(tmp_path, "gray_camera_drone", PLANTED)
    with whole.running():
        run = whole.read()
        assert run["state"] == "reviewing", (run, whole.log.read_text())
        bundle = whole.http.get("/runs/c1/bundle").json()
        assert bundle["warnings"], "a person has to hear that something was hidden"
        for route in ("/runs", "/runs/c1/plan", "/robots", "/robots/drone-01/versions/1/package.json",
                      "/robots/drone-01/versions/1/expected-graph.json"):
            assert whole.http.get(route).status_code == 200, route
        assert whole.everything() == {}
        assert (tmp_path / "composer/runs/c1/out/package.json").is_file()
        answer = whole.http.post("/runs/c1/review", json=made.decision("approve", bundle))
        assert (answer.status_code, answer.json()["state"]) == (200, "ready"), answer.text
        assert whole.everything() == {}
        assert places(tmp_path / "composer/uploads") == {}, "nothing reads the originals any more after the first click"


@pytest.mark.parametrize("name", TELLS)
def test_a_password_with_special_characters_that_only_one_file_tells(tmp_path, name):
    """One file says that it is a password, in its own way to write it. The others hold it in all other ways and do not say so."""
    whole = Whole(tmp_path, "gray_camera_drone", {name: TELLS[name]} | TELLS_NOTHING)
    with whole.running():
        assert whole.read()["state"] == "reviewing", whole.log.read_text()
        assert whole.everything() == {}


def test_a_password_that_only_the_address_of_a_camera_tells(tmp_path):
    """With a dot it looks like the name of a file, but between :// and @ it is a password."""
    word = PASSWORD.replace("-", ".")
    whole = Whole(tmp_path, "gray_camera_drone", {
        "bridge/config/cam.yaml": f"cam:\n  ros__parameters:\n    url: rtsp://pilot:{word}@192.0.2.7:554/live\n",
        "notes/a.py": f"write({word!r})\n", "notes/a.md": f"open http://example.org/{word.replace('.', '%2E')}/x\n"})
    with whole.running():
        assert whole.read()["state"] == "reviewing", whole.log.read_text()
        assert whole.everything() == {}


def test_this_search_sees_a_password_that_the_filter_does_not_know(tmp_path):
    """The proof that the tests above can fail: no file says what this word is, so it goes into the outputs and is found there."""
    word = PASSWORD.replace("-", "_")  # the uploads tell the filter the one with the dash
    code = '#include <rclcpp/rclcpp.hpp>\nclass Log : public rclcpp::Node {\n public:\n  Log() : Node("log") {\n' \
           f'    create_publisher<std_msgs::msg::String>("/log/{word}", 10);\n  }}\n}};\n'
    whole = Whole(tmp_path, "gray_camera_drone", {"bridge/src/log.cpp": code})
    with whole.running():
        assert whole.read()["state"] == "reviewing", whole.log.read_text()
        found = whole.everything()
    assert found.get("runs/c1/out/facts.json") == ["its first half", "its second half"], found
    assert any(name.endswith("bridge/src/log.cpp") for name in found), found


def test_a_reading_that_fails_does_not_say_it_either(tmp_path):
    """No brick is approved, so the service cannot tell the body of a rover, and stops after everything was read."""
    whole = Whole(tmp_path, "silent_lidar", PLANTED)
    with whole.running():
        assert whole.read()["state"] == "failed"
        assert whole.everything() == {}


def test_code_that_git_does_not_bring(tmp_path):
    whole = Whole(tmp_path, "silent_lidar", PLANTED)
    shutil.rmtree(tmp_path / "remote")
    with whole.running():
        run = whole.read()
        assert run["state"] == "failed", run
        assert whole.everything() == {}


def test_a_path_that_is_not_in_the_code(tmp_path):
    """A person mistypes a path. The code was fetched by then, and the filter has not run yet."""
    whole = Whole(tmp_path, "gray_camera_drone", PLANTED)
    with whole.running():
        run = whole.read(lambda message: message["inputs"][1].update(path="swift_drone/urdf/swfit.urdf"))
        assert run["state"] == "failed" and "swfit" in run["says"], run
        assert whole.everything() == {}


@pytest.mark.parametrize("name", [f"bridge/{PASSWORD}.bin", f"bridge/{PASSWORD}.yaml", f"bridge/{PASSWORD}/launch/a.launch.py",
                                  f"bridge/{PASSWORD}.pdf"])
def test_a_file_that_is_named_after_the_password(tmp_path, name):
    whole = Whole(tmp_path, "gray_camera_drone", PLANTED | {name: "\0\0" if name.endswith("bin") else "a: [\n"})
    with whole.running():
        assert whole.read()["state"] == "reviewing", whole.log.read_text()
        assert whole.everything() == {}


def test_a_submodule_that_git_does_not_bring(tmp_path):
    listing = f'[submodule "a"]\n\tpath = libs/{PASSWORD}\n\turl = https://pilot:{PASSWORD}@example.org/a.git\n'
    whole = Whole(tmp_path, "gray_camera_drone", PLANTED | {".gitmodules": listing})
    with whole.running():
        assert whole.read()["state"] == "reviewing", whole.log.read_text()
        assert whole.everything() == {}


def test_a_way_to_start_with_the_password_as_its_setting(tmp_path):
    """A person sees the ways to start the robot before anything else was made of the code."""
    start = f"#!/bin/bash\nros2 launch bridge {{}}.launch.py password:={PASSWORD} token:={PASSWORD}x\n"
    launch = ("from launch import LaunchDescription\nfrom launch_ros.actions import Node\n"  # each its own, or it is one way to start
              "def generate_launch_description():\n    return LaunchDescription([Node(package='bridge', executable='{}')])\n")
    whole = Whole(tmp_path, "gray_camera_drone", PLANTED | {f"{one}.sh": start.format(one) for one in "ab"}
                  | {f"bridge/launch/{one}.launch.py": launch.format(one) for one in "ab"}
                  | {"bridge/package.xml": "<package format=\"3\"><name>bridge</name><version>1.0.0</version></package>"})
    with whole.running():
        run = whole.read()
        assert run["state"] == "picking_setup" and len(run["setups"]) > 1, (run, whole.log.read_text())
        assert whole.everything() == {}


def test_a_reader_that_is_killed_leaves_no_original(tmp_path):
    """Linux ends the largest program when the memory is gone. Here the filter ends its caller, before anything is clean."""
    whole = Whole(tmp_path, "gray_camera_drone", PLANTED)
    filter_ = tmp_path / "filter"
    filter_.write_text(f'#!/bin/bash\ncase "$PWD $*" in *hive-typed-*) exec "{whole.env["BETTERLEAKS"]}" "$@";; esac\nkill -9 $PPID\n')
    filter_.chmod(0o700)
    whole.env["BETTERLEAKS"] = str(filter_)
    with whole.running():
        run = whole.read()
        assert run["state"] == "failed", run
        assert whole.everything() == {}
        assert whole.http.post("/runs/c1/commands", json=made.command("close")).json()["state"] == "closed"
        assert places(tmp_path / "composer") == {}


def test_the_command_alone_with_the_password_in_every_line_that_is_quoted(tmp_path):
    """With drafts, because then bricks match and the lines of the code are quoted as sources in all files. The password
    stands in an address here: behind the word password the filter hides the whole line, and nothing is left to quote."""
    address = f"https://pilot:{PASSWORD}@example.org/tern"
    marks = {".cpp": f"  // {address}", ".urdf": f" <!-- {address} -->", ".py": f"  # {address}", ".yaml": f"  # {address}"}
    names = ("tern_base/src/tern_driver.cpp", "tern_description/urdf/tern.urdf", "tern_base/launch/tern.launch.py",
             "tern_base/config/tern.yaml")
    planted = {name: "".join(f"{line}{marks[Path(name).suffix] if line.strip() and not line.startswith('<?') else ''}\n"
                             for line in (MADE_UP / "silent_lidar" / name).read_text("utf-8").splitlines()) for name in names}
    whole = Whole(tmp_path, "silent_lidar", PLANTED | planted)
    message = made_up.message("silent_lidar", whole.sent)
    for one in message["inputs"]:
        one |= {"repo": ADDRESS, "commit": whole.commit}
    run = whole.folder / "runs/c1"
    run.mkdir(parents=True)
    run.joinpath("order.json").write_text(json.dumps({"run_id": "c1", "robot_id": "rover-01", "version": 1, "intake": message}), "utf-8")
    with whole.log.open("wb") as log:
        ended = subprocess.run([sys.executable, "-m", "hive_composer.compose", str(run), "--drafts"], env=whole.env, stdout=log, stderr=log)
    assert ended.returncode == 0, whole.log.read_text()
    facts = json.loads((run / "out/facts.json").read_text("utf-8"))
    quoted = json.dumps([facts, json.loads((run / "out/package.json").read_text("utf-8"))])
    assert quoted.count("@example.org/tern") > 5, "marked lines are quoted, so the test looks at something"
    assert whole.everything() == {}
