"""Runs one job on a robot's files in a locked container: rootless Podman, gVisor, no network, nothing kept.

There is one box. When gVisor does not start, the job fails and says so; nothing here falls back to a plain container.
Everything that comes out was written next to code we do not trust, so it is data: read with care, checked by the caller.
"""

import contextlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).parent
RUNSC = Path.home() / ".local/bin/runsc"
RUNSC_VERSION = "release-20261223.0"
PLATFORM = "systrap"  # how gVisor catches the calls of the job
IMAGE = "localhost/hive-sandbox:jazzy"
SECONDS = 120
MEMORY_MB = 4096
CORES = 2
PROCESSES = 256
OUT_MB = 64  # all files that a job may write
OUT_FILES = 500
START_S = 60  # what Podman and gVisor may take around the job itself
NO_BOX = 70  # exit code of job.py when it does not run under gVisor
WHY = ("no_box", "time", "memory", "processes", "output", "job")


class JobFailed(Exception):
    """The job gave no result. `why` is a word of WHY; the text is one sentence that a gap can carry."""

    def __init__(self, why: str, says: str):
        super().__init__(says)
        self.why = why


@dataclass(frozen=True)
class Box:
    """Where the parts of the sandbox are on this computer."""

    runsc: Path = RUNSC
    image: str = IMAGE
    seconds: int = SECONDS
    platform: str = PLATFORM  # only the tests of the walls ever name another one

    def image_id(self) -> str:
        """Checks that everything is there, before robot code gets near it. Returns the image as sha256:..."""
        version = _ask([str(self.runsc), "--version"])
        if f"runsc version {RUNSC_VERSION}" not in version:
            raise JobFailed("no_box", f"gVisor {RUNSC_VERSION} is not at {self.runsc}.")
        labels = _ask(["podman", "image", "inspect", "--format", '{{.Id}} {{index .Labels "hive.recipe"}}', self.image])
        found, _, recipe = labels.strip().partition(" ")
        if not re.fullmatch(r"[0-9a-f]{64}", found):
            raise JobFailed("no_box", f"The image {self.image} is not built. Run: python -m hive_composer.sandbox.build")
        if recipe != image_recipe():
            raise JobFailed("no_box", f"The image {self.image} is older than its files. Build it again.")
        return f"sha256:{found}"

    def run(self, order: dict, code: dict[str, Path]) -> dict[str, bytes]:
        """Runs job.py with `order`. `code` maps names to folders, seen as /code/<name>. Returns the files it wrote."""
        image = self.image_id()
        with tempfile.TemporaryDirectory(prefix="hive-box-") as work:
            name = f"hive-box-{uuid.uuid4().hex[:12]}"
            out, view, events = Path(work, "out"), Path(work, "cgroup"), Path(work, "events")
            out.mkdir()
            view.mkdir()
            command = around(name, view, events, self.seconds)
            command += podman(name, self, image, order, code, out)
            try:
                ended = _watch(command, name, out, self.seconds + START_S)
            finally:
                _tell(["podman", "rm", "--force", "--ignore", "--time", "0", name])
            _judge(ended, _limits_hit(events), self.seconds)
            return collect(out)


@dataclass
class Ended:
    code: int
    took_s: float
    tail: str = ""
    stopped: str = ""  # a word of WHY when we stopped it


def around(name: str, view: Path, events: Path, seconds: int) -> list[str]:
    """The scope around Podman and gVisor. systemd holds the same limits a second time, with room for the two."""
    limits = {"Delegate": "yes", "MemoryMax": f"{MEMORY_MB + 512}M", "MemorySwapMax": "0", "TasksMax": str(PROCESSES * 4),
              "RuntimeMaxSec": str(seconds + START_S)}
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--unit={name}",
            *(f"--property={key}={value}" for key, value in limits.items()),
            "podman", "unshare", "unshare", "--mount", "--cgroup", "--propagation", "private",
            "sh", str(HERE / "enter.sh"), str(view), str(events)]


def podman(name: str, box: Box, image: str, order: dict, code: dict[str, Path], out: Path) -> list[str]:
    """The container: nothing it can write but /out and a small /tmp, no network, no rights, limits on everything."""
    mounts = [f"type=bind,source={_plain(folder)},target=/code/{_plain(key)},ro=true" for key, folder in code.items()]
    mounts.append(f"type=bind,source={_plain(out)},target=/out")
    return ["podman", "--cgroup-manager=cgroupfs", f"--runtime={box.runsc}", "--runtime-flag=device-cgroup=best-effort",
            f"--runtime-flag=platform={box.platform}", "run", f"--name={name}", "--pull=never", "--network=none", "--http-proxy=false", "--no-hosts",
            "--hostname=box", "--read-only", "--read-only-tmpfs=false", "--tmpfs=/tmp:rw,size=256m,nosuid,nodev",
            "--cap-drop=all", "--security-opt=no-new-privileges", f"--security-opt=seccomp={HERE / 'seccomp.json'}",
            f"--memory={MEMORY_MB}m", f"--memory-swap={MEMORY_MB}m", f"--cpus={CORES}", f"--pids-limit={PROCESSES}",
            f"--timeout={box.seconds}", "--ulimit=core=0:0", "--ulimit=nofile=1024:1024",
            f"--ulimit=fsize={OUT_MB * 2**20}:{OUT_MB * 2**20}", "--log-driver=none", "--systemd=false",
            *(f"--mount={mount}" for mount in mounts), image, json.dumps(order)]


def collect(out: Path) -> dict[str, bytes]:
    """The text files of the output folder. A link, a pipe, a folder or a file that is no text fails the whole job."""
    files, size = {}, 0
    for entry in sorted(os.scandir(out), key=lambda one: one.name):
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", entry.name):
            raise JobFailed("output", "The job wrote a file with a name that is not allowed.")
        # O_NONBLOCK: opening a pipe would wait for ever. O_NOFOLLOW: a link could lead to any file of this user.
        try:
            handle = os.open(entry.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError as wrong:
            raise JobFailed("output", f"The job wrote {entry.name}, which is no plain file.") from wrong
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            os.close(handle)
            raise JobFailed("output", f"The job wrote {entry.name}, which is no plain file.")
        with os.fdopen(handle, "rb") as file:
            content = file.read(OUT_MB * 2**20 + 1)
        size += len(content)
        if size > OUT_MB * 2**20 or len(files) >= OUT_FILES:
            raise JobFailed("output", f"The job wrote more than {OUT_MB} MB or {OUT_FILES} files.")
        try:
            if "\0" in content.decode():
                raise ValueError
        except ValueError as wrong:
            raise JobFailed("output", f"The job wrote {entry.name}, which is no text.") from wrong
        files[entry.name] = content
    return files


def image_recipe() -> str:
    """The hash of the files the image is built from. The image carries it, so that an old image is noticed."""
    whole = sha256()
    for path in sorted((HERE / "image").iterdir()):
        if path.is_file():
            whole.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return whole.hexdigest()


def _watch(command: list[str], name: str, out: Path, longest_s: float) -> Ended:
    """Waits for the job, and stops it when it takes too long or writes too much."""
    began = time.monotonic()
    job = subprocess.Popen(command, cwd=out.parent, env=_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)  # Podman's helper leaves a file `oom` where it was started
    ended = Ended(code=-1, took_s=0)
    reader = threading.Thread(target=_keep_tail, args=(job.stdout, ended), daemon=True)
    reader.start()
    while job.poll() is None:
        if time.monotonic() - began > longest_s:
            ended.stopped = "time"
        elif _size(out) > OUT_MB * 2**20:
            ended.stopped = "output"
        if ended.stopped:
            _stop(name, job)
            break
        time.sleep(0.2)
    job.wait(START_S)
    reader.join(5)
    ended.code, ended.took_s = job.returncode, time.monotonic() - began
    return ended


def _stop(name: str, job: subprocess.Popen) -> None:
    """Ends the container and the scope around it. The scope takes every process of the job with it."""
    _tell(["podman", "kill", name])
    _tell(["systemctl", "--user", "kill", "--signal=KILL", f"{name}.scope"])
    job.kill()


def _judge(ended: Ended, hit: set[str], seconds: int) -> None:
    lines = [line.strip() for line in re.sub(r"[^\x20-\x7e\n]", "?", ended.tail).split("\n") if line.strip()]
    says = lines[-1][:200] if lines else ""  # job.py ends with its reason
    if ended.stopped == "output":
        raise JobFailed("output", f"The job wrote more than {OUT_MB} MB and was stopped.")
    if ended.stopped == "time" or ended.code != 0 and ended.took_s >= seconds:
        raise JobFailed("time", f"The job ran longer than {seconds} s and was stopped.")
    if "memory" in hit:
        raise JobFailed("memory", f"The job needed more than {MEMORY_MB} MB of memory and was stopped.")
    if "processes" in hit and ended.code != 0:
        raise JobFailed("processes", f"The job started more than {PROCESSES} processes and was stopped.")
    if ended.code in (NO_BOX, 125, 126, 127):  # 125 to 127: Podman or gVisor failed before the job began
        raise JobFailed("no_box", f"The sandbox did not start: {says}")
    if ended.code != 0:
        raise JobFailed("job", says or f"The job ended with the code {ended.code}.")


def _limits_hit(events: Path) -> set[str]:
    """Which limits the kernel had to enforce on the scope. enter.sh wrote the counters.

    Kernels before 6.11 count a refused process only in the group of the container, which is gone by then."""
    counters = {"memory": "oom_kill", "processes": "pids_max"}
    text = events.read_text() if events.is_file() else ""
    return {limit for limit, name in counters.items() if re.search(rf"^{name} [1-9]", text, re.MULTILINE)}


def _keep_tail(stream, ended: Ended) -> None:
    kept = b""
    while chunk := stream.read1(65536):
        kept = (kept + chunk)[-4000:]
        ended.tail = kept.decode(errors="replace")


def _size(folder: Path) -> int:
    total = 0
    for top, _, names in os.walk(folder):
        for name in names:
            try:
                total += os.lstat(os.path.join(top, name)).st_size
            except OSError:
                continue
    return total


def _plain(value) -> str:
    """A path or name that Podman cannot read as more options."""
    if not re.fullmatch(r"[A-Za-z0-9_./@+-]+", str(value)):
        raise JobFailed("no_box", f"The path {str(value)[:80]!r} holds a sign that a mount cannot carry.")
    return str(value)


def _env() -> dict[str, str]:
    """What Podman needs and nothing else: no key folder, and none of this user's own container settings."""
    keep = ("HOME", "PATH", "USER", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "LANG")
    return {key: os.environ[key] for key in keep if key in os.environ} | {"CONTAINERS_CONF": str(HERE / "containers.conf")}


def _ask(command: list[str]) -> str:
    if shutil.which(command[0]) is None:
        raise JobFailed("no_box", f"{command[0]} is not installed.")
    try:
        return subprocess.run(command, env=_env(), capture_output=True, text=True, timeout=START_S, check=False).stdout
    except subprocess.TimeoutExpired as wrong:
        raise JobFailed("no_box", f"{command[0]} did not answer within {START_S} s.") from wrong


def _tell(command: list[str]) -> None:
    """Cleaning up goes on when one step does not answer: systemd ends the scope after RuntimeMaxSec in any case."""
    with contextlib.suppress(subprocess.TimeoutExpired):
        subprocess.run(command, env=_env(), capture_output=True, timeout=START_S, check=False)
