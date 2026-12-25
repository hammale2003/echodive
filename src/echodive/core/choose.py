"""Which button, row or menu command do you mean?

No order is written here, and no app or site either. macOS names everything that can be pressed, layout.py
finds the lists and the places, and a small model on this Mac does the understanding, in short answers:

1. Ahead of time, while nobody talks: what are the lines of each list? "video", "conversation", "song".
2. What do you want, which one do you count, whom do you name, and which line is it? Code then does the
   counting, because a small model counts badly.
3. When the window has nothing for it, the same question about the menus.
4. When it is not obvious, one check: does this really do what you said? If not, the things whose names are
   made of the same words get a second look.

So "open the first video", "the one below Karim" and "sort by date" work in any app and in your language.
"""

import json
import re
import threading
from dataclasses import dataclass, field

from . import prompts
from .layout import CONTENT, FIELDS, LETTERS, OTHERS, PLACES, holds, inside, short
from .screen import CLOSE_WINDOW

NOT_AN_ORDER = "not an order"
NEEDS_NAME = "say “Echodive” first"  # only in a call: there you talk to other people
NOT_THE_REST = "The rest did not sound like an order. If it was one, say it again"
NOT_FOR_US = (NOT_AN_ORDER, NEEDS_NAME)  # these words are forgotten: not in the journal, not on the phone
MOST_COMMANDS = 400  # names in one question
RIVAL = 0.04  # a list that the model finds this likely is worth a second question
SURE = 0.75  # below this, a bigger model or you should look at it
MOST_NEW = 10  # things that a press may open, to choose from at once
MOST_ALIKE = 4  # names with your words in them, for a second look


class Perhaps(str):
    """Heard words that may be an order. The model decides, and only one press may follow."""

    named = False  # you said "Echodive" first, so it is for the Mac


@dataclass
class Choice:
    order: bool = False
    element: object = None
    sure: bool = False  # it is what you asked for. Else it may be only the way there
    wants: str = ""  # what the model understood
    others: list = field(default_factory=list)  # what it could be as well
    named: bool = False  # you counted it, named it or said where it is


@dataclass
class _Seen:
    """What the model understood of one sentence."""

    wants: str
    which: str  # "2", "last", "+1" after a named one, "top right", or "-"
    name: str
    code: str
    odds: dict  # how likely each list is


class Chooser:
    def __init__(self, brain):
        self.brain, self.kinds, self.lock = brain, {}, threading.Lock()

    # ahead of time
    def prepare(self, screen):
        """Read the window and the menus before you speak, so that only your words are left."""
        self._ask(self._about_window(screen, ""), "", slot=prompts.AT_WINDOW, most=0)
        if screen.commands:
            self._ask(self._about_menus(screen, ""), "", slot=prompts.AT_MENUS, most=0)

    def learn(self):
        """Read the examples of the last question, which are always the same."""
        self._ask(prompts.turns(prompts.CHECK, prompts.CHECK_LIKE, ""), "", prompts.AT_CHECK, most=0)

    def learn_ways(self):
        """The same for the questions that only the local model gets that does the work."""
        self._ask(prompts.turns(prompts.WAY, prompts.WAY_LIKE, ""), "", prompts.AT_WAY, most=0)
        self._ask(prompts.turns(prompts.NEXT, prompts.NEXT_LIKE, ""), "", prompts.AT_NEXT, most=0)
        self._ask(prompts.turns(prompts.FOUND, prompts.FOUND_LIKE, ""), "", prompts.AT_FOUND, most=0)

    def _view(self, screen):
        """The window as text, made once for each screen."""
        with self.lock:
            if "_view" not in screen.__dict__:
                screen._view = screen.layout.text(self._kinds_of(screen))
            return screen._view

    def _kinds_of(self, screen):
        """What one line of each list is. A list keeps its kind while its lines change."""
        layout = screen.layout
        keys = [_like(layout, g) for g in layout.lists]
        if any(key not in self.kinds for key in keys):
            heads = "\n".join(layout.heads())
            turns = prompts.turns(prompts.KINDS, prompts.KINDS_LIKE, prompts.window(screen, heads))
            letters = LETTERS[: len(keys)]
            shape = "root ::= " + ' "\\n" '.join(f'"{letter} " kind' for letter in letters)
            answer = self._ask(turns, shape + "\nkind ::= [a-z] [a-z ]{2,30}\n", prompts.AT_KINDS).text
            found = dict(line.split(" ", 1) for line in answer.splitlines() if line[1:2] == " ")
            for letter, key in zip(letters, keys, strict=True):
                self.kinds[key] = found.get(letter, "").strip()
        return [self.kinds[key] or "thing" for key in keys]

    # the questions
    def _ask(self, turns, grammar, slot, chances=0, most=160):
        return self.brain.ask(turns, grammar, slot, chances, most)

    def _about_window(self, screen, said):
        view = prompts.window(screen, self._view(screen))
        return prompts.turns(prompts.AIM, prompts.AIM_LIKE, f"{view}\n\n{prompts.they_say(said)}")

    def _about_menus(self, screen, said):
        lines = "\n".join(e.label for e in screen.commands[:MOST_COMMANDS])
        view = f"Menus of {screen.app}:\n{lines}\n\n{prompts.they_say(said)}"
        return prompts.turns(prompts.MENUS, prompts.MENUS_LIKE, view)

    def choose(self, said, screen, go_on=lambda: None):
        """What to press for these words, or an empty Choice. `go_on()` is called between two questions, and may
        raise when the answer is not needed any more."""
        layout = screen.layout
        if not layout.codes and not screen.commands:
            return Choice()
        seen = self._look(said, screen) if layout.codes else _Seen("", "-", "-", "", {})
        go_on()
        el, clear = self._point(said, seen, layout)
        el = self._or_what_it_belongs_to(said, seen, el, layout)
        if clear:
            return Choice(True, el, el is not None, seen.wants, named=True)
        go_on()
        command, wants = self._in_the_menus(said, screen)
        go_on()
        if command and el and el.label == CLOSE_WINDOW:
            el = None  # it takes everything in the window with it, so a command such as "Close Tab" goes first
        return self._check(said, seen.wants if el else wants or seen.wants, el, command, layout)

    def way(self, said, screen):
        """What has to be pressed first, because it opens the place where it can be done, or None. The model always
        finds something, so a second question looks at it."""
        layout = screen.layout
        if not layout.codes:
            return None
        view = f"{prompts.window(screen, self._view(screen))}\n\n{prompts.they_say(said)}"
        shape = f'root ::= {_ENGLISH} " | " ({_any([*layout.codes, prompts.NOTHING])})\n'
        answer = self._ask(prompts.turns(prompts.WAY, prompts.WAY_LIKE, view), shape, prompts.AT_WAY)
        where, _, code = answer.text.partition(" | ")
        el = layout.codes.get(code.strip())
        if el is None or el.role in FIELDS:  # to press a field opens nothing
            return None
        return self._which(f"{said}: {where}", where, [el], layout)[0]

    def opposite(self, said, el):
        """Would it undo what you ask for? Then that is done already: a video that stands still has a button "Play"."""
        question = prompts.turns(prompts.FOUND, prompts.FOUND_LIKE, prompts.about_found(said, f"{el.role} {el.label}"))
        shape = 'root ::= "does" | "place" | "opposite"\n'
        return self._ask(question, shape, prompts.AT_FOUND, most=3).text == "opposite"

    def next(self, said, pressed, new):
        """Which of the `new` things has to be pressed now? None when `pressed` did it already."""
        few = dict(zip(LETTERS, new[:MOST_NEW], strict=False))
        lines = [f"{e.role} {short(e.label, 60)}" for e in few.values()]
        question = prompts.turns(prompts.NEXT, prompts.NEXT_LIKE, prompts.about_next(said, pressed, lines))
        answer = self._ask(question, f"root ::= {_any([*few, 'N'])}\n", prompts.AT_NEXT, most=2)
        return few.get(answer.text[:1])

    def _look(self, said, screen):
        codes = screen.layout.codes
        answer = self._ask(self._about_window(screen, said), _shape(said, codes), prompts.AT_WINDOW, chances=8)
        wants, which, name, code = ([part.strip() for part in answer.text.split(" | ")] + [""] * 4)[:4]
        name = "" if name == "-" else name
        return _Seen(wants, which, name, code if code in codes else "", _lists(answer))

    def _point(self, said, seen, layout):
        """The element that the model means, and is it clear? The counting is done here."""
        el, which = layout.codes.get(seen.code), seen.which
        if place := _place(seen):
            there = self._at(place, said, seen, layout, el)
            return there, el is not None  # "put the window on the left" is not about something at the left
        if el is None or el.role == "slider":  # a press would move it to its middle
            return None, False
        group = layout.list_of[el.id]
        if which in ("+1", "-1"):
            return _next_to(seen.name, int(which), group, el), True
        if which == "last" or which.isdigit():
            there = self._count(said, seen, layout, el)
            # "The first video about agents", and no video here is: then it is not simply the first one.
            return there, there is None or not seen.name or holds(there.label, seen.name) > 0
        if says_its_name(said, el):
            return el, True
        named = seen.name and holds(el.label, seen.name) >= 0.5 or holds(said, el.label) >= 0.99
        if not named or el.label == CLOSE_WINDOW or seen.odds.get(seen.code[0], 1) < 0.5:
            return el, False
        found, chance = self._which(said, seen.wants, [el], layout)
        return el, found is not None and chance >= SURE  # "add bread to my list" is more than a press on the list

    def _or_what_it_belongs_to(self, said, seen, el, layout):
        """ "The second video", and the model points at the small "More" beside it: every video has one. So it sees
        both, unless you named that button."""
        owner = layout.owners.get(el.id) if el else None
        if owner is None or owner.role not in CONTENT or owner.id not in layout.list_of or holds(said, el.label):
            return el
        return self._which(said, seen.wants, [owner, el], layout)[0] or el

    def _at(self, place, said, seen, layout, el):
        """ "The button at the bottom right": of its list, or of everything that stands there."""
        group = layout.list_of[el.id] if el else []
        if len(group) > 1:
            return layout.nearest(place, group) if layout.tells_apart(place, group) else el
        near = sorted(layout.codes.values(), key=lambda e: layout.away(e, place))[:5]
        few = list({e.id: e for e in ([el] if el else []) + near}.values())
        return self._which(said, seen.wants, few, layout)[0] or el or near[0]

    def _count(self, said, seen, layout, el):
        """ "The third one" of which list? When the model hesitates, it sees the third line of each of them."""
        group = layout.list_of[el.id]
        if seen.name:  # "the last mail from Lina"
            theirs = [e for e in group if holds(e.label, seen.name) >= 0.99]
            group = theirs if 0 < len(theirs) < len(group) else group
        elif seen.which == "last":
            group = layout.column(group)
        n = -1 if seen.which == "last" else int(seen.which) - 1
        there = group[n] if n < len(group) else None
        lists = {x: g for x, g in zip(LETTERS, layout.lists, strict=False) if len(g) > n}
        likely = [x for x in lists if seen.odds.get(x, 0) > RIVAL]
        if there is el and len(likely) < 2:
            return el
        rivals = [lists[x][n] for x in (likely if len(likely) > 1 else lists)]
        if there is not None and there not in rivals:
            rivals.insert(0, there)
        return self._which(said, seen.wants, rivals, layout)[0] or there

    def _in_the_menus(self, said, screen):
        if not screen.commands:
            return None, ""
        names = {e.label: e for e in reversed(screen.commands[:MOST_COMMANDS])}
        shape = f'root ::= "{prompts.NOTHING}" | {_ENGLISH} " | " ({_any([*names, prompts.NOTHING])})\n'
        answer = self._ask(self._about_menus(screen, said), shape, prompts.AT_MENUS)
        wants, _, name = answer.text.partition(" | ")
        return names.get(name), wants if name else ""

    def _check(self, said, wants, here, command, layout):
        """Is it really that? A small model always finds something that looks a little like it. It may also know what
        you want and point at the wrong line, so what has the same words in its name is looked at as well."""
        few = [e for e in (here, command) if e is not None]
        found, chance = self._which(said, wants, few, layout)
        if found is None or chance < SURE:
            alike, how = self._which(said, wants, self._alike(f"{said} {wants}", few, layout), layout)
            found, chance = (alike, how) if alike is not None and how >= SURE else (found, chance)
        others = [e for e in few if e is not found]
        return Choice(True, found, found is not None and chance >= SURE, wants, others)

    @staticmethod
    def _alike(words, seen, layout):
        """What has a name that is mostly made of these words, the longest first: "open my basket" and "0 items in
        shopping basket". A name that several things have says nothing."""
        things, found = list(layout.codes.values()), []
        for e in things:
            much = holds(words, e.label) if e.label and e.role != "slider" else 0
            if much < 0.5 or any(e is x for x in seen):
                continue
            twins = [x.rect for x in things if x.label == e.label]  # a link and its own cell are one thing
            if all(inside(box, e.rect) or inside(e.rect, box) for box in twins):
                found.append((much * len(e.label.split()), -e.id, e))
        return [e for *_, e in sorted(found, key=lambda f: f[:2], reverse=True)[:MOST_ALIKE]]

    def _which(self, said, wants, few, layout):
        """One of a few, or none of them, and how likely that is."""
        if not few:
            return None, 0.0
        few = few[:10]
        lines = [
            f"{letter}: {e.label if e.role == 'command' else layout.full(e, self._kind(e, layout))}"
            for letter, e in zip(LETTERS, few, strict=False)
        ]
        question = f"{prompts.they_say(said)} ({wants})\n" + "\n".join(lines)
        shape = f"root ::= {_any([*LETTERS[: len(few)], 'N'])}\n"
        answer = self._ask(prompts.turns(prompts.CHECK, prompts.CHECK_LIKE, question), shape, prompts.AT_CHECK, 8, 2)
        n = LETTERS.find(answer.text[:1]) if answer.text and answer.text[0] != "N" else -1
        chance = answer.words[0][1].get(answer.text[:1], 1.0) if answer.words else 1.0
        return (few[n], chance) if 0 <= n < len(few) else (None, chance)

    def _kind(self, e, layout):
        """ "conversation or chat", for a line of a list. A button is a button."""
        group = layout.list_of[e.id]
        return self.kinds.get(_like(layout, group), "") if e.role in CONTENT and group in layout.lists else ""


def _like(layout, group):
    """The same list, a moment later: its lines may be others."""
    e = group[0]
    return e.role, e.group, round(e.rect[2] / 20), round(e.rect[3] / 6), layout.where(e)


_ENGLISH = "[A-Za-z] [A-Za-z0-9 ',-]{2,48}"


def says_its_name(said, el):
    """Is it nearly all that you said? "Video call" is, "this habit changed my life" is not a video about it."""
    return holds(el.label.split(" > ")[-1], said) >= 0.75


def _any(names):
    return " | ".join(json.dumps(n, ensure_ascii=False) for n in names)


def _shape(said, codes):
    """Only an answer that exists can be given: your own words for the name, and a line of this window."""
    parts = said.replace("|", " ").strip(" .!?").split()
    pieces = [" ".join(parts[a:b]).strip(" ,.!?") for a in range(len(parts)) for b in range(a + 1, a + 7)]
    names = [p for p in dict.fromkeys(pieces) if p]
    places = _any(["-", "last", "+1", "-1", *PLACES])
    return (
        'root ::= want " | " which " | " name " | " line\n'
        f"want ::= {_ENGLISH}\n"
        f"which ::= {places} | [1-9] [0-9]?\n"
        f"name ::= {_any(['-', *names])}\n"
        f"line ::= {_any([*codes, prompts.NOTHING])}\n"
    )


def _lists(answer):
    """How likely each list was, from the first letter of the line that was chosen."""
    bars = [n for n, (word, _) in enumerate(answer.words) if "|" in word]
    if not bars or bars[-1] + 1 >= len(answer.words):
        return {}
    out = {}
    for word, chance in answer.words[bars[-1] + 1][1].items():
        letter = word.strip()[:1]
        if letter and (letter in LETTERS or letter == OTHERS) and re.fullmatch(r"[A-Z]\d*", word.strip()):
            out[letter] = out.get(letter, 0) + chance
    return out


def _place(seen):
    """Where you said it is. The model writes it in English, whatever language you speak."""
    if seen.which in PLACES:
        return seen.which
    if seen.which == "-" and seen.name.lower() in PLACES:
        return next(p for p in PLACES if p in seen.wants.lower() or p == seen.name.lower())
    return ""


def _next_to(name, step, group, el):
    """The line after or before the one that you named."""
    best = max(group, key=lambda e: holds(e.label, name)) if name else el
    if name and not holds(best.label, name):
        return el
    n = group.index(best) + step
    return group[n] if 0 <= n < len(group) else None
