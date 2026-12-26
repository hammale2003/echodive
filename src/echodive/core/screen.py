"""What Echodive knows about the front window."""

import difflib
import json
import re
from dataclasses import dataclass, field
from functools import cached_property
from itertools import count

from .layout import FIELDS, Layout
from .words import number

CLOCK = r"[\d\s/]*\d:\d[\d\s:/]*"  # "0:42 / 3:15"
CLOSE_WINDOW = "close window"  # the round button of every window, which has no name of its own
MOST_TEXT, MOST_ELSEWHERE = 4000, 400  # characters that a big model gets of the field in use, and of the others
PLACES = 9001  # their numbers start here


@dataclass
class Element:
    id: int
    role: str
    label: str = ""
    value: str = ""
    secure: bool = False
    rect: tuple = (0, 0, 0, 0)
    ref: object = None  # the live macOS object, or None for text read from a picture
    url: str = ""  # where a link leads. Only code uses it, no model sees it
    group: str = ""  # the name of the list or bar that holds it, when it has one
    home: int = 0  # the same number for everything in one list, bar or page
    frame: tuple | None = None  # the scroll area or window that it is seen in
    text: str = ""  # of a field: all that is written in it, because `value` is cut
    limits: tuple | None = None  # of a slider: its smallest and its largest value
    told: str = ""  # how a slider says its own value: "0 minutes 42 seconds of 10 minutes 34 seconds"
    cursor: bool = False  # what you type goes here
    keys: str = ""  # the shortcuts that press it, when the window says so itself, as it can on a PC
    also: str = ""  # of a place without a number: what else is written there, or what macOS calls it
    under: object = None  # of such a place: the macOS object that was there
    risky: bool = False  # of such a place: a click there may send, pay, publish or delete something
    yours: bool = False  # of a menu entry: it names a file, a page or a window of yours, and is no command

    @property
    def name(self):
        return self.label or self.role

    def line(self, new=False, place=None):
        """`place`: gives the @x,y of a point, for a model that reads those and all of a text."""
        out = f'[{self.id}]{"*" if new else ""} {self.role} "{self.label}"'
        x, y, w, h = self.rect
        at = " @{},{}".format(*place(x + w / 2, y + h / 2)) if place and w and h else ""
        if self.secure:
            return out + " (password, owner only)" + at
        if place and self.text and " ".join(self.text.split()) != self.text or place and len(self.text) > 80:
            out += f" = {self._all_of_it()}"
        elif self.value:
            out += f' = "{self.value}"'
        if self.limits:
            out += " from {} to {}".format(*map(number, self.limits)) + (f" ({self.told})" if self.told else "")
        return out + (", the cursor is in it" if place and self.cursor else "") + at

    def _all_of_it(self):
        """As one quoted line, so that it can be quoted back. Of a very long one the middle is left out."""
        most = MOST_TEXT if self.cursor else MOST_ELSEWHERE
        text = self.text if len(self.text) <= most else f"{self.text[: most // 3]} […] {self.text[-most * 2 // 3 :]}"
        return json.dumps(text, ensure_ascii=False)


def is_in(box, at):
    return box[0] <= at[0] < box[0] + box[2] and box[1] <= at[1] < box[1] + box[3]


def _rounded(x, y):
    return round(x), round(y)


def _what_changed(label, before, now, most=60):
    """What is new in a text, without what stayed: at the beginning, at the end, or in the middle."""
    start = 0
    while start < min(len(before), len(now)) and before[start] == now[start]:
        start += 1
    end = 0
    while end < min(len(before), len(now)) - start and before[-1 - end] == now[-1 - end]:
        end += 1
    if start + end < min(len(before), len(now)):  # whole words
        while start and not before[start - 1].isspace():
            start -= 1
        while end and not before[-end].isspace():
            end -= 1
    gone, came = (" ".join(t[start : len(t) - end].split()) for t in (before, now))
    if not gone.strip():
        return f"“{label}” now also says “{came[-most:]}”"
    if not came.strip():
        return f"“{gone[:most]}” is gone from “{label}”"
    return f"in “{label}”, “{gone[:most]}” became “{came[:most]}”"


@dataclass
class Screen:
    app: str
    pid: int = 0
    title: str = ""
    elements: list = field(default_factory=list)
    texts: list = field(default_factory=list)
    hidden: bool = False
    commands: list = field(default_factory=list)  # every command of the menus, only when somebody asked for them
    bounds: tuple | None = None  # the box of the window
    picture: object = field(default=None, compare=False, repr=False)  # of this window, for a model that sees
    look: int = field(default_factory=count(1).__next__, compare=False)  # each look at the screen has its own number
    places: list = field(default_factory=list, compare=False)  # points that a model chose in the picture
    browser: bool = field(default=False, compare=False)  # does this app show pages of the web? macOS knows that
    page: str = field(default="", compare=False)  # the address that a browser shows. Only code uses it
    window: object = field(default=None, compare=False, repr=False)  # the live window, on a PC
    spots: dict = field(default_factory=dict, compare=False)  # where each of the texts stands

    @property
    def size(self):
        return f"{round(self.bounds[2])} x {round(self.bounds[3])}" if self.bounds else ""

    @cached_property
    def layout(self):
        return Layout(self.elements, self.bounds, self.page)

    def find(self, id):
        return next((e for e in [*self.elements, *self.commands, *self.places] if e.id == id), None)

    def add_place(self, el):
        """What has no number on the map gets one here, so that it is handled like everything else."""
        el.id = PLACES + len(self.places)
        self.places.append(el)
        return el

    def field_at(self, el):
        """Is the middle of it in a text field?"""
        x, y = el.rect[0] + el.rect[2] / 2, el.rect[1] + el.rect[3] / 2
        boxes = [e.rect for e in self.elements if e.role in FIELDS]
        return any(left <= x <= left + w and top <= y <= top + h for left, top, w, h in boxes)

    def keys(self):
        return {(e.role, e.label) for e in self.elements}

    def facts(self):
        """Everything readable, each with the state it was seen in."""
        out = {("title", self.title), ("size", self.size)} | {("text", t) for t in self.texts}
        return out | {(e.role, e.label, e.value) for e in self.elements}

    def steady(self):
        """The same without the clock and the slider of something that plays: those change all the time, whatever
        you press. And with all of a long text, of which `facts()` only has the beginning."""
        out = {f[:2] if f[0] == "slider" else f for f in self.facts() if not re.fullmatch(CLOCK, f[-1] or "")}
        return frozenset(out | {("whole", e.label, e.text) for e in self.elements if e.text})

    def same(self, other):
        """Is everything that can be pressed still the same, at the same place? The clock and the slider of a
        video that plays change all the time, and do not count."""

        def buttons(screen):
            return [
                (e.id, e.role, e.label) if e.role == "slider" else (e.id, e.role, e.label, e.value, e.text, e.rect)
                for e in screen.elements
            ]

        return (self.pid, self.title) == (other.pid, other.title) and buttons(self) == buttons(other)

    def refresh(self, newer):
        """Take what does not count from a newer look that is the same()."""
        self.texts, self.spots = newer.texts, newer.spots
        for mine, new in zip(self.elements, newer.elements, strict=True):
            mine.value, mine.rect, mine.ref = new.value, new.rect, new.ref
            mine.told, mine.cursor = new.told, new.cursor

    def news(self, before):
        """What appeared or changed since an earlier screen, in a few words each."""
        if before.pid != self.pid:
            return [f"the app {self.app}"]
        old, now, out = before.steady(), self.steady(), []
        if self.size != before.size and before.size:
            out.append(f"the window, now {self.size}, before {before.size}")
        for text in (t for t in self.texts if ("text", t) in now - old):
            gone = [t for t in before.texts if t not in self.texts and not t[0].isdigit()]
            was = difflib.get_close_matches(text, gone, 1, 0.7)  # "Cart: 0 items" and "Cart: 1 items"
            out.append(f"“{was[0][:60]}” became “{text[:60]}”" if was else f"the text “{text[:60]}”")
        known = {(e.role, e.label): e for e in before.elements}
        for e in self.elements:
            mine = known.get((e.role, e.label))
            if mine and e.text and mine.text and ("whole", e.label, e.text) not in old:
                out.append(_what_changed(e.label, mine.text, e.text))
            elif ((e.role, e.label) if e.role == "slider" else (e.role, e.label, e.value)) not in old:
                out.append(f"“{e.label}” is now “{e.value[:40]}”" if mine else f"{e.role} “{e.label}”")
        return out

    def _place_of(self, text, spot):
        x, y, w, h = self.spots.get(text) or (0, 0, 0, 0)
        return " @{},{}".format(*spot(x + w / 2, y + h / 2)) if spot and w and h else ""

    def thing_at(self, at):
        """The smallest thing or text at a point of the screen, or None."""
        texts = [Element(0, "text", text, rect=box) for text, box in self.spots.items()]
        things = [e for e in [*self.elements, *texts] if at and e.role != "menu" and is_in(e.rect, at)]
        return min(things, key=lambda e: e.rect[2] * e.rect[3], default=None)

    def things(self, most):
        """Everything that can be explained: what you can press, and the texts between."""
        texts = [Element(0, "text", text, rect=self.spots.get(text, (0, 0, 0, 0))) for text in self.texts]
        there = [e for e in self.elements if e.role != "menu" and e.label != CLOSE_WINDOW and (e.label or e.value)]
        return there[: max(most - len(texts), most // 2)] + texts[: max(most - len(there), most // 2)]

    def written(self):
        """What an approval is about: the app and what stands in its fields."""
        return self.pid, [(e.role, e.label, e.value, e.text) for e in self.elements if e.role in FIELDS]

    def names(self, most=32):
        """What you may say by its name now, the hardest to hear first: people and files stand in lists. No model gets
        these, only the one that turns your voice into text."""
        lines = [e.label for e in self.elements if e.role in ("row", "cell", "item")]
        others = [e.label for e in self.elements if e.role in ("link", "radio", "button", "checkbox")]
        found = list(dict.fromkeys(name for name in [self.title, *lines[: most * 3 // 4], *others] if name.strip()))
        return found[:most]

    def read(self, most):
        """What stands in the window, one thing in a line, for a question about it."""
        lines = []
        for e in self.elements:
            there = "" if e.secure else e.text or e.value
            if e.role != "menu" and e.label != CLOSE_WINDOW:
                lines.append(f"{e.label} = {there}" if there and there not in e.label else e.label)
        half = "\n".join(self.texts)[: most // 2]
        return "\n".join(dict.fromkeys(line for line in lines if line.strip()))[: most - len(half)] + "\n" + half

    def render(self, before=None, lists=False, places=False):
        """The text map. With an earlier screen, new elements get a star. `lists` and `places`: with the order
        and the place of everything, for a bigger brain. The places are those in the picture, when there is one."""
        if self.hidden:
            return f"APP {self.app} | hidden: password app"
        old = before.keys() if before and before.pid == self.pid else None
        lines = [f"APP {self.app} | WINDOW {self.title}"]
        spot = (self.picture.spot if self.picture else _rounded) if places else None

        def line(e):
            return e.line(old is not None and (e.role, e.label) not in old, spot)

        lines += self.layout.lines(line) if lists else map(line, self.elements)
        if self.texts:
            lines.append("TEXT ON SCREEN: " + " | ".join(f"{t}{self._place_of(t, spot)}" for t in self.texts))
        return "\n".join(lines)
