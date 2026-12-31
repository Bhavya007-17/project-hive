"""What a start script launches: the words after each `ros2 launch`, one list for every way through the script.

It follows if, case, functions, `[ ... ] &&`, return and exit. Nothing is run, so which way the robot takes is a question for a person.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

LAUNCH = re.compile(r"\bros2\s+launch\s+([^#)]+)")
SPLIT = re.compile(r"(;;|;|&&|\|\||&|\|)")
FUNCTION = re.compile(r"(?:function\s+)?([\w-]+)\s*\(\)\s*|function\s+([\w-]+)\s*")
CASE = re.compile(r"case\s.*?\sin\b\s*")
CHOICE = re.compile(r"\(?([^()]*)\)\s*")
IN_BRACKETS = ("CMD", "ENTRYPOINT", "command:", "entrypoint:")  # Docker writes a command as a list of words, too
HERE = re.compile(r"-?\s*\\?([\"']?)([A-Za-z_][\w.-]*)\1")  # what follows << in a here-document: the word that ends it
KEPT = re.compile(r"\||>(?!>?\s*(?:&|/dev/(?:stdout|stderr|tty|null)\b))")  # a pipe or a file, so a text is not only printed
COMMENT = re.compile(r"(^|\s)#.*")
MOST = 32  # ways through one script that are followed, and launches on one way; chosen, as for the arguments in image/job.py
LONGEST = 200_000  # characters of a script; chosen: the longest one of the mined robots has 18877 bytes
ON, RETURN, END, FAILED = "on", "return", "end", "failed"


@dataclass
class _Block:
    kind: str  # script, if, case, function or group
    branches: list[list] = field(default_factory=lambda: [[]])  # only one of them runs
    complete: bool = False  # False for if and case: maybe none of them runs
    name: str = ""


def ways(text: str) -> tuple[list[list[str]], bool]:
    """Every way that launches something, and whether some were left out because of MOST or LONGEST."""
    if len(text) > LONGEST:
        return [], True
    script = _Script(text)
    try:
        found = script.follow(script.top.branches[0])
    except RecursionError:  # nobody nests like that; the text of a stranger may
        return [], True
    return [list(launched) for launched, state in found if launched and state != FAILED], script.more


def _printed(line: str) -> str:
    """The word that ends a here-document which this line only prints."""
    for command in re.split(r";|&&|\|\|", line):
        before, _, after = command.partition("<<")
        if {"cat", "echo"} & set(before.split()) and (end := HERE.match(after)) and not KEPT.search(command):
            return end[2]
    return ""


class _Script:
    def __init__(self, text: str) -> None:
        self.top = _Block("script")
        self.functions: dict[str, list] = {}
        self.followed: dict[str, list] = {}
        self.more = False  # whether a way was left out
        self.stack = [self.top]
        self.waits = False  # for the next choice of a case
        lines = [COMMENT.sub("", line).strip() for line in text.replace("\\\n", " ").splitlines()]
        last, until = {line: at for at, line in enumerate(lines)}, ""
        for at, line in enumerate(lines):
            if until:
                until = "" if line == until else until
                continue
            self._line(line)
            end = _printed(line)
            until = end if last.get(end, -1) > at else ""
        while len(self.stack) > 1:
            self._close()

    # Reading

    def _line(self, line: str) -> None:
        if line.startswith(IN_BRACKETS):
            line = re.sub(r'[\[\]",]+', " ", line)
        maybe = tested = False  # whether what follows && or || hangs on a test
        sign = ";"
        for piece in SPLIT.split(line):
            if SPLIT.fullmatch(piece):
                sign = piece
                self.waits |= sign == ";;"
                continue
            maybe = sign == "||" or sign == "&&" and (maybe or tested)
            tested = bool(re.match(r"\s*(?:(?:if|elif|then|do|else)\s+)*(?:!\s*)?(?:\[|test\s)", piece))
            self._piece(piece.strip(), maybe)

    def _piece(self, piece: str, maybe: bool) -> None:
        while piece:
            block = self.stack[-1]
            word, _, rest = piece.partition(" ")
            if block.kind == "case" and self.waits and word != "esac":
                if not (choice := CHOICE.match(piece)):
                    return  # the first half of a|b)
                block.branches.append([])
                block.complete |= choice[1].strip() == "*"
                self.waits, piece = False, piece[choice.end():]
            elif word in ("then", "do", "!", "time"):
                piece = rest.strip()
            elif word == "if":
                self.stack.append(_Block("if"))
                piece = rest.strip()
            elif word in ("elif", "else") and block.kind == "if":
                block.branches.append([])
                block.complete = word == "else"
                piece = rest.strip()
            elif start := CASE.match(piece):
                self.stack.append(_Block("case", []))
                self.waits, piece = True, piece[start.end():]
            elif start := FUNCTION.match(piece):
                self.stack.append(_Block("function", complete=True, name=start[1] or start[2]))
                piece = piece[start.end():].removeprefix("{").strip()
            elif word == "{" and not (block.kind == "function" and not block.branches[0]):
                self.stack.append(_Block("group", complete=not maybe))
                piece = rest.strip()
            elif word == "{":
                piece = rest.strip()
            elif (word, block.kind) in (("fi", "if"), ("esac", "case"), ("}", "group"), ("}", "function")):
                self._close()
                piece = rest.strip()
            else:
                self._command(piece, maybe)
                return

    def _command(self, piece: str, maybe: bool) -> None:
        word, _, rest = piece.partition(" ")
        done = []
        if word == "exit":
            done = [("exit", FAILED if re.match(r"[1-9]", rest) else END)]
        elif word == "return":
            done = [("exit", RETURN)]
        elif word not in ("echo", "printf") and (said := LAUNCH.search(piece)):
            done = [("launch", said[1].strip())] + ([("exit", END)] if word == "exec" else [])
        elif word not in ("echo", "printf"):
            done = [("call", word)]
        if maybe:
            done = [("ways", [done, []])]
        self.stack[-1].branches[-1].extend(done)

    def _close(self) -> None:
        block = self.stack.pop()
        self.waits = False
        if block.kind == "function":
            self.functions[block.name] = block.branches[0]
        else:
            self.stack[-1].branches[-1].append(("ways", block.branches + ([] if block.complete else [[]])))

    # Following

    def follow(self, items: list) -> list[tuple[tuple[str, ...], str]]:
        """Every different way through these items: what it launches, and how it goes on."""
        found = [((), ON)]
        for kind, what in items:
            if kind == "launch":
                steps = [((what,), ON)]
            elif kind == "exit":
                steps = [((), what)]
            elif kind == "call":
                steps = self._called(what)
            else:
                steps = self._first(way for branch in what for way in self.follow(branch))
            found = self._first(way for launched, state in found for way in (
                [(launched + then, after) for then, after in steps] if state == ON else [(launched, state)]))
        return found

    def _first(self, ways: Iterable) -> list:
        """The different ones, until there are more than MOST or one has more than MOST launches."""
        found = {}
        for way in ways:
            if len(way[0]) > MOST or len(found) == MOST and way not in found:
                self.more = True
                break
            found[way] = None
        return list(found)

    def _called(self, name: str) -> list:
        """Each function is followed once. One that calls itself adds nothing the second time."""
        if name not in self.functions:
            return [((), ON)]
        if name not in self.followed:
            self.followed[name] = [((), ON)]
            self.followed[name] = self._first(
                (launched, ON if state == RETURN else state) for launched, state in self.follow(self.functions[name]))
        return self.followed[name]
