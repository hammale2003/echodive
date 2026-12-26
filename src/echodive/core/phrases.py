"""Sentences that need no model, and those that Echodive learns from you.

"Open Safari" is one move, so it is done at once. The ways to say it stand in phrases.toml. When a big model has
understood one of your own twice, such as "balance-moi Safari", it is kept in ~/.echodive/habits.jsonl and needs no
model from then on. So are the sites that it found for you and the addresses where they search: later the small model
on this Mac can use them, also without any other model.

Only what opens, quits or scrolls is learned. "Delete it" is read by a model each time.
"""

import difflib
import mimetypes
import re
from urllib.parse import parse_qsl, quote_plus, urlparse

from .. import system
from .book import BOOK, flat, simple
from .language import AT_ONCE, Move
from .screen import FIELDS
from .spoken import bare, bare_kinds, closest, joined

_SLOT = re.compile(r"\{(\w+)\}")
_WHAT = {"address": r"(?:https?:\/\/)?(?:[\w-]+\.)+(?!app$)[a-z]{2,}(?:\/\S*)?", "keys": r"[a-z0-9+]+", "words": r".+"}
_FILES = mimetypes.MimeTypes(filenames=())
ALIKE = 0.85  # speech drops a letter: "la note course" is Courses
TWICE = 2  # times that a model understood the same, before it is not asked any more
LONGEST = 9  # words that a way of saying it may have, and that a name of an app may take


def _pattern(way):
    out, end = "", 0
    for slot in _SLOT.finditer(way):
        out += re.escape(flat(way[end : slot.start()])) + f"(?P<{slot[1]}>{_WHAT.get(slot[1], '.+?')})"
        end = slot.end()
    return re.compile(out + re.escape(flat(way[end:])))


_SAY = [(do, _pattern(way)) for do, ways in BOOK["say"].items() for way in ways]


class Find(str):
    """An order to search. `words`: for what, in the app or site in front."""

    words = ""


def to_find(words, said=""):
    step = Find(said or f"search for {words}")
    step.words = words
    return step


class Named(str):
    """An order to open or to quit something. `name`: which app or site."""

    verb = name = ""


def named_step(verb, name):
    step = Named(f"{verb} {name}")
    step.verb, step.name = verb, name
    return step


def to_open(name):
    return named_step("open", name)


def host_of(address):
    """ "youtube.com" for the address of any page there."""
    return (urlparse(address).hostname or "").removeprefix("www.").removeprefix("m.")


def _is_a_file(name):
    """ "Open invoice.pdf" is no site. "claude.ai" is one, although Illustrator files end like that too."""
    kind = _FILES.guess_type(name)[0] or ""
    return bool(kind) and kind != "application/postscript" and "troff" not in kind


def _together(parts):
    """Every one, two or three words that stand together."""
    return (" ".join(parts[a:b]) for a in range(len(parts)) for b in range(a + 1, min(a + 3, len(parts)) + 1))


class Phrases:
    """`log`: where your habits are kept. `hands`: they know what this Mac calls the app that you name."""

    def __init__(self, log, hands):
        self.log, self.hands = log, hands

    # names
    def where(self, name, close=False):
        """The app on this Mac, or the address of the site, that has this name. `close`: perhaps said a little
        wrong."""
        name = name.strip(" .,;:!?")
        sites, spelled = self.sites(), name.lower()
        same = next((address for site, address in sites.items() if site.lower() == spelled), None)
        for exact in (True, False) if close else (True,):
            if app := self.hands.app_name(name, exact=exact):
                return app
            if site := same or sites.get(closest(name, sites, exact)):  # "Wikipédia" is the French one
                return site
        return None

    def sites(self):
        return BOOK["sites"] | {h["site"]: h["address"] for h in self.log.habits() if "site" in h}

    def names(self):
        """Every app and site that you may name, for the model that reads your words."""
        return sorted({*self.hands.app_names(), *self.sites()})

    def front(self, screen):
        """What you are looking at, in a few words: "Notes", or "YouTube, in Safari"."""
        return f"{self.site_at(screen.page)}, in {screen.app}" if screen.page else screen.app

    def site_at(self, address):
        host = host_of(address)
        return next((name for name, there in self.sites().items() if host_of(there) == host), host)

    def search(self, words, page):
        """The address that shows what the site of this page finds for these words, or None."""
        host, path = host_of(page), urlparse(page).path
        known = BOOK["searches"] | {h["host"]: h["search"] for h in self.log.habits() if "search" in h}
        # The longest one that fits: "maps.google.com" goes before "google.com".
        fits = [k for k in known if host == k or host.endswith("." + k) or (host + path).startswith(k + "/")]
        way = known.get(max(fits, key=len, default=""), "").replace("{host}", urlparse(page).hostname or "")
        return way.replace("{words}", quote_plus(words)) if way else None

    def look_for(self, words, page):
        """The move that searches for these words where you are, or None. "Search for YouTube" is the site itself."""
        site = self.where(words)
        address = site if site and "://" in site else self.search(words, page)
        return _known(address)

    def on_the_web(self, words):
        """The same when there is no place to search in front of you."""
        return self.look_for(words, self.sites().get("Google", "https://www.google.com"))

    # what a sentence asks for
    def move(self, said, screen=None, page="", close=False):
        """The move that these words mean, or None: then a model has to read them. `screen`: a button may be named
        too. `page`: the address in front, where "search for cats" searches."""
        if name := getattr(said, "name", ""):
            return self._by_name(said.verb, name, close)
        text = said.strip(" .,!?")
        words = flat(text)
        for do, pattern in [*_SAY, *self._yours()]:
            if (m := pattern.fullmatch(words)) and (
                move := self._made(do, {k: text[m.start(k) : m.end(k)] for k in m.groupdict()}, screen, page, close)
            ):
                return move
        return None

    def _yours(self):
        return [(h["do"], _pattern(h["say"])) for h in self.log.habits() if h.get("times", 0) >= TWICE]

    def _made(self, do, said, screen, page, close):
        verb, _, rest = do.partition(" ")
        if "app" in said:
            return self._by_name(verb, said["app"], close)
        if "address" in said:
            address = said["address"]
            return None if _is_a_file(address) else _known(address if "://" in address else f"https://{address}")
        if verb == "search":
            if "site" not in said:  # "search for Sam in my notes" is not for this page
                return None if self._names_a_place(said["words"]) or not page else self.look_for(said["words"], page)
            return _known(self.search(said["words"], self.where(said["site"]) or ""))
        if "name" in said:
            what = named(said["name"], screen) if screen else None
            onto = named(said["onto"], screen) if what and "onto" in said else None
            if not what or verb == "drag" and onto in (None, what):
                return None
            return Move(verb, what, str(onto or ""))
        return Move(verb, text=said.get("keys", rest)) if verb in ("scroll", "press") else None

    def _by_name(self, verb, name, close=False):
        """A site is a page of a browser, so only an app can be quit."""
        if verb != "quit":
            return _known(self.where(name, close)) if verb == "open" else None
        name = name.strip(" .,;:!?")
        app = self.hands.app_name(name, exact=True)  # "exit the chat" is no app: the model reads that
        return Move("quit", text=app) if app and app != system.HERE.always_open else None

    def _names_a_place(self, words):
        return any(self.where(name) for name in _together(words.split()[1:]))

    def apps_in(self, words):
        """Every app of this Mac that these words name."""
        found = (self.hands.app_name(name.strip(" .,;:!?"), exact=True) for name in _together(words.split()))
        return {app for app in found if app}

    def is_quiet(self, said):
        """ "Stop listening" switches the hands-free voice off."""
        words = simple(said)
        return any(do == "quiet" and simple(way) == words for do, ways in BOOK["say"].items() for way in ways)

    def place(self, said):
        """(the app or site where it happens, the words without it) for "turn on dark mode in System Settings"."""
        text = said.strip(" .,!?")
        for do, pattern in _SAY:
            m = pattern.fullmatch(flat(text)) if do.startswith("in ") else None
            if m and (there := self.where(text[m.start("app") : m.end("app")])):
                return there, text[m.start("words") : m.end("words")]
        return None, said

    def leading(self, said):
        """What a sentence opens first, and the rest: "open Chrome and YouTube, then search for cats" opens two things
        before a model has read it, and while you still talk. The rest is empty when you stopped at "and then"."""
        found, start = [], joined(said)
        rest = said[start:]
        while rest:
            step, end = self._first_of(rest, also=found[-1].verb if found else "open" if start else "")
            if not step:
                break
            found.append(step)
            if not rest[end:].strip(" .,!?;:"):
                return found
            rest = rest[end:].lstrip(" .,!?;:")
            rest = rest[joined(rest) :]
        if found:
            return [*found, rest]
        there, rest = self.place(said)
        first = self.move(rest) if there and "://" not in there else None
        if first and first.verb == "open":  # "open YouTube in Chrome"
            return [to_open(there), rest]
        return [said[start:] or said]

    def _first_of(self, said, also):
        """`also`: what was asked before. After "open Chrome and", a name alone is enough."""
        ends = [m.end() for m in re.finditer(r"\S+", said)][:LONGEST]
        for end in reversed(ends):
            words, after = said[:end], said[end:].lstrip()
            if after and words[-1] not in ",.;:!?" and not joined(after):
                continue  # "open YouTube search for cats" was said in one breath
            name = words.strip(" ,.;:!?")
            if (move := self.move(name)) and move.verb in AT_ONCE:
                step = Named(name)
                step.verb = move.verb
                return step, end
            if also and self._by_name(also, name):
                return named_step(also, name), end
        return "", 0

    # learning
    def learn(self, said, route):
        """A big model understood this sentence, and it worked. When that took one move that only opens something, the
        next time needs no model."""
        verb, _, target = route[0].partition(" ") if len(route) == 1 else ("", "", "")
        said = said.strip(" .,!?")
        if self.move(said) or len(said.split()) > LONGEST or "{" in said:
            return
        if verb == "open" and "://" in target:
            self._learn_site(said, target)
        elif verb in AT_ONCE:
            self._learn_way(
                said, "app", lambda name: self.hands.app_name(name, exact=True) == target, f"{verb} {{app}}"
            )
        elif verb == "scroll":
            self._keep_way(said, route[0])

    def _learn_way(self, said, slot, fits, do):
        """Your own words, with a blank where the name was."""
        if part := _part(said, fits):
            a, b = part
            way = f"{said[:a]}{{{slot}}}{said[b:]}"
            if simple(_SLOT.sub("", way)):
                self._keep_way(way, do)

    def _keep_way(self, way, do):
        way, rows = way.lower(), self.log.habits()
        same = next((h for h in rows if h.get("say") == way), None)
        if same and same["do"] == do:
            same["times"] += 1
        elif same:
            rows.remove(same)  # it meant two things, so it is left to the model
        else:
            rows.append({"say": way, "do": do, "times": 1})
        self.log.keep_habits(rows)

    def _learn_site(self, said, address):
        at, rows = urlparse(address), self.log.habits()
        host = host_of(address)
        name = re.sub(r"[^a-z0-9]", "", host.rpartition(".")[0].rpartition(".")[2] or host)
        if at.path in ("", "/") and not at.query:
            if part := _part(said, lambda words: re.sub(r"[^a-z0-9]", "", flat(words)) == name):
                site = said[slice(*part)]
                if not self.where(site):
                    self.log.keep_habits([*rows, {"site": site, "address": f"{at.scheme}://{at.netloc}"}])
                if not self.move(said):
                    self._learn_way(said, "app", lambda words: words == site, "open {app}")
            return
        for key, value in parse_qsl(at.query):  # a part of the address holds the words that you wanted to find
            if simple(value) and _part(said, lambda words, value=value: simple(words) == simple(value)):
                way = re.sub(rf"([?&]{re.escape(key)}=)[^&]*", r"\1{words}", address)
                if not self.search("x", address):
                    self.log.keep_habits([*rows, {"host": host, "search": way}])
                return


def _known(target):
    """Opening it needs no permission: it is an app or a site that you use, and you said the rest."""
    return Move("open", text=target, known=True) if target else None


def _part(said, fits):
    """Where the words stand that fit, the longest first."""
    spots = [m.span() for m in re.finditer(r"[\w.&+-]+", said)]
    for size in range(min(len(spots), LONGEST), 0, -1):
        for n in range(len(spots) - size + 1):
            a, b = spots[n][0], spots[n + size - 1][1]
            if fits(said[a:b]):
                return a, b
    return None


def named(name, screen):
    """The number of the one thing in the window that has this name."""
    names = {" ".join(flat(name).split()), bare(name), *bare_kinds(name)}
    labels = [" ".join(flat(e.label).split()) for e in screen.elements]
    fits = [label for e, label in zip(screen.elements, labels, strict=True) if e.role not in FIELDS]
    if not names & set(fits):
        names = {c for n in names for c in difflib.get_close_matches(n, fits, 1, ALIKE) if c[0] == n[0]}
    found = [e.id for e, label in zip(screen.elements, labels, strict=True) if e.role not in FIELDS and label in names]
    return found[0] if len(found) == 1 else None
