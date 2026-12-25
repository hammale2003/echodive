"""Points of a picture and points of the screen."""

import struct
import zlib

from echodive.core.picture import Picture, a_dot


def test_a_point_of_the_picture_is_a_point_of_the_screen():
    shot = Picture(b"", (1440, 900), (100, 50, 1440, 900))
    assert shot.point((0, 0)) == (100, 50) and shot.point((720, 450)) == (820, 500)
    assert shot.spot(820, 500) == (720, 450)


def test_a_large_window_is_a_smaller_picture():
    shot = Picture(b"", (1440, 720), (0, 0, 2880, 1440))
    assert shot.point((720, 360)) == (1440, 720) and shot.spot(1440, 720) == (720, 360)


def test_a_model_that_counts_to_a_thousand():
    shot = Picture(b"", (1440, 720), (0, 0, 1440, 720), grid=1000)
    assert shot.counts == (1000, 1000)
    assert shot.point((500, 500)) == (720, 360) and shot.spot(720, 360) == (500, 500)


def test_a_place_that_another_model_counted():
    shot = Picture(b"", (1440, 720), (0, 0, 2880, 1440))
    assert shot.at(500, 250, 1000) == (720, 180) and shot.point(shot.at(500, 250, 1000)) == (1440, 360)
    shot.grid = 1000  # the big model counts in the same way
    assert shot.at(500, 250, 1000) == (500, 250)


def test_the_dot_is_where_it_says():
    dot, (x, y) = a_dot()
    wide, high = struct.unpack(">II", dot.data[16:24])
    assert dot.data.startswith(b"\x89PNG") and dot.size == (wide, high) and dot.url.startswith("data:image/")
    rows, at = [], 8
    while at < len(dot.data):
        size, kind = struct.unpack(">I4s", dot.data[at : at + 8])
        rows += [dot.data[at + 8 : at + 8 + size]] if kind == b"IDAT" else []
        at += size + 12
    raw = zlib.decompress(b"".join(rows))
    line = 1 + 3 * wide

    def colour(px, py):
        return tuple(raw[py * line + 1 + 3 * px : py * line + 4 + 3 * px])

    red = colour(x * wide // 1000, y * high // 1000)
    assert red[0] > 180 > 90 > red[1] and colour(2, 2) == (255, 255, 255)


def test_a_window_that_changed():
    grey = bytes([200] * 100)
    dots = [grey, grey, bytes([200] * 99 + [90]), bytes([200] * 90 + [90] * 10)]
    before, same, blinks, other = (Picture(b"%d" % n, (10, 10), (0, 0, 10, 10), small=d) for n, d in enumerate(dots))
    assert not before.differs(same) and not before.differs(blinks) and before.differs(other)
    assert Picture(b"a", (1, 1), (0, 0, 1, 1)).differs(Picture(b"b", (1, 1), (0, 0, 1, 1)))


def test_a_point_beside_the_picture_is_nothing():
    shot = Picture(b"", (1440, 900), (100, 50, 1440, 900))
    assert shot.point((1500, 10)) is None and shot.point((10, -1)) is None and shot.point((1440, 900)) == (1540, 950)
