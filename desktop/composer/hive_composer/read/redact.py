"""Takes the secrets out before anything is stored or read by a model. The filter is the one of hive_models.

All inputs of a robot, the pages of its PDFs too, are cleaned in one pass: a password that one file names is hidden in
every other one. The originals that intake fetched are removed here, so that only the clean copy stays on the disk.
"""

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from hive_models.clean_copy import NotClean as NotClean
from hive_models.clean_copy import make

from .intake import Intake, freeze, is_pdf

PAGES = "_pages"  # the folder of the PDF texts beside the folders of the inputs


@dataclass(frozen=True)
class Cleaned:
    folders: dict[str, Path]  # input id: the clean copy its files are read from
    hidden: tuple[dict, ...]  # input, file, line and why; never the value
    left_out: tuple[dict, ...]
    documents: dict[str, dict]  # input id: {file of a PDF: text of each page}, only PDFs without a secret


def clean(taken: Intake, place: Path, program: Path) -> Cleaned:
    """A read-only clean copy of every folder that intake fetched. NotClean when that is not safe.

    The originals go away also when the cleaning fails.
    """
    originals = {one.folder for one in taken.taken}
    stage, target = place / "stage", place / "clean"
    try:
        for folder in originals:
            shutil.copytree(folder, stage / folder.name, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        unread, pdfs = _stage_pdfs(taken, stage)
        copy = make(stage, target, program)
    finally:
        remove_original(stage, place)
        for folder in originals:
            remove_original(folder, place)

    owner = {one.folder.name: one.id for one in reversed(taken.taken)}
    hidden, left_out, secret = [], list(unread), {}
    for entry in copy.hidden:
        top, _, name = entry["file"].partition("/")
        if top == PAGES:
            number, _, page = name.partition("/")
            secret.setdefault(int(number), []).append(int(Path(page).stem[4:]))
        else:
            hidden.append(entry | {"input": owner[top], "file": name})
    for entry in copy.left_out:
        top, _, name = entry["file"].partition("/")
        left_out.append(entry | {"input": owner[top], "file": name})
    documents = {}
    for number, (input_id, name, texts) in enumerate(pdfs):
        if number in secret:
            pages = ", ".join(map(str, sorted(set(secret[number]))))
            left_out.append({"input": input_id, "file": name,
                             "why": f"It has a secret on page {pages}. A person uploads a clean one."})
        else:
            documents.setdefault(input_id, {})[name] = texts
    remove_original(target / PAGES, target)
    freeze(target)
    folders = {one.id: target / one.folder.name for one in taken.taken}
    return Cleaned(folders, tuple(hidden), tuple(left_out), documents)


def remove_original(folder: Path, place: Path) -> None:
    """Deletes a folder that stands right under `place`, and nothing else."""
    if folder.parent.resolve() != place.resolve() or not folder.exists():
        return

    def writable(function, path, _):
        os.chmod(path, stat.S_IWRITE)  # git writes its files read-only, which Windows does not delete
        function(path)

    shutil.rmtree(folder, onexc=writable)


def _stage_pdfs(taken: Intake, stage: Path) -> tuple[list[dict], list[tuple]]:
    """Takes every PDF out of the staged files and puts its page texts there. Returns (unread, [(input, file, texts)])."""
    unread, pdfs = [], []
    for one in taken.taken:
        for name in one.files:
            staged = stage / one.folder.name / name
            if not staged.is_file() or staged.is_symlink() or not is_pdf(name, staged.read_bytes()[:1024]):
                continue
            try:
                with pdfplumber.open(staged) as pdf:
                    texts = [page.extract_text() or "" for page in pdf.pages]
            except Exception as wrong:  # a broken file of a stranger fails in many ways, and none may stop the run
                texts, why = [], f"The PDF cannot be read: {type(wrong).__name__}."
            else:
                why = "The PDF has no text, such as a scan."
            staged.unlink()
            if not any(text.strip() for text in texts):
                unread.append({"input": one.id, "file": name, "why": why})
                continue
            folder = stage / PAGES / str(len(pdfs))
            folder.mkdir(parents=True)
            for number, text in enumerate(texts, 1):
                (folder / f"page{number:04d}.txt").write_text(text, "utf-8")
            pdfs.append((one.id, name, texts))
    return unread, pdfs
