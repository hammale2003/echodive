"""Watches you do a task and writes it down as named steps for a Lesson.

It keeps button names, shortcuts, and the final text of the fields you filled in. The
text is read from the field, so single keys are never recorded. Password fields and
password apps are skipped.
"""

import os
import queue
import threading
import time

from ..core.gate import private
from ..core.screen import FIELDS
from . import ax
from .keyboard import MODS, NAMED
from .sonar import ROLES, front_window, name_of

COMMAND = MODS["cmd"] | MODS["ctrl"]
STEPS = {NAMED[k] for k in ("enter", "tab", "escape", "up", "down", "left", "right", "pageup", "pagedown")}
SWITCHERS = ("cmd+tab", "cmd+shift+tab", "cmd+space")  # the app that comes to the front is what counts


class Witness:
    def __init__(self, lesson, keyboard):
        self.lesson, self.keyboard = lesson, keyboard
        self.queue, self.field, self.searching = queue.Queue(), None, False
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def saw(self, *what):
        """Called for every click and key, so it must return at once."""
        self.queue.put(what)

    def finish(self):
        self.queue.put(None)
        self.thread.join(timeout=3)

    def _work(self):
        while (what := self.queue.get()) is not None:
            try:
                self.handle(*what)
            except Exception as e:
                print("lesson:", e)
        self._close_field()

    def handle(self, kind, *args):
        app = front_window()[1]
        if kind == "key":
            self._key(app, *args)
            return
        el, pid = ax.at(*args)
        if pid == os.getpid():
            return  # our own menu
        self._close_field()
        self.searching = False
        if private(app) or kind != "click":
            self.lesson.unclear(app)
            return
        role, label = self._named(el)
        if role is None:
            self.lesson.unclear(app)
        else:
            self.lesson.click(app, label, field=role in FIELDS)

    @staticmethod
    def _named(el):
        """The button itself, not the picture or text inside it."""
        for _ in range(6):
            if el is None:
                break
            a = ax.read(el)
            if a.get("AXRole") in ROLES:
                return ROLES[a["AXRole"]], name_of(a)
            el = ax.get(el, "AXParent")
        return None, ""

    def _key(self, app, code, flags):
        combo = self.keyboard.name(code, flags) if flags & COMMAND or code in STEPS else ""
        if (flags & COMMAND or code in STEPS) and combo != "cmd+v":  # pasting is a way of typing
            if combo in SWITCHERS:
                self._close_field()
                self.searching = combo == "cmd+space"
            elif self.searching:
                self.searching = code not in STEPS
            else:
                self._close_field()
                self.lesson.press(app, combo) if combo else self.lesson.unclear(app)
            return
        if self.searching:
            return
        if self.field is None:
            self._open_field(app)
        if self.queue.empty():
            time.sleep(0.03)  # let the letter arrive before reading the field
            self._read_field()

    def _open_field(self, app):
        pid = front_window()[0]
        el = ax.get(ax.app(pid), "AXFocusedUIElement") if pid is not None else None
        a = ax.read(el) if el is not None else {}
        hidden = private(app) or a.get("AXSubrole") == "AXSecureTextField" or ROLES.get(a.get("AXRole")) not in FIELDS
        before = "" if hidden else self._value(el)
        self.field = {"app": app, "el": el, "label": name_of(a), "hidden": hidden, "text": before}
        self.field["before"] = before if len(before) > 1 else ""

    @staticmethod
    def _value(el):
        value = ax.get(el, "AXValue")
        return value[:2000] if isinstance(value, str) else ""

    def _read_field(self):
        f = self.field
        if f and not f["hidden"]:
            # An emptied field means it was just sent, so keep what was there.
            f["text"] = self._value(f["el"]) or f["text"]

    def _close_field(self):
        self._read_field()
        f, self.field = self.field, None
        if f is None:
            return
        if f["hidden"]:
            self.lesson.unclear(f["app"])
        else:
            self.lesson.type(f["app"], f["label"], f["text"].removeprefix(f["before"]))
