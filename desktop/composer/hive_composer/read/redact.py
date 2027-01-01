"""Takes the secrets out before anything is stored or read by a model. The filter is the one of hive_models.

All inputs of a robot, the pages of its PDFs too, are cleaned in one pass: a password that one file names is hidden in
every other one. The originals that intake fetched are removed here, so that only the clean copy stays on the disk.
"""

import logging
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from hive_models.clean_copy import NotClean as NotClean
from hive_models.clean_copy import HIDDEN, PART, make

from . import forms, mend
from .intake import SHAPES, Intake, freeze, is_pdf, is_text, remove_original

PAGES = "_pages"  # the folder of the PDF texts beside the folders of the inputs
# what a person types freely in the intake and the review; an address or an id never changes, also when a password is the robot's own name
TYPED = ("path", "xacro_args", "version", "build_target", "airframe", "by", "command_entry", "other_command_sources", "says")
# What a 3-D shape consists of: numbers, signs and these words. Any other word, and a letter beside a digit, ends the run.
WORDS = (rb"v|vn|vt|f|facet|normal|outer|loop|vertex|endloop|endfacet|CARTESIAN_POINT|DIRECTION|VECTOR|LINE|CIRCLE|PLANE|VERTEX_POINT|"
         rb"EDGE_CURVE|ORIENTED_EDGE|EDGE_LOOP|FACE_BOUND|FACE_OUTER_BOUND|ADVANCED_FACE|AXIS2_PLACEMENT_3D|B_SPLINE_CURVE_WITH_KNOTS")
NUMBERS = re.compile(rb"(?:[\s\d.,;+\-/#=()*$]++|[eE](?=[-+]?\d)|[TFU](?=\.)|'(?:|NONE|Origin|Ctrl Pts)'|(?<!\w)(?:" + WORDS + rb")(?!\w))++")
BESIDE = 100  # bytes of a run that stay at both ends, so that a number behind the name of a password is searched; chosen
WHOLE = re.compile(rb"(?s)\s(.*)\s")  # no word is cut in two
logging.getLogger("pdfminer").setLevel(logging.ERROR)  # it warns about fonts, in words from the file


@dataclass(frozen=True)
class Cleaned:
    folders: dict[str, Path]  # input id: the clean copy its files are read from
    hidden: tuple[dict, ...]  # input, file, line and why; never the value
    left_out: tuple[dict, ...]
    documents: dict[str, dict]  # input id: {file of a PDF: text of each page}, only PDFs without a secret
    gaps: tuple[dict, ...] = ()  # those of intake, which was written from the originals, without a name that holds a secret
    hide: Callable = lambda said: said  # gives a message of a person back without the values that were hidden in the code


def clean(taken: Intake, place: Path, program: Path) -> Cleaned:
    """A read-only clean copy of every folder that intake fetched. NotClean when that is not safe.

    The originals go away also when the cleaning fails.
    """
    originals = {one.folder for one in taken.taken}
    stage, target = place / "stage", place / "clean"
    try:
        for folder in originals:
            shutil.copytree(folder, stage / folder.name, symlinks=True, ignore=_not_copied, copy_function=_copy)
        unread, pdfs = _stage_pdfs(taken, stage)
        copy = make(stage, target, program)
        secrets = forms.plain_values(_secrets(stage, target))
        again = _hide_again(target, secrets)
        for path in [path for path in target.rglob("*") if path.name.lower().endswith(SHAPES) and path.is_file()]:
            path.unlink()  # it was only there to be searched
        mend.mend(stage, target)
    finally:
        remove_original(stage, place)
        for folder in originals:
            remove_original(folder, place)

    owner = {one.folder.name: one.id for one in reversed(taken.taken)}
    hidden, left_out, secret = [], list(unread), {}
    for entry in [*copy.hidden, *again]:
        top, _, name = entry["file"].partition("/")
        if top == PAGES:
            number, _, page = name.partition("/")
            secret.setdefault(int(number), []).append(int(Path(page).stem[4:]))
        else:
            hidden.append(entry | {"input": owner[top], "file": name})
    unseen = set()  # PDFs with a page that the filter could not read: nobody has looked for a secret on it
    for entry in copy.left_out:
        top, _, name = entry["file"].partition("/")
        if top == PAGES:
            unseen.add(int(name.partition("/")[0]))
        else:
            left_out.append(entry | {"input": owner[top], "file": name})
    documents = {}
    for number, (input_id, name, texts) in enumerate(pdfs):
        if number in unseen:
            left_out.append({"input": input_id, "file": name, "why": "A page of it is no text that the filter can read."})
        elif number in secret:
            pages = ", ".join(map(str, sorted(set(secret[number]))))
            left_out.append({"input": input_id, "file": name,
                             "why": f"It has a secret on page {pages}. A person uploads a clean one."})
        else:
            documents.setdefault(input_id, {})[name] = texts
    remove_original(target / PAGES, target)
    named = _drop_named(target, secrets)
    left_out = [entry for entry in left_out if not _holds(entry["file"], secrets)]
    hidden = [entry for entry in hidden if not _holds(entry["file"], secrets)]
    documents = {one: {name: texts for name, texts in files.items() if not _holds(name, secrets)}
                 for one, files in documents.items()}
    left_out += [{"input": owner.get(top, ""), "file": "(a file)", "why": "Its name holds a hidden value."} for top in named]
    freeze(target)
    folders = {one.id: target / one.folder.name for one in taken.taken}
    unnamed = "A file or folder that could not be taken is not named here: its name holds a hidden value."
    gaps = tuple(one | {"text": unnamed} if _holds(one["text"], secrets) else one for one in taken.gaps)
    # no partial: its repr would show the secrets, in a log too
    return Cleaned(folders, tuple(hidden), tuple(left_out), documents, gaps, lambda said: _typed(secrets, said))


def _not_copied(folder: str, names: list) -> list:
    """`.git`, what has a name that is no UTF-8 text, and links to 3-D shapes: shapes are counted, and nothing reads them."""
    return [name for name in names if name == ".git" or not is_text(name)
            or name.lower().endswith(SHAPES) and (Path(folder) / name).is_symlink() and not (Path(folder) / name).is_dir()]


def _copy(source: str, target: str) -> None:
    """A 3-D shape is only searched for secrets, so it comes without its numbers, and not at all when it is no text."""
    if source.lower().endswith(SHAPES) and not is_pdf(source, content := Path(source).read_bytes()):
        if b"\0" not in content:
            Path(target).write_bytes(without_numbers(content))
    else:
        shutil.copy2(source, target)


def without_numbers(shape: bytes) -> bytes:
    """A shape without its long runs of numbers, often hundreds of megabytes. Every line keeps its number."""
    pieces, last = [], 0
    for run in NUMBERS.finditer(shape):
        start, end = run.start() + BESIDE, run.end() - BESIDE
        if start < end and (inside := WHOLE.search(shape, start, end)):
            pieces += [shape[last:inside.start(1)], b"\n" * shape.count(b"\n", *inside.span(1))]
            last = inside.end(1)
    return b"".join([*pieces, shape[last:]])


def _stage_pdfs(taken: Intake, stage: Path) -> tuple[list[dict], list[tuple]]:
    """Takes every PDF out of the staged files and puts its page texts there. Returns (unread, [(input, file, texts)])."""
    unread, pdfs = [], []
    owner = {one.folder.name: one.id for one in reversed(taken.taken)}
    for path in sorted(stage.rglob("*")):  # every file of the copy, also beside the folders that were handed in
        if not path.is_file() or path.is_symlink() or not is_pdf(path.name, path.read_bytes()[:1024]):
            continue
        top, _, name = path.relative_to(stage).as_posix().partition("/")
        input_id = owner[top]
        try:
            with pdfplumber.open(path) as pdf:
                texts = [page.extract_text() or "" for page in pdf.pages]
        except Exception as wrong:  # a broken file of a stranger fails in many ways, and none may stop the run
            texts, why = [], f"The PDF cannot be read: {type(wrong).__name__}."
        else:
            why = "The PDF has no text, such as a scan."
        path.unlink()
        if not any(text.strip() for text in texts):
            unread.append({"input": input_id, "file": name, "why": why})
            continue
        folder = stage / PAGES / str(len(pdfs))
        folder.mkdir(parents=True)
        for number, text in enumerate(texts, 1):
            (folder / f"page{number:04d}.txt").write_text(text, "utf-8")
        pdfs.append((input_id, name, texts))
    return unread, pdfs


def _secrets(stage: Path, target: Path) -> set[str]:
    """The values that were hidden, to look for them in the other files and in names. They are never stored or returned."""
    values, sure = set(), set()
    for path in target.rglob("*"):
        if not path.is_file() or HIDDEN.encode() not in path.read_bytes():
            continue
        clean_lines = path.read_bytes().decode("latin-1").split("\n")
        original = (stage / path.relative_to(target)).read_bytes().decode("latin-1").split("\n")
        for before, after in zip(original, clean_lines):
            if HIDDEN not in after:
                continue
            around = after.split(HIDDEN)
            if match := re.fullmatch("(.*?)".join(map(re.escape, around)), before, re.DOTALL):
                values |= {part for value in match.groups() for part in _parts(value)}
                sure |= {_whole(*place) for place in zip(around, match.groups(), around[1:])}
    values, sure = _long_enough(values), _long_enough(sure)
    for path in target.rglob("*"):  # the filter hides a secret everywhere, so what still stands somewhere is code or a word
        text = path.read_bytes().decode("latin-1") if values and path.is_file() else ""
        values = {value for value in values if value not in text}
    return values | sure


def _whole(before: str, value: str, behind: str) -> str:
    """The password where its place says which word it is, whatever signs it has. The filter does not look for these elsewhere."""
    if before.endswith("://") and behind.startswith("@"):  # user:password@address
        return value.partition(":")[2]
    word = re.match(r"[^\s\"'$(][^\s(]*(?!\S)", value)  # not the start of a call in code
    if word and re.search(r"(?<![=!<>])=[ \t]*$", before):  # PASSWORD=x and more words of a shell line
        return word[0].rstrip(";,)}]")
    return ""


def _long_enough(values: set[str]) -> set[str]:
    """A short or plain word, such as the name of the robot, would take honest files with it."""
    return {value for value in values if len(value) >= 8 and re.search(r"\d", value) and re.search(r"[A-Za-z]", value)}


def _parts(value: str) -> set[str]:
    """What was hidden can be a whole sentence with the secret in it. A word with one of / _ . is a file or a topic."""
    words = {word.rstrip(".!?*") for word in PART.findall(value)}
    return {value.strip().strip("\"'"), *(word for word in words if not re.search(r"[/_.]", word))}


def _hide_again(target: Path, secrets: tuple[str, ...]) -> list[dict]:
    """Hides the values also where another file writes them in another form. No line moves."""
    hidden = []
    for path in sorted(target.rglob("*")) if secrets else []:
        text = path.read_bytes().decode("latin-1") if path.is_file() else ""
        pieces, last, line = [], 0, 1
        for start, end in forms.places(text, secrets):
            line += text.count("\n", last, start)
            pieces += [text[last:start], HIDDEN]
            last = end
            entry = {"file": path.relative_to(target).as_posix(), "line": line, "why": "the same value in another form"}
            hidden += [entry] if entry not in hidden[-1:] else []
        if pieces:
            path.write_bytes("".join([*pieces, text[last:]]).encode("latin-1"))
    return hidden


def _typed(secrets: tuple[str, ...], value: object, free: bool = False) -> object:
    """The same message, with every hidden value taken out of the words in TYPED."""
    if isinstance(value, dict):
        return {key: _typed(secrets, one, free or key in TYPED) for key, one in value.items()}
    if isinstance(value, list | tuple):
        return type(value)(_typed(secrets, one, free) for one in value)
    if not free or not isinstance(value, str):
        return value
    text = value.encode().decode("latin-1")  # as the files are read, so that a secret is found in the same way
    pieces, last = [], 0
    for start, end in forms.places(text, secrets):
        pieces += [text[last:start], HIDDEN]
        last = end
    return "".join([*pieces, text[last:]]).encode("latin-1").decode()


def _holds(name: str, secrets: tuple[str, ...]) -> bool:
    shown = forms.plain(name)
    return any(secret in shown for secret in secrets)


def _drop_named(target: Path, secrets: tuple[str, ...]) -> list[str]:
    """Removes every file and folder whose name holds a hidden value. Returns the input folder of each removed file."""
    dropped = []
    for path in sorted(target.rglob("*"), reverse=True):  # a folder comes after what is in it
        inside = path.relative_to(target).as_posix()
        if not _holds(inside, secrets):
            continue
        if path.is_dir():
            path.rmdir()
        else:
            path.unlink()
            dropped.append(inside.partition("/")[0])
    return dropped
