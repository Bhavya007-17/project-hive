"""Qwen3-Embedding-0.6B on the desktop's CPU, pinned to one revision: texts into vectors for the search by meaning.

It needs the packages of the extra `meaning` and the model on the disk, and stops when one is not there. Nothing is
downloaded while the Composer runs. Fetch the model once with `python -m hive_composer.match.embedding`.
"""

from functools import lru_cache

MODEL = "Qwen/Qwen3-Embedding-0.6B"
REVISION = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"  # the model card of 2026-04-20
TASK = "Instruct: Given a job that a part of a robot does, find the code of a robot that does this job\nQuery: "


class NoModel(RuntimeError):
    """The search by meaning cannot run here. The text says what is missing."""


@lru_cache(maxsize=1)
def _model():
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as missing:
        raise NoModel("The search by meaning needs the extra `meaning`: uv sync --all-packages --extra meaning") from missing
    try:
        return SentenceTransformer(MODEL, revision=REVISION, device="cpu", local_files_only=True)
    except OSError as missing:
        raise NoModel(f"{MODEL} is not on this computer: python -m hive_composer.match.embedding") from missing


def embed(jobs: list[str], code: list[str]) -> tuple[list[list[float]], list[list[float]]]:
    """The vectors of the jobs that are searched for, and of the places of code."""
    model = _model()
    return tuple(model.encode(texts, batch_size=4, convert_to_numpy=True).tolist()
                 for texts in ([TASK + one for one in jobs], code))


if __name__ == "__main__":
    from huggingface_hub import snapshot_download

    print(snapshot_download(MODEL, revision=REVISION, token=False))
