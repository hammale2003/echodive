"""The card with a question. Needs macOS, and you see nothing: the window is real, but clear as air and far outside the
screen."""

import pytest

pytest.importorskip("AppKit")

from AppKit import NSEvent, NSLeftMouseDown, NSLeftMouseUp, NSTextField  # noqa: E402

from echodive.core.question import Question  # noqa: E402
from echodive.ui import card  # noqa: E402

SEND = {
    "what": "Send the message",
    "app": "WhatsApp, “Karim”",
    "why": "Enter may send a message here",
    "written": ["I am late", "Start without me"],
}


class Unseen:
    """A real window that remembers whether you would see it. One that is not shown at all gets no clicks."""

    def __init__(self, window):
        self.real, self.shown = window, False

    def __getattr__(self, name):
        return getattr(self.real, name)

    def orderFrontRegardless(self):
        self.shown = True
        self.real.setAlphaValue_(0)
        self.real.setFrameOrigin_((-9000, -9000))
        self.real.orderFrontRegardless()

    def orderOut_(self, _):
        self.shown = False
        self.real.orderOut_(None)


@pytest.fixture
def shown(monkeypatch):
    """Asks a question, and gives the card a second later."""
    build, clock = card.Card._build, [100.0]
    monkeypatch.setattr(card.Card, "_build", staticmethod(lambda: Unseen(build())))
    monkeypatch.setattr(card.AppHelper, "callAfter", lambda draw, *args: draw(*args))
    monkeypatch.setattr(card.time, "monotonic", lambda: clock[0])

    def ask(question, later=1.0):
        c = card.Card()
        c.ask(question)
        clock[0] += later
        cards.append(c)
        return c

    cards = []
    yield ask
    for c in cards:
        c.close()


def words(view):
    here = [str(view.stringValue())] if isinstance(view, NSTextField) else []
    return here + [text for inside in view.subviews() for text in words(inside)]


def button(c, name):
    return next(v for v in c.window.contentView().subviews() if v.accessibilityLabel() == name)


def test_it_says_what_goes_where(shown):
    c = shown(Question("confirm", "in one text", SEND))
    assert c.window.shown and words(c.window.contentView()) == [
        "Send the message?", "In WhatsApp, “Karim”. Enter may send a message here",
        "“I am late”\n“Start without me”", "Yes", "No",
    ]  # fmt: skip
    c.ask(Question("confirm", "x", dict(what="Click “Delete”", app="Mail", why="the button says “Delete”", written=[])))
    assert words(c.window.contentView()) == ["Click “Delete”?", "In Mail", "Yes", "No"]
    c.ask(Question("confirm", "Not sure\n\nWhat I saw: a list\n\nGo on?"))
    assert words(c.window.contentView())[:2] == ["Not sure", "What I saw: a list\n\nGo on?"]


def test_a_long_text_does_not_fill_the_screen(shown):
    c = shown(Question("confirm", "x", SEND | {"written": ["word " * 2000]}))
    size = c.window.frame().size
    assert size.width == card.WIDE and size.height < 300
    inside = c.window.contentView()
    assert all(v.frame().origin.y >= 0 and v.frame().origin.x >= 0 for v in inside.subviews())
    tops = [(v.frame().origin.y, v.frame().origin.y + v.frame().size.height) for v in inside.subviews()][:4]
    assert all(low >= high for (low, _), (_, high) in zip(tops, tops[1:], strict=False))  # nothing covers anything


@pytest.mark.parametrize("name, answer", [("Yes", True), ("No", False)])
def test_a_click_answers(shown, name, answer):
    question = Question("confirm", "x", SEND)
    c = shown(question)
    choice = button(c, name)
    assert choice.acceptsFirstMouse_(None)  # your app is in front, and one click is enough

    def mouse(kind, x, y):
        """Given to the window, as macOS does it, so that the window finds what is under it."""
        at = choice.convertPoint_toView_((x, y), None)
        c.window.sendEvent_(NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_(
            kind, at, 0, 0, c.window.windowNumber(), None, 0, 1, 0))  # fmt: skip

    middle = card.CHOICE[0] / 2, card.CHOICE[1] / 2  # where the word is
    mouse(NSLeftMouseDown, *middle)
    mouse(NSLeftMouseUp, -30, -5)  # you moved away before you let go
    assert not question.done and c.window.shown
    mouse(NSLeftMouseDown, *middle)
    mouse(NSLeftMouseUp, *middle)
    assert question.answer is answer and not c.window.shown


def test_a_click_that_was_on_its_way_does_not_count(shown):
    question = Question("confirm", "x", SEND)
    button(shown(question, later=0.1), "Yes").accessibilityPerformPress()
    assert not question.done
    button(shown(question), "Yes").accessibilityPerformPress()
    assert question.answer is True


def test_it_goes_away_with_an_answer_from_elsewhere(shown):
    c = shown(Question("confirm", "x", SEND))
    c.close()
    assert not c.window.shown and c.works
    c._choose(True)  # too late, and no question is open
    answered = Question("confirm", "x", SEND)
    answered.put(False)
    assert shown(answered).window is None and answered.answer is False


def test_when_it_cannot_be_drawn_a_window_asks(shown, monkeypatch, capsys):
    monkeypatch.setattr(card.Card, "_build", staticmethod(lambda: 1 / 0))
    assert shown(Question("confirm", "x", SEND)).works is False and "card:" in capsys.readouterr().out
