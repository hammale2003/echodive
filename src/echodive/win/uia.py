"""What Windows can tell about its windows: every button, field and text in them, and what each of them can do.

Microsoft calls it UI Automation, and it is what a screen reader uses. Apps lie, change and disappear, so nothing here
raises when one does not answer: callers get None and carry on."""

import contextlib
import functools
import math
import sys
import threading
import time
from dataclasses import dataclass, field

from . import api

# What is asked about each thing, all at once: its name here, and what Windows calls it.
ASKED = {
    "name": "Name", "enabled": "IsEnabled", "secret": "IsPassword", "focused": "HasKeyboardFocus", "pid": "ProcessId",
    "id": "AutomationId", "toolkit": "FrameworkId", "help": "HelpText", "value": "ValueValue",
    "fixed": "ValueIsReadOnly", "toggled": "ToggleToggleState", "chosen": "SelectionItemIsSelected",
    "opened": "ExpandCollapseExpandCollapseState", "at": "RangeValueValue", "low": "RangeValueMinimum",
    "high": "RangeValueMaximum", "keys": "AcceleratorKey", "letter": "AccessKey", "aria": "AriaRole",
    "more": "AriaProperties", "window": "NativeWindowHandle", "hidden": "IsOffscreen",
}  # fmt: skip
CAN = ("Invoke", "Toggle", "SelectionItem", "ExpandCollapse", "Value", "Text", "RangeValue", "Scroll", "ScrollItem")
FOLDED, UNFOLDED, IN_PART, LEAF = range(4)  # what `opened` says. A leaf cannot be opened
PRESSES = {"Invoke": "Invoke", "Toggle": "Toggle", "Select": "SelectionItem", "Expand": "ExpandCollapse",
           "Collapse": "ExpandCollapse", "ScrollIntoView": "ScrollItem"}  # fmt: skip
PATIENCE = 2000  # milliseconds for an app that does not answer
ANSWERS = 1.0  # seconds for a press. A button may only answer when the question that it opened is closed again
TOO_LATE = -2146233083  # what Windows says when an app took longer than that
IN_PIECES = 1.5  # seconds to read a window part by part, when it cannot be read at once
AWAY = 15.0  # seconds that an app may not answer at all, as Firefox does in the first moments after its start
ENOUGH = 4  # answers after that, when each of them is different, because the page moves
OLD = ("Win32", "WinForm")  # each field is a window of its own there
LONGEST = 20000  # characters of a text that is read
MOST_PARTS = 2500  # that one thing may have. A long page has many more, and to look at all of them takes seconds
READ_ONLY = 40015  # the number that Windows has for "nobody can write in this text"
A_DEFAULT = 0x100  # and for the button that Enter presses
NOT_THIS_WAY = -1.0  # what Windows calls a direction in which nothing is scrolled
MOVES = 3.0  # seconds that a page may need until it says that it was scrolled. Edge says it a moment later


@dataclass(eq=False)
class Node:
    """One thing in a window, as Windows describes it. Two of them are never equal: ask same()."""

    kind: str = "Pane"
    name: str = ""
    box: tuple = (0, 0, 0, 0)
    enabled: bool = True
    secret: bool = False
    focused: bool = False
    pid: int = 0
    id: str = ""  # a name for programs, which stays the same in every language
    toolkit: str = ""  # what draws it: Win32, XAML, WPF, WinForm, Chrome, Gecko, DirectUI
    help: str = ""
    value: str = ""
    fixed: bool = True  # nobody can write in it. Also when it has no value at all
    toggled: int = 2
    chosen: bool = False
    opened: int = LEAF
    at: float = 0.0
    low: float = 0.0
    high: float = 0.0
    keys: str = ""
    letter: str = ""
    aria: str = ""
    more: str = ""
    window: int = 0
    hidden: bool = False  # scrolled away, or in another tab
    can: frozenset = frozenset()
    inside: list | None = field(default=None, repr=False)
    live: object = field(default=None, repr=False)

    @property
    def parts(self):
        """What it holds. This is only looked up when somebody asks, because a page can hold thousands."""
        if self.inside is None:
            self.inside = _parts(self.live) if self.live is not None else []
        return self.inside


class _Com:
    """One thread keeps the door to Windows open. All others may use what it found, except the one that draws."""

    def __init__(self):
        self.ready, self.broken = threading.Event(), None
        self.errors = (OSError, ValueError)
        threading.Thread(target=self._keep, daemon=True, name="windows").start()
        self.ready.wait()
        if self.broken:
            raise RuntimeError(f"Windows cannot say what is in its windows: {self.broken}")

    def _keep(self):
        try:
            sys.coinit_flags = 0  # so that every thread may use what another one found
            import comtypes
            import comtypes.client

            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as names

            self.names, self.errors = names, (comtypes.COMError, OSError, ValueError)
            self.asks = comtypes.CoCreateInstance(
                names.CUIAutomation8._reg_clsid_,
                interface=names.IUIAutomation2,
                clsctx=comtypes.CLSCTX_INPROC_SERVER,
            )
            self.asks.ConnectionTimeout = self.asks.TransactionTimeout = PATIENCE
            self.kinds = {
                getattr(names, name): name[4:-13]
                for name in dir(names)
                if name.startswith("UIA_") and name.endswith("ControlTypeId")
            }
            self.facts = [(mine, getattr(names, f"UIA_{theirs}PropertyId")) for mine, theirs in ASKED.items()]
            self.can = [(name, getattr(names, f"UIA_Is{name}PatternAvailablePropertyId")) for name in CAN]
            self.one = self._request(names.TreeScope_Element)
            self.all = self._request(names.TreeScope_Subtree)
            self.seen = self._request(names.TreeScope_Subtree, seen=True)
        except Exception as e:
            self.broken = e
        self.ready.set()
        threading.Event().wait()

    def _request(self, scope, seen=False):
        """What to bring along in one go. `seen`: only what is on the screen, and not what is scrolled away."""
        request, names = self.asks.CreateCacheRequest(), self.names
        for _, number in [*self.facts, *self.can]:
            request.AddProperty(number)
        request.AddProperty(names.UIA_ControlTypePropertyId)
        request.AddProperty(names.UIA_BoundingRectanglePropertyId)
        request.TreeScope = scope
        request.TreeFilter = self.asks.ControlViewCondition
        if seen:
            shown = self.asks.CreatePropertyCondition(names.UIA_IsOffscreenPropertyId, False)
            request.TreeFilter = self.asks.CreateAndCondition(self.asks.ControlViewCondition, shown)
        return request


@functools.lru_cache(maxsize=1)
def _kept():
    return _Com()


_door = threading.Lock()


def _com():
    with _door:  # two threads may be the first ones
        return _kept()


_patience = threading.local()


@contextlib.contextmanager
def for_at_most(seconds):
    """An app that is busy may need a second for each question. After this time it is asked nothing more in here. What
    it said about its window at the start is there anyway."""
    _patience.ends = time.monotonic() + seconds
    try:
        yield
    finally:
        del _patience.ends


def _in_time():
    return time.monotonic() < getattr(_patience, "ends", math.inf)


def _quiet(f):
    """None when the app does not answer in time, or when what was asked about is gone."""

    @functools.wraps(f)
    def ask(*args, **more):
        if not _in_time():
            return None
        try:
            return f(*args, **more)
        except _com().errors:
            return None

    return ask


def start():
    """The first time takes a second or two, so it happens before you ask for something."""
    _com()


def _node(el):
    if not el:
        return None
    com, get = _com(), el.GetCachedPropertyValue
    box = el.CachedBoundingRectangle
    facts = {name: get(number) for name, number in com.facts}
    can = frozenset(name for name, number in com.can if get(number) is True)
    edges = box.left, box.top, box.right - box.left, box.bottom - box.top
    return Node(com.kinds.get(el.CachedControlType, "Custom"), box=edges, can=can, live=el, **facts)


def _parts(el):
    found = []
    with contextlib.suppress(*_com().errors):
        parts = el.GetCachedChildren()
        for n in range(min(parts.Length, MOST_PARTS) if parts else 0):
            if part := _node(parts.GetElement(n)):
                found.append(part)
    return found


def window(id, everything=False):
    """A window with all that can be seen in it, or None. `everything`: also what is scrolled away."""
    com = _com()
    wanted, missed = com.all if everything else com.seen, 0
    end, sizes = time.monotonic() + AWAY, None
    while missed < 2:  # an app that is just starting may miss the first question
        try:
            root = _node(com.asks.ElementFromHandleBuildCache(id, wanted))
        except com.errors as e:
            if getattr(e, "hresult", 0) != TOO_LATE:
                missed += 1
            elif everything:  # it is too much for this PC, and will be the next time too
                return window(id)
            elif time.monotonic() >= end:
                break
            else:
                sizes = sizes or []
            continue
        if sizes is None:
            return root
        sizes.append(_size(root))  # one that was away for a while may first leave out a part. So it is asked twice,
        alike = sizes[-2:-1] == sizes[-1:]  # and more often when the answers are not alike
        if alike or len(sizes) == ENOUGH or time.monotonic() >= end:
            return root
        time.sleep(0.1)
    with contextlib.suppress(*com.errors):
        return _in_pieces(com.asks.ElementFromHandleBuildCache(id, com.one), wanted, time.monotonic() + IN_PIECES)
    return None


def _size(node):
    return 1 + sum(map(_size, node.parts))


def _in_pieces(el, wanted, end):
    """One part that does not answer hides all the others, as the bar of Copilot does in Edge. So each part is asked by
    itself, and only that one is left out."""
    com, node, part = _com(), _node(el), None
    node.inside, walk = [], com.asks.CreateTreeWalker(wanted.TreeFilter)
    with contextlib.suppress(*com.errors):
        part = walk.GetFirstChildElementBuildCache(el, com.one)
        while part and time.monotonic() < end:
            try:
                node.inside.append(_node(part.BuildUpdatedCache(wanted)))
            except com.errors:
                node.inside.append(_in_pieces(part, wanted, end))
            part = walk.GetNextSiblingElementBuildCache(part, com.one)
    return node


@_quiet
def again(node):
    """The same thing as it is now, or None when it is gone. What it holds is not read."""
    return _node(node.live.BuildUpdatedCache(_com().one)) if node.live else None


@_quiet
def focused():
    """What gets the keys now."""
    com = _com()
    return _node(com.asks.GetFocusedElementBuildCache(com.one))


@_quiet
def _at(x, y):
    com = _com()
    return _node(com.asks.ElementFromPointBuildCache(com.names.tagPOINT(round(x), round(y)), com.one))


def thing_at(x, y):
    """The smallest thing at a point of the screen. Edge and Chrome first say only which page it is, and begin to look
    for the thing when they are asked."""
    found = _at(x, y)
    for _ in range(4):
        if found is None or found.kind != "Document" or found.toolkit != "Chrome":
            break
        time.sleep(0.03)
        found = _at(x, y)
    return found


@_quiet
def holder(node):
    """What holds it, or None at the top."""
    com = _com()
    return _node(com.asks.ControlViewWalker.GetParentElementBuildCache(node.live, com.one))


@_quiet
def _same(a, b):
    return bool(_com().asks.CompareElements(a.live, b.live))


def same(a, b):
    """Is it one and the same thing of a window?"""
    return a is b or bool(a and b and a.live and b.live and _same(a, b))


def holds(outer, node, most=8):
    """Is it somewhere in the other one?"""
    for _ in range(most):
        node = holder(node)
        if node is None or same(node, outer):
            return node is not None
    return False


@_quiet
def _way(node, name):
    """One of the things that it can do, ready to be used."""
    names = _com().names
    way = node.live.GetCurrentPattern(getattr(names, f"UIA_{name}PatternId"))
    return way.QueryInterface(getattr(names, f"IUIAutomation{name}Pattern")) if way else None


def press(node, how):
    """One of PRESSES. True, False when it does not work, or "unsure" when the app did not answer in time."""
    com, result = _com(), []

    def ask():
        try:
            getattr(_way(node, PRESSES[how]), how)()
            result.append(True)
        except AttributeError:  # it cannot do that
            result.append(False)
        except com.errors as e:
            result.append("unsure" if getattr(e, "hresult", 0) == TOO_LATE else False)

    waiting = threading.Thread(target=ask, daemon=True)
    waiting.start()
    waiting.join(ANSWERS)
    return result[0] if result else "unsure"


def focus(node):
    """Give it the keys. True when it has them."""
    with contextlib.suppress(*_com().errors):
        node.live.SetFocus()
    for _ in range(10):
        now = again(node)
        if now is None or now.focused:
            return now is not None
        time.sleep(0.02)
    return False


def put(node, value):
    """A new value for a slider or a field, without the keys. True when it took it. Ask for the value to be sure."""
    way = _way(node, "RangeValue" if isinstance(value, (int, float)) else "Value")
    with contextlib.suppress(*_com().errors):
        if way:
            way.SetValue(value)
            return True
    return False


@_quiet
def scroll(node, part):
    """Move what it holds up by this part of what you can see of it, or down when it is below zero. True when that
    worked."""
    way = _way(node, "Scroll") if "Scroll" in node.can else None
    seen = way.CurrentVerticalViewSize if way and way.CurrentVerticallyScrollable else 100
    if not 0 < seen < 100:
        return False
    before = way.CurrentVerticalScrollPercent
    wanted, end = min(max(before + part * seen / (100 - seen) * 100, 0), 100), time.monotonic() + MOVES
    if abs(wanted - before) < 0.01:  # it is at its end
        return False
    way.SetScrollPercent(NOT_THIS_WAY, wanted)
    while (moved := way.CurrentVerticalScrollPercent != before) is False and time.monotonic() < end:
        time.sleep(0.01)
    return moved


# texts
def flat(text):
    """Windows ends its lines with two signs, or with the wrong one. A model gets one, and so do our own counts. And
    where a page has a picture or an empty field, there is a sign that is no letter."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\ufffc", "")


@_quiet
def _document(node):
    way = _way(node, "Text")
    return way.DocumentRange if way else None


@_quiet
def _said(part, most=LONGEST):
    return flat(part.GetText(most))


def text(node, most=LONGEST):
    """All that is written in it now."""
    if node.secret:
        return ""
    if (field := _old_field(node)) and _in_time() and (said := api.written_in(field, most)) is not None:
        return flat(said)
    whole = _document(node) if "Text" in node.can and node.live is not None else None
    said = _said(whole, most) if whole else None
    if said and not node.value and said.strip() == node.name.strip() and node.kind == "Edit":
        return ""  # Chrome reads out what an empty place to write is called
    return with_its_lines(node, flat(node.value) if said is None else said)[:most]


def _old_field(node):
    """A field that is a window of its own, or 0. Windows only looks at it again when its text is longer or shorter than
    before: when you make "at 9" of "at 8", it goes on saying "at 8". So such a field is asked itself."""
    return node.window if node.window and node.toolkit in OLD and api.is_field(node.window) else 0


def _counted(raw, at):
    """Where our letter number `at` stands for such a field. The end of a line is two letters there, and so is a
    smiley."""
    place = 0
    for _ in range(at):
        place += 2 if raw.startswith("\r\n", place) else 1
    return len(raw[:place].encode("utf-16-le")) // 2


def _marked_itself(field):
    raw, marks = api.written_in(field, LONGEST), api.marked_in(field)
    if raw is None or marks is None:
        return None
    first, last = marks
    return flat(raw.encode("utf-16-le")[2 * first : 2 * last].decode("utf-16-le", "replace"))


def _mark_itself(field, words, before):
    first, last = 0, -1  # all of it
    if words is not None:
        if (raw := api.written_in(field, LONGEST)) is None:
            return None
        first, last = _counted(raw, len(before)), _counted(raw, len(before + words))
    api.mark_in(field, first, last)
    return _marked_itself(field)


def with_its_lines(node, said):
    """Firefox leaves out where a line ends when each line is a thing of its own, as in a mail."""
    if node.toolkit != "Gecko" or not said:
        return said
    lines = _lines(node if node.parts else _whole(node) or node)
    return lines if lines.replace("\n", "") == said.replace("\n", "") else said


@_quiet
def _whole(node):
    """The same thing as it is now, with all that it holds."""
    return _node(node.live.BuildUpdatedCache(_com().all)) if node.live else None


def _lines(node):
    lines, end = [""], None
    for part in node.parts:
        top, high = part.box[1], part.box[3]
        if end is not None and high and top >= end - 2 and not lines[-1].endswith("\n"):
            lines.append("")
        lines[-1] += flat(part.name) if part.kind == "Text" else _lines(part).removesuffix("\n")
        end = top + high if high else end
    return "\n".join(lines)


def written(node):
    """What was written in it when the window was read. Only what did not come along then is asked for."""
    if node.secret:
        return ""
    if node.toolkit not in OLD and (node.value or "Value" in node.can and node.toolkit == "Chrome"):
        return with_its_lines(node, flat(node.value))[:LONGEST]
    return text(node)


@_quiet
def _never_changes(node):
    return _document(node).GetAttributeValue(READ_ONLY) is not False


def can_write(node):
    """Can you write in it? Word does not say that as other apps do, but its text knows."""
    if "Value" in node.can:
        return not node.fixed
    return node.live is not None and "Text" in node.can and _never_changes(node) is False


@_quiet
def is_default(node):
    """Is it the button of a small window that Enter presses, wherever you are in it?"""
    way = _way(node, "LegacyIAccessible") if node.live is not None else None
    return bool(way and way.CurrentState & A_DEFAULT)


@_quiet
def marked(node):
    """The words that are marked in it."""
    if field := _old_field(node):
        return _marked_itself(field)
    way = _way(node, "Text")
    chosen = way.GetSelection() if way else None
    return _said(chosen.GetElement(0)) if chosen and chosen.Length else ""


@_quiet
def mark(node, words=None, before=""):
    """Mark these words, which stand behind `before`, or all of it. Returns what is marked then."""
    if field := _old_field(node):
        return _mark_itself(field, words, before)
    names, whole = _com().names, _document(node)
    if whole is None:
        return None
    if words is not None:
        start, end = names.TextPatternRangeEndpoint_Start, names.TextPatternRangeEndpoint_End
        part, rest = None, whole
        for _ in range(before.count(words) + 1):
            part = rest.FindText(words, False, False)
            if not part:
                return None
            rest = whole.Clone()
            rest.MoveEndpointByRange(start, part, end)
        whole = part
    whole.Select()
    time.sleep(0.03)
    return marked(node)


@_quiet
def mark_between(node, start, length):
    """The same, counted in letters. Every app counts in its own way, so look at what is marked then."""
    if _old_field(node):
        return None  # it was asked by letters already
    names, part = _com().names, _document(node)
    if part is None:
        return None
    first, last = names.TextPatternRangeEndpoint_Start, names.TextPatternRangeEndpoint_End
    part.MoveEndpointByRange(last, part, first)
    part.MoveEndpointByUnit(last, names.TextUnit_Character, start + length)
    part.MoveEndpointByUnit(first, names.TextUnit_Character, start)
    part.Select()
    time.sleep(0.03)
    return marked(node)
