"""Reads the words of a picture, on this Mac.

For a window without readable buttons, so that a model that cannot look at pictures knows what is there. And for the
place of a press: what stands there is read by code, and not only told by a model.
"""

import Quartz as Q

from ..core.screen import Element
from . import eyes

NEAR = (90, 16)  # how far around a place, to the sides and up and down, words can belong to it


def words(window_id, bounds, first=1, limit=80):
    """Everything that can be read in a window, each with its place."""
    image = eyes.shot([window_id], bounds)
    x, y, w, h = bounds
    out = []
    for text, (left, top, wide, high) in _read(image)[:limit] if image is not None else []:
        box = (x + left * w, y + top * h, wide * w, high * h)
        out.append(Element(first + len(out), "words", text[:80], rect=box))
    return out


def words_at(picture, at):
    """What stands at one point of the screen, or an empty string."""
    if picture is None or picture.full is None:
        return ""
    left, top, width, height = picture.box
    fine = Q.CGImageGetWidth(picture.full) / width
    x, y = max(left, at[0] - 2 * NEAR[0]), max(top, at[1] - 2 * NEAR[1])
    w, h = min(4 * NEAR[0], left + width - x), min(4 * NEAR[1], top + height - y)
    part = Q.CGImageCreateWithImageInRect(
        picture.full, Q.CGRectMake((x - left) * fine, (y - top) * fine, w * fine, h * fine)
    )
    best = None
    for text, (tx, ty, tw, th) in _read(part) if part is not None else []:
        box = (x + tx * w, y + ty * h, tw * w, th * h)
        aside = max(box[0] - at[0], at[0] - box[0] - box[2], 0)
        above = max(box[1] - at[1], at[1] - box[1] - box[3], 0)
        if aside <= NEAR[0] and above <= NEAR[1] and (best is None or aside + 3 * above < best[0]):
            best = aside + 3 * above, text
    return best[1][:80] if best else ""


def _read(image):
    """The lines of text, each with its box from 0 to 1, counted from the top left."""
    import Vision

    request = Vision.VNRecognizeTextRequest.alloc().init()
    if hasattr(request, "setAutomaticallyDetectsLanguage_"):
        request.setAutomaticallyDetectsLanguage_(True)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, None)  # macOS 27 refuses a {}
    ok, _ = handler.performRequests_error_([request], None)
    out = []
    for item in list(request.results() or []) if ok else []:
        best, b = item.topCandidates_(1), item.boundingBox()
        if best:
            box = (b.origin.x, 1 - b.origin.y - b.size.height, b.size.width, b.size.height)
            out.append((str(best[0].string()), box))
    return out
