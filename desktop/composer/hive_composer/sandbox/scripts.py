"""What a start script launches: the words after each `ros2 launch`, one list for every way through the script. The variables
that the script has set by then stand in front, as a shell writes them. NAME=$? is one with a value that only a run knows.

It follows if, case, functions, `[ ... ] &&`, return, exit and commands for a shell of their own. Nothing is run, so which way the robot takes is a question for a person.
"""

import re
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field

LAUNCH = re.compile(r"\bros2\s+launch\s+([^#)]+)")
# Everything that can end a command, or a quoted text or a $( ) in which nothing ends it.
SIGN = re.compile(r"""\\.|['"`]|[$=<>]\(|\(\)|\(\(|[()]|(?:^|(?<=\s))\#[^\n]*|[<>]&|&>|;;|&&|\|\||[;&|\n]""", re.DOTALL | re.MULTILINE)
QUOTED = re.compile(r"""'([^']*)'|"((?:[^"\\]|\\.)*)\"""", re.DOTALL)
ENTER = re.compile(r"\\(?:[nr]|01[25])|\^M")  # how a script presses Enter in the text for another window
BEFORE_A_COMMAND = ("", "then", "do", "else", "if", "elif", "while", "until", "!", "{")
FUNCTION = re.compile(r"(?:function\s+)?([\w-]+)\s*\(\)\s*|function\s+([\w-]+)\s*")
CASE = re.compile(r"case\s.*?\sin\b\s*")
CHOICE = re.compile(r"\(?([^()]*)\)\s*")
IN_BRACKETS = ("CMD", "ENTRYPOINT", "command:", "entrypoint:")  # Docker writes a command as a list of words, too
HERE = re.compile(r"-?\s*\\?([\"']?)([A-Za-z_][\w.-]*)\1")  # what follows << in a here-document: the word that ends it
KEPT = re.compile(r"\||>(?!>?\s*(?:&|/dev/(?:stdout|stderr|tty|null)\b))")  # a pipe or a file, so a text is not only printed
WRITTEN = re.compile(r"""(?<!=)["';&|\n]\s*(?:exec\s+)?ros2\s+launch\s""")  # a text that holds this as a command, not as a word of a message
COMMENT = re.compile(r"(^|\s)#.*")
SET = re.compile(r"""(?:^|(?<=\s))([A-Za-z_]\w*)=("(?:[^"\\]|\\.)*"|'[^']*'|[^\s"']*)""", re.DOTALL)
GIVES = re.compile(r"(?:^|(?<=\s))([A-Za-z_]\w*)\+?=")
PLAIN = re.compile(r"""(?:[A-Za-z_]\w*=(?:"[^"$`\\]*"|'[^']*'|[^\s"'$`\\]*)(?:\s+|$))*""")  # values that are the same in every run
# Commands that give a variable a value which only a run knows, and the word for another window, which takes commands as a text.
CHANGES = re.compile(r"(?:(?:while|until)\s+)?(?:\w+=\S*\s+)*(?:read|getopts|for|select|declare|typeset|local|readonly|printf\s+-v|tmux|screen)\s")
# The files that ROS and Python make: they only add to lists of paths. Any other file can set every variable.
ONLY_PATHS = re.compile(r"(?:/opt/ros/[^/\s]+|\b(?:install|devel))/(?:local_)?setup\.\w*sh\b|/bin/activate\b|argcomplete")
# What starts on another computer, in a container, for another user or later gets nothing of what was exported here.
ELSEWHERE = re.compile(r"^(?:echo|printf)\s|(?:^|[\s/])(?:(?:ssh|docker|docker-compose|podman|su|runuser|systemd-run)\s|env\s+(?:-i?|--ignore-environment)\s|"
                       r"sudo\s(?!(?:.{0,200}\s)?(?:-[A-Za-z]*E[A-Za-z]*|--preserve-env)\s))")
OVERRULED = re.compile(r"^\s*(?:EnvironmentFile|UnsetEnvironment)=\s*\S", re.MULTILINE)  # systemd: these win, wherever they stand
MOST = 32  # ways through one script that are followed, and launches on one way; chosen, as for the arguments in image/job.py
LONGEST = 200_000  # characters of a script; chosen: the longest one of the mined robots has 18877 bytes
ON, RETURN, END, FAILED = "on", "return", "end", "failed"


@dataclass
class _Block:
    kind: str  # script, if, case, function, group or shell
    branches: list[list] = field(default_factory=lambda: [[]])  # only one of them runs
    complete: bool = False  # False for if and case: maybe none of them runs; for a function: its { was read
    name: str = ""


def ways(text: str, asked: Collection[str] = ()) -> tuple[list[list[str]], bool]:
    """Every way that launches something, and whether some were left out because of MOST or LONGEST. `asked` are the variables
    that count."""
    if len(text) > LONGEST:
        return [], bool(LAUNCH.search(text))
    if not LAUNCH.search(_without_texts(text)):
        return [], False
    try:
        script = _Script(text, asked, set())
        found = script.follow(script.top.branches[0])
    except RecursionError:  # nobody nests like that; the text of a stranger may
        return [], True
    return [list(one) for one in dict.fromkeys(_written(way) for way, state in found if state != FAILED) if one], script.more


def _written(way: tuple[tuple[str, str], ...]) -> tuple[str, ...]:
    """What a way launches, with the variables that it exported before. Such a variable stays exported when it gets another value.
    Nobody can read NAME=$?, and NAME=$, which is maybe not exported any more."""
    held, outside, found = {}, [], []
    for kind, what in way:
        name = what.partition("=")[0]
        if kind == "launch":
            found.append(" ".join([*held.values(), what]))
        elif kind == "open":
            outside.append(dict(held))
        elif kind == "close":
            held = outside.pop()
        elif kind == "away":
            held = {name: one if one == f"{name}=$" else name + what for name, one in held.items()}
        elif kind == "set" or held.get(name, f"{name}=$") != f"{name}=$":
            held[name] = what
    return tuple(found)


def _here(line: str) -> tuple[str, bool]:
    """The word that ends the here-document of this line, and whether its text goes into a file or a program."""
    for command in re.split(r";|&&|\|\|", COMMENT.sub("", line)):
        before, _, after = command.partition("<<")
        if end := HERE.match(after):
            return end[2], not {"cat", "echo"} & set(before.split()) or bool(KEPT.search(command))
    return "", False


def _without_texts(text: str) -> str:
    """The script without what it only prints. A text for a file or a program is a shell of its own."""
    lines = text.replace("\\\n", " ").splitlines()
    last, until, kept, found = {line.strip(): at for at, line in enumerate(lines)}, "", False, []
    for at, line in enumerate(lines):
        if not until:
            line = line.strip()
            found.append(re.sub(r'[\[\]",]+', " ", line) if line.startswith(IN_BRACKETS) else line)
            end, kept = _here(line)
            until = end if last.get(end, -1) > at else ""
            if until and kept:
                found += ["("] if re.match(r"(?:\S*/)?\w*sh\b(?!\s+\w)", line) and not ELSEWHERE.match(line) else ["(", "unset *"]
        elif line.strip() == until:
            found += [")"] * kept
            until = ""
        elif kept:
            found.append(line)
    return "\n".join(found)


class _Script:
    def __init__(self, text: str, asked: Collection[str], given: set[str]) -> None:
        self.asked, self.given = asked, given  # given: those that are exported somewhere, also in the script around this one
        self.overruled = bool(OVERRULED.search(text))
        self.top = _Block("script")
        self.functions: dict[str, list] = {}
        self.followed: dict[str, list] = {}
        self.more = False  # whether a way was left out
        self.stack = [self.top]
        self.waits = False  # for the next choice of a case
        maybe = tested = False  # whether what follows && or || hangs on a test
        for sign, piece, after in self._commands(_without_texts(text)):
            maybe = sign == "||" or sign == "&&" and (maybe or tested)
            tested = bool(re.match(r"\s*(?:(?:if|elif|then|do|else)\s+)*(?:!\s*)?(?:\[|test\s)", piece))
            self._piece(piece.strip(), maybe, after in ("&", "|"))
            self.waits |= after == ";;"
            if after == "(":
                body = self.stack[-1].kind == "function" and not self.stack[-1].complete
                self.stack.append(_Block("shell", complete=body or not maybe, name=self.stack[-1].name if body else ""))
            while after == ")" and self._close() != "shell":
                pass
        while len(self.stack) > 1:
            self._close()

    # Reading

    def _commands(self, text: str) -> Iterator[tuple[str, str, str]]:
        """Each command with the sign before and after it. "(" and ")" are signs where they stand for a shell of its own."""
        begin = at = opened = 0
        sign, inside, quotes = ";", [], True
        while True:
            if not (found := SIGN.search(text, at)):
                if not inside:
                    break
                at, inside, quotes = opened, [], False  # never closed, so from there on a quote is a letter like any other
                continue
            word, at = found[0], found.end()
            top = inside[-1] if inside else ""
            if word[0] == "\\" or word in ("()", ">&", "<&", "&>"):
                continue
            if word == "'":
                if quotes and top != '"':
                    at = text.find("'", at) + 1 or at
            elif word in ('"', "`") and word == top or word == ")" and top == "(":
                inside.pop()
            elif word in ('"', "`") or word[-1] == "(" and (word != "(" or inside or not self._starts_shell(text[begin:found.start()])):
                if quotes and (top != '"' or word in ("`", "$(")) and not (word == "(" and self.waits):
                    opened = opened if inside else at
                    inside += ["("] * word.count("(") or [word]
            elif inside:
                at = found.start() + 1
            elif word == ")" and self.waits:
                yield sign, text[begin:at], ";"  # the label of a choice
                sign, begin = ";", at
            elif word == ")" and all(block.kind != "shell" for block in self.stack):
                continue
            elif word == "\n" and sign in ("&&", "||", "|") and not text[begin:found.start()].strip():
                continue
            else:
                yield sign, text[begin:found.start()], word
                sign, begin = word, at
        yield sign, text[begin:], ";"

    def _starts_shell(self, before: str) -> bool:
        before = before.strip()
        return not self.waits and (before in BEFORE_A_COMMAND or bool(FUNCTION.fullmatch(before)))

    def _piece(self, piece: str, maybe: bool, apart: bool) -> None:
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
                if (word, block.kind, len(block.branches)) == ("then", "if", 1):  # what it asks runs in every way
                    self.stack[-2].branches[-1].extend(block.branches[0])
                    block.branches[0] = []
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
                self.stack.append(_Block("function", name=start[1] or start[2]))
                piece = piece[start.end():]
            elif word == "{" and (block.kind != "function" or block.complete):
                self.stack.append(_Block("group", complete=not maybe))
                piece = rest.strip()
            elif word == "{":
                block.complete, piece = True, rest.strip()
            elif (word, block.kind) in (("fi", "if"), ("esac", "case"), ("}", "group"), ("}", "function")):
                self._close()
                piece = rest.strip()
            else:
                self._command(piece, maybe, apart)
                return

    def _command(self, piece: str, maybe: bool, apart: bool) -> None:
        """`apart`: it runs beside the script, so an exec does not end it."""
        word, _, rest = piece.partition(" ")
        done = []
        if word == "exit":
            done = [("exit", FAILED if re.match(r"[1-9]", rest) else END)]
        elif word == "return":
            done = [("exit", RETURN)]
        elif word == "unset" or piece.startswith("export -n "):
            done = [("away", "=$")] if rest == "*" else [("set", f"{name}=$") for name in rest.split() if name in self.asked]
        elif word == "export" or word.startswith("Environment="):  # the second one is how systemd writes it
            done = self._sets(re.sub(r'(?<!=)"(\w+)=([^"]*)"', r'\1="\2"', piece.removeprefix("Environment=")))
            if word != "export" and self.overruled:
                done = [(kind, f"{what.partition('=')[0]}=$?") for kind, what in done]
            elif re.match(r"[\"']?[$`]", rest):  # the names come from a file or a program, too
                done = [("away", "=$?")]
        elif word in ("source", ".", "eval") and not LAUNCH.search(piece):
            done = [] if ONLY_PATHS.search(rest) else [("away", "=$?")]
        elif CHANGES.match(piece) and not LAUNCH.search(piece):
            kind = "local" if word in ("local", "declare", "typeset") else "plain"
            done = [(kind, f"{name}=$?") for name in re.findall(r"(?<![$\w{])[A-Za-z_]\w*", piece) if name in self.asked]
        elif GIVES.match(piece) and not LAUNCH.search(piece):
            done = self._assigned(piece)
        elif word not in ("echo", "printf", "alias") or WRITTEN.search(piece) and (apart or KEPT.search(QUOTED.sub("", piece))):
            done = self._launched(piece) or [("call", word)]
            if word == "exec" and not apart and not re.match(r"[\d&]?[<>]", rest):  # exec > file only moves the output
                done.append(("exit", END))
        if maybe:
            done = [("ways", [done, []])]
        self.stack[-1].branches[-1].extend(done)

    def _launched(self, piece: str) -> list:
        """What this command launches: itself, or in quoted texts, each for a shell of its own."""
        said = LAUNCH.search(piece)
        texts = [one for one in QUOTED.finditer(piece) if said and LAUNCH.search(one[0])]
        if said and not any(one.start() < said.start() < one.end() for one in texts):
            done, begin = [("launch", said[1].strip())], said.start()
        else:
            done, begin = [], texts[0].start() if texts else 0
            for one in texts:
                text = ENTER.sub("\n", one[1] or re.sub(r'\\(["\\$`])', r"\1", one[2]))
                done.append(("text", _Script(text, self.asked, self.given)))
        before, sets = piece[:begin], []
        for one in ELSEWHERE.finditer(before):
            before, sets = piece[one.end():begin], [("away", "=$")]
        sets += self._sets(before)
        sets += [("set", f"{name}=$") for name in re.findall(r"\s(?:-u\s*|--unset=)(\w+)", before) if name in self.asked]  # env -u NAME
        return [("shell", sets + done)] if sets else done

    def _sets(self, piece: str) -> list:
        """The variables that this exports. A value of several parts, such as "a"$1, is none that can be read."""
        found = {one[1]: one[0] if not piece[one.end():one.end() + 1].strip() else f"{one[1]}=$?" for one in SET.finditer(piece)}
        found |= {name: f"{name}=$?" for name in re.findall(r"(?<=\s)(\w+)\+=", piece)}
        self.given |= found.keys() & set(self.asked)
        return [("set", what) for name, what in found.items() if name in self.asked]

    def _assigned(self, piece: str) -> list:
        """A new value for the script itself. In front of a command it is only for that command."""
        same = PLAIN.match(piece).end()
        if same == len(piece):
            return [("plain", one[0]) for one in SET.finditer(piece) if one[1] in self.asked]
        names = GIVES.findall(piece) if GIVES.match(piece, same) else []
        return [("plain", f"{name}=$?") for name in names if name in self.asked]

    def _close(self) -> str:
        block = self.stack.pop()
        self.waits = False
        if block.kind == "function":
            self.functions[block.name] = block.branches[0]
        else:
            ways = [[("shell", block.branches[0])]] if block.kind == "shell" else block.branches
            self.stack[-1].branches[-1].append(("ways", ways + ([] if block.complete else [[]])))
        if block.kind == "shell" and block.name:  # it was the body of this function
            self._close()
        return block.kind

    # Following

    def follow(self, items: list) -> list[tuple[tuple[tuple[str, str], ...], str]]:
        """Every different way through these items: what it sets and launches, and how it goes on."""
        found = [((), ON)]
        for kind, what in items:
            if kind == "away" and not self.given or kind in ("plain", "local") and what.partition("=")[0] not in self.given:
                continue  # no launch gets it, so it makes no way of its own
            if kind == "exit":
                steps = [((), what)]
            elif kind == "call":
                steps = self._called(what)
            elif kind in ("shell", "text"):
                ways = self.follow(what) if kind == "shell" else what.follow(what.top.branches[0])
                self.more |= kind == "text" and what.more
                steps = self._first(((("open", ""), *way, ("close", "")) if "launch" in dict(way) else (), ON) for way, _ in ways)
            elif kind == "ways":
                steps = self._first(way for branch in what for way in self.follow(branch))
            else:
                steps = [(((kind, what),), ON)]
            found = self._first(way for launched, state in found for way in (
                [(launched + then, after) for then, after in steps] if state == ON else [(launched, state)]))
        return found

    def _first(self, ways: Iterable) -> list:
        """The different ones, until there are more than MOST or one launches more than MOST times. What happens beside the launches
        is counted too, so that no text makes a way without an end."""
        found = {}
        for way in ways:
            if (len(way[0]) > MOST and (len(way[0]) > 4 * MOST or sum(kind == "launch" for kind, _ in way[0]) > MOST)
                    or len(found) == MOST and way not in found):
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
            self.followed[name] = self._first(  # what was local is again what it was before, and nobody kept that
                (way + tuple(("set", what[:-1]) for kind, what in way if kind == "local"), ON if state == RETURN else state)
                for way, state in self.follow(self.functions[name]))
        return self.followed[name]
