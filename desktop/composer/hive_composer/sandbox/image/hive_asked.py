"""What the robot's files ask of the computer while they are read. In the sandbox the sandbox answers, and only the robot knows
its own answer. So each question becomes a sentence, and the sentence becomes a gap."""

import datetime
import os
import platform
import sys
import time
from pathlib import Path

CODE, ROBOT = Path("/code"), Path("/tmp/robot")
# The substitutions of launch and xacro that ask in the name of the robot's file.
FOR_THE_ROBOT = "environment_variable.py", "substitution_args.py", "anon_name.py", "command.py"
# A question goes through these on its way from the robot's file.
BETWEEN = {f"<frozen {name}>" for name in ("os", "posixpath", "genericpath", "_collections_abc", "codecs")} | {
    str(Path(os.__file__).with_name(f"{name}.py")) for name in ("pathlib", "glob", "subprocess")}
SAME = "ROS_VERSION", "ROS_PYTHON_VERSION"  # these variables are the same on every robot with ROS 2
OURS = "/code/", "/tmp/", "/opt/ros/jazzy/"  # what is there comes from the robot's code or from ROS
SAID = {
    "missing": "The variable {} of the robot's computer is not known. The files were read as if it is not set.",
    "given": "The variable {} of the robot's computer is not known. The files were read with the value of the sandbox, {}.",
    "all": "The files take all variables of the computer. The values are those of the sandbox, not of the robot's computer.",
    "computer": "The files ask for the host name or the kind of the computer. The sandbox answered, not the robot's computer.",
    "path": "The files look at {}, which is not in the code. The sandbox answered, not the robot's computer.",
    "program": "The files run a program while they are read: {}. It ran in the sandbox, not on the robot's computer.",
    "time": "The files ask for the date or the time. They were read as if it is 1970-01-01 00:00.",
}
NOW = {  # in place of the real time, so that a name made of it is the same in every run
    "time": lambda: 0.0, "time_ns": lambda: 0,
    "localtime": lambda: time.gmtime(0), "gmtime": lambda: time.gmtime(0),
    "ctime": lambda: time.ctime(0), "asctime": lambda: time.asctime(time.gmtime(0)),
    "strftime": lambda form: time.strftime(form, time.gmtime(0)),
}
said = {}  # the sentences; in place of a set, because it keeps the order
models = []  # the words of each call of xacro as a program of its own, where nobody listens


def asks(kind: str, *what: str) -> bool:
    """Notes a question if a file of the robot, or a launch file of ROS that it uses, is the one that asks."""
    asking = sys._getframe(2)
    while asking.f_back and asking.f_code.co_filename in BETWEEN:
        if asking.f_code.co_name == "get_exec_path":  # the search for a program, and that one is said by itself
            return False
        asking = asking.f_back
    file = Path(asking.f_code.co_filename)
    if not (file.name in FOR_THE_ROBOT or file.is_relative_to(CODE) or file.is_relative_to(ROBOT) or "share" in file.parts):
        return False
    said[SAID[kind].format(*what)] = None
    return True


class Watched(type(os.environ)):
    first = {}  # as the sandbox set them

    def __getitem__(self, name):
        try:
            value = super().__getitem__(name)
        except KeyError:
            asks("missing", str(name))
            raise
        if self.first.get(name) == value and name not in SAME and SAID["all"] not in said:
            asks("given", name, value[:80])
        return value

    def __iter__(self):
        asks("all")
        return super().__iter__()


class Moment(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(0 if asks("time") else time.time(), tz)

    @classmethod
    def utcnow(cls):
        return cls.fromtimestamp(0 if asks("time") else time.time())  # the sandbox lives in UTC

    @classmethod
    def today(cls):
        return cls.fromtimestamp(0 if asks("time") else time.time())


class Day(datetime.date):
    @classmethod
    def today(cls):
        return cls.fromtimestamp(0 if asks("time") else time.time())


def outside(path) -> bool:
    path = os.path.normpath(path) if isinstance(path, (str, os.PathLike)) else ""
    return path.startswith("/") and not f"{path}/".startswith(OURS)


def heard(event: str, args: tuple) -> None:
    """Python calls this before it opens a file, lists a folder, starts a program or asks for the name of the computer."""
    if event in ("open", "os.listdir", "os.scandir"):
        if outside(args[0]):
            asks("path", str(args[0]))
    elif event == "socket.gethostname":
        asks("computer")
    elif event == "subprocess.Popen" or event == "os.system":
        words = [args[0]] if event == "os.system" else [args[1]] if isinstance(args[1], str) else [str(word) for word in args[1]]
        program = Path(words[0]).name
        if program == "xacro":
            models.append(words[1:])
        elif program != "cat" or any(outside(word) for word in words[1:]):
            asks("program", " ".join(words[2:] if words[:2] == ["/bin/sh", "-c"] else words)[:120])


def listen() -> None:
    """Puts an ear on everything through which a file can ask for something that only the robot's computer knows."""
    Watched.first = dict(os.environ)
    os.environ.__class__ = Watched
    datetime.datetime, datetime.date = Moment, Day
    for name, now in NOW.items():
        setattr(time, name, _timed(getattr(time, name), now))
    for name in ("exists", "lexists", "isfile", "isdir"):
        setattr(os.path, name, _looking(getattr(os.path, name)))
    Path.stat = _looking(Path.stat)
    for holder, name in ((os, "uname"), *((platform, name) for name in ("node", "machine", "processor", "uname", "platform"))):
        setattr(holder, name, _naming(getattr(holder, name)))
    sys.addaudithook(heard)


def _timed(real, now):
    def told(*args):
        return now(*args) if len(args) == now.__code__.co_argcount and asks("time") else real(*args)
    return told


def _looking(real):
    def told(path, *args, **named):
        if outside(path):
            asks("path", str(path))
        return real(path, *args, **named)
    return told


def _naming(real):
    def told(*args, **named):
        asks("computer")
        return real(*args, **named)
    return told
