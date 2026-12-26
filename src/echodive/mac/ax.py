"""A thin wrapper over the macOS Accessibility API. Nothing here raises for a missing
attribute: apps lie, change and disappear, so callers get None and carry on."""

import unicodedata

import ApplicationServices as AS

from ..core.screen import CLOSE_WINDOW

ATTRS = [
    "AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXValue", "AXPlaceholderValue", "AXHelp",
    "AXPosition", "AXSize", "AXChildren", "AXVisibleChildren", "AXEnabled", "AXSelected", "AXURL",
    "AXRoleDescription", "AXFocused",
]  # fmt: skip
CANNOT_COMPLETE = -25204
LONGEST = 20000  # characters of a text


def trusted(prompt=False):
    return bool(AS.AXIsProcessTrustedWithOptions({"AXTrustedCheckOptionPrompt": prompt}))


def app(pid):
    AS.AXUIElementSetMessagingTimeout(AS.AXUIElementCreateSystemWide(), 1.0)
    return AS.AXUIElementCreateApplication(pid)


def get(el, name):
    err, value = AS.AXUIElementCopyAttributeValue(el, name, None)
    return value if err == 0 else None


def put(el, name, value):
    return AS.AXUIElementSetAttributeValue(el, name, value) == 0


def can_put(el, name):
    err, yes = AS.AXUIElementIsAttributeSettable(el, name, None)
    return err == 0 and bool(yes)


def ask(el, name, about):
    """An attribute that depends on something, such as the text between two marks."""
    err, value = AS.AXUIElementCopyParameterizedAttributeValue(el, name, about, None)
    return value if err == 0 else None


def size(text):
    """How macOS counts letters: a smiley is two."""
    return len(text.encode("utf-16-le")) // 2


def select(el, text, everything=True):
    """Mark all the `text` that a field holds, so that what is typed next takes its place. Or go behind it."""
    return mark(el, 0, size(text)) if everything else mark(el, size(text), 0)


def mark(el, start, length):
    return put(el, "AXSelectedTextRange", AS.AXValueCreate(AS.kAXValueTypeCFRange, (start, length)))


def knows_its_marks(el):
    return isinstance(get(el, "AXSelectedTextRange"), AS.AXValueRef)


def cursor(el):
    """(start, length) of what is marked, with length 0 for a cursor. None when the app does not say."""
    if not knows_its_marks(el):
        return None
    ok, where = AS.AXValueGetValue(get(el, "AXSelectedTextRange"), AS.kAXValueTypeCFRange, None)
    return tuple(where) if ok else None


def mark_between(el, start, length):
    """The same in a page, which has marks of its own. Some browsers count them from the beginning of the field, and
    others from the beginning of the page."""
    whole = ask(el, "AXTextMarkerRangeForUIElement", el)
    try:
        first = ask(el, "AXIndexForTextMarker", AS.AXTextMarkerRangeCopyStartMarker(whole)) if whole is not None else 0
    except (AttributeError, TypeError, ValueError):
        first = 0
    marks = [ask(el, "AXTextMarkerForIndex", (first or 0) + n) for n in (start, start + length)]
    if None in marks:
        return False
    both = ask(el, "AXTextMarkerRangeForUnorderedTextMarkers", marks)
    return both is not None and put(el, "AXSelectedTextMarkerRange", both)


def marked(el):
    """The words that are marked now, or None when the app does not say."""
    if isinstance(text := get(el, "AXSelectedText"), str):
        return text
    marks = get(el, "AXSelectedTextMarkerRange")
    text = ask(el, "AXStringForTextMarkerRange", marks) if marks is not None else None
    return text if isinstance(text, str) else None


def all_text(el):
    """All that is written in a field or a page, also what is scrolled away."""
    if isinstance(text := get(el, "AXValue"), str) and text:
        return text[:LONGEST]
    marks = ask(el, "AXTextMarkerRangeForUIElement", el)
    text = ask(el, "AXStringForTextMarkerRange", marks) if marks is not None else None
    return text[:LONGEST] if isinstance(text, str) else ""


def read(el, names=ATTRS):
    """Many attributes in one call, which is far faster than one by one."""
    err, values = AS.AXUIElementCopyMultipleAttributeValues(el, names, 0, None)
    if err != 0 or values is None:
        return {}
    return {n: v for n, v in zip(names, values, strict=False) if v is not None and not _is_error(v)}


def _is_error(v):
    return isinstance(v, AS.AXValueRef) and AS.AXValueGetType(v) == AS.kAXValueAXErrorType


def actions(el):
    err, names = AS.AXUIElementCopyActionNames(el, None)
    return list(names or []) if err == 0 else []


def press(el, action="AXPress"):
    """Press through the app itself, without moving the pointer.
    Returns True, False when the app cannot do that, or "unsure" when it did not answer."""
    if action not in actions(el):
        return False
    err = AS.AXUIElementPerformAction(el, action)
    # A button that opens a dialog can answer late. It may have worked, so never press twice.
    return "unsure" if err == CANNOT_COMPLETE else err == 0


def at(x, y):
    """(element, process id) under a point of the screen, or (None, None)."""
    err, el = AS.AXUIElementCopyElementAtPosition(AS.AXUIElementCreateSystemWide(), x, y, None)
    if err != 0 or el is None:
        return None, None
    err, pid = AS.AXUIElementGetPid(el, None)
    return el, (pid if err == 0 else None)


def rect(a):
    """(x, y, width, height) from the attributes returned by read()."""
    try:
        _, p = AS.AXValueGetValue(a["AXPosition"], AS.kAXValueCGPointType, None)
        _, s = AS.AXValueGetValue(a["AXSize"], AS.kAXValueCGSizeType, None)
        return (p.x, p.y, s.width, s.height)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def clean(v, limit):
    """One line, without the marks that nobody sees: WhatsApp starts its names with one."""
    if not isinstance(v, str):
        return ""
    return " ".join("".join(c for c in v if c == "\u200d" or unicodedata.category(c) != "Cf").split())[:limit]


# The round buttons of every window have no name of their own, only a help text about something else they can do.
OF_THE_WINDOW = {
    "AXCloseButton": CLOSE_WINDOW, "AXMinimizeButton": "minimize window",
    "AXFullScreenButton": "full screen", "AXZoomButton": "zoom window",
}  # fmt: skip


def label(a):
    if part := OF_THE_WINDOW.get(a.get("AXSubrole")):
        return part
    for name in ("AXTitle", "AXDescription", "AXPlaceholderValue", "AXHelp"):
        if text := clean(a.get(name), 80):
            return text
    if a.get("AXRole") == "AXButton" and a.get("AXSubrole"):
        return clean(a.get("AXRoleDescription"), 80)
    return ""
