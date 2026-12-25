"""The question before something that cannot be undone: a small card at the top of your screen, with No and Yes. Your
app stays in front, so nothing that it opened closes, and you may as well say it. `ask` and `close` work from any
thread."""

import time

from AppKit import (
    NSColor,
    NSFont,
    NSMakeRect,
    NSPanel,
    NSPointInRect,
    NSScreen,
    NSTextAlignmentCenter,
    NSTextField,
    NSView,
)
from PyObjCTools import AppHelper

from .overlay import CARD, KEEPS_YOUR_APP_IN_FRONT, WHITE, _rgb, _window

WIDE, EDGE, GAP, BELOW_THE_PILL = 380, 18, 6, 46  # points
CHOICE, YES, NO = (92, 30), (0x1F8FFF, 1.0), (WHITE, 0.16)
SETTLES = 0.4  # seconds. A click so soon was meant for what is under the card


class EchodiveChoice(NSView):
    def acceptsFirstMouse_(self, _event):
        return True

    def mouseUp_(self, event):
        if NSPointInRect(self.convertPoint_fromView_(event.locationInWindow(), None), self.bounds()):
            self.chosen()

    def accessibilityPerformPress(self):
        self.chosen()
        return True


def parts(question):
    """What it wants to do, where and why, and the words that go out."""
    d = question.details
    if not d:
        first, _, rest = question.text.partition("\n\n")
        return first, rest, ""
    why = "" if d["why"].startswith("the button says") else f". {d['why'][:1].upper()}{d['why'][1:]}"
    return f"{d['what']}?", f"In {d['app']}{why}", "\n".join(f"“{text}”" for text in d["written"])


class Card:
    def __init__(self):
        self.window, self.question, self.since = None, None, 0.0
        self.works = True  # else the question is asked in a window of macOS

    def ask(self, question):
        AppHelper.callAfter(self._show, question)

    def close(self):
        AppHelper.callAfter(self._hide)

    def _show(self, question):
        if question.done:
            return
        try:
            self._lay_out(question)
            self.window.orderFrontRegardless()
        except Exception as e:
            print("card:", e, flush=True)
            self.works = False

    def _hide(self):
        self.question = None
        if self.window:
            self.window.orderOut_(None)

    def _choose(self, answer):
        if self.question and time.monotonic() - self.since > SETTLES:
            self.question.put(answer)
            self._hide()

    def _lay_out(self, question):
        self.question, self.since = question, time.monotonic()
        self.window = self.window or self._build()
        inside = self.window.contentView()
        for view in list(inside.subviews()):
            view.removeFromSuperview()
        title, about, written = parts(question)
        lines = [
            _text(title, 15, 1.0, 3, bold=True),
            about and _text(about, 12, 0.68, 6),
            written and _text(written, 13, 0.92, 6),
        ]
        lines = [line for line in lines if line]
        high = 2 * EDGE + sum(line.frame().size.height + GAP for line in lines) + 2 * GAP + CHOICE[1]
        y = high - EDGE
        for line in lines:  # macOS counts from the bottom up
            y -= line.frame().size.height
            line.setFrameOrigin_((EDGE, y))
            inside.addSubview_(line)
            y -= GAP
        for n, (name, look, answer) in enumerate((("Yes", YES, True), ("No", NO, False))):
            x = WIDE - EDGE - CHOICE[0] - n * (CHOICE[0] + 10)
            inside.addSubview_(self._choice(name, look, answer, NSMakeRect(x, EDGE, *CHOICE)))
        area = NSScreen.mainScreen().visibleFrame()
        left, top = area.origin.x + (area.size.width - WIDE) / 2, area.origin.y + area.size.height - BELOW_THE_PILL
        self.window.setFrame_display_(NSMakeRect(left, top - high, WIDE, high), True)

    def _choice(self, name, look, answer, box):
        view = EchodiveChoice.alloc().initWithFrame_(box)
        view.setWantsLayer_(True)
        view.layer().setCornerRadius_(8)
        view.layer().setBackgroundColor_(_rgb(*look))
        view.chosen = lambda: self._choose(answer)
        view.setAccessibilityElement_(True)
        view.setAccessibilityRole_("AXButton")
        view.setAccessibilityLabel_(name)
        word = _text(name, 13, 1.0, 1, bold=True, wide=box.size.width)
        word.setAlignment_(NSTextAlignmentCenter)
        word.setFrameOrigin_((0, (box.size.height - word.frame().size.height) / 2))
        view.addSubview_(word)
        return view

    @staticmethod
    def _build():
        window = _window(16, NSPanel, KEEPS_YOUR_APP_IN_FRONT)
        window.setIgnoresMouseEvents_(False)
        window.setHidesOnDeactivate_(False)
        window.setBecomesKeyOnlyIfNeeded_(True)
        window.setHasShadow_(True)
        layer = window.contentView().layer()
        layer.setBackgroundColor_(_rgb(CARD, 0.96))
        layer.setBorderWidth_(0.75)
        layer.setBorderColor_(_rgb(WHITE, 0.22))
        return window


def _text(words, size, white, most, bold=False, wide=WIDE - 2 * EDGE):
    label = NSTextField.wrappingLabelWithString_(words)
    label.setSelectable_(False)
    label.setFont_(NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size))
    label.setTextColor_(NSColor.colorWithWhite_alpha_(1.0, white))
    label.setMaximumNumberOfLines_(most)
    label.cell().setTruncatesLastVisibleLine_(True)
    label.setPreferredMaxLayoutWidth_(wide)
    label.setFrameSize_((wide, label.intrinsicContentSize().height))
    return label
