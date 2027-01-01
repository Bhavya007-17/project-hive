"""Finds the setups that the code holds, asks a person when there are several, and expands the files of the chosen one.

A setup is what somebody starts on the robot: the launch files of a start script, or one launch file with a choice of its
arguments. Two that give the same result are one. Hive never picks between two different ones.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from pathlib import Path

from hive_models.clean_copy import HIDDEN
from lxml import etree

from ..read.intake import BadIntake, Intake
from ..read.parse import NOT_BUILT, SKIPPED
from ..read.parse_setup import RESULT, Job
from ..read.redact import Cleaned
from . import scripts
from .box import MEMORY_MB, Box, JobFailed

SCRIPTS = (".sh", ".bash", ".service")
COMPOSE = ("docker-compose", "compose.")
ASKING = (".py", ".launch", ".xml", ".yaml", ".yml", ".xacro", ".urdf")
ARGUMENT = re.compile(r"""([A-Za-z_]\w*):=(?:"([^"]*)"|'([^']*)'|([^\s"']*))""")
WORDS = re.compile(r"""[^\s"']+""")
MOST = 32  # as in image/job.py
MEMORY = Path("/proc/meminfo")
MOST_COMPARED = 200  # jobs of about 9 s; chosen: the largest mined robot has 119 launch files
ASKS = "Its arguments make different bodies ({}). Give the ones of this robot when you add it."
LEFT_OUT = (f"Some ways through this script were not followed, so the list can lack a setup: it has more than {scripts.MOST} ways or "
            f"launches, is nested too deeply, or is longer than {scripts.LONGEST} characters.")
TOO_MANY = f"The code has more than {MOST_COMPARED} starts to compare. The others stand in the list, and nobody looked for equal ones."
HIDDEN_WORDS = "It launches '{}'. The filter hid a secret there, and what stood behind it in the line, so an argument can be missing."
HIDDEN_ARGUMENT = "It was not expanded: an argument that was typed for it holds a value that the filter hid in the code."
OTHERS = "At {} places that the chosen setup does not use, something about the list of setups is open. Here: {}"
OTHER_BODY = "With the arguments that were given it makes another body than the chosen launch files. Theirs is used."


@dataclass(frozen=True)
class Start:
    """One file that is expanded: `file` as the sandbox sees it, such as repo1/my_robot/launch/bringup.launch.py."""

    file: str
    arguments: dict[str, str]
    program: str = "launch"  # or xacro
    environment: dict[str, str] = field(default_factory=dict)  # what a start script sets before it

    def words(self) -> str:
        return " ".join([*(f"{name}={value}" for name, value in self.environment.items()), self.file.partition("/")[2],
                         *(f"{name}:={value}" for name, value in self.arguments.items())])


@dataclass(frozen=True)
class Setup:
    starts: tuple[Start, ...]
    script: str = ""  # the start script that says so
    read: bool = True  # False: the sandbox could or did not expand it, so nobody knows whether it equals another one

    @property
    def title(self) -> str:
        words = ", ".join(start.words() for start in self.starts)
        return (f"{self.script}: " if self.script else "") + words + ("" if self.read else " (not expanded)")

    @property
    def setup_id(self) -> str:
        """The same in every reading of the same files."""
        words = json.dumps([self.script, [asdict(start) for start in self.starts]], sort_keys=True)
        return f"s{sha256(words.encode()).hexdigest()[:12]}"


class Several(Exception):
    """A person has to pick. `listed` goes into the run as hive.onboarding_run/v1 `setups`."""

    def __init__(self, setups: list[Setup]) -> None:
        super().__init__("The code holds several setups.")
        self.listed = [{"setup_id": one.setup_id, "title": one.title} for one in setups]


def jobs(message: dict, taken: Intake, cleaned: Cleaned, picked: str, known: Path, box: Box | None = None) -> list[Job]:
    """One job for each launch and xacro file of the chosen setup, a failed one with its reason. Several: a person picks.

    `message` is the hive.intake/v1. `known` is a file that keeps what each setup means until the pick comes.
    """
    work = _Work(message, taken, cleaned, box or Box())
    if picked and known.is_file():
        setups, notes = _load(known)
    else:
        setups, notes = work.setups(), work.notes
        known.write_text(json.dumps({"setups": [asdict(one) for one in setups], "notes": notes}), encoding="utf-8")
    chosen = [one for one in setups if one.setup_id == picked] if picked else setups
    if picked and not chosen:
        raise BadIntake("The picked setup is not in the code any more.")
    if len(chosen) > 1:
        raise Several(chosen)
    done = [work.expand(start) for one in chosen for start in one.starts]
    return done + work.bodies(done) + [work.note(file, why) for file, why in _shortened(notes, chosen)]


def _shortened(notes: list[tuple[str, str]], chosen: list[Setup]) -> list[tuple[str, str]]:
    """The sentences about the chosen setup, and one for all that is open about the setups that nobody picked."""
    starts = [start for one in chosen for start in one.starts]
    own = {one.script for one in chosen} | {words for start in starts for words in (start.words(), Start(start.file, {}).words())}
    near = [note for note in notes if note[0] in own or note[1] == TOO_MANY]
    far = [note for note in notes if note not in near]
    return near + ([(far[0][0], OTHERS.format(len(far), far[0][1]))] if len(far) > 1 else far)


def _at_once() -> int:
    """How many sandboxes compare launch files side by side: two where the memory that both may take is free now, or one."""
    free = re.search(r"^MemAvailable:\s+(\d+) kB", MEMORY.read_text("utf-8") if MEMORY.exists() else "", re.M)
    return 2 if free and int(free[1]) >= 2 * (MEMORY_MB + 512) * 1024 else 1  # 512 MB: what box.around allows gVisor beside the job


class _Work:
    """One reading: the folders of the clean copy and the sandbox."""

    def __init__(self, message: dict, taken: Intake, cleaned: Cleaned, box: Box) -> None:
        self.box, self.no_box = box, ""
        self.code = {folder.name: folder for folder in cleaned.folders.values()}
        self.made_from = tuple(one.id for one in taken.taken if one.kind in ("code", "urdf"))
        self.notes: list[tuple[str, str]] = []  # file and sentence of what is not certain about the list
        self.xacro = []  # the body files that a person handed in, with the arguments of the real robot if they gave some
        for entry, one in zip(message["inputs"], taken.taken, strict=True):
            given = dict(words.split(":=", 1) for words in entry.get("xacro_args", []))
            if one.kind == "urdf" and len(one.files) == 1 and (given or one.path.endswith(".xacro")):
                start = Start(f"{cleaned.folders[one.id].name}/{next(iter(one.files))}", given, "xacro")
                if any(HIDDEN in word for word in entry.get("xacro_args", [])):
                    self.notes.append((next(iter(one.files)), HIDDEN_ARGUMENT))
                else:
                    self.xacro.append(start)
        self.files = _files(taken, cleaned)
        self.packages = _packages(self.files, self.code)
        self.compared: dict[str, list[tuple[Start, str, bool]]] = {}  # each question to the sandbox once
        self.ahead: dict[str, dict | None] = {}  # answers of the sandbox that nobody has looked at yet

    # What the code holds

    def setups(self) -> list[Setup]:
        """Every setup once: those of start scripts, the launch files as they are, then their other choices."""
        found: dict[str, Setup] = {}
        for one in self._scripts():
            results = [self._compare("fingerprint", start)[0] for start in one.starts]
            key = " ".join(key for _, key, _ in results)
            found.setdefault(key, Setup(one.starts, one.script, all(read for *_, read in results)))
        plain = [Start(file, {}) for file, kind in self.files.items() if kind == "launch"]
        if not plain and not found and len(self.xacro) == 1 and not self.xacro[0].arguments:
            plain = self.xacro
        for number, start in enumerate(plain):
            if number == 1:  # the first one alone: it shows whether there is a sandbox
                self._ask_ahead(plain[1:])
            for one, key, read in self._compare("compare", start):
                found.setdefault(key, Setup((one,), read=read))
        return sorted(found.values(), key=lambda one: 0 if one.script else 1 + len(one.starts[0].arguments))

    def _scripts(self) -> list[Setup]:
        found, texts = [], {}
        for file, kind in self.files.items():
            if file.endswith(SCRIPTS) or Path(file).name.startswith(COMPOSE) or kind == "deploy_config":
                texts[file] = self._text(file)
        asked = self._asked({one[1] for text in texts.values() for one in re.finditer(r"([A-Za-z_]\w*)=", text)})
        for file, text in texts.items():
            name = file.partition("/")[2]
            ways, more = scripts.ways(text, asked)
            if more:
                self.notes.append((name, LEFT_OUT))
            starts = {words: self._start(name, words) for words in dict.fromkeys(words for way in ways for words in way)}
            found += [Setup(known, name) for way in ways if (known := tuple(starts[words] for words in way if starts[words]))]
        return found

    def _text(self, file: str) -> str:
        folder, _, name = file.partition("/")
        return (self.code[folder] / name).read_text("utf-8", errors="replace")

    def _asked(self, names: set[str]) -> set[str]:
        """Those of these variables that the code names. Any other one changes nothing of what a launch file starts."""
        return {word for file in self.files if names and file.endswith(ASKING) for word in names & set(re.findall(r"\w+", self._text(file)))}

    def _start(self, script: str, words: str) -> Start | None:
        """What stands behind `ros2 launch`: a package and its launch file, or only a file, and the arguments. In front of it the
        variables. One with a value that only a run knows is left out, and the sandbox says so when a file asks for it."""
        environment = {}
        while variable := scripts.SET.match(words):
            words = words[variable.end():].lstrip()
            environment[variable[1]] = variable[2].strip("\"'")
        environment = {name: value for name, value in environment.items() if not re.search(rf"[$`\\]|{re.escape(HIDDEN)}", value)}
        line = " ".join(words.split())[:200]
        if "$" in line or "`" in line:
            self.notes.append((script, f"It launches '{line}', and only a run knows some of these words."))
            return None
        values = {one[1]: one[2] or one[3] or one[4] or "" for one in ARGUMENT.finditer(words)}
        named = [word for word in WORDS.findall(ARGUMENT.sub(" ", words)) if not word.startswith("-")]
        top, name = "", named[0].rpartition("/")[2] if named else ""
        if len(named) > 1 and not name.endswith((".py", ".xml", ".yaml", ".launch")):
            top, name = self.packages.get(named[0], "?") + "/", named[1]
        places = [file for file, kind in self.files.items() if kind == "launch" and file.startswith(top) and
                  file.endswith(f"/{name}")]
        if len(places) == 1:
            if HIDDEN in words:
                self.notes.append((script, HIDDEN_WORDS.format(line)))
            return Start(places[0], values, environment=environment)
        self.notes.append((script, f"It launches '{line}', and the code holds {len(places) or 'no'} launch files of that name."))
        return None

    # The sandbox

    def _compare(self, do: str, start: Start) -> list[tuple[Start, str, bool]]:
        """(what is started, what its result is known by, whether it was read), for "compare" once for each known choice."""
        asked, unread = json.dumps([do, asdict(start)]), [(start, json.dumps(asdict(start)), False)]
        if asked in self.compared:
            return self.compared[asked]
        if len(self.compared) >= MOST_COMPARED:
            if TOO_MANY not in [why for _, why in self.notes]:
                self.notes.append((start.words(), TOO_MANY))
            return unread
        self.compared[asked] = self._look(do, start) or unread  # one that failed stays in the list; once chosen it is a gap
        return self.compared[asked]

    def _ask_ahead(self, starts: list[Start]) -> None:
        """Compares several launch files at the same time. Their answers are then looked at one by one, in the order of the list."""
        keys = {json.dumps(["compare", asdict(start)]): start for start in starts}
        left = [key for key in keys if key not in self.compared][:max(0, MOST_COMPARED - len(self.compared))]
        with ThreadPoolExecutor(_at_once()) as pool:
            self.ahead = dict(zip(left, pool.map(lambda key: self._answer("compare", keys[key]), left), strict=True))

    def _answer(self, do: str, start: Start) -> dict | None:
        try:
            return _result(self._files_of(do, start))
        except JobFailed:
            return None

    def _look(self, do: str, start: Start) -> list[tuple[Start, str, bool]]:
        asked = json.dumps([do, asdict(start)])
        result = self.ahead.pop(asked) if asked in self.ahead else self._answer(do, start)
        if result is None:
            return []
        if result["left_out"]:
            self.notes.append((start.words(), f"{result['left_out']} combinations of its arguments were not compared."))
        return [(replace(start, arguments=one["arguments"]), one.get("hash") or json.dumps(one), "hash" in one)
                for one in result["sets"]]

    def _files_of(self, do: str, start: Start) -> dict[str, bytes]:
        if self.no_box:  # it will not come back within this reading
            raise JobFailed("no_box", self.no_box)
        try:
            return self.box.run({"do": do, "file": start.file, "arguments": start.arguments, "environment": start.environment}, self.code)
        except JobFailed as wrong:
            self.no_box = str(wrong) if wrong.why == "no_box" else ""
            raise

    def expand(self, start: Start) -> Job:
        try:
            files = self._files_of(start.program, start)
            version = _result(files)["version"]
        except JobFailed as wrong:
            return Job(self.made_from, start.program, "", start.file, start.arguments, {}, str(wrong))
        return Job(self.made_from, start.program, version, start.file.partition("/")[2], start.arguments, files)

    def note(self, file: str, why: str) -> Job:
        """What a person has to know about this file. No run stands behind it, and it does not say that the file was chosen."""
        return Job(self.made_from, "", "", file, {}, {}, why)

    def bodies(self, done: list[Job]) -> list[Job]:
        """The xacro files that a person handed in, unless the chosen files made the body already."""
        made, found = _bodies(done), []
        expanded = {(job.program, job.file) for job in done}
        for start in self.xacro:
            if ("xacro", start.file.partition("/")[2]) in expanded or made and not start.arguments:
                continue
            sets = {} if start.arguments else {key: one for one, key, _ in self._compare("compare", start)}
            if len(sets) > 1:
                names = sorted({name for one in sets.values() for name in one.arguments})
                found.append(self.note(start.words(), ASKS.format(", ".join(names))))
                continue
            job = self.expand(start)
            if made and _bodies([job]) - made:
                found.append(self.note(start.words(), OTHER_BODY))
            elif not made or job.why:
                found.append(job)
        return found


def _files(taken: Intake, cleaned: Cleaned) -> dict[str, str]:
    """Every file that belongs to the robot, as the sandbox sees it, with its kind."""
    listed = {f"{cleaned.folders[one.id].name}/{name}": about["kind"] for one in taken.taken for name, about in one.files.items()
              if (cleaned.folders[one.id] / name).is_file()}
    ignored = tuple(file.rpartition("/")[0] + "/" for file in listed if file.rpartition("/")[2] in NOT_BUILT)
    return {file: kind for file, kind in sorted(listed.items()) if not file.startswith(ignored or ("//",))
            and not any(part in SKIPPED or part.startswith(".") for part in file.split("/")[1:-1])}


def _packages(files: dict[str, str], code: dict[str, Path]) -> dict[str, str]:
    """The folder of each package."""
    found = {}
    for file in files:
        folder, _, name = file.partition("/")
        if name.rpartition("/")[2] == "package.xml":
            text = (code[folder] / name).read_text("utf-8", errors="replace")
            if said := re.search(r"<name>\s*([A-Za-z0-9_-]+)\s*</name>", text):
                found[said[1]] = file.rpartition("/")[0]
    return found


def _result(files: dict[str, bytes]) -> dict:
    """result.json. The robot's code ran beside the program that wrote it, so it is checked like any stranger's file."""
    try:
        result = json.loads(files[RESULT])
        if "version" in result:
            return {"version": str(result["version"])}
        sets = result["sets"]
        words = [word for one in sets for word in (one.get("hash", ""), *one["arguments"].keys(), *one["arguments"].values())]
        if not 0 < len(sets) <= MOST or not all(isinstance(word, str) and len(word) < 300 for word in words):
            raise ValueError
        return {"left_out": int(result["left_out"]), "sets": sets}
    except (KeyError, TypeError, ValueError, AttributeError) as wrong:
        raise JobFailed("output", "The sandbox gave a result that cannot be read.") from wrong


def _bodies(done: list[Job]) -> set[bytes]:
    return {_plain(content) for job in done for name, content in job.files.items() if name.endswith(".urdf")}


def _plain(body: bytes) -> bytes:
    """A body without its comments and its layout, to compare two."""
    parser = etree.XMLParser(remove_blank_text=True, remove_comments=True, resolve_entities=False, no_network=True)
    try:
        return etree.tostring(etree.fromstring(body, parser), method="c14n")
    except etree.XMLSyntaxError:
        return body


def _load(known: Path) -> tuple[list[Setup], list[tuple[str, str]]]:
    kept = json.loads(known.read_text("utf-8"))
    setups = [Setup(tuple(Start(**start) for start in one["starts"]), one["script"], one["read"]) for one in kept["setups"]]
    return setups, [tuple(note) for note in kept["notes"]]
