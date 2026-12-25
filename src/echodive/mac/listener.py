"""Watches your keyboard and mouse, to obey shortcuts and to stay out of your way.

It only listens. Nothing you type is stored, and your input is never delayed.
"""

import threading
import time

import Quartz as Q

from .chords import ALT, CMD, CTRL, TALK, Chords
from .hands import MARK

FLAGS = {CTRL: Q.kCGEventFlagMaskControl, ALT: Q.kCGEventFlagMaskAlternate,
         CMD: Q.kCGEventFlagMaskCommand, "shift": Q.kCGEventFlagMaskShift}  # fmt: skip
MOUSE = (Q.kCGEventMouseMoved, Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseDragged,
         Q.kCGEventRightMouseDown, Q.kCGEventScrollWheel)  # fmt: skip
ESCAPE = 53


class Listener:
    def __init__(self, on_event, on_activity):
        self.on_event, self.on_activity = on_event, on_activity
        self.chords, self.tap = Chords(), None
        self.witness = None  # set during a lesson

    def start(self):
        """False when macOS has not given permission yet."""
        mask = 0
        for kind in (*MOUSE, Q.kCGEventKeyDown, Q.kCGEventFlagsChanged):
            mask |= Q.CGEventMaskBit(kind)
        self.tap = Q.CGEventTapCreate(
            Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap, Q.kCGEventTapOptionListenOnly,
            mask, self._seen, None,
        )  # fmt: skip
        if self.tap is None:
            return False
        threading.Thread(target=self._loop, daemon=True).start()
        return True

    def _loop(self):
        source = Q.CFMachPortCreateRunLoopSource(None, self.tap, 0)
        Q.CFRunLoopAddSource(Q.CFRunLoopGetCurrent(), source, Q.kCFRunLoopCommonModes)
        Q.CGEventTapEnable(self.tap, True)
        Q.CFRunLoopRun()

    def _seen(self, proxy, kind, event, info):
        if kind in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
            Q.CGEventTapEnable(self.tap, True)
            return event
        if Q.CGEventGetIntegerValueField(event, Q.kCGEventSourceUserData) == MARK:
            return event  # our own move
        now = time.monotonic()
        held = {n for n, bit in FLAGS.items() if Q.CGEventGetFlags(event) & bit}
        if kind != Q.kCGEventFlagsChanged or not held <= TALK:  # letting go of the talk keys is not work
            self.on_activity(now)
        if self.witness and kind in (Q.kCGEventLeftMouseDown, Q.kCGEventRightMouseDown):
            point = Q.CGEventGetLocation(event)
            self.witness.saw("click" if kind == Q.kCGEventLeftMouseDown else "other", point.x, point.y)
        if kind == Q.kCGEventFlagsChanged:
            self._tell(self.chords.modifiers(held, now))
            threading.Timer(Chords.HOLD + 0.02, self._tick).start()
        elif kind == Q.kCGEventKeyDown:
            code = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
            if self.witness:
                self.witness.saw("key", code, Q.CGEventGetFlags(event))
            if not Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventAutorepeat):
                self._tell(self.chords.key(code == ESCAPE, now))
        return event

    def _tick(self):
        self._tell(self.chords.tick(time.monotonic()))

    def _tell(self, event):
        if event in ("stop", "quiet"):
            self.on_event(event)  # at once, on this thread
        elif event:
            threading.Thread(target=self.on_event, args=(event,), daemon=True).start()
