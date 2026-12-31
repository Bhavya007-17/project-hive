"""Takes the secrets out before anything is stored or read by a model. The filter is the one of hive_models.

The originals that intake fetched are removed here, so that only the clean copy stays on the disk.
"""

import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.utils.exceptions import PdfminerException
from hive_models.clean_copy import NotClean, make

from .intake import Intake, freeze


@dataclass(frozen=True)
class Cleaned:
    folders: dict[str, Path]  # input id: the clean copy its files are read from
    hidden: tuple[dict, ...]  # input, file, line and why; never the value
    left_out: tuple[dict, ...]
    documents: dict[str, dict]  # input id: {file of a PDF: text of each page}, only PDFs without a secret


class SecretInPdf(NotClean):
    """A page holds a secret, so no model reads this PDF."""


def clean(taken: Intake, place: Path, program: Path) -> Cleaned:
    """A read-only clean copy of every folder that intake fetched. NotClean when that is not safe.

    The originals go away also when the cleaning fails.
    """
    folders, hidden, left_out, documents, copies = {}, [], [], {}, {}
    try:
        for one in taken.taken:
            for name, file in one.files.items():
                if file["kind"] == "document" and name.lower().endswith(".pdf"):
                    try:
                        documents.setdefault(one.id, {})[name] = pdf_pages(one.folder / name, program)
                    except SecretInPdf as wrong:
                        left_out.append({"input": one.id, "file": name, "why": str(wrong)})
                    except (PDFSyntaxError, PdfminerException) as wrong:
                        left_out.append({"input": one.id, "file": name, "why": f"The PDF cannot be read: {type(wrong).__name__}."})
            if one.folder not in copies:
                copy = make(one.folder, place / "clean" / one.folder.name, program)
                copies[one.folder] = copy
                _drop_pdfs(copy.folder)
                hidden += [{"input": one.id} | entry for entry in copy.hidden]
                left_out += [{"input": one.id} | entry for entry in copy.left_out]
            folders[one.id] = copies[one.folder].folder
        for copy in copies.values():
            freeze(copy.folder)
    finally:
        for folder in {one.folder for one in taken.taken}:
            remove_original(folder, place)
    return Cleaned(folders, tuple(hidden), tuple(left_out), documents)


def pdf_pages(path: Path, program: Path) -> list[str]:
    """The text of each page. NotClean when a filter finds a secret: then no model reads this PDF at all."""
    with pdfplumber.open(path) as pdf:
        texts = [page.extract_text() or "" for page in pdf.pages]
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / "pages"
        source.mkdir()
        for number, text in enumerate(texts, 1):
            (source / f"page{number:04d}.txt").write_text(text, "utf-8")
        found = make(source, Path(temp) / "clean", program)
        if found.hidden:
            numbers = ", ".join(sorted({str(int(Path(entry['file']).stem[4:])) for entry in found.hidden}))
            raise SecretInPdf(f"{path.name} has a secret on page {numbers}. A person uploads a clean one.")
    return texts


def remove_original(folder: Path, place: Path) -> None:
    """Deletes a folder that intake made under `place`, and nothing else."""
    if folder.parent.resolve() != place.resolve() or not folder.exists():
        return

    def writable(function, path, _):
        os.chmod(path, stat.S_IWRITE)  # git writes its files read-only, which Windows does not delete
        function(path)

    shutil.rmtree(folder, onexc=writable)


def _drop_pdfs(folder: Path) -> None:
    """A PDF without a zero byte passes for text, but no filter can see into it. It is read page by page instead."""
    for path in list(folder.rglob("*")):
        if path.suffix.lower() == ".pdf" and path.is_file():
            path.unlink()
