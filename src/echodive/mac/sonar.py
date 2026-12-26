"""Sonar: turns the front window into a numbered text map."""

import os
import re
import time
from collections import Counter
from dataclasses import dataclass
from itertools import count

import Quartz as Q

from ..core.gate import private
from ..core.language import shortcut
from ..core.layout import inside
from ..core.prompts import MOST_INSIDE
from ..core.screen import FIELDS, Element, Screen
from ..core.words import number
from . import apps, ax
from .keyboard import NAMED

ROLES = {
    "AXButton": "button", "AXTextField": "textfield", "AXTextArea": "textarea",
    "AXSearchField": "searchfield", "AXComboBox": "combobox", "AXLink": "link",
    "AXCheckBox": "checkbox", "AXRadioButton": "radio", "AXPopUpButton": "popup",
    "AXMenuButton": "menubutton", "AXMenuItem": "menuitem", "AXMenuBarItem": "menu",
    "AXDisclosureTriangle": "toggle", "AXSlider": "slider", "AXRow": "row", "AXCell": "cell",
}  # fmt: skip
TEXTS = ("AXStaticText", "AXHeading")
MAYBE = ("AXGroup", "AXImage", "AXGenericElement", *TEXTS)  # some apps make their rows and buttons of these
HOLDERS = ("AXTable", "AXOutline", "AXList", "AXToolbar", "AXTabGroup", "AXWebArea", "AXSheet", "AXPopover", "AXMenu")
WINDOWS = ("AXScrollArea", "AXWebArea")  # what is outside of these is scrolled away
MAX_ELEMENTS, MAX_TEXTS, MAX_NODES, MAX_SECONDS = 160, 60, 2500, 1.2
MOST_READ, READ_SECONDS = 12000, 2.0  # characters of a page that is read as a whole, and how long that may take
COMMANDS = 1001  # their numbers start here, so they stay the same while the window changes
MENU_ENTRIES, MENU_SECONDS = 60, 0.6  # of one menu: a long history or list of fonts is cut
DELETES = {"\b": "delete", "\x7f": "delete", 0x17: "delete"}  # how a menu may write that key: a sign, or its number
SHORTCUT = ("AXMenuItemCmdChar", "AXMenuItemCmdVirtualKey", "AXMenuItemCmdGlyph", "AXMenuItemCmdModifiers")
LONG = 12  # entries between two lines of a menu. When there are more and most have no shortcut, it is a list of yours


def windows():
    """What is on the screen now and bigger than an icon, the top one first: (layer, pid, app name, window id, bounds).
    A normal window is in layer 0. The question of an app may stand above those."""
    options = Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements
    for w in Q.CGWindowListCopyWindowInfo(options, 0) or []:
        b, name = w["kCGWindowBounds"], str(w.get("kCGWindowOwnerName", "?"))
        if b["Width"] > 60 and b["Height"] > 60:
            bounds = (b["X"], b["Y"], b["Width"], b["Height"])
            yield w["kCGWindowLayer"], int(w["kCGWindowOwnerPID"]), name, int(w["kCGWindowNumber"]), bounds


def front_window():
    """The top normal window that is not ours: (pid, app name, window id, bounds)."""
    for layer, pid, name, window, bounds in windows():
        if layer == 0 and pid != os.getpid():
            return pid, ax.clean(name, 100), window, bounds
    return None, "Desktop", 0, None


def windows_of(pids):
    """The ids of all windows that these programs have on the screen now."""
    return {window for _, pid, _, window, _ in windows() if pid in pids}


def shown(box, frame):
    """The part of a box that you can see, or None when it is scrolled away."""
    if not box or not frame:
        return box
    left, top = max(box[0], frame[0]), max(box[1], frame[1])
    right, bottom = min(box[0] + box[2], frame[0] + frame[2]), min(box[1] + box[3], frame[1] + frame[3])
    return (left, top, right - left, bottom - top) if right - left > 3 and bottom - top > 3 else None


@dataclass
class Around:
    """What holds an element: the frame it can be seen in, and the list or bar it belongs to."""

    frame: tuple | None = None
    group: str = ""
    home: int = 0
    in_item: bool = False  # inside something that can be pressed as a whole


class Sonar:
    def __init__(self):
        self.woken = set()

    def look(self):
        pid, name, _, _ = front_window()
        if pid is None:
            return Screen("Desktop")
        if private(name):  # decided before anything is read
            return Screen(name, pid, hidden=True)
        app = ax.app(pid)
        self._wake(app, pid)
        window = ax.get(app, "AXFocusedWindow") or ax.get(app, "AXMainWindow")
        title = ax.clean(ax.get(window, "AXTitle"), 100) if window else ""
        screen = Screen(name, pid, title, browser=apps.is_browser(pid))
        for menu in self._open_menus({"AXChildren": ax.get(app, "AXChildren")}):  # after a right click
            self._walk(menu, screen, None)
        if window is not None:
            screen.bounds = ax.rect(ax.read(window))
            self._walk(window, screen, screen.bounds)
        if (bar := ax.get(app, "AXMenuBar")) is not None:
            self._walk(bar, screen, None)
        return screen

    def commands(self, screen):
        """Every command of the menu bar, without opening a menu: "Window > Zoom". macOS lists them, in the
        language of the app, so nothing about any app has to be known here. Their box is that of the title of
        their menu, because a closed menu has no place on the screen."""
        app = ax.app(screen.pid)
        bar, found, end = ax.get(app, "AXMenuBar"), [], time.monotonic() + MENU_SECONDS
        windows = {ax.clean(ax.get(window, "AXTitle"), 80) for window in ax.get(app, "AXWindows") or []}
        parts, cut = count(1), set()  # the parts of all menus, between two lines, and those not read to the end
        most, titled = {}, set()  # entries that a part may have, and the parts that list your windows

        def walk(menu, path, deep, box):
            items, part = ax.read(menu).get("AXChildren") or [], next(parts)
            yours = len(path) > 1 and len(items) > MOST_INSIDE  # recent files, bookmarks, the pages of a day
            for n, item in enumerate(items):
                if n == MENU_ENTRIES or time.monotonic() > end:
                    cut.add(part)
                    break
                a = ax.read(item)
                name = ax.clean(a.get("AXTitle"), 80)
                if not name:
                    part = next(parts)  # the line between two parts
                    continue
                if a.get("AXEnabled") is False:
                    continue
                inside = a.get("AXChildren") or []
                for deeper in inside if deep else []:
                    walk(deeper, [*path, name], deep, box)
                if not inside:
                    label = " > ".join([*path, name])
                    command = Element(COMMANDS + len(found), "command", label, rect=box, ref=item, home=part)
                    command.yours, most[part] = yours, MOST_INSIDE if len(path) > 1 else LONG
                    if any(_same_title(name, title) for title in windows) and not has_shortcut(item):
                        titled.add(part)
                    found.append(command)

        for n, title in enumerate((ax.read(bar).get("AXChildren") or []) if bar is not None else []):
            a = ax.read(title)
            for menu in a.get("AXChildren") or []:
                # The first menu is that of the Mac. What it folds away are your recent files, not commands.
                walk(menu, [ax.clean(a.get("AXTitle"), 40)], n > 0, ax.rect(a) or (0, 0, 0, 0))
        for part, size in Counter(e.home for e in found).items():
            inside = [e for e in found if e.home == part]
            if part in titled:  # those on another desktop are in this list too, and macOS does not name them
                for e in inside:
                    e.yours = e.yours or not has_shortcut(e.ref)
            elif (size > most[part] or part in cut) and sum(has_shortcut(e.ref) for e in inside) * 2 < size:
                for e in inside:
                    e.yours = True
        return found

    def _wake(self, app, pid):
        """Chrome and Electron apps hide their content until a helper asks for it."""
        if pid in self.woken:
            return
        self.woken.add(pid)
        asked = ax.put(app, "AXManualAccessibility", True)
        if apps.is_browser(pid):
            asked = ax.put(app, "AXEnhancedUserInterface", True) or asked
        if asked:
            time.sleep(0.4)

    def _walk(self, root, screen, bounds):
        queue, seen, end = [(root, Around(bounds))], 0, time.monotonic() + MAX_SECONDS
        while seen < len(queue) and seen < MAX_NODES and time.monotonic() < end:
            el, around = queue[seen]
            seen += 1
            a = ax.read(el)
            box, role = ax.rect(a), a.get("AXRole")
            if box and box[2] and box[3]:
                box = shown(box, around.frame)
                if box is None:
                    continue
            item = self._add(el, a, box, screen, around)
            if role == "AXMenuBarItem":
                queue.extend((menu, around) for menu in self._open_menus(a))
            elif role not in ("AXButton", "AXLink"):  # their text is already the label
                inner = self._inner(a, box, around, seen, item)
                queue.extend((child, inner) for child in a.get("AXVisibleChildren") or a.get("AXChildren") or [])

    @staticmethod
    def _inner(a, box, around, number, item):
        role = a.get("AXRole")
        frame = box if role in WINDOWS and box and box[2] and box[3] else around.frame
        if role in HOLDERS:
            return Around(frame, ax.label(a)[:40], number, item or around.in_item)
        return Around(frame, around.group, around.home, item or around.in_item)

    def _add(self, el, a, box, screen, around):
        """Put it on the map. True when it is something that can be pressed as a whole."""
        role = a.get("AXRole")
        if role in TEXTS:
            text = ax.clean(a.get("AXValue"), 120) or ax.label(a)
            if text and len(screen.texts) < MAX_TEXTS:
                screen.texts.append(text)
                if box:
                    screen.spots.setdefault(text, box)
        if role == "AXWebArea" and screen.browser and not screen.page:  # the outer one comes first
            screen.page = str(a.get("AXURL") or "")
        page = role == "AXWebArea" and a.get("AXFocused") and ax.can_put(el, "AXValue")  # a mail that you write
        if not box or a.get("AXEnabled") is False or len(screen.elements) >= MAX_ELEMENTS:
            return False
        kind = "searchfield" if a.get("AXSubrole") == "AXSearchField" else "textarea" if page else ROLES.get(role)
        if kind is None:
            if role not in MAYBE or around.in_item or not name_of(a) or "AXPress" not in ax.actions(el):
                return False
            kind = "item"
        secure = a.get("AXSubrole") == "AXSecureTextField"
        label = name_of(a)
        if not label and kind in ("row", "cell"):
            return False
        written = (ax.all_text(el) if page else a.get("AXValue")) if kind in FIELDS and not secure else None
        value = "" if secure else state_of(kind, written if page else a.get("AXValue"))
        if kind in ("row", "cell") and not value and a.get("AXSelected"):
            value = "selected"
        id = len(screen.elements) + 1
        address = str(a.get("AXURL") or "") if kind == "link" else ""
        screen.elements.append(
            Element(id, kind, label, value, secure, box, el, address, around.group, around.home, around.frame)
        )
        new = screen.elements[-1]
        new.text, new.cursor = written[: ax.LONGEST] if isinstance(written, str) else "", bool(a.get("AXFocused"))
        if kind == "slider":
            new.limits, new.told = _range(el), ax.clean(ax.get(el, "AXValueDescription"), 60)
        return kind == "item"

    def read(self, screen):
        """All the text of the window, also what is scrolled away: a long mail, a page, a document."""
        app = ax.app(screen.pid)
        window = ax.get(app, "AXFocusedWindow") or ax.get(app, "AXMainWindow")
        queue, seen, parts, end = [window] if window else [], 0, [], time.monotonic() + READ_SECONDS
        while seen < len(queue) and seen < MAX_NODES and sum(map(len, parts)) < MOST_READ and time.monotonic() < end:
            el, seen = queue[seen], seen + 1
            a = ax.read(el)
            if a.get("AXSubrole") == "AXSecureTextField":
                continue
            page = ax.all_text(el) if a.get("AXRole") == "AXWebArea" else ""
            text = page or (a.get("AXValue") if a.get("AXRole") in (*TEXTS, "AXTextArea") else "")
            if isinstance(text, str) and text.strip():
                parts.append(text.strip())
            if not page:
                queue.extend(a.get("AXChildren") or [])
        return re.sub(r"[ \t]*\n\s*\n\s*", "\n\n", "\n".join(parts))[:MOST_READ]

    @staticmethod
    def _open_menus(a):
        """A menu always lists its items. Only follow it when it is open on screen."""
        for menu in a.get("AXChildren") or []:
            inside = ax.read(menu)
            box = ax.rect(inside)
            if inside.get("AXRole") in (None, "AXMenu") and box and box[2] > 1 and box[3] > 1:
                yield menu


def under(el, screen, box):
    """A point of the box where a click really reaches this element, or None when all of it is covered.
    A row can be half behind a bar of its own app, and then its middle is something else."""
    x, y, w, h = box
    for right, down in ((0.5, 0.5), (0.25, 0.5), (0.75, 0.5), (0.5, 0.2), (0.5, 0.8)):
        at = x + w * right, y + h * down
        found, pid = ax.at(*at)
        if pid in (None, os.getpid()):
            return at  # macOS cannot say, or it is our own cursor, which lets clicks through
        if pid == screen.pid and (el.ref is None or _belongs(found, el.ref, box)):
            return at
    return None


def _same_title(name, title):
    """Is it this window? A browser adds its own name to the title: "Shoes - Google Chrome - Ann"."""
    short, long = sorted((name, title), key=len)
    return bool(short) and long.startswith(short) and re.match(r"$| [-–—] ", long[len(short) :]) is not None


def _range(el):
    """The two ends of a slider, or None."""
    low, high = ax.get(el, "AXMinValue"), ax.get(el, "AXMaxValue")
    return (low, high) if all(isinstance(n, (int, float)) for n in (low, high)) and low < high else None


def keys_of(item):
    """The shortcut of a menu command, such as "cmd+shift+d", or an empty string."""
    a = ax.read(item, SHORTCUT)
    char, code, sign, held = (a.get(name) or 0 for name in SHORTCUT)
    char = str(char or "")
    key = char.lower() if char.strip().isprintable() else DELETES.get(char, "")
    key = key.strip() or DELETES.get(sign) or next((n for n, c in NAMED.items() if c == code and code), "")
    mods = [name for bit, name in ((1, "shift"), (2, "alt"), (4, "ctrl")) if held & bit]
    return shortcut("+".join([*mods, *([] if held & 8 else ["cmd"]), key])) if key else ""


def has_shortcut(item):
    return bool(ax.get(item, "AXMenuItemCmdChar"))


def _belongs(found, ref, box):
    """Is the thing under the mouse this element, a part of it, or what holds it?"""
    there = ax.rect(ax.read(found))
    return found == ref or there is not None and inside(there, box) or holds(ref, found) or holds(found, ref)


def holds(outer, el, most=8):
    for _ in range(most):
        el = ax.get(el, "AXParent")
        if el is None or el == outer:
            return el is not None
    return False


def state_of(kind, value):
    if kind in ("checkbox", "radio", "toggle") and isinstance(value, (int, float)):
        return "on" if value else "off"
    return number(value) if kind == "slider" and isinstance(value, (int, float)) else ax.clean(value, 80)


def name_of(a):
    """The label, or the text inside for buttons and rows that have none."""
    if text := ax.label(a):
        return text
    if a.get("AXRole") in TEXTS:
        return ax.clean(a.get("AXValue"), 80)
    if a.get("AXRole") not in ("AXRow", "AXCell", "AXLink", "AXButton", "AXGroup", "AXGenericElement"):
        return ""
    parts, queue = [], list(a.get("AXChildren") or [])[:8]
    for _ in range(16):
        if not queue:
            break
        child = ax.read(queue.pop(0))
        is_text = child.get("AXRole") in TEXTS
        if text := (ax.clean(child.get("AXValue"), 60) if is_text else ax.label(child)):
            parts.append(text)
        queue.extend(list(child.get("AXChildren") or [])[:4])
    return " ".join(parts)[:80]
