"""Eyes: a picture of the window in front, for a model that can look at pictures.

It shows one app: its window in front, with the menu or the list that it opened. The rest of your screen is not on it.
Password fields are painted black, and a password app is never photographed. The picture stays in memory: it goes with
one question and is then forgotten.
"""

import subprocess
import tempfile
from pathlib import Path

import Quartz as Q

from ..core.picture import Picture

LONGEST, QUALITY = 1440, 0.7  # pixels of the long side, where small letters can still be read, and of a JPEG
DOTS = 48, 30  # of the small picture that shows whether something changed
FINE, MOST_DOTS = 4, 96  # points of the screen for one dot of the picture of a single thing, and dots of its long side
OF_THE_SYSTEM = range(20, 27)  # the levels of the Dock, of the menu bar and of its icons


def allowed(ask=False):
    """macOS calls it Screen Recording. It asks you only once, and after that only System Settings can change it."""
    if Q.CGPreflightScreenCaptureAccess():
        return True
    return bool(ask and Q.CGRequestScreenCaptureAccess())


def windows(pid, bounds):
    """The numbers of the windows to show, from front to back, and the box around them."""
    options = Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements
    numbers, boxes, end = [], [], 0
    for w in Q.CGWindowListCopyWindowInfo(options, 0) or []:
        b, level = w["kCGWindowBounds"], w["kCGWindowLayer"]
        box = (b["X"], b["Y"], b["Width"], b["Height"])
        if int(w["kCGWindowOwnerPID"]) != pid or level in OF_THE_SYSTEM or min(box[2:]) < 5:
            continue
        numbers.append(int(w["kCGWindowNumber"]))
        boxes.append(box)
        end = end or level == 0 and len(boxes)
        if level == 0 and bounds and all(abs(a - b) < 3 for a, b in zip(box, bounds, strict=True)):
            end = len(boxes)
            break  # this is the window itself. What is behind it does not count
    if not end:
        return [], None
    numbers, boxes = numbers[:end], boxes[:end]
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    return numbers, (left, top, right - left, bottom - top)


def shot(numbers, box):
    """The picture as macOS takes it, twice as fine as the screen counts. None when macOS does not give one."""
    image = _part(numbers, box)
    return _by_command(numbers[0]) if image is None and len(numbers) == 1 else image


def _part(numbers, box):
    if take := getattr(Q, "CGWindowListCreateImageFromArray", None):
        image = take(Q.CGRectMake(*box), numbers, Q.kCGWindowImageBoundsIgnoreFraming)
        if image is not None and Q.CGImageGetWidth(image) > 1:
            return image
    return None


def _by_command(number):
    """The same through a command of macOS, for a version that no longer has the function above."""
    from Foundation import NSURL

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "window.png"
        subprocess.run(["screencapture", "-x", "-o", f"-l{number}", str(path)], timeout=10)
        source = Q.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(str(path)), None) if path.exists() else None
        return Q.CGImageSourceCreateImageAtIndex(source, 0, None) if source is not None else None


def picture(screen):
    """The window as a small JPEG, or None."""
    numbers, box = windows(screen.pid, screen.bounds)
    full = shot(numbers, box) if numbers else None
    if full is None:
        return None
    scale = min(1.0, LONGEST / max(box[2:]))
    size = max(1, round(box[2] * scale)), max(1, round(box[3] * scale))
    black = [e.rect for e in screen.elements if e.secure]
    return Picture(_jpeg(full, size, box, black), size, box, full=full, small=_dots(full))


def close_up(screen, rect):
    """One thing in the window, in a few grey dots. Empty when macOS does not give it at once."""
    numbers, _ = windows(screen.pid, screen.bounds)
    image = _part(numbers, rect) if numbers else None
    fine = max(FINE, max(rect[2:]) / MOST_DOTS)
    return _dots(image, [max(1, round(long / fine)) for long in rect[2:]]) if image is not None else b""


def _dots(image, size=DOTS):
    wide, high = size
    page = Q.CGBitmapContextCreate(None, wide, high, 8, wide, Q.CGColorSpaceCreateDeviceGray(), Q.kCGImageAlphaNone)
    Q.CGContextSetInterpolationQuality(page, Q.kCGInterpolationMedium)
    Q.CGContextDrawImage(page, Q.CGRectMake(0, 0, wide, high), image)
    return bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(Q.CGBitmapContextCreateImage(page))))


def _jpeg(image, size, box, black):
    from Foundation import NSMutableData

    wide, high = size
    page = Q.CGBitmapContextCreate(None, wide, high, 8, 0, Q.CGColorSpaceCreateDeviceRGB(), Q.kCGImageAlphaNoneSkipLast)
    Q.CGContextSetInterpolationQuality(page, Q.kCGInterpolationHigh)
    Q.CGContextDrawImage(page, Q.CGRectMake(0, 0, wide, high), image)
    Q.CGContextSetRGBFillColor(page, 0, 0, 0, 1)
    scale = wide / box[2]
    for x, y, w, h in black:  # macOS draws from the bottom up
        left, bottom = (x - box[0]) * scale, high - (y - box[1] + h) * scale
        Q.CGContextFillRect(page, Q.CGRectMake(left, bottom, w * scale, h * scale))
    data = NSMutableData.data()
    out = Q.CGImageDestinationCreateWithData(data, "public.jpeg", 1, None)
    Q.CGImageDestinationAddImage(
        out, Q.CGBitmapContextCreateImage(page), {Q.kCGImageDestinationLossyCompressionQuality: QUALITY}
    )
    Q.CGImageDestinationFinalize(out)
    return bytes(data)
