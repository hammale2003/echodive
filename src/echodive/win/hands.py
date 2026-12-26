"""Hands: click, type, correct, slide, press, scroll and open on a real PC.

An app presses its own buttons when Windows lets it, so your mouse stays where it is. Only what cannot do that gets a
real click."""

import contextlib
import os
import re
import subprocess
import threading
import time

from .. import system
from ..core.gate import ONE_LINE, is_chat, joins
from ..core.layout import inside
from ..core.screen import FIELDS, PLACES, Element, is_in
from ..core.text import clean
from ..core.words import nearest, number, only_place, same_words, value_of
from . import api, apps, eyes, keys, uia
from .computer import language_name
from .sonar import ASKS, DIALOG, SO_MUCH_MEMORY, WEB, Sonar, name_of, shown, under

APP_OPENS, APP_DRAWS, PAGE_DRAWS = 15.0, 0.4, 1.0  # seconds. The first time after a start, a PC needs long
APP_QUITS = {"open": 5.0, "asks": 1.0, "closed": 0.5}  # seconds after which an app that was closed will not do more
NO_WINDOW = 1.5  # seconds before another window that came to the front is taken as the app that was opened
CHANGES, AFTER_A_CHANGE = 0.4, 0.06  # how long to wait for a window to answer a press, and then to draw it
SLIDES, STEPS = 0.7, 40  # seconds that a slider may need to say its new value, and the most small steps to it
SCROLLS, A_NOTCH = 0.7, 100  # the part of a list that goes by in one scroll, and pixels for one step of the wheel
DEEP = 40  # things inside each other, from a word on a page to what scrolls it
A_FEW = 8  # and from the button of a question to the box of it
AT_ONCE = 16  # letters that are typed together
MOST_MARKED = 2000  # characters of the words that you marked
SILENCE = 60  # seconds without an answer to a question. That is a no
REST = 1.2  # seconds without your mouse and your keys before Echodive uses them
OLD = ("Win32", "WinForm", "WPF", "")  # what draws a field in which Enter makes a new line
CANNOT_MARK = "the app does not let me mark these words. Write all of the text again: replace NUMBER all with"
AS_ADMINISTRATOR = "that app runs as administrator, and Windows lets no other program touch it. Do this one yourself"


class WinHands:
    def __init__(self, cfg, halo=None):
        self.cfg, self.halo = cfg, halo
        self.sonar = Sonar()
        self.drawn = self.answered = self.looked = 0.0
        self.card = None  # where the app shows its questions
        self.before = None  # signs of the window just before the last press
        self.stopping = threading.Event()  # that of the move under way
        self.clicked, self.marked = None, False  # what we clicked last, and is all the text in a field marked
        self.rich = 0  # the field that we are in, when it takes a whole text better than letters

    # eyes
    def look(self):
        time.sleep(max(0.0, self.drawn - time.monotonic()))  # what just opened is not readable at once
        screen, self.looked = self.sonar.look(), time.monotonic()
        return screen

    def picture(self, screen):
        """What this window looks like now, or None."""
        return None if screen.hidden or not _is_in_front(screen) else eyes.picture(screen)

    def close_up(self, screen, el):
        """What one thing in this window looks like now, to see whether a press changed it."""
        if screen.hidden or el.secure or min(el.rect[2:]) < 1 or not _is_in_front(screen):
            return b""
        return eyes.close_up(el.rect)

    @staticmethod
    def words(screen):
        """The words of a window that Windows cannot describe. Nothing reads them from a picture here yet."""
        return []

    def read(self, screen):
        """All the text of the window, also what is scrolled away."""
        return self.sonar.read(screen)

    def what_is_at(self, screen, at, called=""):
        """The thing at a point of the screen. A button of the map keeps its number. Anything else is a place, whose
        name is what the model calls it. What Windows says stands beside it, because the gate looks at both."""
        with self._aside():
            window = api.window_at(*at)
            if window not in (None, screen.window.id) and api.owner_of(window) != screen.pid:
                raise RuntimeError("another app covers that place")
            parts = [found] if (found := uia.thing_at(*at)) else []
        while parts and len(parts) < 5 and (up := uia.holder(parts[-1])):
            parts.append(up)
        near = [e for e in screen.elements if e.ref is not None and e.role not in FIELDS and is_in(e.rect, at)]
        for part in parts:
            if mine := next((e for e in near if uia.same(e.ref, part)), None):
                return mine
        said = next((name for part in parts[:3] if (name := name_of(part))), "")
        label, *others = dict.fromkeys(name for name in (called, said) if name) or [""]
        x, y = at
        place = Element(0, "place", label, rect=(x - 4, y - 4, 8, 8), also=" / ".join(others))
        place.under = parts[0] if parts else None
        return place

    def _focused(self, screen):
        """What gets the keys in this window, or None. While you write in the bar of Echodive, that is the bar."""
        if not _is_in_front(screen):
            return None
        if screen.window and not api.is_on_top(screen.window.id):
            self.wait_for_owner(self.stopping)
            api.to_front(screen.window.id)
        return uia.focused()

    def cursor(self, screen):
        """The thing that gets the keys now, or None. Some are not on the map, such as a page that is drawn."""
        focused = self._focused(screen)
        if focused is None:
            return None
        around = [focused]
        while len(around) < 4 and (up := uia.holder(around[-1])):
            around.append(up)
        for e in screen.elements:
            if e.ref is not None and e.role in FIELDS and any(uia.same(e.ref, part) for part in around):
                return e
        place = Element(0, "place", name_of(focused) or "the place of the cursor", ref=focused, cursor=True)
        place.rect, place.secure = focused.box, focused.secret
        if not place.secure and focused.kind in ("Edit", "Document", "ComboBox") and uia.can_write(focused):
            place.role, place.text = "textarea", uia.text(focused)
        return place

    @staticmethod
    def same_window(screen):
        """Is it still in front, and with the same title?"""
        window = api.front()
        return bool(window and screen.window) and window.id == screen.window.id and window.title == screen.window.title

    def still_there(self, el):
        if el.ref is None:
            x, y, w, h = el.rect
            with self._aside():
                return el.under is None or uia.same(uia.thing_at(x + w / 2, y + h / 2), el.under)
        now = uia.again(el.ref)
        if now is None or el.id >= PLACES:  # the place of the cursor
            return now is not None and now.focused
        return any(now.box) and (now.kind, _lasting(now.name)) == (el.ref.kind, _lasting(el.ref.name))

    @staticmethod
    def commands(screen):
        """What is in a menu can only be read while it is open."""
        return []

    @staticmethod
    def keys_of(el):
        """The shortcut that the app itself gives a command, or an empty string. Not the letter that chooses it in its
        open menu: alt+d is Delete in one, and the address of a page elsewhere."""
        return keys.told(el.ref.keys) if el.ref is not None else ""

    # hands
    def point(self, el, says=""):
        """Show what is meant. Returns where it is now and how long that takes. `says`: a sentence about it."""
        now = uia.again(el.ref) if el.ref is not None else None
        box = shown(now.box if now and any(now.box) else None, el.frame) or el.rect
        return box, self.halo.show(box, el.name, says=says) if self.halo else 0.0

    def says(self, text):
        """A sentence that is about no place."""
        if self.halo:
            self.halo.says(text)

    def meant(self, screen):
        """What "this" may be: the point under your own mouse when it is in this window, and the words you marked."""
        if screen.hidden or screen.window is None:
            return None, ""
        at = api.pointer()
        mouse = at if api.window_at(*at) == screen.window.id else None
        focused = self._focused(screen)
        if focused is None or focused.secret:
            return mouse, ""
        return mouse, (uia.marked(focused) or "").strip()[:MOST_MARKED]

    def idle(self):
        """Seconds since you used the mouse or the keyboard."""
        last = api.last_used()
        return time.monotonic() - (last if last > self.answered else 0.0)

    def point_at_nothing(self):
        """What it pointed at will not be pressed."""
        if self.halo:
            self.halo.leave()

    def click(self, screen, el, how="click"):
        """how: "click", "double" or "right"."""
        if how == "click" and el.role in ("row", "cell"):  # not the empty space beside the link in it
            named = (e for e in screen.elements if e.role in ("link", "button") and e.label == el.label)
            el = next((e for e in named if inside(e.rect, el.rect)), el)
        _bring_front(screen)
        box = self._point_at(el)
        self.marked, self.clicked = False, el.ref
        self.before = self.signs()
        self._let_you_read(el)
        if (way := _by_itself(el, how)) and (pressed := uia.press(el.ref, way)):
            self._pressed()
            return pressed
        self.wait_for_owner(self.stopping)  # from here your own mouse is needed
        if self.stopping.is_set():
            raise RuntimeError("stopped")
        with self._aside():
            api.move(*self._free_point(screen, el, box))
            time.sleep(0.03)  # some things only become buttons when the mouse comes
            for _ in (1, 2) if how == "double" else (1,):
                for event in api.RIGHT if how == "right" else api.LEFT:
                    api.mouse(event)
                    time.sleep(0.02)
        self._pressed()
        return True

    def _let_you_read(self, el):
        """Chrome ignores the first moment of a question, without a word, so that nobody agrees by accident."""
        early = self.looked + api.user32.GetDoubleClickTime() / 1000 + 0.05 - time.monotonic()
        if early > 0 and _is_an_answer(el) and self.stopping.wait(early):
            raise RuntimeError("stopped")

    def drag(self, screen, el, onto):
        self.wait_for_owner(self.stopping)
        if self.stopping.is_set():
            raise RuntimeError("stopped")
        with self._aside():
            start = end = self._free_point(screen, el, self._point_at(el))
            api.move(*start)
            api.mouse(api.LEFT[0])
            try:
                to = self._free_point(screen, onto, self._point_at(onto))
                for n in range(1, 11):  # in small steps, or the app does not see a drag
                    api.move(start[0] + (to[0] - start[0]) * n / 10, start[1] + (to[1] - start[1]) * n / 10)
                    time.sleep(0.02)
                end = to
            finally:
                api.move(*end)  # put it back when it cannot get there
                api.mouse(api.LEFT[1])
        self._pressed()

    def _point_at(self, el):
        """You see what is meant before anything is pressed."""
        box, travel = self.point(el)
        time.sleep(travel)
        return box

    def _pressed(self):
        if self.halo:
            self.halo.pressed()

    def _aside(self):
        """The bar of Echodive lets the mouse through: it may stand in front of the button."""
        return self.card.aside() if self.card else contextlib.nullcontext()

    @staticmethod
    def _free_point(screen, el, box):
        _bring_front(screen)
        at = under(el, screen, box)
        if at is None:
            raise RuntimeError("something covers that button")
        return at

    def set(self, screen, el, to):
        """Move a slider, whatever it slides: a video, the sound, a colour. Returns what it says then. Some take a
        value, some only a click on their line or small steps, so what it says decides whether that worked."""
        wanted = value_of(to, _value(el), el.limits)
        _bring_front(screen)
        box, _ = self.point(el)
        spot = _spot_of(el, box, wanted)
        far = el.limits[1] - el.limits[0] if el.limits else 100
        near = max(far / max(box[2], box[3], 60) * 1.5, 1.01 if far > 20 else 0)  # as fine as a mouse can be
        took = "RangeValue" in el.ref.can and uia.put(el.ref, float(wanted))
        if not (took and _gets_to(el, wanted, near, SLIDES / 2)):
            if self._slide(screen, el, spot):
                _gets_to(el, wanted, near, SLIDES)
            self._step(screen, el, wanted, near)
        self._pressed()
        now = _value(el)
        if now is not None and abs(now - wanted) > near * 3:  # a video goes on playing
            raise RuntimeError(f"it is at {number(now)} now, and not at {number(wanted)}")
        said = clean(getattr(uia.again(el.ref), "value", ""), 60)
        return said if re.search(r"[^\d.,\s]", said) else number(wanted if now is None else now)

    def _slide(self, screen, el, spot):
        """Click on its line, where that value is. False when there is no line to click on: the one of the sound of a
        video is folded away until the mouse comes."""
        if not el.limits or min(el.rect[2:]) <= 1:
            return False
        self.wait_for_owner(self.stopping)
        if self.stopping.is_set():
            raise RuntimeError("stopped")
        with self._aside():
            at = under(el, screen, spot)
            if at is None:
                return False
            api.move(*at)
            time.sleep(0.15)  # the line of a video only comes when the mouse does
            for event in api.LEFT:
                api.mouse(event)
        return True

    def _step(self, screen, el, wanted, near):
        """With the arrows, as long as that brings it nearer."""
        now = _value(el)
        if now is None or abs(now - wanted) <= near or not uia.focus(el.ref):
            return
        for _ in range(STEPS):
            if abs(now - wanted) <= near or self.stopping.is_set():
                return
            forward, back = ("right", "left") if now < wanted else ("left", "right")
            self.press(screen, forward)
            end = time.monotonic() + SLIDES / 2
            while (after := _value(el)) == now and time.monotonic() < end:  # some answer late
                time.sleep(0.02)
            if after is None or after == now:
                return
            if abs(after - wanted) >= abs(now - wanted):
                self.press(screen, back)
                return
            now = after

    def type(self, screen, el, text, top=False):
        """`top`: before what is there, such as your signature under a mail. A place without a number is where the
        cursor is already, so nothing is clicked."""
        there = self._go_in(screen, el)
        marked, kept = there and self.marked, there and not uia.same(self.clicked, el.ref)  # you put the cursor there
        if el.role != "place" and not marked:
            text = self._place(screen, el, text, kept, top)
        self._write(screen, el, text)

    def replace(self, screen, el, old, new):
        """Correct some words of a text, or all of it. What stays is not touched, so it keeps its form and its links."""
        self._go_in(screen, el)
        there = uia.text(el.ref) if el.ref is not None else ""
        start, length = only_place(there, old) if old else (0, len(there))
        if there and not (_mark(el.ref, there, start, length) if old else _mark_all(el.ref, there)):
            if old:
                raise RuntimeError(CANNOT_MARK)
            self.press(screen, "ctrl+a")
        if new:
            self._write(screen, el, new)
        elif there:
            self.press(screen, "delete")
        self.marked, self.clicked = False, el.ref  # the cursor stands there because of us: what comes next goes behind

    def _go_in(self, screen, el):
        """Put the cursor in a field. True when it was there already."""
        _bring_front(screen)
        now = uia.again(el.ref) if el.ref is not None else None
        there = bool(now and now.focused)
        if el.role != "place" and not there and not (el.ref is not None and uia.focus(el.ref)):
            self.click(screen, el)
            time.sleep(0.15)
        else:
            self._point_at(el)
        focused = uia.focused()
        if focused is not None and focused.secret:
            raise RuntimeError("a password field has the focus")
        self.rich = focused.window if focused and api.is_rich(focused.window) and uia.can_write(focused) else 0
        return there

    def _place(self, screen, el, text, kept, top=False):
        """Mark what will be replaced, or go behind what is there (see gate.joins). In a longer text, a cursor that
        you put somewhere stays there: `kept`. Returns what has to be typed."""
        there = uia.text(el.ref) if el.ref is not None else ""
        if not there:
            return text
        if top:
            self.press(screen, "ctrl+home")
            return text
        behind = joins(screen.app, el, there, text)
        if behind is None:
            if not _mark_all(el.ref, there):
                self.press(screen, "ctrl+a")
            return text
        if el.role in ONE_LINE or not kept:
            self.press(screen, "end" if el.role in ONE_LINE else "ctrl+end")
        return behind

    def _write(self, screen, el, text):
        self.marked, self.clicked = False, None
        lines = uia.flat(text).split("\n")
        if el.role in ONE_LINE:
            lines = [" ".join(line.strip() for line in lines if line.strip())] if len(lines) > 1 else lines
        if self.rich:  # the Notepad of Windows 11 mixes up letters that come as fast as ours
            if not api.put_in(self.rich, "\n".join(lines)):
                raise RuntimeError("the app does not answer")
            return self._pressed()
        for n, line in enumerate(lines):
            if n:
                self.press(screen, _new_line(screen, el))
            for at in range(0, len(line), AT_ONCE):
                if self.stopping.is_set():
                    raise RuntimeError("stopped")
                if screen.window and not api.is_on_top(screen.window.id):
                    raise RuntimeError("another window came to the front")
                api.write(line[at : at + AT_ONCE])
                time.sleep(0.01)
        window = api.front()  # the last letters may have gone to one that came meanwhile
        if screen.window and window and window.pid != screen.window.pid and apps.own_name(window) != screen.app:
            raise RuntimeError("another window came to the front")
        self._pressed()

    @staticmethod
    def still_writes_in(screen, el):
        """Do the keys go to this field? When Windows cannot say, the answer is no."""
        focused = uia.focused() if el.ref is not None and _is_in_front(screen) else None
        return focused is not None and (uia.same(focused, el.ref) or uia.holds(el.ref, focused))

    def press(self, screen, combo):
        codes = keys.find(combo)
        self.marked, self.clicked = combo == "ctrl+a", None
        _bring_front(screen)
        api.press(codes)
        time.sleep(0.02)

    def scroll(self, screen, way, el=None):
        """A list moves by itself when Windows lets it. Else what is under the mouse goes by, so it goes there."""
        _bring_front(screen)
        lists = [e.frame for e in ([el] if el else screen.elements) if e.frame]
        box = max(lists, key=lambda box: box[2] * box[3], default=el.rect if el else screen.bounds)
        x, y, w, h = shown(box, screen.bounds) or box
        middle, sign = (x + w / 2, y + h / 2), 1 if way == "down" else -1
        with self._aside():
            part = el.ref if el and el.ref is not None else uia.thing_at(*middle)
        for _ in range(DEEP):
            if part is None:
                break
            if uia.scroll(part, sign * SCROLLS):
                return
            part = uia.holder(part)
        self.wait_for_owner(self.stopping)
        with self._aside():
            api.move(*middle)
            for _ in range(max(1, round(h * SCROLLS / (A_NOTCH * api.scale(screen.window.id))))):
                api.mouse(api.WHEEL, -sign * api.NOTCH)
                time.sleep(0.02)

    @staticmethod
    def language(text):
        """In which language is this? "French", or an empty string."""
        return language_name(text)

    @staticmethod
    def app_names():
        return list(apps.installed())

    @staticmethod
    def app_name(text, exact=False):
        """The app you mean, or None: "note" and "Calendrier" become the names in the Start menu."""
        return apps.named(text, exact)

    def open(self, target):
        """An app that has a window already comes to the front with it."""
        if "://" in target:  # in the browser you are looking at, else in your usual one
            window = api.front()
            if window and apps.is_browser(window.pid):
                subprocess.Popen([api.exe_of(window.pid), target], close_fds=True)
            else:
                _start(target, target)
            self.drawn = time.monotonic() + PAGE_DRAWS
            return
        known, before = {window.id for window in api.windows()}, api.front()
        if target.startswith(system.WINDOWS.settings):
            _start(target, target)
            target = self.app_name("Settings", exact=True) or target
        elif not any(api.to_front(window.id) for window in apps.open_as(target) if not window.away):
            _start(target, apps.BY_ID + apps.id_of(target))
        start = time.monotonic()
        while not self._came(target, known, before, time.monotonic() - start > NO_WINDOW):
            if time.monotonic() - start > APP_OPENS or self.stopping.is_set():  # what comes next was meant for it
                raise RuntimeError(f"{target} has no window yet")
            time.sleep(0.05)
        self.drawn = time.monotonic() + APP_DRAWS

    @staticmethod
    def _came(target, known, before, late):
        """Is the window of this app in front? `late`: then another one that came to the front is taken for it. The
        Command Prompt opens in the Terminal, also as one more tab in it."""
        window = api.front()
        if window and apps.own_name(window) == target:
            return True
        if not late:
            return False
        if window and (window.id not in known or before is None or window.id != before.id):
            return True
        if window and window.title != before.title and apps.is_terminal(window):
            return True
        new = [w for w in api.windows() if w.id not in known and not w.aside and min(w.box[2:]) > api.AN_ICON]
        for behind in [*[w for w in apps.open_as(target) if not w.away], *new][:1]:  # Windows left it there
            api.to_front(behind.id)
        return False

    @staticmethod
    def quit(target):
        """Close its windows as their own buttons do it, so the app saves or asks what it has to. Returns when they are
        gone, and what to say when there was nothing to close."""
        found = apps.open_as(target)
        if not found:
            return f"{target} was not open"
        pids = {window.pid for window in found}
        if pids & api.we_run_in():
            raise RuntimeError(f"Echodive runs in {target} and would end with it. Quit that one yourself")
        if not all(map(api.may_touch, pids)):
            raise RuntimeError(AS_ADMINISTRATOR)
        before, state, since = _windows_of(pids), "", time.monotonic()
        for window in found:
            api.close(window.id)
        while time.monotonic() - since <= APP_QUITS.get(state, 1):
            time.sleep(0.03)
            there, last = _windows_of(pids), state
            state = "asks" if there - before else "open" if there & {window.id for window in found} else "closed"
            since = since if state == last else time.monotonic()
        if state != "closed":
            raise RuntimeError(f"{target} is still open. It may be asking you something")
        return None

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
        window = api.front()
        if window is None or apps.is_private(window):
            return (window and window.id,)
        focused = uia.focused()
        return (
            window.id, window.title, window.box, len(api.above(window)), api.state(window.id),
            (focused.kind, focused.name, focused.chosen, focused.toggled) if focused else None,
        )  # fmt: skip

    # you
    def wait_for_owner(self, stopping, el=None):
        """While you use the mouse or keyboard, Echodive waits its turn. Not for a button that the app can press
        by itself: that needs neither of them."""
        self.stopping = stopping
        if el is not None and _by_itself(el):
            return
        while self.idle() < REST and not stopping.is_set():
            time.sleep(0.05)

    def ask(self, question, stopping):
        """Show the question until it is answered here, or until Esc Esc. Without the bar nobody can answer."""
        if self.card:
            self.card.ask(question)
            end = time.monotonic() + SILENCE
            while self.card.works and not question.done and not stopping.is_set() and time.monotonic() < end:
                time.sleep(0.05)
        question.put(None)
        if self.card:
            self.card.close()
            time.sleep(0.1)
        self.answered = time.monotonic()  # your click on the bar does not mean that you are using the mouse yourself


def _is_in_front(screen):
    """Is it still the one that we looked at, or still only the desktop?"""
    window = api.front()
    return (window and window.id) == (screen.window and screen.window.id)


def _windows_of(pids):
    """The windows of these programs that you could work in, also when they are only in the taskbar."""
    return {window.id for window in api.windows(folded=True) if window.pid in pids and not window.away}


def _bring_front(screen):
    """Keys go to the front window, so refuse when it is not the one we looked at."""
    if not _is_in_front(screen):
        raise RuntimeError("another window came to the front")
    if screen.window is None:
        return
    if not api.may_touch(api.owner_of(screen.window.id)):
        raise RuntimeError(AS_ADMINISTRATOR)
    if not api.to_front(screen.window.id):
        raise RuntimeError("Windows does not bring that window to the front")


def _start(name, target):
    try:
        os.startfile(target)
    except OSError as e:
        raise RuntimeError(f"cannot open {name}") from e


def _lasting(name):
    """The name of a tab without the memory that it uses, which changes all the time."""
    return SO_MUCH_MEMORY.sub("", name)


def _is_an_answer(el):
    """Is it in a box in which Chrome, or an app that is made of it, asks something?"""
    node = el.ref
    for _ in range(A_FEW):
        if node is None or node.toolkit != "Chrome":
            return False
        if node.aria in ASKS:
            return True
        node = uia.holder(node)
    return False


def _by_itself(el, how="click"):
    """The way in which the app presses this itself (see uia.PRESSES), or an empty string when only a real mouse can."""
    node = el.ref
    if node is None or how == "right" or el.role in (*FIELDS, "slider", "place"):
        return ""
    can, files = node.can, node.toolkit == "DirectUI"
    if how == "double":
        return "Invoke" if files and "Invoke" in can else ""
    if el.role == "row":
        ways = ("Select",) if files else ("Invoke", "Select") if node.toolkit not in ("Win32", *WEB) else ("Invoke",)
    elif el.role == "radio":
        ways = ("Select", "Invoke")
    elif el.role in ("menu", "menuitem", "popup"):
        ways = ("Expand", "Collapse", "Toggle", "Invoke") if node.toolkit not in WEB else ("Invoke",)
    else:
        ways = ("Invoke", "Toggle", "Expand", "Collapse")
    folds = {"Expand": node.opened == uia.FOLDED, "Collapse": node.opened == uia.UNFOLDED}
    return next((way for way in ways if uia.PRESSES[way] in can and folds.get(way, True)), "")


def _value(el):
    now = uia.again(el.ref) if el.ref is not None else None
    return now.at if now and "RangeValue" in now.can else None


def _spot_of(el, box, wanted):
    """The small box on the line of a slider where a value is. High ones begin at the bottom."""
    if not el.limits:
        return box
    x, y, w, h = box
    part = (wanted - el.limits[0]) / (el.limits[1] - el.limits[0])
    along = min(max((w if w >= h else h) * part, 1), max(w, h) - 1)
    right, down = (along, h / 2) if w >= h else (w / 2, h - along)
    return x + right - 1, y + down - 1, 2, 2


def _gets_to(el, wanted, near, seconds):
    end = time.monotonic() + seconds
    while (now := _value(el)) is not None and time.monotonic() < end:
        if abs(now - wanted) <= near:
            return True
        time.sleep(0.03)
    return False


def _new_line(screen, el):
    """The keys that make a new line and send nothing: with shift in a page and in what is made like one, and with ctrl
    in a small window, where Enter alone presses its button."""
    if el.ref is None or el.ref.toolkit not in OLD or is_chat(screen.app):
        return "shift+enter"
    return "ctrl+enter" if screen.window.kind == DIALOG else "enter"


def _mark_all(node, text):
    got = uia.mark(node)
    return bool(got) and same_words(got, text)


def _mark(node, text, start, length):
    """Mark these words, and look whether it really is them. Apps count new lines, pictures and links in ways of their
    own. Then what is marked tells how far off it is, and the next try is right."""
    words = text[start : start + length]
    if (got := uia.mark(node, words, text[:start])) and same_words(got, words):
        return True
    at = start
    for _ in range(4):
        got = uia.mark_between(node, at, length)
        if got and same_words(got, words):
            return True
        where = nearest(text, got, start) if got else None
        if where in (None, start):
            break
        at += start - where
    return False
