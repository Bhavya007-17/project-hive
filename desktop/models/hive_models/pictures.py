"""Drawn pictures for the tests, and picture files as data URLs. A drawn picture is made up: it shows no real robot."""

import base64
import random
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

Color = int | tuple[int, int, int]
Point = tuple[float, float]
KINDS = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg"}


class Drawing:
    """A picture in pixels, x to the right and y down. One gray value per pixel, or red, green and blue."""

    def __init__(self, width: int, height: int, back: Color) -> None:
        self.width, self.height = width, height
        self._depth = 1 if isinstance(back, int) else 3
        self._rows = [bytearray(self._ink(back) * width) for _ in range(height)]

    def _ink(self, color: Color) -> bytes:
        ink = bytes([color]) if isinstance(color, int) else bytes(color)
        if len(ink) != self._depth:
            raise ValueError("A gray picture takes one gray value, a color picture takes three values.")
        return ink

    def box(self, x0: float, y0: float, x1: float, y1: float, color: Color) -> "Drawing":
        return self.shape([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color)

    def shape(self, corners: list[Point], color: Color) -> "Drawing":
        """Fills a shape without dents, given by its corners in order. What is outside the picture is cut off."""
        ink, depth = self._ink(color), self._depth
        sides = list(zip(corners, corners[1:] + corners[:1], strict=True))
        for y in range(max(0, int(min(c[1] for c in corners))), min(self.height, int(max(c[1] for c in corners)) + 1)):
            middle = y + 0.5
            cuts = [a[0] + (middle - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                    for a, b in sides if (a[1] <= middle) != (b[1] <= middle)]
            if cuts:
                start, end = (min(max(round(cut), 0), self.width) for cut in (min(cuts), max(cuts)))
                self._rows[y][start * depth:end * depth] = ink * (end - start)
        return self

    def noise(self, seed: int, most: int = 6) -> "Drawing":
        """A little grain, the same for the same seed, so that no two pictures are equal and no area is perfectly even."""
        rng = random.Random(seed)
        for row in self._rows:
            grain = rng.randbytes(len(row))
            row[:] = bytes(min(255, max(0, value + grain[at] % (2 * most + 1) - most)) for at, value in enumerate(row))
        return self

    def png(self) -> bytes:
        def part(name: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

        head = struct.pack(">IIBBBBB", self.width, self.height, 8, 0 if self._depth == 1 else 2, 0, 0, 0)
        rows = b"".join(b"\0" + bytes(row) for row in self._rows)
        return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", zlib.compress(rows, 6)) + part(b"IEND", b"")

    def url(self) -> str:
        return data_url(self.png())


def data_url(picture: bytes) -> str:
    """ValueError for anything but a PNG or a JPEG, judged by the bytes and not by a file name."""
    for start, kind in KINDS.items():
        if picture.startswith(start):
            return f"data:image/{kind};base64," + base64.b64encode(picture).decode()
    raise ValueError("This is neither a PNG nor a JPEG picture.")


def file_url(path: Path) -> str:
    try:
        return data_url(path.read_bytes())
    except ValueError as wrong:
        raise ValueError(f"{path.name}: {wrong}") from wrong


def part(url: str) -> dict:
    """The picture as one part of a chat message."""
    return {"type": "image_url", "image_url": {"url": url}}


@dataclass(frozen=True)
class Picture:
    """A picture for a model, with the words that stand in front of it: which camera, gray or color, how old."""

    url: str
    words: str
    observation_id: str = ""  # of the stored observation, for the record of the call


def last_message(text: str, pictures: tuple[Picture, ...]) -> dict:
    """The newest facts and pictures. They always go last, so that the service can reuse the fixed part before them."""
    parts = [{"type": "text", "text": text}]
    for number, picture in enumerate(pictures, 1):
        parts += [{"type": "text", "text": f"PICTURE {number}: {picture.words}"}, part(picture.url)]
    return {"role": "user", "content": parts}
