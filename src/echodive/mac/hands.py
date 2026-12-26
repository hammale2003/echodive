"""Hands: click, type, correct, slide, press, scroll and open on the real Mac."""

import os
import subprocess
import threading
import time

import Quartz as Q

from .. import system
from ..core.gate import ONE_LINE, joins, private
from ..core.layout import inside
from ..core.screen import FIELDS, PLACES, Element
from ..core.words import nearest, number, only_place, same_words, value_of
from . import apps, ax, dialogs, eyes, ocr, speech
from .keyboard import Keyboard
from .sonar import Sonar, front_window, holds, keys_of, name_of, shown, under, windows, windows_of

MARK = 0x4543484F  # tags our own events, so they are not mistaken for yours
APP_OPENS, APP_DRAWS, PAGE_DRAWS = 5.0, 0.4, 1.0  # seconds
# Seconds after which an app that was asked to quit will not do more. Its windows may stay, a new one may come with a
# question, or all are gone: WhatsApp then goes on unseen for 20 seconds, and for you it has quit.
APP_QUITS = {"open": 5.0, "asks": 1.0, "closed": 0.5, "unseen": 3.0}
NO_WINDOW = 1.5  # seconds before an app that is in front is taken as open, also without a window
CHANGES, AFTER_A_CHANGE = 0.4, 0.06  # how long to wait for a window to answer a press, and then to draw it
SLIDES, STEPS = 0.7, 40  # seconds that a slider may need to say its new value, and the most small steps to it
SCROLLS, IN_PARTS = 0.7, 8  # the part of a list that goes by in one scroll, and in how many small moves
EDITS = ("AXTextArea", "AXTextField", "AXComboBox", "AXWebArea")
MOST_MARKED = 2000  # characters of the words that you marked
SILENCE = 60  # seconds without an answer to a question. That is a no
CANNOT_MARK = "the app does not let me mark these words. Write all of the text again: replace NUMBER all with"


class MacHands:
    def __init__(self, cfg, halo=None):
        self.cfg, self.halo = cfg, halo
        self.sonar, self.keyboard = Sonar(), Keyboard()
        self.keyboard.refresh()
        self.last_activity = self.drawn = 0.0
        self.in_dialog = False
        self.card = None  # where the app shows its questions. Without the app they come in a window of macOS
        self.before = None  # signs of the window just before the last press
        self.stopping = threading.Event()  # that of the move under way
        self.clicked, self.marked = None, False  # what we clicked last, and is all the text in a field marked
        self.corrected = None  # the field of the last correction, where that left the cursor, and where you write in it
        self.leaving = set()  # the programs that quit last and were not finished yet

    # eyes
    def look(self):
        time.sleep(max(0.0, self.drawn - time.monotonic()))  # what just opened is not readable at once
        return self.sonar.look()

    @staticmethod
    def picture(screen):
        """What this window looks like now, or None when you did not allow that."""
        if screen.hidden or not eyes.allowed() or front_window()[0] != screen.pid:
            return None
        return eyes.picture(screen)

    @staticmethod
    def close_up(screen, el):
        """What one thing in this window looks like now, to see whether a press changed it."""
        if screen.hidden or el.secure or min(el.rect[2:]) < 1 or not eyes.allowed() or front_window()[0] != screen.pid:
            return b""
        return eyes.close_up(screen, el.rect)

    @staticmethod
    def words(screen):
        """The words of a window that macOS cannot describe, for a model that cannot look at pictures."""
        pid, _, number, bounds = front_window()
        if screen.hidden or not eyes.allowed() or pid is None or pid != screen.pid:
            return []
        return ocr.words(number, bounds, len(screen.elements) + 1)

    def read(self, screen):
        """All the text of the window, also what is scrolled away."""
        return self.sonar.read(screen)

    @staticmethod
    def what_is_at(screen, at, called=""):
        """The thing at a point of the screen. A button of the map keeps its number. Anything else is a place, whose
        name is what the model calls it. What macOS says and what can be read there stands beside it, because the gate
        looks at all three."""
        found, pid = ax.at(*at)
        if pid not in (None, screen.pid, os.getpid()):
            raise RuntimeError("another app covers that place")
        parts = [found] if found is not None and pid == screen.pid else []
        while parts and len(parts) < 5 and (up := ax.get(parts[-1], "AXParent")) is not None:
            parts.append(up)
        for part in parts:
            mine = next((e for e in screen.elements if e.ref is not None and e.ref == part), None)
            if mine and mine.role not in FIELDS and "AXPress" in ax.actions(part):
                return mine
        said = next((name for part in parts[:3] if (name := name_of(ax.read(part)))), "")
        names = dict.fromkeys(name for name in (called, said, ocr.words_at(screen.picture, at)) if name)
        label, *others = names or [""]
        x, y = at
        place = Element(0, "place", label, rect=(x - 4, y - 4, 8, 8), also=" / ".join(others))
        place.under = parts[0] if parts else None
        return place

    @staticmethod
    def cursor(screen):
        """The thing that gets the keys now, or None. Some are not on the map, such as a page that is drawn."""
        focused = ax.get(ax.app(screen.pid), "AXFocusedUIElement")
        if focused is None:
            return None
        for e in screen.elements:
            if e.ref is not None and e.role in FIELDS and (e.ref == focused or holds(e.ref, focused, 3)):
                return e
        a = ax.read(focused)
        place = Element(0, "place", name_of(a) or "the place of the cursor", ref=focused, cursor=True)
        place.rect, place.secure = ax.rect(a) or place.rect, a.get("AXSubrole") == "AXSecureTextField"
        if a.get("AXRole") in EDITS and ax.can_put(focused, "AXValue"):
            place.role, place.text = "textarea", ax.all_text(focused) if not place.secure else ""
        return place

    @staticmethod
    def same_window(screen):
        """Is it still in front, at the same place and with the same title?"""
        pid = front_window()[0]
        if pid is None or pid != screen.pid:
            return False
        window = ax.get(ax.app(pid), "AXFocusedWindow")
        return window is not None and ax.clean(ax.get(window, "AXTitle"), 100) == screen.title

    def still_there(self, el):
        if el.role == "place" and el.ref is None:
            x, y, w, h = el.rect
            return el.under is None or ax.at(x + w / 2, y + h / 2)[0] == el.under
        if el.ref is None:  # words from a picture: read it again
            pid, _, number, bounds = front_window()
            if pid is None:
                return False
            return any(
                w.label == el.label and abs(w.rect[0] - el.rect[0]) + abs(w.rect[1] - el.rect[1]) < 12
                for w in ocr.words(number, bounds)
            )
        a = ax.read(el.ref)
        if el.role == "command":  # a closed menu has no place on the screen
            return el.label.endswith(ax.clean(a.get("AXTitle"), 80) or "?")
        if el.id >= PLACES:  # the place of the cursor
            return bool(a.get("AXFocused"))
        return bool(a) and ax.rect(a) is not None and name_of(a) == el.label

    def commands(self, screen):
        return self.sonar.commands(screen)

    @staticmethod
    def keys_of(el):
        """The shortcut of a menu command, or an empty string."""
        return keys_of(el.ref) if el.ref is not None else ""

    # hands
    def point(self, el, says=""):
        """Send the cursor of Echodive there. Returns where it is now and how long the cursor needs. `says`: a sentence
        about it, which stands beside the cursor instead of its name."""
        if el.role == "command":  # it is inside a closed menu, so its name is shown under the title of that menu
            return None, self.halo.show(el.rect if any(el.rect) else None, menu=el.label) if self.halo else 0.0
        box = shown(ax.rect(ax.read(el.ref)) if el.ref is not None else None, el.frame) or el.rect
        return box, self.halo.show(box, el.name, says=says) if self.halo else 0.0

    def says(self, text):
        """A sentence that is about no place."""
        if self.halo:
            self.halo.says(text)

    @staticmethod
    def meant(screen):
        """What "this" may be: the point under your own mouse when it is in this window, and the words you marked."""
        if screen.hidden:
            return None, ""
        at = Q.CGEventGetLocation(Q.CGEventCreate(None))
        under_it = (
            pid for layer, pid, _, _, (x, y, w, h) in windows()
            if layer == 0 and pid != os.getpid() and x <= at.x < x + w and y <= at.y < y + h
        )  # fmt: skip
        mouse = (at.x, at.y) if next(under_it, None) == screen.pid else None
        focused = ax.get(ax.app(screen.pid), "AXFocusedUIElement")
        if focused is None or ax.get(focused, "AXSubrole") == "AXSecureTextField":
            return mouse, ""
        return mouse, (ax.marked(focused) or "").strip()[:MOST_MARKED]

    def idle(self):
        """Seconds since you used the mouse or the keyboard."""
        return time.monotonic() - self.last_activity

    def point_at_nothing(self):
        """What it pointed at will not be pressed."""
        if self.halo:
            self.halo.leave()

    def click(self, screen, el, how="click"):
        """how: "click", "double" or "right"."""
        if how == "click" and el.role in ("row", "cell"):  # not the empty space beside the link in it
            named = (e for e in screen.elements if e.role in ("link", "button") and e.label == el.label)
            el = next((e for e in named if inside(e.rect, el.rect)), el)
        box = self._point_at(el)
        self.marked, self.clicked, self.corrected = False, el.ref, None
        action = {"click": "AXPress", "right": "AXShowMenu"}.get(how)
        self.before = self.signs()
        if el.ref is not None and action and (pressed := ax.press(el.ref, action)):
            self._pressed()
            return pressed
        if el.role == "command":
            raise RuntimeError("the menu did not answer")
        self.wait_for_owner(self.stopping)  # from here your own mouse is needed
        if self.stopping.is_set():
            raise RuntimeError("stopped")
        at = self._free_point(screen, el, box)
        self._mouse(Q.kCGEventMouseMoved, at)
        down, up = Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp
        if how == "right":
            down, up = Q.kCGEventRightMouseDown, Q.kCGEventRightMouseUp
        for count in (1, 2) if how == "double" else (1,):
            self._mouse(down, at, count)
            self._mouse(up, at, count)
        self._pressed()
        return True

    def drag(self, screen, el, onto):
        start = self._free_point(screen, el, self._point_at(el))
        self._mouse(Q.kCGEventLeftMouseDown, start)
        try:
            end = self._free_point(screen, onto, self._point_at(onto))
            for n in range(1, 11):  # in small steps, or the app does not see a drag
                at = Q.CGPointMake(start.x + (end.x - start.x) * n / 10, start.y + (end.y - start.y) * n / 10)
                self._mouse(Q.kCGEventLeftMouseDragged, at)
        except Exception:
            end = start  # put it back
            raise
        finally:
            self._mouse(Q.kCGEventLeftMouseUp, end)
        self._pressed()

    def _point_at(self, el):
        """You see the cursor of Echodive arrive before anything is pressed."""
        box, travel = self.point(el)
        time.sleep(travel)
        return box

    def _pressed(self):
        if self.halo:
            self.halo.pressed()

    def _free_point(self, screen, el, box):
        self._bring_front(screen)
        at = under(el, screen, box)
        if at is None:
            raise RuntimeError("something covers that button")
        return Q.CGPointMake(*at)

    def _mouse(self, kind, at, count=1):
        right = kind in (Q.kCGEventRightMouseDown, Q.kCGEventRightMouseUp)
        event = Q.CGEventCreateMouseEvent(None, kind, at, Q.kCGMouseButtonRight if right else Q.kCGMouseButtonLeft)
        Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventClickState, count)
        self._post(event)
        time.sleep(0.03)

    def set(self, screen, el, to):
        """Move a slider, whatever it slides: a video, the sound, a colour. Returns what it says then. Some take a
        value, some only a click on their line or small steps, so what it says decides whether that worked."""
        wanted = value_of(to, self._value(el), el.limits)
        self._bring_front(screen)
        box = shown(ax.rect(ax.read(el.ref)), el.frame) or el.rect
        spot = self._spot_of(el, box, wanted)
        if self.halo:  # you see the cursor arrive at the value, not in the middle of the slider
            time.sleep(self.halo.show(spot, el.name))
        far = el.limits[1] - el.limits[0] if el.limits else 100
        near = max(far / max(box[2], box[3], 60) * 1.5, 1.01 if far > 20 else 0)  # as fine as a mouse can be
        took = ax.can_put(el.ref, "AXValue") and ax.put(el.ref, "AXValue", wanted)
        if not (took and self._gets_to(el, wanted, near, SLIDES / 2)):
            if self._slide(screen, el, spot):
                self._gets_to(el, wanted, near, SLIDES)
            self._step(el, wanted, near)
        self._pressed()
        now = self._value(el)
        if now is not None and abs(now - wanted) > near * 3:  # a video goes on playing
            raise RuntimeError(f"it is at {number(now)} now, and not at {number(wanted)}")
        return ax.clean(ax.get(el.ref, "AXValueDescription"), 60) or number(wanted if now is None else now)

    @staticmethod
    def _value(el):
        now = ax.get(el.ref, "AXValue") if el.ref is not None else None
        try:
            return float(now)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _spot_of(el, box, wanted):
        """The small box on the line of a slider where a value is. High ones begin at the bottom."""
        if not el.limits:
            return box
        x, y, w, h = box
        part = (wanted - el.limits[0]) / (el.limits[1] - el.limits[0])
        along = min(max((w if w >= h else h) * part, 1), max(w, h) - 1)
        right, down = (along, h / 2) if w >= h else (w / 2, h - along)
        return x + right - 1, y + down - 1, 2, 2

    def _gets_to(self, el, wanted, near, seconds):
        end = time.monotonic() + seconds
        while (now := self._value(el)) is not None and time.monotonic() < end:
            if abs(now - wanted) <= near:
                return True
            time.sleep(0.03)
        return False

    def _slide(self, screen, el, spot):
        """Click on its line, where that value is. False when there is no line to click on: the one of the sound of a
        video is folded away until the mouse comes."""
        at = under(el, screen, spot) if el.limits and min(el.rect[2:]) > 1 else None
        if at is None:
            return False
        self.wait_for_owner(self.stopping)
        if self.stopping.is_set():
            raise RuntimeError("stopped")
        at = Q.CGPointMake(*at)
        self._mouse(Q.kCGEventMouseMoved, at)
        time.sleep(0.15)  # the line of a video only comes when the mouse does
        self._mouse(Q.kCGEventLeftMouseDown, at)
        self._mouse(Q.kCGEventLeftMouseUp, at)
        return True

    def _step(self, el, wanted, near):
        """In the small steps of the slider itself, as long as that brings it nearer."""
        for _ in range(STEPS):
            now = self._value(el)
            if now is None or abs(now - wanted) <= near or self.stopping.is_set():
                return
            forward, back = ("AXIncrement", "AXDecrement") if now < wanted else ("AXDecrement", "AXIncrement")
            if not ax.press(el.ref, forward):
                return
            end = time.monotonic() + SLIDES / 2
            while (after := self._value(el)) == now and time.monotonic() < end:  # some answer late
                time.sleep(0.02)
            if after is None or after == now:
                return
            if abs(after - wanted) >= abs(now - wanted):
                ax.press(el.ref, back)
                return

    def type(self, screen, el, text, top=False):
        """`top`: before what is there, such as your signature under a mail. A place without a number is where the
        cursor is already, so nothing is clicked."""
        there = self._go_in(screen, el)
        marked, kept = there and self.marked, there and self.clicked != el.ref  # you put the cursor there, not we
        if kept and self._left_by_a_correction(el):
            kept = self.corrected[2] is not None and ax.mark(el.ref, self.corrected[2], 0)
        if el.role != "place" and not marked:
            text = self._place(screen, el, text, kept, top)
        self._write(screen, el, text)

    def replace(self, screen, el, old, new):
        """Correct some words of a text, or all of it. What stays is not touched, so it keeps its form and its links.
        The place where you write stays the same, so what is added next does not land behind the corrected words."""
        writes = self._writes_at(el) if self._go_in(screen, el) else None
        there = ax.all_text(el.ref) if el.ref is not None else ""
        start, length = only_place(there, old) if old else (0, len(there))
        if there and not self._mark(el.ref, there, start, length):
            if old:
                raise RuntimeError(CANNOT_MARK)
            self.press(screen, "cmd+a")
        at = ax.cursor(el.ref) if old else (0, ax.size(there))
        if new:
            self._write(screen, el, new)
        elif there:
            self.press(screen, "delete")
        self.marked, self.clicked = False, None
        behind = at and at[0] + ax.size(new)
        if at and writes is not None and writes > at[0]:
            writes = max(behind, writes + ax.size(new) - at[1])
        self.corrected = el.ref, at and (behind, 0), writes

    def _left_by_a_correction(self, el):
        """Is the cursor still where the last correction left it? Else you put it somewhere since."""
        return self.corrected is not None and self.corrected[:2] == (el.ref, ax.cursor(el.ref))

    def _writes_at(self, el):
        """The place where the text goes on, or None for its end."""
        if self._left_by_a_correction(el):
            return self.corrected[2]
        at = ax.cursor(el.ref) if self.clicked != el.ref else None
        return at and sum(at)

    @staticmethod
    def _mark(el, text, start, length):
        """Mark these words, and look whether it really is them. Apps count new lines, pictures and links in ways of
        their own. Then what is marked tells how far off it is, and the next try is right."""
        words = text[start : start + length]
        for mark in (ax.mark, ax.mark_between):
            at = ax.size(text[:start])
            for _ in range(4):
                if at < 0 or not mark(el, at, ax.size(words)):
                    break
                time.sleep(0.03)
                got = ax.marked(el)
                if got and same_words(got, words):
                    return True
                where = nearest(text, got, start) if got else None
                if where in (None, start):
                    break
                at += ax.size(text[:start]) - ax.size(text[:where])
        return False

    def _go_in(self, screen, el):
        """Put the cursor in a field. True when it was there already."""
        self._bring_front(screen)
        there = el.ref is not None and bool(ax.get(el.ref, "AXFocused"))
        if el.role != "place" and (el.ref is None or not self._focus(el)):
            self.click(screen, el)
            time.sleep(0.15)
        else:
            self._point_at(el)
        focused = ax.get(ax.app(screen.pid), "AXFocusedUIElement")
        if focused is not None and ax.get(focused, "AXSubrole") == "AXSecureTextField":
            raise RuntimeError("a password field has the focus")
        return there

    def _write(self, screen, el, text):
        self.marked, self.clicked, self.corrected = False, None, None
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        for n, line in enumerate(lines):
            if n:
                self.press(screen, self._new_line(screen))
            for i in range(0, len(line), 16):
                if self.stopping.is_set():
                    raise RuntimeError("stopped")
                part = line[i : i + 16]
                for down in (True, False):
                    event = Q.CGEventCreateKeyboardEvent(None, 0, down)
                    Q.CGEventKeyboardSetUnicodeString(event, ax.size(part), part)
                    self._post(event, 0)
                time.sleep(0.01)
        self._pressed()

    @staticmethod
    def _new_line(screen):
        """The keys that make a new line and send nothing: with shift in a page, also when that page is an app or the
        mail that you write, and with option in the text fields that macOS makes."""
        el = ax.get(ax.app(screen.pid), "AXFocusedUIElement")
        for _ in range(40):
            if el is None:
                break
            if ax.get(el, "AXRole") == "AXWebArea":
                return "shift+return"
            el = ax.get(el, "AXParent")
        return "alt+return"

    def _place(self, screen, el, text, kept, top=False):
        """Mark what will be replaced, or go behind what is there (see gate.joins). In a longer text, a cursor that
        you put somewhere stays there: `kept`. Returns what has to be typed."""
        there = ax.all_text(el.ref) if el.ref is not None else ""
        if not there:
            return text
        if top:
            self.press(screen, "cmd+up")
            return text
        behind = joins(screen.app, el, there, text)
        if behind is None or not kept:
            ax.select(el.ref, there, everything=behind is None)
        if behind is not None and el.role in ONE_LINE:
            self.press(screen, "cmd+right")  # addresses are little boxes, which macOS counts in another way
        elif behind is not None and not kept and not ax.knows_its_marks(el.ref):
            self.press(screen, "cmd+down")  # a page, where only the keys do that
        return text if behind is None else behind

    @staticmethod
    def still_writes_in(screen, el):
        """Do the keys go to this field? When macOS cannot say, the answer is no."""
        focused = ax.get(ax.app(screen.pid), "AXFocusedUIElement")
        return focused is not None and el.ref is not None and (focused == el.ref or holds(el.ref, focused))

    def press(self, screen, combo):
        code, flags = self.keyboard.find(combo)
        self.marked, self.clicked, self.corrected = combo == "cmd+a", None, None
        self._bring_front(screen)
        for down in (True, False):
            self._post(Q.CGEventCreateKeyboardEvent(None, code, down), flags)
            time.sleep(0.02)

    def scroll(self, screen, way, el=None):
        """What is under the mouse goes by, so the mouse goes there first: to a list, or into the window."""
        self._bring_front(screen)
        lists = [e.frame for e in ([el] if el else screen.elements) if e.frame]
        box = max(lists, key=lambda box: box[2] * box[3], default=el.rect if el else screen.bounds)
        if box:
            x, y, w, h = shown(box, screen.bounds) or box
            here = Q.CGEventGetLocation(Q.CGEventCreate(None))
            if el or not (x < here.x < x + w and y < here.y < y + h):
                self.wait_for_owner(self.stopping)
                self._mouse(Q.kCGEventMouseMoved, Q.CGPointMake(x + w / 2, y + h / 2))
        far = round((h if box else 600) * SCROLLS / IN_PARTS) * (-1 if way == "down" else 1)
        for _ in range(IN_PARTS):
            self._post(Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitPixel, 1, far))
            time.sleep(0.012)

    @staticmethod
    def language(text):
        """In which language is this? "French", or an empty string."""
        return speech.language_name(text)

    @staticmethod
    def app_names():
        return list(apps.installed())

    @staticmethod
    def app_name(text, exact=False):
        """The app you mean, or None: "note" and "Calendrier" become the names macOS knows."""
        return apps.named(text, exact)

    def open(self, target):
        command = ["open", "-a", target]
        if target.startswith(system.MAC.settings):
            command, target = ["open", target], self.app_name("System Settings") or target
        elif "://" in target:  # in the browser you are looking at, else in your usual one
            pid, front, *_ = front_window()
            command = ["open", "-a", front, target] if apps.is_browser(pid) else ["open", target]
        if subprocess.run(command, capture_output=True, timeout=15).returncode:
            raise RuntimeError(f"cannot open {target}")
        if "://" in target:
            self.drawn = time.monotonic() + PAGE_DRAWS
            return
        start = time.monotonic()
        while time.monotonic() - start < APP_OPENS and self.app_name(front_window()[1], exact=True) != target:
            if time.monotonic() - start > NO_WINDOW and self._in_front(target):
                break
            time.sleep(0.05)
        self.drawn = time.monotonic() + APP_DRAWS

    def quit(self, target):
        """As its own menu does it, so the app saves or asks what it has to. Returns when it is gone, and what to say
        when there was nothing to quit or when nobody can see whether it did."""
        found = apps.open_as(target)
        pids = {int(app.processIdentifier()) for app in found}
        if not found:
            return f"{target} was not open"
        if pids & apps.we_run_in():
            raise RuntimeError(f"Echodive runs in {target} and would end with it. Quit that one yourself")
        before, start, state, since = windows_of(pids), time.monotonic(), "", 0.0
        without = "closed" if before or pids <= self.leaving else "unseen"  # on another desktop, or it never had one
        for app in found:
            app.terminate()
        while not all(map(apps.is_gone, pids)):
            there, last, now = windows_of(pids), state, time.monotonic()
            state = "asks" if there - before else "open" if there else without
            since = since if state == last else now
            if now - since > APP_QUITS[state] or now - start > 2 * APP_QUITS["open"]:
                break
            time.sleep(0.03)
        else:
            return None
        if there:
            raise RuntimeError(f"{target} is still open. It may be asking you something")
        self.leaving = pids
        return None if state == "closed" else f"{target} was asked to quit. I see no window of it here"

    def _in_front(self, target):
        from AppKit import NSWorkspace

        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return app is not None and self.app_name(ax.clean(str(app.localizedName()), 100), exact=True) == target

    def settle(self):
        """Until the window answers the last press, and not longer than it needs."""
        before, self.before = self.before, None
        end = time.monotonic() + (CHANGES if before else 0.25)
        while time.monotonic() < end:
            time.sleep(0.04)
            if before and self.signs() != before:
                time.sleep(AFTER_A_CHANGE)
                return

    @staticmethod
    def signs():
        """A few cheap signs that something happened: another window, title, place to write or menu."""
        pid, name, number, bounds = front_window()
        if pid is None or private(name):
            return (pid,)
        app = ax.app(pid)
        window = ax.get(app, "AXFocusedWindow")
        focused = ax.get(app, "AXFocusedUIElement")
        inside = ax.get(focused, "AXChildren") if focused is not None else None
        return (
            pid, number, bounds, ax.clean(ax.get(window, "AXTitle"), 100) if window is not None else "",
            ax.clean(ax.get(focused, "AXRole"), 40) if focused is not None else "", len(inside or []),
            len(ax.get(app, "AXChildren") or []),
        )  # fmt: skip

    @staticmethod
    def _focus(el):
        if not ax.get(el.ref, "AXFocused"):  # else what is marked in it stays marked
            ax.put(el.ref, "AXFocused", True)
            time.sleep(0.05)
        return bool(ax.get(el.ref, "AXFocused"))

    @staticmethod
    def _bring_front(screen):
        """Keys go to the front app, so refuse when it is not the one we looked at."""
        if front_window()[0] != screen.pid:
            raise RuntimeError("another window came to the front")
        app = ax.app(screen.pid)
        if not ax.get(app, "AXFrontmost"):
            ax.put(app, "AXFrontmost", True)
            time.sleep(0.25)

    @staticmethod
    def _post(event, flags=None):
        Q.CGEventSetIntegerValueField(event, Q.kCGEventSourceUserData, MARK)
        if flags is not None:
            Q.CGEventSetFlags(event, flags)
        Q.CGEventPost(Q.kCGHIDEventTap, event)

    # you
    def activity(self, now):
        if not self.in_dialog:
            self.last_activity = now

    def wait_for_owner(self, stopping, el=None):
        """While you use the mouse or keyboard, Echodive waits its turn. Not for a button that the app can press
        by itself: that needs neither of them."""
        self.stopping = stopping
        if el is not None and el.ref is not None and "AXPress" in ax.actions(el.ref):
            return
        while time.monotonic() - self.last_activity < 1.2 and not stopping.is_set():
            time.sleep(0.05)

    def ask(self, question, stopping):
        """Show the question until it is answered here or on the phone, or until Esc Esc."""
        self.in_dialog = True
        if self.halo:
            self.halo.asks(question.text.partition("\n")[0])
        try:
            if not (self.card and question.kind == "confirm" and self._ask_on_the_card(question, stopping)):
                self._ask_in_a_window(question, stopping)
        finally:
            self.last_activity, self.in_dialog = 0.0, False

    def _ask_on_the_card(self, question, stopping):
        """Your app stays in front, so its menus stay open. False when the card could not be drawn."""
        self.card.ask(question)
        end = time.monotonic() + SILENCE
        while self.card.works and not question.done and not stopping.is_set() and time.monotonic() < end:
            time.sleep(0.05)
        if self.card.works:
            question.put(None)
            self.card.close()
            time.sleep(0.1)  # your click on the card does not mean that you are using the mouse yourself
        return self.card.works

    @staticmethod
    def _ask_in_a_window(question, stopping):
        window, end = dialogs.start(question), time.monotonic() + SILENCE + 30
        while window.poll() is None and not question.done and not stopping.is_set() and time.monotonic() < end:
            time.sleep(0.05)
        if window.poll() is None:
            window.kill()  # this also closes it on screen
            window.wait()
            question.put(None)
        else:
            question.put(dialogs.answer(question, window))
        time.sleep(0.3)  # until your app is in front again
