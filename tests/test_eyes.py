"""The picture of a window, with the real libraries of macOS. The window is drawn here: your screen is never read."""

import pytest

from echodive.core.picture import Picture, looks_new
from echodive.core.screen import Element, Screen


@pytest.fixture
def eyes():
    pytest.importorskip("Vision")
    from test_mac import forget

    forget()  # the pretend macOS of other tests
    from echodive.mac import eyes, ocr

    return eyes, ocr


def drawn(words, wide=800, high=400, letters=24):
    """A white window with these words, each at its place counted from the top left."""
    import Quartz as Q
    from AppKit import NSFont, NSGraphicsContext, NSString

    page = Q.CGBitmapContextCreate(None, wide, high, 8, 0, Q.CGColorSpaceCreateDeviceRGB(), Q.kCGImageAlphaNoneSkipLast)
    Q.CGContextSetRGBFillColor(page, 1, 1, 1, 1)
    Q.CGContextFillRect(page, Q.CGRectMake(0, 0, wide, high))
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.setCurrentContext_(NSGraphicsContext.graphicsContextWithCGContext_flipped_(page, False))
    for text, (x, y) in words.items():
        font = {"NSFont": NSFont.systemFontOfSize_(letters)}
        NSString.stringWithString_(text).drawAtPoint_withAttributes_((x, high - y - 1.2 * letters), font)
    NSGraphicsContext.restoreGraphicsState()
    return Q.CGBitmapContextCreateImage(page)


def read_back(ocr, jpeg):
    import Quartz as Q
    from Foundation import NSData

    source = Q.CGImageSourceCreateWithData(NSData.dataWithBytes_length_(jpeg, len(jpeg)), None)
    image = Q.CGImageSourceCreateImageAtIndex(source, 0, None)
    return (Q.CGImageGetWidth(image), Q.CGImageGetHeight(image)), " ".join(text for text, _ in ocr._read(image))


def test_a_password_is_black_on_the_picture(eyes, monkeypatch):
    eyes, ocr = eyes
    window = drawn({"Send the letter": (80, 80), "my secret word": (80, 480)}, 1600, 800, 48)
    monkeypatch.setattr(eyes, "windows", lambda pid, bounds: ([1], (100, 50, 800, 400)))  # twice as fine
    monkeypatch.setattr(eyes, "shot", lambda numbers, box: window)
    secret = Element(1, "textfield", "Password", secure=True, rect=(120, 280, 600, 60))
    size, words = read_back(ocr, eyes.picture(Screen("Shop", 1, elements=[])).data)
    assert size == (800, 400) and "letter" in words and "secret" in words
    size, words = read_back(ocr, eyes.picture(Screen("Shop", 1, elements=[secret])).data)
    assert "letter" in words and "secret" not in words


def test_a_large_window_becomes_a_smaller_picture(eyes, monkeypatch):
    eyes, ocr = eyes
    monkeypatch.setattr(eyes, "windows", lambda pid, bounds: ([1], (0, 0, 2880, 1440)))
    monkeypatch.setattr(eyes, "shot", lambda numbers, box: drawn({}, 2880, 1440))
    shot = eyes.picture(Screen("Shop", 1))
    assert shot.size == (1440, 720) and shot.point((720, 360)) == (1440, 720)
    assert len(shot.small) == eyes.DOTS[0] * eyes.DOTS[1]
    monkeypatch.setattr(eyes, "shot", lambda numbers, box: None)  # macOS gives none
    assert eyes.picture(Screen("Shop", 1)) is None


def test_a_close_look_at_one_thing(eyes, monkeypatch):
    """The button of a voice message, as wide as the message itself."""
    eyes, _ = eyes
    screen, seen = Screen("Chat", 1, bounds=(0, 0, 900, 700)), []

    def look(icon, rect=(500, 300, 300, 60), numbers=(1,)):
        window = drawn({icon: (20, 40), "0:07": (500, 60)}, 600, 120, 40) if icon else None
        monkeypatch.setattr(eyes, "windows", lambda pid, bounds: (list(numbers), (0, 0, 900, 700)))
        monkeypatch.setattr(eyes, "_part", lambda numbers, box: seen.append(box) or window)
        monkeypatch.setattr(eyes, "_by_command", None)  # this one takes too long
        return eyes.close_up(screen, rect)

    play, pause = look("▶"), look("❚❚")
    assert len(play) == 75 * 15 and seen[-1] == (500, 300, 300, 60)
    assert looks_new(play, pause) and not looks_new(play, look("▶"))
    assert len(look("▶", (0, 0, 1920, 40))) == 96 * 2  # a wide one is not looked at more closely than that
    assert look("") == b"" == look("▶", numbers=())


def test_the_words_at_one_place(eyes):
    eyes, ocr = eyes
    window = drawn({"Pay now": (40, 40), "Cancel": (560, 300)})
    shot = Picture(b"", (400, 200), (100, 50, 400, 200), full=window)
    assert ocr.words_at(shot, (140, 78)) == "Pay now" and ocr.words_at(shot, (400, 210)) == "Cancel"
    assert ocr.words_at(shot, (250, 130)) == "" and ocr.words_at(None, (140, 78)) == ""


def test_the_words_of_a_window_without_names(eyes, monkeypatch):
    eyes, ocr = eyes
    monkeypatch.setattr(eyes, "shot", lambda numbers, box: drawn({"New game": (40, 40), "Settings": (40, 200)}))
    found = ocr.words(1, (100, 50, 400, 200), first=7)
    assert [(e.id, e.role, e.label) for e in found] == [(7, "words", "New game"), (8, "words", "Settings")]
    x, y, w, h = found[1].rect
    assert abs(x - 120) < 6 and 145 < y < 165 and 35 < w < 60


def test_only_the_window_in_front_and_what_it_opened(eyes, monkeypatch):
    eyes, _ = eyes

    def window(number, pid, box, level=0):
        bounds = dict(zip(("X", "Y", "Width", "Height"), box, strict=True))
        return {"kCGWindowNumber": number, "kCGWindowOwnerPID": pid, "kCGWindowLayer": level, "kCGWindowBounds": bounds}

    listed = [
        window(1, 7, (0, 0, 1500, 30), 24),  # its part of the menu bar
        window(2, 7, (300, 80, 200, 400), 101),  # the list that it opened
        window(3, 9, (0, 0, 900, 900)),  # another app
        window(4, 7, (100, 50, 800, 600)),
        window(5, 7, (0, 0, 1000, 900)),  # another window of the same app, behind it
    ]
    quartz = eyes.Q
    monkeypatch.setattr(quartz, "CGWindowListCopyWindowInfo", lambda options, number: listed)
    assert eyes.windows(7, (100, 50, 800, 600)) == ([2, 4], (100, 50, 800, 600))
    assert eyes.windows(8, None) == ([], None)


def test_a_few_dots_tell_whether_a_window_changed(eyes):
    def seen(words):
        full = drawn(words)
        return Picture(b"", (800, 400), (0, 0, 800, 400), full=full, small=eyes[0]._dots(full))

    first = seen({"Hello": (40, 40)})
    assert len(first.small) == eyes[0].DOTS[0] * eyes[0].DOTS[1]
    assert not first.differs(seen({"Hello": (40, 40)})) and not first.differs(seen({"Hello": (40, 40), "|": (300, 40)}))
    assert first.differs(seen({"Hello": (40, 40), "Something new": (400, 200)}))
