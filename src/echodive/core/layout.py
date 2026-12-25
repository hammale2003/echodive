"""Where things stand in a window, the way you see them: lists, their order, and what belongs to what.

"The first video", "the one below Karim" and "the button at the bottom right" are about places. macOS gives
the box of every button and row, so the lists are found by looking at which boxes stand in line. On a page the
addresses help: all videos of a site have the same sort of address, and an advert between them leads to another
site. Nothing here knows an app, a site or a word.
"""

import re
from collections import Counter
from functools import cached_property, lru_cache
from urllib.parse import urlsplit

from .text import plain

SMALLEST = 3  # things in line before it is called a list
A_TITLE = 4  # words: a film, an article or a letter has a name like that. One of them is a list already
MOST_LISTS, MOST_ALONE = 14, 4  # lists, and those of one title only
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXY"
OTHERS = "Z"
FIELDS = ("textfield", "textarea", "searchfield", "combobox")
CONTENT = ("row", "cell", "link", "item")  # what a list of things is made of
PLACES = ("top left", "top right", "bottom left", "bottom right", "top", "bottom", "left", "right", "middle")
COLUMNS = ("checkbox", "radio", "toggle", "button")  # sections of a form, one under the other, are counted as one
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def short(text, most=60):
    text = " ".join(_INVISIBLE.sub("", text).split())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0]


def words(text):
    return [w for w in re.findall(r"\w+", plain(text)) if len(w) > 1]


def holds(label, name):
    """How much of a name is in a label, from 0 to 1. "Famille" is in "Famille, Sara: photo"."""
    mine, asked = words(label), words(name)
    asked = [w for w in asked if len(w) > 2] or asked
    if not asked:
        return 0.0
    return sum(any(m == w or len(w) > 4 and m.startswith(w[:-1]) for m in mine) for w in asked) / len(asked)


def inside(a, b):
    return (
        a[0] >= b[0] - 2 and a[1] >= b[1] - 2
        and a[0] + a[2] <= b[0] + b[2] + 2 and a[1] + a[3] <= b[1] + b[3] + 2
    )  # fmt: skip


def reading_order(elements):
    """From top to bottom, and from left to right in one line."""
    lines = []
    for e in sorted(elements, key=lambda e: e.rect[1]):
        if lines and e.rect[1] < lines[-1][0].rect[1] + e.rect[3] / 2:
            lines[-1].append(e)
        else:
            lines.append([e])
    return [e for line in lines for e in sorted(line, key=lambda e: e.rect[0])]


def site(address):
    """ "www.films.example" and "m.films.example" are one site."""
    return ".".join(urlsplit(address).netloc.split(".")[-2:])


@lru_cache(maxsize=2000)
def sort_of(address):
    """How all addresses of one sort begin on a site: /watch?v=1 and /watch?v=2, or /article/…"""
    at = urlsplit(address)
    parts = [part for part in at.path.split("/") if part]
    return (site(address), parts[0]) if len(parts) > 1 or parts and at.query else None


def same_kind(a, b):
    """Do they lead to two things of one kind: two films, or two articles? A list and one thing in it are not."""
    a, b = urlsplit(a), urlsplit(b)
    folder = a.path.rpartition("/")[0]
    if (a.netloc, folder) != (b.netloc, b.path.rpartition("/")[0]):
        return False
    return a.path == b.path if a.query and b.query else bool(folder)


def _in_line(a, b):
    """Do two things belong to one list? The same kind and height, under each other or next to each other. The title
    of one film may take two lines, and that of the next one only one: then their addresses tell it."""
    if (a.role, a.group, a.home) != (b.role, b.group, b.home) or not a.rect[2] or not b.rect[2]:
        return False
    (ax, ay, aw, ah), (bx, by, bw, bh) = a.rect, b.rect
    same_width, column, row = abs(aw - bw) <= 3, abs(ax - bx) <= 4, abs(ay - by) <= 4
    if a.url and (column or row and same_width) and sort_of(a.url) and sort_of(a.url) == sort_of(b.url):
        return True
    if abs(ah - bh) > 0.3 * max(ah, bh):
        return False
    if column:
        return same_width or a.role in ("link", "row", "cell") and min(aw, bw) > 60
    return row and (same_width or max(aw, bw) < 120 and abs(ax - bx) <= 3 * max(ah, bh) + max(aw, bw))


def _is_title(e):
    return e.role in CONTENT and len(words(e.label)) >= A_TITLE


def _lines_up(elements, home=""):
    """The elements in groups that stand in line, each in reading order. `home`: the site that you are on."""
    top = list(range(len(elements)))

    def first(n):
        while top[n] != n:
            n = top[n]
        return n

    for n, e in enumerate(elements):
        for m in range(n):
            if first(m) != first(n) and _in_line(e, elements[m]):
                top[first(n)] = first(m)
    groups = {}
    for n, e in enumerate(elements):
        groups.setdefault(first(n), []).append(e)
    for group in groups.values():
        named, nameless = [e for e in group if e.label], [e for e in group if not e.label]
        if len(named) > len(nameless) > 0:  # an advert between the videos is not one of the videos
            yield from ([e] for e in nameless)
            group = named
        away = [e for e in group if home and e.url and site(e.url) != home]
        if 0 < len(away) < len(group) and 2 * sum(map(_is_title, group)) >= len(group):  # it may have a name, too
            yield reading_order(away)
            group = [e for e in group if e not in away]
        yield reading_order(group)


class Layout:
    """The lists of one window. Every line gets a short code, such as B3: the third line of list B."""

    def __init__(self, elements, bounds=None, page=""):
        self.everything, self.home = elements, site(page)
        self.elements = self._without_doubles([e for e in elements if _can_be_meant(e)])
        self.bounds = bounds or self._around()
        groups = sorted(_lines_up(self.elements, self.home), key=lambda g: -sum(e.rect[2] * e.rect[3] for e in g))
        alone = [g for g in groups if len(g) == 1 and _is_title(g[0])][:MOST_ALONE]
        self.lists = [
            g for g in groups if len(g) >= SMALLEST or len(g) == 2 and all(map(_is_title, g)) or g in alone
        ][:MOST_LISTS]  # fmt: skip
        alone = reading_order([e for g in groups if g not in self.lists for e in g])
        self.codes, self.list_of = {}, {}
        for letter, group in zip(LETTERS, self.lists, strict=False):
            for n, e in enumerate(group, 1):
                self.codes[f"{letter}{n}"], self.list_of[e.id] = e, group
        for n, e in enumerate(alone, 1):
            self.codes[f"{OTHERS}{n}"], self.list_of[e.id] = e, [e]

    @staticmethod
    def _without_doubles(elements):
        """A row and the only cell in it have one name and one place: that is one thing."""
        named, out = {}, []
        for e in elements:
            before = named.setdefault((e.label, e.role in ("cell", "row")), [])
            if not (e.label and e.role in ("cell", "row") and any(inside(e.rect, o.rect) for o in before)):
                before.append(e)
                out.append(e)
        return out

    def _around(self):
        boxes = [e.rect for e in self.elements] or [(0, 0, 1, 1)]
        left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
        return left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top

    # places
    def _middle(self, e):
        x, y, w, h = self.bounds
        return (e.rect[0] + e.rect[2] / 2 - x) / max(w, 1), (e.rect[1] + e.rect[3] / 2 - y) / max(h, 1)

    def where(self, e):
        """ "top right", "left", "middle"."""
        x, y = self._middle(e)
        high = "top" if y < 0.2 else "bottom" if y > 0.85 else ""
        return " ".join(filter(None, [high, "left" if x < 0.33 else "right" if x > 0.67 else ""])) or "middle"

    def nearest(self, place, group):
        """The one of the group that stands most at the top right, at the bottom, and so on."""
        return min(group, key=lambda e: self.away(e, place))

    @staticmethod
    def tells_apart(place, group):
        """Does it say which line? "On the right" does not, for the lines of a column that stands there."""
        across, down = (max(e.rect[n] for e in group) - min(e.rect[n] for e in group) > 4 for n in (0, 1))
        sides = across and ("left" in place or "right" in place)
        return sides or down and ("top" in place or "bottom" in place) or place == "middle"

    def away(self, e, place):
        x = 0 if "left" in place else 1 if "right" in place else 0.5
        y = 0 if "top" in place else 1 if "bottom" in place else 0.5
        mx, my = self._middle(e)
        return abs(mx - x) * (0.2 if x == 0.5 else 1) + abs(my - y) * (0.2 if y == 0.5 else 1)

    def column(self, group):
        """The group, with the sections above and below it that look the same: "the last switch"."""
        a = group[0]
        if a.role not in COLUMNS or len(group) > 1 and abs(group[0].rect[0] - group[1].rect[0]) > 4:
            return group
        same = [
            e for g in self.lists for e in g
            if e.role == a.role and abs(e.rect[0] - a.rect[0]) <= 4 and abs(e.rect[2] - a.rect[2]) <= 3
        ]  # fmt: skip
        return reading_order(same)

    # names
    @cached_property
    def owners(self):
        """Six buttons "More" in a row of songs: each belongs to its own song."""
        seen = Counter((e.role, e.label) for e in self.elements)
        twins = {}
        for e in self.elements:
            if seen[e.role, e.label] > 1 or not e.label:
                twins.setdefault((e.role, e.label), []).append(e)
        unclear = {e.id for group in twins.values() for e in group}
        out = {}
        for group in twins.values():
            group = reading_order(group)
            if match := self._list_beside(group, unclear):
                out |= {e.id: owner for e, owner in zip(group, match, strict=True)}
            else:
                out |= {e.id: owner for e in group if (owner := self._owner(e, unclear))}
        return out

    def _list_beside(self, group, unclear):
        """The list with as many lines, the closest one."""
        best = None
        for other in self.lists:
            if len(other) != len(group) or len(group) < 2 or any(e.id in unclear for e in other):
                continue
            gap = 0
            for a, b in zip(group, other, strict=True):
                gap += abs(a.rect[1] - b.rect[1]) + _apart(a.rect, b.rect) - b.rect[2] * b.rect[3] / 1000
            if best is None or gap < best[0]:
                best = gap, other
        return best and best[1]

    def _owner(self, e, unclear):
        """The line that holds it, else the named thing beside it or above it."""
        best, box = None, e.rect
        middle = box[1] + box[3] / 2
        for o in self.elements:
            other = o.rect
            if o is e or not o.label or o.id in unclear or other[2] * other[3] > 0.3 * self.bounds[2] * self.bounds[3]:
                continue
            if inside(box, other):
                cost = other[2] * other[3] / 1e6 - 1000
            elif other[2] < 60:
                continue
            elif other[1] <= middle <= other[1] + other[3]:
                cost = _apart(box, other)
            elif other[1] + other[3] <= middle and other[0] <= box[0] + box[2]:
                cost = 200 + _apart(box, other) + 2 * (box[1] - other[1] - other[3])
            else:
                continue
            if best is None or cost < best[0]:
                best = cost, o
        return best and best[1]

    def tell(self, e, most=60):
        """Its name. "More (of Night Train)" when several have the same one."""
        text = short(e.label, most)
        if owner := self.owners.get(e.id):
            return f"{text or 'button'} (of {short(owner.label, 30)})"
        return text or "no name"

    def full(self, e, kind=""):
        """Its name, what it is and where: enough to judge it without the rest of the window."""
        group = self.list_of[e.id]
        n = group.index(e) + 1
        here = f"number {n} of {len(group)}{', the last' if n == len(group) else ''}, " if len(group) > 1 else ""
        return f"{kind or e.role} {self.tell(e)} ({here}{self.where(e)})"

    def heads(self):
        """One line per list: what its lines are is asked of the model (see choose.py)."""
        for letter, group in zip(LETTERS, self.lists, strict=False):
            e = group[0]
            name = f" of {e.group}" if e.group else ""
            lines = " / ".join(short(x.label) or "no name" for x in [*group[:2], group[-1]])
            size = f"{round(e.rect[2])} x {round(e.rect[3])}"
            away = {site(x.url) if x.url else self.home for x in group} if self.home else {self.home}
            if self.home not in away:  # what an advert has, and the videos beside it do not
                size += f", to {next(iter(away)) if len(away) == 1 else 'other sites'}"
            yield f"{letter}: {len(group)} {_many(e.role, len(group))}{name}, {self.where(e)}, {size}: {lines}"

    def text(self, kinds=()):
        """The whole window for a small model. `kinds`: what the lines of each list are."""
        out = []
        for n, (letter, group) in enumerate(zip(LETTERS, self.lists, strict=False)):
            e, kind = group[0], f"{kinds[n]}, " if n < len(kinds) else ""
            name = f" of {e.group}" if e.group else ""
            out.append(f"\n{letter}: {kind}{len(group)} {_many(e.role, len(group))}{name}, {self.where(e)}")
            out += [
                f"{letter}{k} {self.tell(x)}{_state(x)}{' (last)' if k == len(group) else ''}"
                for k, x in enumerate(group, 1)
            ]
        out.append(f"\n{OTHERS}: other things")
        alone = [(code, e) for code, e in self.codes.items() if code[0] == OTHERS]
        for code, e in alone:
            place = f" of {short(e.group, 30)}" if e.group and e.role in FIELDS else ""  # the page, or the browser
            out.append(f"{code} {e.role} {self.tell(e)}{place}{_state(e)}, {self.where(e)}")
        return "\n".join(out).strip()

    def lines(self, line):
        """The same window for a big model, which keeps its own numbers: [12]."""
        lists = [group for group in self.lists if len(group) > 1]
        for n, group in enumerate(lists, 1):
            e = group[0]
            name = f" of {e.group}" if e.group else ""
            yield f"LIST {n}, {self.where(e)}: {len(group)} {_many(e.role)}{name}, in the order you see them"
            for k, x in enumerate(group, 1):
                owner = self.owners.get(x.id)
                yield f"  {k}. {line(x)}" + (f' of "{short(owner.label, 40)}"' if owner else "")
        yield "OTHER THINGS"
        placed = {e.id for e in self.codes.values()}
        for e in self.codes.values():
            if len(self.list_of[e.id]) == 1:
                owner = self.owners.get(e.id)
                yield f"{line(e)}, {self.where(e)}" + (f', of "{short(owner.label, 40)}"' if owner else "")
        yield from (line(e) for e in self.everything if e.id not in placed)


def _many(role, n=2):
    return role if n == 1 else role + ("es" if role.endswith("x") else "s")


def _state(e):
    return f" = {short(e.value, 30)}" if e.value else ""


def _can_be_meant(e):
    if e.role == "menu" or e.secure:
        return False
    return e.ref is None or e.rect[2] > 0 and e.rect[3] > 0


def _apart(a, b):
    """The empty space between two boxes, from left to right."""
    return max(0, a[0] - b[0] - b[2], b[0] - a[0] - a[2])
