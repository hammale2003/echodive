"""A pretend Mac. Used by the demo and the tests, so both run on any computer."""

import re
import sys
from urllib.parse import unquote_plus

from . import system
from .brains.openai import Answer
from .core import prompts, tricks
from .core.gate import joins
from .core.prompts import AFTER, FOR_THE_MAC, JUDGE, LATER, MEANS, PLAN
from .core.screen import FIELDS, Element, Screen
from .core.spoken import closest, like_an_order, yes_or_no
from .core.words import only_place, value_of


class PretendMac:
    """A small Mail app that behaves like the real one."""

    def __init__(self, yes=True, say=None):
        self.yes, self.say = yes, say or (lambda text: None)
        self.app, self.writing, self.sent = "Mail", False, False
        self.body, self.did, self.asked, self.pointed = "", [], [], []
        self.explained, self.mouse, self.marked = [], None, ""  # what was said about what, and what you mean by "this"

    def look(self):
        if self.app != "Mail":
            return Screen(self.app, 2, "Start", [Element(1, "searchfield", "Search")])
        found = [Element(1, "button", "New Message"), Element(2, "searchfield", "Search")]
        if self.writing:
            found += [Element(3, "textarea", "Body", self.body), Element(4, "button", "Send")]
        return Screen("Mail", 1, "Inbox", found, ["Message sent"] if self.sent else [])

    def commands(self, screen):
        return []

    def _note(self, *what):
        self.did.append(what)
        self.say("   did: " + " ".join(map(str, what)))

    def click(self, screen, el, how="click"):
        self._note(how, el.label)
        if el.label == "New Message":
            self.writing = True
        elif el.label == "Send":
            self.writing, self.sent = False, True

    def drag(self, screen, el, onto):
        self._note("drag", el.label, onto.label)

    def type(self, screen, el, text, top=False):
        self._note("type", el.label, text)
        if el.label == "Body":
            self.body = text + self.body if top else self.body + text

    def replace(self, screen, el, old, new):
        self._note("replace", el.label, old, new)
        self.body = _corrected(self.body, old, new)

    def set(self, screen, el, to):
        self._note("set", el.label, to)
        return to

    def cursor(self, screen):
        return next((e for e in screen.elements if e.cursor), None)

    def picture(self, screen):
        return None

    def close_up(self, screen, el):
        return b""

    def words(self, screen):
        return []

    def read(self, screen):
        return "\n".join([*(e.text or e.label for e in screen.elements), *screen.texts])

    def press(self, screen, keys):
        self._note("press", keys)

    def scroll(self, screen, way, el=None):
        self._note("scroll", way, *([el.label] if el else []))

    @staticmethod
    def language(text):
        return ""

    @staticmethod
    def app_names():
        return ["Mail", "Safari", "Notes", "Calendar", "1Password"]

    def app_name(self, text, exact=False):
        return closest(text, self.app_names(), exact)

    def open(self, target):
        self._note("open", target)
        self.app = target

    def quit(self, target):
        self._note("quit", target)
        self.app = "Finder" if target == self.app else self.app

    @staticmethod
    def keys_of(el):
        return "cmd+q" if " > Quit " in el.label else ""

    def ask(self, question, stopping):
        self.asked.append(question.text)
        self.say("   asks you: " + question.text.replace("\n\n", " | ").replace("\n", " | "))
        self.say("   you say: " + ("Do it" if self.yes else "No"))
        question.put(self.yes if question.kind == "confirm" else "yes" if self.yes else None)

    def still_there(self, el):
        return True

    def wait_for_owner(self, stopping, el=None):
        pass

    def still_writes_in(self, screen, el):
        return True

    def same_window(self, screen):
        return True

    def meant(self, screen):
        return self.mouse, self.marked

    def idle(self):
        return 0.0

    def says(self, text):
        self.explained.append(("", text))

    def point_at_nothing(self):
        pass

    def point(self, el, says=""):
        self.pointed.append(el.label)
        if says:
            self.explained.append((el.label, says))
        return el.rect, 0.0

    def settle(self):
        pass


def _corrected(text, old, new):
    start, length = only_place(text, old) if old else (0, len(text))
    return text[:start] + new + text[start + length :]


DESK = ("Mail", "Notes", "System Settings", "Safari", "Google Chrome", "Finder", "WhatsApp")
BROWSERS = ("Safari", "Google Chrome")


class PretendDesk(PretendMac):
    """A few small apps that remember what was done, to try whole tasks with a real model."""

    def __init__(self, app="Finder"):
        super().__init__()
        self.app, self.page, self.dark, self.sent = app, "", False, []
        self.mail, self.notes, self.cart = None, {"Courses": "lait"}, []
        self.typed = self.found = ""  # on a web page
        self.focus, self.marked = "", False  # the field with the cursor, and is all of its text marked
        self.window = ""  # what a menu command did to it: "filled", "full screen", "left", "closed"
        self.playing, self.ad = True, 3  # looks until the ad of a video may be skipped. None: it is gone
        self.chats = {"Lina Haddad": "see you at 8", "Karim Benali": "ok", "Famille": "a photo", "Yanis Roy": "thanks"}
        self.message, self.told = "", []  # what is written in the open chat, and (to whom, the text) that went out
        self.at, self.long = 42, 1800  # where the video is, and how long it takes, in seconds

    def look(self):
        def screen(title, *items, texts=()):
            rows = [Element(i, *item) for i, item in enumerate([*items, *MENUS], 1)]
            for e in rows:
                if e.role in FIELDS:  # as on a real Mac: the beginning, and all of it
                    e.text, e.value, e.cursor = e.value, " ".join(e.value.split())[:80], e.label == self.focus
            page = self.page.partition(" ")[0] if self.app in BROWSERS and "://" in self.page else ""
            number, web = hash(self.app) % 999 + 1, self.app in BROWSERS
            return Screen(self.app, number, title, rows, list(texts), browser=web, page=page)

        if self.app == "Mail":
            said = ["Message sent"] if self.sent else []
            fields = [("textfield", "To"), ("textfield", "Subject"), ("textarea", "Message body")]
            draft = [(r, n, self.mail[n]) for r, n in fields] + [("button", "Send")] if self.mail else []
            title = "New Message" if draft else "Inbox"
            return screen(title, ("button", "New Message"), ("searchfield", "Search"), *draft, texts=said)
        if self.app == "Notes":
            rows = [("row", name) for name in self.notes]
            text = [("textarea", "Note text", self.notes[self.page])] if self.page in self.notes else []
            return screen(self.page or "Notes", ("button", "New Note"), ("button", "Delete"), *rows, *text)
        if self.app == "System Settings":
            state = "on" if self.dark else "off"
            inside = [("checkbox", "Dark mode", state)] if self.page == "Appearance" else []
            rows = [("row", name) for name in ("Wi-Fi", "Bluetooth", "Appearance", "Sound")]
            return screen(self.page or "Settings", ("searchfield", "Search"), *rows, *inside)
        if self.app == "WhatsApp":
            return self._chat(screen)
        if self.app in BROWSERS and "://" in self.page:
            words = [f"Results for {self.found}"] if self.found else []
            page = screen(self.page, ("textfield", "Address"), ("searchfield", "Search", self.typed), texts=words)
            return self._youtube(page) if "youtube.com" in self.page else page
        if self.app == "Google Chrome":
            return screen("New Tab", ("textfield", "Address"))
        if self.app == "Safari":
            texts = ["Blue shoes, 89 €", f"Cart: {len(self.cart)} items"]
            return screen("Shop", ("textfield", "Address"), ("link", "Bags"), ("button", "Add to cart"), texts=texts)
        names = ("Invoice March.pdf", "Invoice May.pdf")
        return screen("Documents", *[("row", n, "selected" if n == self.page else "") for n in names])

    def click(self, screen, el, how="click"):
        self._note(how, el.label)
        self.focus, self.marked = el.label if el.role in FIELDS else "", False
        if el.label == "Apple > System Settings…":
            self.app, self.page = "System Settings", ""
        elif el.role == "command":
            self.window = COMMANDS.get(el.label) or self.window
        elif el.label == "New Message":
            self.mail = {"To": "", "Subject": "", "Message body": ""}
        elif el.label == "Send" and self.app == "WhatsApp":
            self._tell_them()
        elif el.label == "Send":
            self.sent.append(self.mail)
            self.mail = None
        elif el.label.partition(",")[0] in self.chats:
            self.page, self.message, self.typed = el.label.partition(",")[0], "", ""
        elif el.label == "New Note":
            self.page = "New Note"
            self.notes[self.page] = ""
        elif el.label == "Dark mode":
            self.dark = not self.dark
        elif el.url:
            self.page = f"{el.url} {el.label}"
        elif el.label in ("Pause (k)", "Play (k)"):
            self.playing = not self.playing
        elif el.label == "Skip":
            self.ad = None
        elif el.label == "Add to cart":
            self.cart.append("shoes")
        elif el.role == "row":
            self.page = el.label

    def type(self, screen, el, text, top=False):
        self._note("type", el.label, text)
        marked, self.focus, self.marked = self.marked and self.focus == el.label, el.label, False
        if text_of := self._holds_text():
            there = text_of[0][text_of[1]]
            behind = joins(self.app, el, there, text) if there and not marked else None
            text_of[0][text_of[1]] = text + there if top else text if behind is None else there + behind
        elif el.label == "Search" and ("://" in self.page or self.app == "WhatsApp"):
            self.typed = text

    def replace(self, screen, el, old, new):
        self._note("replace", el.label, old, new)
        self.focus, self.marked = el.label, False
        if text_of := self._holds_text():
            text_of[0][text_of[1]] = _corrected(text_of[0][text_of[1]], old, new)

    def set(self, screen, el, to):
        self._note("set", el.label, to)
        self.at = value_of(to, self.at, el.limits)
        return _clock(self.at, self.long)

    def press(self, screen, keys):
        super().press(screen, keys)
        self.marked = keys == "cmd+a"
        if keys in ("enter", "return"):
            text_of = self._holds_text()
            if text_of and self.focus in ("Note text", "Message body"):
                text_of[0][text_of[1]] += "\n"
            elif text_of and self.focus == "Compose message" and self.message:
                self._tell_them()
            self.found = self.typed

    def _tell_them(self):
        self.told.append((self.page, self.message))
        self.message = ""

    def _holds_text(self):
        """Where the text of the field with the cursor is kept."""
        if self.mail and self.focus in self.mail:
            return self.mail, self.focus
        if self.app == "WhatsApp" and self.focus == "Compose message":
            return self.__dict__, "message"
        return (self.notes, self.page) if self.focus == "Note text" and self.page in self.notes else None

    def commands(self, screen):
        return [
            Element(200 + n, "command", name) for n, name in enumerate((*COMMANDS, f"{self.app} > Quit {self.app}"))
        ]

    def _chat(self, screen):
        """The last three conversations, or those that the search finds, and the one that is open."""
        self.page = self.page or "Lina Haddad"
        found = [name for name in self.chats if self.typed.lower() in name.lower()]
        rows = [
            ("row", f"{n}, {self.chats[n]}", "selected" if n == self.page else "")
            for n in found[: len(found) if self.typed else 3]
        ]
        send = [("button", "Send")] if self.message else []
        return screen(
            "WhatsApp", ("searchfield", "Search", self.typed), *rows, ("button", f"{self.page}, online"),
            ("button", "Voice call"), ("textarea", "Compose message", self.message), *send,
        )  # fmt: skip

    def _youtube(self, page):
        """An ad first, then videos, as on the real page."""
        page.title = f"{self.found or 'Home'} - YouTube"
        if "/watch" in self.page:
            page.title = self.page.partition(" ")[2] + " - YouTube"
            names = ["Pause (k)" if self.playing else "Play (k)", "Mute (m)", "Next (SHIFT+n)"]
            names += ["Skip"] if self.ad == 0 else []
            page.texts += [] if self.ad is None else ["Sponsored", "1 of 1", "0:15"]
            self.ad = self.ad and self.ad - 1  # the button comes after a while
            page.elements += [Element(80 + n, "button", name) for n, name in enumerate(names)]
            told = _clock(self.at, self.long)
            page.elements.append(Element(79, "slider", "Seek slider", str(self.at), limits=(0, self.long), told=told))
            for n in (8, 9):
                url = f"https://www.youtube.com/watch?v={n}"
                page.elements.append(Element(90 + n, "link", f"Video {n} to see next", rect=(60, 9 * n, 9, 9), url=url))
            self.at += 1 if self.playing else 0
        else:
            about = f"about {self.found}" if self.found else "that is popular"
            links = [("An ad", "https://ads.example")]
            links += [(f"Video {n} {about}", f"https://www.youtube.com/watch?v={n}") for n in (1, 2)]
            for n, (label, url) in enumerate(links):
                page.elements.append(Element(90 + n, "link", label, rect=(0, 90 * n, 9, 9), url=url))
        return page

    @staticmethod
    def language(text):
        """The real one of this computer: a small model writes in the wrong language without it."""
        if sys.platform == "win32":
            from .win.computer import language_name
        else:
            from .mac.speech import language_name
        return language_name(text)

    @staticmethod
    def app_names():
        return [*DESK, "Réglages Système"]  # both, as on a real Mac

    def app_name(self, text, exact=False):
        found = closest(text, self.app_names(), exact)
        return "System Settings" if found == "Réglages Système" else found

    def open(self, target):
        self._note("open", target)
        if "://" in target:
            self.app = self.app if self.app in BROWSERS else "Safari"
            self.page, self.typed, self.found = target, "", unquote_plus(target.partition("=")[2])
            return
        if target.startswith(system.MAC.settings):
            pages = ("Wi-Fi", "Bluetooth", "Appearance", "Sound")
            self.app, self.page = "System Settings", next((p for p in pages if p.lower() in target.lower()), "")
            return
        if target not in DESK:
            raise RuntimeError(f"cannot open {target}")
        self.app, self.page = target, ""


def _clock(at, long):
    return " of ".join(f"{round(n) // 60} minutes {round(n) % 60} seconds" for n in (at, long))


COMMANDS = {  # a part of what macOS lists for a real app, and what it does to the window here
    "Apple > System Settings…": "", "Apple > Lock Screen": "locked", "Apple > Force Quit…": "",
    "File > New Window": "", "File > New Tab": "new tab", "File > Close Tab": "", "File > Close Window": "closed",
    "File > Print…": "", "Edit > Undo": "", "Edit > Copy": "", "Edit > Paste": "", "Edit > Select All": "",
    "View > Zoom In": "", "View > Zoom Out": "", "View > Hide Sidebar": "", "View > Enter Full Screen": "full screen",
    "Window > Minimize": "minimized", "Window > Zoom": "filled", "Window > Fill": "filled", "Window > Center": "",
    "Window > Move & Resize > Left": "left", "Window > Move & Resize > Right": "right",
    "Window > Full Screen Tile > Left of Screen": "left", "Window > Full Screen Tile > Right of Screen": "right",
    "Window > Bring All to Front": "", "Help > Search": "",
}  # fmt: skip
MENUS = [("menu", name) for name in ("Apple", "File", "Edit", "View", "Window", "Help")]


class ScriptedBrain:
    """Answers with prepared lines, one list of chunks per turn."""

    def __init__(self, turns, picks=None):
        self.turns, self.prompts = list(turns), []
        self.picks = picks or {}  # what you say: the button or command that does it
        self.means = {}  # what you say: what the model makes of it, when that is not obvious
        self.changes = {}  # (the question, what you say): what moves, or what is written
        self.plans = {}  # what you say: the steps of it, when it is more than one thing
        self.ways = {}  # what you say: the names of what has to be pressed for it, one after the other
        self.answers = {}  # what you ask: what the window says about it
        self.explains = {}  # what you do not understand: (name of a thing, sentence about it), one after the other
        self.sought = {}  # what you say: the words to look for, when it is not on the screen
        self.whom = {}  # what you say: for whom that text is
        self.sends = set()  # what you say, when the text has to go out at once
        self.quits = set()  # what you say, when the whole app that you name has to end
        self.names = set()  # what you say, when you name a thing and do not ask for a search
        self.does = {}  # what you say, or the name of a button: what the click does, when it is more than to open
        self.verdict = "no"  # is it done now? A scripted dive ends when its script says so

    def think(self, system, prompt, grammar="", picture=None, like=()):
        if system == prompts.TEACH:
            self.prompts.append(prompt)
            for name, text in self.explains[re.search(r'They ask: "(.*?)"', prompt)[1]]:
                number = re.search(r"^(\d+) .*" + re.escape(name), prompt, re.M)[1]
                yield f'say {number} "{text}"\n'
            return
        if system == JUDGE:
            yield self.verdict
            return
        self.prompts.append(prompt)
        yield from self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]

    def ask(self, turns, grammar="", slot=None, chances=0, most=160):
        """The short questions about what to press, and whether you talk to the Mac."""
        system, prompt = turns[0]["content"], turns[-1]["content"]
        said = re.search(r'(?:They (?:say|ask)(?: in \w+)?: "|SAID: )(.*?)(?:"$|" \(|"\nThe click|\.? =>$)', prompt)
        said = said[1] if said else ""
        if system == tricks.TRICK:
            return Answer("no")
        if system == prompts.WHOLE:
            return Answer("yes" if len(self.explains[said]) > 1 else "no")
        if system == prompts.WANTS:
            return Answer(prompts.EXPLAIN if said in self.explains else "do")
        if system in (MEANS, FOR_THE_MAC, AFTER, LATER, prompts.SEARCHES):
            about = "SAID: " if system in (LATER, prompts.SEARCHES) else "HEARD: "
            return Answer(self._hear(system, prompt.partition(about)[2][:-3]))
        if system.startswith(PLAN):
            return Answer(self.plans.get(said, "DO"))
        if system in (prompts.TELL, prompts.SENDS, prompts.QUITS):
            true_for = {prompts.TELL: self.answers, prompts.SENDS: self.sends, prompts.QUITS: self.quits}[system]
            return Answer("yes" if said in true_for else "no")
        if system in (prompts.READ, prompts.SOUGHT, prompts.WHOM):
            known = {prompts.READ: self.answers, prompts.SOUGHT: self.sought, prompts.WHOM: self.whom}[system]
            return Answer(known.get(said, "nothing"))
        if system == prompts.DOES:
            return Answer(self.does.get(said, "opens"))
        if system == prompts.PRESS:
            return Answer(self.does.get(prompt.partition(": ")[2], "opens"))
        if system == prompts.FOUND:  # "play" and only a button "Pause", or the other way round
            asked, _, thing = prompt.lower().partition('they say: "')[2].partition('"\nthe button: ')
            other = {"play": "pause", "pause": "play"}.get(asked, "no such thing")
            return Answer("opposite" if other in thing else "place")
        if system == prompts.NEXT:
            asked, _, new = prompt.partition('They said: "')[2].partition('"\nPressed: ')
            names, new = self.ways.get(asked, ()), new.partition("New: ")[2]
            return Answer(next((line[0] for line in new.splitlines() if any(n in line for n in names)), "N"))
        if system == prompts.KINDS:
            return Answer("\n".join(f"{line[0]} line or thing" for line in prompt.splitlines()[1:]))
        if system in (prompts.SLIDERS, prompts.FILL, prompts.TEXT):
            return Answer(self.changes.get((system, said), "NO"))
        view, _, rest = prompt.partition("They say: ")
        name = next((n for s, n in self.picks.items() if s in rest), "")
        names = [name] if name else next((names for s, names in self.ways.items() if s in rest), ())
        names = names if system in (prompts.WAY, prompts.CHECK) or name else ()
        seen = rest.splitlines()[1:] if system == prompts.CHECK else view.splitlines()
        lines = [line for line in seen if any(n in line for n in names)]
        if system == prompts.WAY:  # what you typed to look for it is not it
            lines = [line for line in lines if line.split()[1] not in FIELDS]
        if system == prompts.CHECK:
            return Answer(lines[0][0] if lines else "N")
        if system == prompts.WAY:
            return Answer(f"the place for it | {lines[0].split()[0] if lines else 'nothing'}")
        if system == prompts.MENUS:
            return Answer(f"do it | {lines[0] if lines else 'nothing'}")
        return Answer(f"do it | - | - | {lines[0].split()[0] if lines else 'nothing'}")

    def _hear(self, system, said):
        if said in self.means:
            return self.means[said]
        if system in (AFTER, LATER):
            return "no"
        if system == prompts.SEARCHES:
            return "no" if said.rstrip(".") in self.names else "yes"
        if system == FOR_THE_MAC:
            return "yes" if like_an_order(said) else "no"
        return {True: "do it" if len(said.split()) > 1 else "only yes", False: "no", None: "other"}[yes_or_no(said)]


def demo(home):
    """One whole dive on the pretend Mac. No model, no permission, nothing real."""
    from .config import defaults
    from .core.diver import Diver
    from .core.logbook import Logbook

    mac = PretendMac(say=print)
    brain = ScriptedBrain(
        [["click 1\n"], ['type 3 "See you at 8"\n'], ["click 4\n"], ['done "The message is sent." seen "Message sent"']]
    )
    diver = Diver(defaults() | {"mode": "act"}, mac, Logbook(home), lambda cfg, name: brain)
    diver.switch(True)
    goal = "write to Sam: see you at 8"
    print("Pretend Mail window:\n" + mac.look().render() + f"\n\nGoal: {goal}\n")
    result = diver.dive(goal)
    print("\nResult:", result)
    return mac.sent
