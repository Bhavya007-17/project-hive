"""Runs one job on a robot's files in a locked container: rootless Podman, gVisor, no network, nothing kept.

There is one box. When gVisor does not start, the job fails and says so; nothing here falls back to a plain container.
Everything that comes out was written next to code we do not trust, so it is data: read with care, checked by the caller.
"""

import contextlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).parent
RUNSC = Path.home() / ".local/bin/runsc"
RUNSC_VERSION = "release-20261223.0"
# Where Podman looks for itself and its helpers. The PATH of WSL also holds the folders of Windows, where each search is slow:
# one box took 8 s with them and takes 1 s without (measured on 2027-01-01).
PROGRAMS = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
PLATFORM = "systrap"  # how gVisor catches the calls of the job
IMAGE = "localhost/hive-sandbox:jazzy"
SECONDS = 120
MEMORY_MB = 4096
CORES = 2
PROCESSES = 256
OUT_MB = 64  # all files that a job may write
OUT_FILES = 500
TOO_MUCH = f"The job wrote more than {OUT_MB} MB or {OUT_FILES} files."
START_S = 60  # what Podman and gVisor may take around the job itself
NO_BOX = 70  # exit code of job.py when it does not run under gVisor
NOTHING = {"do": "nothing"}  # an order that loads no file of the robot
WHY = ("no_box", "time", "memory", "processes", "output", "job")
CHANGING = (  # words of Podman and gVisor that are new in each run; a gap with one would give each run another package
    (r"hive-box-[\w-]+", "hive-box-<run>"),
    (r"\b[0-9a-f]{64}\b|\b(?=[a-f]*[0-9])(?=[0-9]*[a-f])[0-9a-f]{12,}\b", "<id>"),
    (r"\b\d{4}-\d\d-\d\dT[\d:.]+(Z|[+-]\d\d:?\d\d)?", "<time>"),
    (r"\b(pid|PID|process)([ =:]+)\d+", r"\1\2<number>"),
    (r"\b0x[0-9a-f]+", "<address>"),  # of a Python object or in a Go error
    (r"^[IWEF]\d{4} [\d:.]+ +\d+ ", ""),  # the start of a gVisor log line: its date, time and process
    (r"/proc/\d+", "/proc/<number>"),
    (r"\brun-[ru][0-9a-f]+\.scope", "run-<run>.scope"),
)


def _stable(text: str, mounted: dict[str, Path] = {}) -> str:
    """Without what is new in each run or belongs to this computer: a gap with it names a user and changes the package.

    A path inside the robot's code stays: `mounted` folders become the names under which the job sees them."""
    for name, folder in mounted.items():
        text = text.replace(str(folder), f"/code/{name}")
    text = re.sub(re.escape(tempfile.gettempdir()) + r"(/hive-box-[\w-]+)?", "<temporary>", text)
    text = text.replace(str(Path.home()), "~")
    text = re.sub(r"/run/user/\d+", "<run>", text)
    for changing, stable in CHANGING:
        text = re.sub(changing, stable, text)
    return text


class JobFailed(Exception):
    """The job gave no result. `why` is a word of WHY; the text is one sentence that a gap can carry."""

    def __init__(self, why: str, says: str):
        super().__init__(_stable(says))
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
            out, events, packed = Path(work, "out"), Path(work, "events"), Path(work, "out.tar")
            out.mkdir()
            command = around(name, Path(work), self.seconds) + podman(name, self, image, order, code, out)
            try:
                ended = _watch(command, name, Path(work), self.seconds + START_S)
            finally:
                _tell(["podman", "rm", "--force", "--ignore", "--time", "0", name])
            try:
                _judge(replace(ended, tail=_stable(ended.tail, code)), _limits_hit(events), self.seconds)
            except JobFailed as wrong:
                if wrong.why == "no_box" and order != NOTHING and self._starts():
                    raise JobFailed("job", f"The robot's code ended the job with the code {ended.code}.") from wrong
                raise
            return collect(packed)

    def _starts(self) -> bool:
        """Robot code can end with any code, also with one that means: there is no sandbox. A job without it cannot lie."""
        try:
            self.run(NOTHING, {})
        except JobFailed:
            return False
        return True


@dataclass
class Ended:
    code: int
    took_s: float
    tail: str = ""
    stopped: bool = False  # by us, after the longest time


def around(name: str, work: Path, seconds: int) -> list[str]:
    """The scope around Podman and gVisor. systemd holds the same limits a second time, with room for the two."""
    limits = {"Delegate": "yes", "MemoryMax": f"{MEMORY_MB + 512}M", "MemorySwapMax": "0", "TasksMax": str(PROCESSES * 4),
              "RuntimeMaxSec": str(seconds + START_S)}
    view = work / "cgroup"
    view.mkdir()
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--unit={name}",
            *(f"--property={key}={value}" for key, value in limits.items()),
            "podman", "unshare", "unshare", "--mount", "--cgroup", "--propagation", "private",
            "sh", str(HERE / "enter.sh"), str(view), str(work / "events"), str(work / "out"), str(work / "out.tar"),
            str(OUT_MB), str(OUT_FILES)]


def podman(name: str, box: Box, image: str, order: dict, code: dict[str, Path], out: Path) -> list[str]:
    """The container: nothing it can write but /out and a small /tmp, no network, no rights, limits on everything."""
    mounts = [f"type=bind,source={_plain(folder)},target=/code/{_plain(key)},ro=true" for key, folder in code.items()]
    mounts.append(f"type=bind,source={_plain(out)},target=/out")
    return ["podman", "--cgroup-manager=cgroupfs", f"--runtime={box.runsc}", "--runtime-flag=device-cgroup=best-effort",
            f"--runtime-flag=platform={box.platform}", "run", "--rm", f"--name={name}", "--pull=never", "--network=none", "--http-proxy=false", "--no-hosts",
            "--hostname=box", "--read-only", "--read-only-tmpfs=false", "--tmpfs=/tmp:rw,size=256m,nosuid,nodev",
            "--cap-drop=all", "--security-opt=no-new-privileges", f"--security-opt=seccomp={HERE / 'seccomp.json'}",
            f"--memory={MEMORY_MB}m", f"--memory-swap={MEMORY_MB}m", f"--cpus={CORES}", f"--pids-limit={PROCESSES}",
            f"--timeout={box.seconds}", "--ulimit=core=0:0", "--ulimit=nofile=1024:1024",
            f"--ulimit=fsize={OUT_MB * 2**20}:{OUT_MB * 2**20}", "--log-driver=none", "--systemd=false",
            *(f"--mount={mount}" for mount in mounts), image, json.dumps(order)]


def collect(packed: Path) -> dict[str, bytes]:
    """The text files that the job wrote. A link, a pipe, a folder or a file that is no text fails the whole job.

    They come as one tar file and are read in memory: nothing that the job made ever lies on this computer's disk."""
    files, size = {}, 0
    try:
        with tarfile.open(packed, "r:") as archive:
            for entry in archive:
                name = entry.name.removeprefix("./")
                if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", name):
                    raise JobFailed("output", "The job wrote a file with a name that is not allowed.")
                if not entry.isreg():
                    raise JobFailed("output", f"The job wrote {name}, which is no plain file.")
                size += entry.size
                if size > OUT_MB * 2**20 or len(files) >= OUT_FILES:
                    raise JobFailed("output", TOO_MUCH)
                files[name] = _text(name, archive.extractfile(entry).read())
    except (tarfile.TarError, OSError) as wrong:
        raise JobFailed("output", "What the job wrote could not be read.") from wrong
    return dict(sorted(files.items()))


def _text(name: str, content: bytes) -> bytes:
    try:
        if "\0" in content.decode():
            raise ValueError
    except ValueError as wrong:
        raise JobFailed("output", f"The job wrote {name}, which is no text.") from wrong
    return content


def image_recipe() -> str:
    """The hash of the files the image is built from. The image carries it, so that an old image is noticed."""
    whole = sha256()
    for path in sorted((HERE / "image").iterdir()):
        if path.is_file():
            whole.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return whole.hexdigest()


def _watch(command: list[str], name: str, work: Path, longest_s: float) -> Ended:
    """Waits for the job, and stops it when it takes too long."""
    began = time.monotonic()
    job = subprocess.Popen(command, cwd=work, env=_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)  # Podman's helper leaves a file `oom` where it was started
    ended = Ended(code=-1, took_s=0)
    reader = threading.Thread(target=_keep_tail, args=(job.stdout, ended), daemon=True)
    reader.start()
    while job.poll() is None:
        if time.monotonic() - began > longest_s:
            ended.stopped = True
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
    says = _stable(lines[-1])[:200] if lines else ""  # job.py ends with its reason
    if ended.stopped or ended.code != 0 and ended.took_s >= seconds:
        raise JobFailed("time", f"The job ran longer than {seconds} s and was stopped.")
    if "memory" in hit:
        raise JobFailed("memory", f"The job needed more than {MEMORY_MB} MB of memory and was stopped.")
    if "processes" in hit and ended.code != 0:
        raise JobFailed("processes", f"The job started more than {PROCESSES} processes and was stopped.")
    if ended.code in (NO_BOX, 125, 126, 127):  # 125 to 127: Podman or gVisor failed before the job began
        raise JobFailed("no_box", f"The sandbox did not start: {says}")
    if ended.code != 0 and "No space left on device" in says:
        raise JobFailed("output", TOO_MUCH)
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


def _plain(value) -> str:
    """A path or name that Podman cannot read as more options."""
    if odd := re.search(r"[^A-Za-z0-9_./@+-]|^$", str(value)):  # the reason becomes a gap, so it does not name the folder
        raise JobFailed("no_box", f"The path of a folder for the sandbox holds {odd[0]!r}, which a mount cannot carry.")
    return str(value)


def _env() -> dict[str, str]:
    """What Podman needs and nothing else: no key folder, and none of this user's own container settings."""
    keep = ("HOME", "USER", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "LANG")
    return {key: os.environ[key] for key in keep if key in os.environ} | {"CONTAINERS_CONF": str(HERE / "containers.conf"),
                                                                          "PATH": PROGRAMS}


def _ask(command: list[str]) -> str:
    if shutil.which(command[0], path=PROGRAMS) is None:
        raise JobFailed("no_box", f"{command[0]} is not installed.")
    try:
        return subprocess.run(command, env=_env(), capture_output=True, text=True, timeout=START_S, check=False).stdout
    except subprocess.TimeoutExpired as wrong:
        raise JobFailed("no_box", f"{command[0]} did not answer within {START_S} s.") from wrong


def _tell(command: list[str]) -> None:
    """Cleaning up goes on when one step does not answer: systemd ends the scope after RuntimeMaxSec in any case."""
    with contextlib.suppress(subprocess.TimeoutExpired):
        subprocess.run(command, env=_env(), capture_output=True, timeout=START_S, check=False)
