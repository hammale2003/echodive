"""Eyes: a picture of the window in front, for a model that can look at pictures.

It shows one app: its window in front, with the menu or the list that it opened. What covers it and is of another app
is painted grey, password fields are painted black, and a password app is never photographed. The picture stays in
memory: it goes with one question and is then forgotten.
"""

import io

from ..core.picture import Picture
from . import api

LONGEST, QUALITY = 1440, 70  # pixels of the long side, where small letters can still be read, and of a JPEG
DOTS = 48, 30  # of the small picture that shows whether something changed
FINE, MOST_DOTS = 4, 96  # pixels of the screen for one dot of the picture of a single thing, and dots of its long side
GREY = 128, 128, 128


def around(boxes):
    """The box around a window and its menus, without what hangs over the edge of the screen."""
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    x, y, w, h = api.all_screens()
    left, top, right, bottom = max(left, x), max(top, y), min(right, x + w), min(bottom, y + h)
    return (left, top, right - left, bottom - top) if right > left and bottom > top else None


def _shot(box):
    """This part of the screen. The bar of Echodive is not on it, because Windows leaves it out (see bar.py)."""
    from PIL import ImageGrab

    x, y, w, h = map(round, box)
    try:
        return ImageGrab.grab((x, y, x + w, y + h), all_screens=True).convert("RGB")
    except OSError:  # a question of Windows itself, or the locked screen
        return None


def _paint(image, box, parts, colour):
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    for x, y, w, h in parts:
        left, top = x - box[0], y - box[1]
        draw.rectangle((left, top, left + w - 1, top + h - 1), fill=colour)


def picture(screen):
    """The window as a small JPEG, or None."""
    there = api.windows()
    place = next((n for n, window in enumerate(there) if window.id == screen.window.id), None)
    if place is None:
        return None
    mine = [window.box for window in there[:place] if window.pid == screen.pid]
    others = [window.box for window in there[:place] if window.pid != screen.pid]
    box = around([there[place].box, *mine])
    full = _shot(box) if box else None
    if full is None:
        return None
    _paint(full, box, others, GREY)
    _paint(full, box, [e.rect for e in screen.elements if e.secure], (0, 0, 0))
    scale = min(1.0, LONGEST / max(box[2:]))
    size = max(1, round(box[2] * scale)), max(1, round(box[3] * scale))
    out = io.BytesIO()
    full.resize(size).save(out, "JPEG", quality=QUALITY)
    return Picture(out.getvalue(), size, box, full=full, small=_dots(full))


def close_up(rect):
    """One thing in the window, in a few grey dots."""
    image = _shot(rect)
    fine = max(FINE, max(rect[2:]) / MOST_DOTS)
    return _dots(image, [max(1, round(long / fine)) for long in rect[2:]]) if image is not None else b""


def _dots(image, size=DOTS):
    return image.convert("L").resize(tuple(size)).tobytes()
