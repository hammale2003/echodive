"""A picture of the window in front, and which point of the screen each of its points is.

The map gives every place in the pixels of the picture, so a model finds [12] at the same @x,y in both, and what has
no number can be pressed by its place."""

import base64
import struct
import time
import zlib
from dataclasses import dataclass, field
from functools import cached_property

A_LITTLE, SOME_DOTS = 6, 3  # of 255 shades of grey, and of the dots of a small picture
CLEARLY = 24  # shades of grey, in the picture of a single thing


@dataclass
class Picture:
    data: bytes  # a JPEG
    size: tuple  # width and height in pixels
    box: tuple  # the part of the screen that it shows
    grid: int = 0  # some models count from 0 to 1000 in both directions, whatever the size
    full: object = field(default=None, repr=False)  # as macOS took it, to read the words at one place
    small: bytes = field(default=b"", repr=False)  # the same in a few grey dots, to see whether something changed
    taken: float = field(default_factory=time.monotonic, compare=False)

    @cached_property
    def url(self):
        """All of it in one line of text, as a server of models takes it."""
        return "data:image/jpeg;base64," + base64.b64encode(self.data).decode()

    @property
    def counts(self):
        """How far the places go to the right and down."""
        return (self.grid, self.grid) if self.grid else self.size

    def spot(self, x, y):
        """Where a point of the screen is in the picture."""
        (wide, high), (left, top, width, height) = self.counts, self.box
        return round((x - left) * wide / width), round((y - top) * high / height)

    def differs(self, other):
        """Does the window look different now? A cursor that blinks does not count."""
        if self.size != other.size or len(self.small) != len(other.small) or not self.small:
            return self.data != other.data
        return sum(abs(a - b) > A_LITTLE for a, b in zip(self.small, other.small, strict=True)) >= SOME_DOTS

    def again(self, newer):
        """This one, because the `newer` one looks the same: what a model said about it stays true."""
        self.taken, self.full, self.box = newer.taken, newer.full, newer.box
        return self

    def at(self, x, y, grid):
        """The place that a model means which counts from 0 to `grid`, counted as in this picture."""
        wide, high = self.counts
        return round(x * wide / grid), round(y * high / grid)

    def point(self, spot):
        """The point of the screen, or None when it is outside of the picture."""
        (wide, high), (left, top, width, height) = self.counts, self.box
        if not (0 <= spot[0] <= wide and 0 <= spot[1] <= high):
            return None
        return left + spot[0] * width / wide, top + spot[1] * height / high


def looks_new(before, now):
    """Does one thing look different after a press: "play" became "pause"? All of it turns a little darker when the
    mouse comes over it, and that does not count."""
    if not before or len(before) != len(now):
        return False
    steps = [new - old for old, new in zip(before, now, strict=True)]
    usual = sorted(steps)[len(steps) // 2]
    return sum(abs(step - usual) > CLEARLY for step in steps) >= SOME_DOTS


def a_dot(size=(640, 400), at=(480, 100), wide=24):
    """A white picture with one red dot, and where the dot is, counted to 1000 in both directions."""

    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    lines = []
    for y in range(size[1]):
        half = int(max(0, wide**2 - (y - at[1]) ** 2) ** 0.5)
        white, red = b"\xff\xff\xff", b"\xe0\x20\x20"
        lines.append(b"\0" + white * (at[0] - half) + red * (2 * half) + white * (size[0] - at[0] - half))
    head, page = struct.pack(">IIBBBBB", *size, 8, 2, 0, 0, 0), zlib.compress(b"".join(lines))
    data = b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", page) + part(b"IEND", b"")
    return Picture(data, size, (0, 0, *size)), tuple(1000 * a // b for a, b in zip(at, size, strict=True))
