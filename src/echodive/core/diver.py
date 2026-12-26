"""The harness: look, think, check, move, look again.

Diver is the long-lived switch and the single owner of the hands.
Dive is one goal, from the first look to the last move.
"""

import collections
import json
import re
import threading
import time
from dataclasses import replace
from functools import partial
from urllib.parse import urlparse

from .. import brains, system
from . import gate, prompts
from .ahead import Answer, Early, Known, Newest, Silent
from .choose import (
    MOST_NEW,
    NOT_AN_ORDER,
    NOT_FOR_US,
    NOT_THE_REST,
    Choice,
    Chooser,
    Perhaps,
    says_its_name,
)
from .gate import plain
from .instinct import exactly_named, is_stop, remembered
from .language import (
    AT_ONCE,
    EXPLAINS,
    SAYS,
    WORDS_ONLY,
    YES_OR_NO,
    Move,
    answer_so_far,
    failed_move,
    grammar,
    lines,
    parse,
    shortcut,
    words_only,
)
from .layout import CONTENT, holds, same_kind, short, sort_of
from .layout import words as words_of
from .lesson import THINK, Lesson, name_step, parts, quote, read_step, without_words
from .logbook import Logbook
from .meaning import APP, DO, DO_IT, FIND, LONG_TEXT, NO, OTHER, Meaning, before
from .phrases import Find, Phrases, host_of, to_find, to_open
from .picture import looks_new
from .question import Question
from .screen import CLOCK, CLOSE_WINDOW, FIELDS, PLACES, Element, Screen, is_in
from .sight import Sight
from .spoken import heard, joined, like_an_order, without_politeness, yes_or_no
from .words import correction

OFF = f"Echodive is off. Switch it on in {system.HERE.switch}."
SAID_NO = "the owner said no"
ENOUGH = "refused: this button did its work already. If the goal is reached, answer done"
WRITES_IN = ("textfield", "textarea", "combobox")
ONCE_MORE = {"next", "suivant", "more", "plus", "continue", "continuer", "back", "retour", "previous", "precedent",
             "ok", "allow", "autoriser", "skip", "passer", "close", "fermer"}  # fmt: skip
ADDRESS = r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
AGAIN = "refused: you did exactly this on this same screen before. If the goal is reached, answer done"
DOUBTED = "Write only the name, or ask for the address. If you do read it on the screen, do the same once more"
WRITTEN = "refused: that text is already in this field. Go on with the next step, or answer done"
BY_NAME = "When you do mean this app, write quit and its name"
NO_MOVE = "not done, this is no valid move"
GONE = "not done, it was gone or had another name by then. Look at the new map and press it there"
NOT_IN_IT = "not done, the cursor is not in that field any more"
STILL_TO_DO = "you say that this is finished, but your last move did not work. Do it now, or answer end when it is so"
CHANGED = ". Now on the map: "
# The slider itself says where it is, pointing at something changes nothing, and an app that quit is gone.
CERTAIN = ("set", "show", "quit")
LOOKS = ("read", "scroll", "show", "wait")  # to know more, before an answer. No window has to show that they worked
FEW = 4  # a window with fewer readable things than this shows a drawing, a game or a page that macOS cannot describe
LOADING = f"The model on this {system.HERE.computer} is still loading. Until then, say “Echodive” first"
NO_ANSWER = f"The model on this {system.HERE.computer} does not answer, so say “Echodive” first"
APPEARS = 15  # seconds to wait for a button that comes by itself
YOUR_TURN = 120  # seconds that it waits for you, when you do the steps yourself
RESTS, LOOKS_AGAIN = (
    1.0,
    1.0,
)  # seconds without your mouse and keyboard before it looks at what you did, and between looks
MOST_SAID = 12  # sentences of one explanation
READING, READS, TALKS = (
    1.0,
    17,
    40,
)  # seconds to find a sentence, then letters in a second that you read, or that a voice says at most
WIDE, HIGH = 700, 120  # in a bigger thing, the cursor goes to the point itself and not to the middle
YOU_STOPPED = "I am not waiting any more. Say “go on” when you want the next step."
DEEP = 4  # presses that the model on this Mac may need for one thing: the settings, a page of them, a button there
NO_BUTTON, NOT_HERE = "I see no button for that now.", "I do not see that here."
NO_ROOM = " Too little memory is free to look at the picture, so I only know the names."
NOT_FOUND = "I looked for “{}”, and I do not see what you mean there."
NO_CONVERSATION = "I do not see a conversation with “{}” here."
NO_PLACE = "I see nothing here to write that in."
ALREADY = "That looks done already: I only see “{}”."
SOMETHING_NEW = "make something new to write in"  # asked of the model on this Mac, which finds "New Note" or "Compose"
SEND_IT = "send it"
FRESH = 1.0  # seconds that a look at the screen stays good when nothing seems to have moved
SHORT = 6  # words. A longer sentence that is no order cannot be the name of a button either
OF_THE_MAC = "Apple > "  # so its menu is called in every language
PASSES_ON = 120  # seconds after "Forward" in a chat, where the next "Forward" sends
REMEMBERS = 300  # seconds that "do it again" and "not that one" may be about what was asked before
CORRECTS, MOST_CORRECTING = 60, 12  # seconds after an order, and words, that may correct it without being an order
TRY_AGAIN = 30  # seconds before a model that did not start is asked again to read ahead
MENUS_LAST = 20  # seconds before the menus of the same window are read again
ANSWERS = {"link": 3.0, "row": 1.5, "cell": 1.5}  # seconds before it is said that a press changed nothing
USUAL = 0.8  # the same, for a button
GROWS = 1.5  # the same, when a big model says that it is done: a window may grow or open slowly
SOON = 0.5  # the same, when you gave another order meanwhile
FIRST_WORD = 15  # seconds that a quick brain in the cloud may be silent, before the local one takes over
STAYS_GOOD = 10  # seconds that an answer to words that you were still saying can be used
MOST_EARLY = 3  # such answers for one sentence: each one is a question to the cloud
PAGE_LOADS = 10  # seconds a page may take before its links are given up
PAGE_CALMS = 4  # seconds that a big model waits at most for a page that keeps growing
STILL = 2.5  # seconds without anything new, and a page is complete
UNSURE = "pressed, but the app did not confirm it. Look at the map before pressing again"
LESSON = "You are showing me a task. Choose “Finish the lesson” in the menu, or say “stop” to forget it."
HOW_TO_NAME = """Lesson finished. Now say in one sentence what you did, with the same words you typed.

For example: write to Sam that I am late

Next time you can change those words."""


_AGAIN = (
    r"\d|\b(?:two|three|four|five|twice|times|again|each|every|all|deux|trois|quatre|cinq|fois|encore|chaque|tou\w+)\b"
)


def _simple(text):
    return " ".join(re.findall(r"\w+", plain(text)))


def moves_focus(keys):
    """These leave the window as it was."""
    return keys in ("tab", "shift+tab", f"{system.HERE.main}+a")


def _backwards(plan, said):
    """Does it begin with a search for what you said last?"""
    places = [said.lower().find(words.lower()) for _, words in plan]
    return bool(plan) and plan[0][0] == FIND and -1 not in places and places != sorted(places)


def _own_words(text):
    """The words that say something: no "the" and no "you"."""
    return {plain(w) for w in re.findall(r"\w+", text) if len(w) > 3 or w.isupper() and len(w) > 1 or w.isdigit()}


def _unsure(step):
    """Words from the room that may be no order at all."""
    return isinstance(step, Perhaps) and not step.named


def _one_more(pressed, new, guess):
    """ "Play the video" opened one, and what is new are only more videos. After a guess they must be more alike: the
    right thing may be a page further on the same site."""
    return bool(pressed) and (same_kind(pressed, new) or not guess and sort_of(pressed) == sort_of(new))


def _quit_it(app, note):
    """What you are told: the app is gone, was not open, or is still there."""
    return f"Quit: {app}" if note == "done" else f"{note.removeprefix('failed: ')}."


def nothing_written(el):
    """A new mail with your signature in it, or an answer above the mail that it answers: its first line is empty."""
    return el is not None and el.role == "textarea" and bool(el.text.strip()) and not el.text.split("\n")[0].strip()


def _same_words(said):
    """Whisper may still add a capital or a full stop."""
    return " ".join(said.lower().strip(" .!").split())


class Diver:
    def __init__(self, cfg, hands, logbook=None, make_brain=brains.make):
        self.cfg, self.hands, self.make_brain = cfg, hands, make_brain
        self.log = logbook or Logbook(journal=cfg["journal"])
        self.phrases = Phrases(self.log, hands)
        self.on = False
        self.status = "off"
        self.stopping = threading.Event()
        self.busy = threading.Lock()
        self.screen = None
        self.last_typed = None
        self.goal = ""
        self.notes = []
        self.question = None  # what the owner is being asked right now
        self.todo = None  # the steps of the request under way. Empty for a moment between two requests
        self.later, self.working = collections.deque(), False  # what you said meanwhile, and is somebody doing it
        self.saying = self.failed = None  # the steps of your last sentence, and of the last request that went wrong
        self.lock = threading.Lock()  # for all of these: you go on talking while a step is being done
        self.helper = ""  # the local model that listens while a brain in the cloud does the work
        self.deaf = ""  # why that model cannot listen now. Meanwhile nothing goes to the cloud without the name
        self._model = None, None, None, None
        self.known, self.ahead, self.learned = Known(), Newest(), None
        self.looking, self.eye = Newest(), threading.Lock()  # reads the picture ahead, and one is taken at a time
        self.look_again, self.shown = 0.0, None  # a picture that was taken before this is old, and the last one
        self.last_plan = ("plan", "", ""), None  # the newest words that were planned, and the steps
        self.seen_ahead = None, 0.0  # a look at the screen before you spoke, and when
        self.aimed_at = ""  # the words that the cursor is already on
        self.no_model_until = 0.0  # when nothing answers, it is not started again and again
        self.menus = None, 0.0, []  # whose menus, when they were read, and what is in them
        self.latest = None  # the last dive, for a sentence that goes on
        self.early, self.guesses = None, 0  # what a big model answers to words that you may still be saying
        self.rounds = 0  # jobs done so far: a look that was taken during one is old
        self.recent = collections.deque(maxlen=3)  # (when, which brain, what you asked and what was done)
        self.whole_text = ""  # of a window, when a model asked for it in this dive. Never saved
        self.below = {}  # what stood in a new letter before anything was written: your signature. Never saved
        self.on_step = self.on_result = lambda *_: None  # the app shows these
        self.on_answer = self.on_question = lambda *_: None  # and says these
        self.on_say = lambda text: None  # says one sentence, and gives back a question: is it still being said?
        self.lesson = None  # what the owner is showing right now
        self.last_result = ""
        self.last_proof = ""  # the words on screen that showed the last dive worked
        self.approved = []  # what the owner already allowed in this dive
        self.passing_on = "", 0.0  # the chat app where "Forward" was pressed, and when
        self.typed = []  # in this dive, only to show it when asking. Never saved
        self.went_to = ""  # the conversation or note that this dive opened to write in, for the same question
        self.done, self.plan = [], []  # steps of this dive in plain words: behind us, and known ahead
        self.coming = []  # the next steps of a request with several, as the owner said them
        self.dives = 0  # finished so far, so a screen can tell a new result from an old one

    # the switch
    def switch(self, on):
        self.on = on
        if not on:
            self.stop()
        self.status = "ready" if on else "off"

    def stop(self):
        with self.lock:
            self.later.clear()
            self.failed = self.saying  # nor what you were still saying
        self.stopping.set()
        self._drop_early()
        self.aimed_at = ""
        if self.lesson:
            self._end_lesson()

    @property
    def acting(self):
        return self.cfg["mode"] == "act"

    # what callers use
    def look(self):
        return self._alone(lambda: self.see().render())

    def act(self, line):
        """One move sent by another agent over MCP."""
        move = parse(line)
        if move is None or move.verb in SAYS:
            return "Not a valid move."

        def job():
            self.goal = ""  # the owner said nothing here, so web addresses are confirmed
            if self.screen is None:
                self.see()
            if move.verb == EXPLAINS:
                return "said" if self.says(move.text, self.thing_of(move)) else "stopped"
            self.find_places(move)
            worked, note = self.move(move)
            return self.whole_text if worked and move.verb == "read" and self.acting else note

        return self._alone(job)

    def dive(self, goal):
        said = without_politeness(goal)

        def job():
            if self.listens and not self.sure(self.phrases.leading(said)[0]):  # the model is told what is in front
                self.seen_ahead = self.glance(), time.monotonic()
            return self._one_by_one(self.cut(said, think=True), for_sure=True)

        return self._alone(job)

    @property
    def small(self):
        """Is the brain a model on this Mac? Then it may read every menu, and is asked small questions."""
        return brains.on_this_mac(self.cfg, self.cfg["brain"])

    # what you mean: asked of the model on this Mac, whoever does the work
    @property
    def listens(self):
        """Is there a model on this Mac that can say what you mean?"""
        return self.small or bool(self.helper)

    def _local(self):
        name = self.cfg["brain"] if self.small else self.helper
        wanted = (name, str(self.cfg["brains"].get(name)))
        if self._model[0] != wanted:
            brain = self.make_brain(self.cfg, name)
            self._model = wanted, Meaning(brain), Chooser(brain), Sight(brain)
        return self._model

    @property
    def model(self):
        return self._local()[1]

    @property
    def chooser(self):
        return self._local()[2]

    @property
    def sight(self):
        return self._local()[3]

    def wake_model(self):
        """Start the local model, so that it can listen while a brain in the cloud does the work."""
        if self.small:
            return
        self.deaf = LOADING
        try:
            brain = self.make_brain(self.cfg, "local")
            brain.resolve()
            self.helper = "local"
        finally:
            self.deaf = ""  # without any model, whoever asked for it tells the owner what that means

    def _understand(self, ask, otherwise):
        """Without a model on this Mac, a few usual words have to do."""
        try:
            return ask(self.model) if self.listens else otherwise()
        except brains.BrainError:
            return otherwise()

    def is_for_me(self, said):
        """Is it an order, or do you talk to somebody else? A list of words is a bad judge of that, so it does not
        decide what leaves this Mac while the model is only late."""
        key = ("order", _same_words(said))
        if self.listens:
            try:
                answer = self.known.get(key, lambda: self.model.is_order(said))
                self.deaf = ""
                return answer
            except brains.BrainError:
                self.deaf = "" if self.small else NO_ANSWER
        return not self.deaf and like_an_order(said)

    def corrects(self, said):
        """Is it about what was done a moment ago: "not that one", "a bit more", "to Karim, not to Sara"?"""
        when, _, what = self.recent[-1] if self.recent else (0.0, "", "")
        if not self.listens or time.monotonic() - when > CORRECTS or len(said.split()) > MOST_CORRECTING:
            return False
        done = what.partition("”.")[0].strip("“")
        try:
            return self.known.get(("after", done, _same_words(said)), lambda: self.model.corrects(said, done))
        except brains.BrainError:
            return False

    def comes_later(self, said):
        """May the button for it come by itself in a moment?"""
        try:
            return self.known.get(("later", _same_words(said)), lambda: self.model.comes_later(said))
        except brains.BrainError:
            return False

    def asks(self, said):
        """Do you want to be told something? For a model on this Mac that does the work alone."""
        return self.known.get(("asks", _same_words(said)), lambda: self.model.asks(said))

    def wonders(self, said):
        """Do you want something explained, or to learn how it is done? The same."""
        return self.known.get(("wonders", _same_words(said)), lambda: self.model.wonders(said))

    def explain(self, said, screen):
        """(thing, sentence), one after the other, from the model on this Mac."""
        try:
            mouse, marked = self.hands.meant(screen)
        except Exception as e:  # most sentences do not need it
            print("mouse:", e, flush=True)
            mouse, marked = None, ""
        return self.model.explain(said, screen, mouse, marked, self.hands.language(said))

    def quits(self, said):
        """Do these words want the app that they name to end as a whole? For a model on this Mac that works alone."""
        try:
            return self.known.get(("quits", _same_words(said)), lambda: self.model.quits(said))
        except brains.BrainError:
            return False

    def _may_ask(self, said, think):
        """Without `think`, it may be a question as long as nobody looked at that."""
        if think:
            return self._understand(lambda model: self.asks(said), lambda: False)
        return self.known.ready(("asks", _same_words(said))) is not False

    def may_be_there(self, said):
        """ "The grey shoes" sound like something to look for, but the picture may show them. "Search for grey shoes" is
        a search."""
        return (
            self.small
            and self.sight.sees
            and not self.known.get(("searches", _same_words(said)), lambda: self.model.searches(said))
        )

    def sought(self, said):
        """The words to look for when what you name is not on the screen. Empty when you name nothing like that."""
        front = self._front()
        return self.known.get(("sought", _same_words(said), front), lambda: self.model.sought(said, front))

    def meant_for(self, said):
        """The person or the group that a text is for, in your own words."""
        return self.known.get(("meant for", _same_words(said)), lambda: self.model.meant_for(said))

    def sends(self, said):
        """Does what you want written have to go out as well?"""
        return self.known.get(("sends", _same_words(said)), lambda: self.model.sends(said))

    def answer_to(self, said, screen):
        """The answer, from what stands in the window. An empty string when it is not there."""
        return self.known.get(("told", _same_words(said), screen.look), lambda: self.model.read(said, screen))

    # what only the picture shows: asked of the model on this Mac that looks at pictures, when there is one
    def seen_at(self, said, screen):
        """What has no name and is meant by these words: a photo, a symbol, a shape. It is a thing of the map or a
        place, or None when the picture does not show it."""
        try:
            picture = self.with_picture(screen, self.sight).picture
            if picture is None:
                return None
            key = ("seen", _same_words(said), hash(picture.data))
            found = self.known.get(key, lambda: self.sight.find(said.strip(" .!"), picture))
            if not found:
                return None
            name, spot = found
            el = screen.find(self._place_at(spot, name, screen))
            el.risky = el.role == "place" and (gate.sounds_risky(said) or self._cannot_be_undone(said, name))
            return el
        except (brains.BrainError, RuntimeError) as e:  # another app covers that place
            print("eyes:", e, flush=True)
            return None

    def or_what_you_see(self, said, choice, screen, only=False):
        """The names know what "Share" is, and only the picture knows on which of the videos a dog is. So what the names
        say counts when you said that name. For all other words the picture is asked too, and it goes first. `only`:
        nothing else counts than a name that you said and what the picture shows."""
        el = choice.element
        if choice.sure and (says_its_name(said, el) or choice.named and not self.only_read(el)):
            return choice  # but "redo the last thing" is not the last line that can be read there
        seen = self.seen_at(said, screen)
        if seen is None:
            return replace(choice, sure=False) if only or choice.sure and self.only_read(el) else choice
        if choice.sure and el.role not in FIELDS and screen.field_at(seen):  # a press there would do nothing
            return choice
        return Choice(True, seen, True, choice.wants, [e for e in (el, *choice.others) if e and e is not seen])

    def only_read(self, el):
        """Words that were read in the picture are no button, when a model here looks at it for what you mean."""
        if el.role != "words" or not (self.small and self.cfg["see"] and self.sight.sees):
            return False
        try:
            return self.sight.can_point()
        except brains.BrainError:
            return False

    def _cannot_be_undone(self, said, name):
        return self.known.get(("undone", _same_words(said), name), lambda: self.model.cannot_be_undone(said, name))

    def shown_answer(self, said, screen):
        """The answer to a question that no text in the window answers, or an empty string."""
        try:
            picture = self.with_picture(screen, self.sight).picture
            key = ("shown", _same_words(said), picture and hash(picture.data))
            return picture and self.known.get(
                key, lambda: self.sight.tell(said.strip(), picture, self.hands.language(said))
            )
        except brains.BrainError as e:
            print("eyes:", e, flush=True)
            return ""

    def meaning(self, question, said):
        def by_words():
            answer = yes_or_no(said)
            return OTHER if answer is None else DO_IT if answer else NO

        meaning = self._understand(lambda model: model.answer(question.short, said), by_words)
        # A list of words may refuse, never allow: "no" stays no, whatever a model makes of it.
        return NO if meaning == DO_IT and yes_or_no(said) is False else meaning

    def cut(self, goal, whole=True, think=False):
        """The steps of a request. Code knows the apps and sites that it opens first (see phrases.py). The model on
        this Mac says what the rest is, in any language. `think`: wait for that answer. Without it, only what is
        known already counts, because you may still be talking."""
        if whole and self.taught(goal):
            return [goal]
        *first, rest = self.phrases.leading(goal)
        front = None if first else self.seen_ahead[0]
        page = self.phrases.move(first[-1]).text if first else front.page if front else ""
        if not rest or self.phrases.move(rest, front, page):
            return [*first, rest]
        return [*first, *self._planned(rest, first, think)]

    def _planned(self, said, opened, think):
        """A model on this Mac gets the steps one by one. One in the cloud can plan, so it gets everything in one piece
        and in your own words, and only the apps and sites that come first are opened while it reads."""
        if self.phrases.where(said):
            return [to_open(said)]
        if not self.listens:
            return [said]
        front = opened[-1].partition(" ")[2] if opened else self._front()
        key = ("plan", _same_words(said), front)
        if think:
            plan = self._understand(
                lambda model: self.known.get(key, lambda: model.plan(said, self.phrases.names(), front)), lambda: None
            )
            self.last_plan = key, plan
        else:
            (_, words, where), so_far = self.last_plan  # it may be about the first half of what you are saying
            goes_on = where == front and _same_words(said).startswith(words + " ")
            plan = self.known.ready(key) or (so_far if goes_on else None)
        plan = [(kind, words) for kind, words in plan or [] if kind != APP or self._is_named(words, said)]
        # "Search for YouTube and pick the first one": what comes after "and" is a new order, not what you search for.
        plan = [
            (DO, words[joined(words) :]) if kind == FIND and joined(words) else (kind, words) for kind, words in plan
        ]
        if self.small and _backwards(plan, said) and self._may_ask(said, think):
            return [said]  # "what colour is the scarf of the dog?" is one question, and no search for a scarf
        if not self.small:
            first = next((n for n, (kind, _) in enumerate(plan) if kind != APP), len(plan))
            return [to_open(name) for _, name in plan[:first]] + ([said] if first < len(plan) or not plan else [])
        if len(plan) < 2:
            kind, words = plan[0] if plan else (DO, said)
            return [to_open(words) if kind == APP else to_find(words, said) if kind == FIND else said]
        todo = []
        for kind, words in plan:
            todo += [to_open(words)] if kind == APP else [to_find(words)] if kind == FIND else self._in_one(words)
        return todo

    def _in_one(self, words):
        """A part of a longer sentence. "Go to YouTube" in the middle of it is a site too."""
        *first, rest = self.phrases.leading(words)
        return [*first, rest] if rest else first

    def _is_named(self, name, said):
        """Did you say the name of this app or site? A small model would open Mail for "write to Ann"."""
        there, parts = self.phrases.where(name), said.split()
        some = (" ".join(parts[a:b]) for a in range(len(parts)) for b in range(a + 1, a + 5))
        return any(self.phrases.where(words, close=True) == there for words in some)

    def _front(self):
        screen = self.seen_ahead[0] or self.screen
        return self.phrases.front(screen) if screen else system.HERE.files

    def taught(self, goal):
        """The steps you taught for this request. For a model on this Mac, those of a dive that worked count too.
        A bigger one looks each time: the first mail of today is not that of yesterday."""
        return self.log.exact(goal, worked=self.small)

    def sure(self, step):
        """An app or a site that this Mac knows: to open or to quit it is harmless, and needs no look and no model."""
        move = None if isinstance(step, (Find, Perhaps)) else self.phrases.move(step)
        return bool(move) and move.verb in AT_ONCE

    @property
    def next_order(self):
        """Did you give another order meanwhile? What people say to each other waits in the same line, and does not
        count."""
        with self.lock:
            return any(steps and not _unsure(steps[0]) for steps, *_ in self.later)

    def add(self, new, more=False, for_sure=False):
        """Steps from a sentence that may still be going on. `more`: it had steps before these. Every
        sentence is a request of its own: when one fails, the next ones are still done. `for_sure`: you held the
        keys or said the name, so it is not for somebody else."""
        with self.lock:
            self.guesses = 0
            if more and self.saying is not None:
                if self.saying is self.failed:
                    return  # what comes next would be done in the wrong place
                if self.saying is self.todo or any(self.saying is steps for steps, *_ in self.later):
                    self.saying.extend(new)
                    return
            self.saying = list(new)
            self.later.append((self.saying, self.latest if more else None, for_sure))
            if self.todo is not None:
                return  # it waits for its turn
            self.todo, self.working = [], True
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        """One sentence after the other, until nothing is left to do."""
        went_well = False
        while True:
            with self.lock:
                if not self.later:
                    self.todo, self.working = None, False
                    return
                steps, before, for_sure = self.later.popleft()
                self.todo = steps
            goes_on = before is not None
            before = before or (self.latest if went_well else None)  # "open YouTube", and at once "search for cats"
            job = partial(self._one_by_one, steps, before, goes_on, for_sure)
            result = self._alone(job, wait=5)
            went_well = self.failed is not steps and result not in NOT_FOR_US
            self.on_result(result)

    def _one_by_one(self, todo, dive=None, goes_on=True, for_sure=False):
        """A request with several steps becomes several small dives. A step that fails ends it: the
        next ones would be done in the wrong place. Steps may be added meanwhile. `goes_on`: the dive before is
        an earlier step of the same request, and not of the one before it."""
        self.todo, finished, result = todo, 0, "done"
        try:
            while True:
                with self.lock:
                    if finished == len(todo):
                        self.todo = []  # from here, a new step starts a new request
                        break
                step, self.coming = todo[finished], todo[finished + 1 :]
                doubt, earlier = _unsure(step), result
                dive = self.latest = Dive(self, step, dive, goes_on or finished > 0)
                result = dive.run()
                if dive.then:
                    with self.lock:
                        todo.insert(finished + 1, dive.then)
                if not self.acting:
                    if len(todo) > 1:
                        plan = "\n".join(f"{n}. {s}" for n, s in enumerate(todo, 1))
                        result += f"\n\nYour request has {len(todo)} steps, and this was the first:\n{plan}"
                    break
                if result in NOT_FOR_US:
                    if not finished and not for_sure:
                        return result
                    if doubt:  # "open Notes", and then you went on talking to somebody else
                        result = f"{earlier}. {NOT_THE_REST}"
                        del todo[finished:]
                        break
                    result = "I do not see how to do that here."
                good = not self.stopping.is_set() and (dive.reached_goal or self._go_on(dive))
                self.on_step(step, good)
                if not good:
                    self.failed = todo
                    if finished:
                        result = f"Step {finished + 1} of {len(todo)}, “{step}”: {result}"
                    break
                finished += 1
                del self.notes[: dive.noted]  # they were about the step that is finished
            if len(todo) > 1 and finished == len(todo):
                result = f"Done, all {len(todo)} steps. {result}"
        finally:
            with self.lock:
                alone = not self.working  # it was typed, or came from another program
                self.todo, self.working = None if alone and not self.later else [], bool(self.later) or not alone
                start = alone and self.working
            if start:
                threading.Thread(target=self._work, daemon=True).start()
        self.last_result, self.dives = result, self.dives + 1
        return result

    def _go_on(self, dive):
        """A small model may do a step and not see it. Something did change, so the owner decides."""
        if not self.coming or not dive.effect or dive.refused:
            return False
        question = f"I am not sure this step is finished: “{dive.goal}”\n\nWhat I saw: {dive.effect}\n\n"
        return self.ask("confirm", question + f"Go on with the next step, “{self.coming[0]}”?") is True

    def _name_the_app(self, move):
        if move.verb == "open" and ":" not in move.text:
            move.text = self.phrases.where(move.text) or self.phrases.where(move.text, close=True) or move.text
        elif move.verb == "quit":
            move.text = self.hands.app_name(move.text) or move.text
        return move

    def what_quits(self, move):
        """cmd+q, and the Quit command of a menu in any language, quit the app in front. That is done in one way.
        True: it was such a move, so nobody wrote which app that is."""
        el = self.screen.find(move.id) if move.verb == "click" else None
        keys = self.hands.keys_of(el) if el and el.role in ("command", "menuitem") else ""
        if not system.HERE.quits or shortcut(move.text if move.verb == "press" else keys) != system.HERE.quits:
            return False
        move.verb, move.id, move.text, move.risky = "quit", None, self.screen.app, False
        return True

    def tell(self, text):
        """A new goal, a note for the dive that is already running, or stop."""
        if is_stop(text):
            self.stop()
            return "Stopped."
        if self.on and self.busy.locked():
            self.notes.append(text)
            return "Noted."
        return self.dive(text)

    def hear(self, text):
        """What the owner said out loud. Only their own voice may answer a question this way: a goal
        sent by another program goes to tell(), where "yes" means nothing."""
        said = heard(text)
        if not said:
            return ""
        return self.tell(said) if self.question is None or is_stop(said) else self.answer(said)

    def answer(self, said):
        question = self.question
        if question is None:
            return ""
        meaning = self.meaning(question, said) if question.kind == "confirm" else ""
        if meaning == OTHER:
            return "Say yes or no."
        question.put(meaning != NO if meaning else said)
        return ""

    # teaching
    def start_lesson(self):
        if not self.on:
            return OFF
        if not self.busy.acquire(blocking=False):
            return "Echodive is already in a dive."
        self.stopping.clear()
        self.lesson, self.status = Lesson(), "watching you"
        return "Do the task now, then choose Finish the lesson. Esc Esc forgets it."

    def _end_lesson(self):
        with self.lock:
            lesson, self.lesson = self.lesson, None
        if lesson:
            self.status = "ready" if self.on else "off"
            self.busy.release()
        return lesson

    def finish_lesson(self):
        lesson = self._end_lesson()
        if lesson is None:
            return "No lesson was running."
        if lesson.empty:
            return "I did not see anything to learn."
        return self._alone(lambda: self._save_lesson(lesson))

    def _save_lesson(self, lesson):
        sentence = (self.ask("text", HOW_TO_NAME) or "").strip()
        if not sentence:
            return "The lesson was not saved."
        goal, steps, fixed = lesson.learn(sentence)
        if fixed:
            words = "\n".join(f"“{t}”" for t in fixed)
            question = f"Write exactly these words every time?\n\n{words}\n\nNo: your model writes new ones each time."
            if self.ask("confirm", question) is not True:
                steps = without_words(steps)
            if self.stopping.is_set():
                return "The lesson was not saved."
        self.log.teach(goal, steps, sentence)
        change = [f"“{words}”" for words, can_change in parts(goal, sentence) if can_change]
        note = f" Next time you can change {' and '.join(change)}." if change else ""
        return f"Learned in {len(steps)} steps.{note}"

    # questions
    def ask(self, kind, text, details=None):
        """Ask the owner, on the Mac and on a paired phone. Returns None for silence."""
        self.status = "waiting for you"
        question = self.question = Question(kind, text, details)
        try:
            self.on_question(question)
            self.hands.ask(question, self.stopping)
        finally:
            self.question = None
            self.on_question(None)
        return question.answer

    def _alone(self, job, wait=0):
        if not self.on:
            return OFF
        if self.lesson and self.lesson.empty:
            self._end_lesson()  # you showed nothing, so what you ask for comes first
        if self.lesson:
            return LESSON
        if not self.busy.acquire(timeout=wait):
            return "Echodive is already in a dive."
        try:
            self.stopping.clear()
            self.notes.clear()
            self.typed.clear()
            self.approved.clear()
            self.went_to = ""
            self.whole_text = ""
            self.done, self.plan, self.coming = [], [], []
            return job()
        except Exception as e:
            return f"That failed: {e}"
        finally:
            with self.lock:
                self.rounds += 1
                self.seen_ahead = None, 0.0  # this and the early answer are about the window as it was before
            self._drop_early()
            self.status = "ready" if self.on else "off"
            self.busy.release()

    # before you speak, and while you do
    def look_ahead(self, read=True):
        """Look at the window in front and its menus. `read`: let the model on this Mac read them too, so that
        only your words are left to understand when you stop talking."""
        if not self.on or self.busy.locked() or self.small and not self.listens:
            return
        before, rounds = self.seen_ahead[0], self.rounds
        self.look_again = time.monotonic() if read else self.look_again
        screen, looked = self._look(), time.monotonic()
        if self.busy.locked() or self.rounds != rounds:
            return  # something was done meanwhile
        if screen.hidden or not screen.elements:
            self.seen_ahead = None, 0.0
            return
        if before and before.same(screen):
            before.refresh(screen)
            screen = before  # what the model said about it stays true
        self.with_menus(screen)
        with self.lock:
            if self.busy.locked() or self.rounds != rounds:
                return
            self.seen_ahead = screen, looked
        if not read or not self.listens or time.monotonic() < self.no_model_until:
            return
        try:
            self.known.get(("window", screen.look), lambda: self.chooser.prepare(screen) or True)
            if self.learned is not self.model:
                self.model.learn()
                self.model.learn_names(self.phrases.names())
                self.chooser.learn()
                if self.small:
                    self.model.learn_to_change()
                    self.chooser.learn_ways()
                self.learned = self.model
        except brains.BrainError:  # you hear about it when you ask for something
            self.no_model_until = time.monotonic() + TRY_AGAIN
            return
        if self.small:  # the names first: they are read sooner, and mostly they are enough
            self.looking.do(screen.look, lambda: self._read_the_picture(screen))

    def _read_the_picture(self, screen):
        try:
            if picture := self.with_picture(screen, self.sight).picture:
                self.sight.read(picture)
        except brains.BrainError as e:  # it goes on with the names
            print("eyes:", e, flush=True)

    def aim(self, said, show=True, paused=True):
        """What these words would press, while you may still be talking. Nothing is pressed: the answer is only
        ready when you are done. `show`: the words will hardly change, so the cursor may go there already.
        `paused`: you said nothing since. Only then are they sent to a brain in the cloud."""
        screen = self.seen_ahead[0]
        if screen is None or not self.on or not self.acting or self.busy.locked():
            return
        el, clear = exactly_named(said, screen), self.phrases.move(said, screen, screen.page)
        el = el or clear and screen.find(clear.id) if not clear or clear.id is not None else None
        if (el or clear) and (el and el.role != "command" or self.is_for_me(said)):  # there is nothing to understand
            self.aimed_at = _same_words(said)
            if show and el:
                self.hands.point(el)
            if el and self.listens and gate.may_act(el, screen):
                self._does(el)
            return
        if clear or len(self.phrases.leading(said)) > 1 and not self.phrases.leading(said)[-1]:
            return
        cutting = threading.Thread(target=self.cut, args=(said,), kwargs={"think": True}, daemon=True)
        cutting.start()  # several questions at the same time
        mine = self.is_for_me(said)
        if not self.small:
            cutting.join()
            if mine and self._opens_all(said):
                self.aimed_at = _same_words(said)
            elif paused:
                self._think_early(said, screen)
            return
        if not mine and len(said.split()) > SHORT:
            return  # people who talk to each other
        if mine and self.wonders(said):
            self.aimed_at = _same_words(said)
            return
        if mine and self.asks(said):
            self.answer_to(said, screen) or self.shown_answer(said, screen)
            self.aimed_at = _same_words(said)
            return
        if mine and (found := self.slider_for(said, screen)):
            self.aimed_at = _same_words(said)
            if show and self.seen_ahead[0] is screen and not self.busy.locked():
                self.hands.point(found[0])
            return
        if mine:
            found, then = self.written_for(said, screen)
            self.ahead.go_on()
            if gets := [e for e, text in found if text or self.text_for(before(said, then), e, screen)]:
                self.aimed_at = _same_words(said)
                if show and self.seen_ahead[0] is screen and not self.busy.locked():
                    self.hands.point(gets[0])
                return
        choice = self.choose(said, screen, self.ahead.go_on)
        cutting.join()
        todo = self.cut(said, think=True)
        if mine and self._opens_all(said):
            self.aimed_at = _same_words(said)
        search = isinstance(todo[0], Find)
        if len(todo) != 1 or self.sure(todo[0]) or search and not self.may_be_there(said):
            return
        self.ahead.go_on()
        if mine and (show or paused) and not (self.new_text(said) or not choice.sure and self.comes_later(said)):
            choice = self.or_what_you_see(said, choice, screen, only=search)
        meant = choice.sure and (mine or says_its_name(said, choice.element))
        if not meant or self.busy.locked() or self.seen_ahead[0] is not screen:
            return
        self.aimed_at = _same_words(said)
        if show:
            self.hands.point(choice.element)
        if gate.may_act(choice.element, screen):
            self._does(choice.element)

    def _opens_all(self, said):
        """Is it all apps and sites? Then a short silence is enough to go."""
        return all(map(self.sure, self.cut(said, think=True)))

    def _think_early(self, said, screen):
        """You make a pause. Perhaps you are done, so the big model starts to answer. When you go on talking, the
        answer is thrown away."""
        todo = self.cut(said, think=True)
        if len(todo) != 1 or self.sure(todo[0]) or self.taught(todo[0]) or not self.is_for_me(said):
            return
        words, old = _same_words(todo[0]), self.early
        if old and not old.dropped and old.said == words and old.screen is screen or self.guesses >= MOST_EARLY:
            return
        brain = self.make_brain(self.cfg, self.cfg["brain"])
        if not getattr(brain, "quick", False):
            return

        def show_it(move):
            el = screen.find(move.id) if move.id is not None else None
            if self.early is early and self.seen_ahead[0] is screen and not self.busy.locked():
                self.aimed_at = _same_words(said)
                if el:
                    self.hands.point(el)

        self._drop_early()
        prompt = self.first_question(todo[0], self.with_menus(screen), brain)
        ready, picture = threading.Event(), {"picture": screen.picture} if screen.picture else {}

        def answer():
            ready.wait()  # until it has its name here
            yield from brain.think(prompts.HANDS, prompt, **picture)

        with self.lock:
            if self.todo is not None or self.busy.locked() or not self.on or self.seen_ahead[0] is not screen:
                return  # you were done meanwhile, and the same question is asked there
            early = self.early = Early(words, screen, answer(), show_it, getattr(brain, "cancel", None))
            self.guesses += 1
        ready.set()

    def _drop_early(self):
        early, self.early = self.early, None
        if early:
            early.drop()

    def early_answer(self, goal):
        """What the big model wrote already about these words and this window, or None. Its numbers are those of
        the menus as they were then: a menu gets other ones when you select something."""
        early, self.early = self.early, None
        if early is None:
            return None
        fits = early.said == _same_words(goal) and early.age < STAYS_GOOD and early.screen.same(self.screen)
        if early.dropped or not fits:
            early.drop()
            return None
        self.screen.commands, self.screen.picture = early.screen.commands, early.screen.picture
        return early

    def with_picture(self, screen, brain):
        """For a model that can look at pictures: what the window looked like when you began to talk, once for each
        look. The map then gives every place as it is in that picture, so this comes before the map is written."""
        with self.eye:
            old = screen.picture is None or screen.picture.taken < self.look_again
            if old and self.cfg["see"] and getattr(brain, "sees", False):
                last, screen.picture = self.shown, None
                try:
                    screen.picture = self.hands.picture(screen)
                except Exception as e:  # the map alone is good enough to go on
                    print("eyes:", e, flush=True)
                if screen.picture:
                    if isinstance(brain, Sight) and last and not last.differs(screen.picture):
                        screen.picture = last.again(screen.picture)  # it was read already, and that takes a second
                    screen.picture.grid = getattr(brain, "grid", 0)
                self.shown = screen.picture
        return screen

    def close_up(self, el):
        """What this one thing looks like now, when you allow pictures."""
        try:
            return self.hands.close_up(self.screen, el) if self.cfg["see"] else b""
        except Exception as e:  # it only makes the report better
            print("eyes:", e, flush=True)
            return b""

    def first_question(self, goal, screen, brain):
        self.with_picture(screen, brain)
        return prompts.cloud_turn(
            self.log.about(screen.app), prompts.map_for_cloud(screen), goal, recent=self.just_before(),
            about_this=self.this(screen),
        )  # fmt: skip

    def this(self, screen):
        """What you may mean by "this": what is under your mouse, and what you marked."""
        try:
            return prompts.what_they_mean(screen, *self.hands.meant(screen))
        except Exception as e:  # most sentences do not need it
            print("mouse:", e, flush=True)
            return ""

    def thing_of(self, move):
        """What a sentence is about: a thing with a number, or what stands at that point of the window. Else None."""
        screen = self.screen
        if move.id is not None:
            return screen.find(move.id)
        at = move.spot and (screen.picture.point(move.spot) if screen.picture else move.spot)
        if not at or screen.bounds and not is_in(screen.bounds, at):
            return None
        thing = screen.thing_at(at)
        if thing and thing.rect[2] <= WIDE and thing.rect[3] <= HIGH:
            return thing
        return Element(0, "place", rect=(at[0] - 4, at[1] - 4, 8, 8))

    def says(self, text, el=None):
        """One sentence of an explanation: out loud, and beside the cursor on the thing that it is about. Comes back
        when it was said. False: you said something yourself, so the rest of it can wait."""
        began, notes, going = time.monotonic(), len(self.notes), True
        try:
            self.hands.point(el, text) if el else self.hands.says(text)
        except Exception as e:  # the thing is gone, and the sentence is still true
            print("point:", e, flush=True)
        voice = self.on_say(text)
        while going and not self.stopping.wait(0.03):
            if self.next_order or len(self.notes) > notes:
                return False
            since = time.monotonic() - began
            going = voice() if voice else since < READING + len(text) / READS
            if going is None:
                return False
            going = (going or since < len(text) / TALKS) and since < 10 + len(text) / 5
        return not self.stopping.is_set()

    def just_before(self):
        """What you asked in the last minutes and what was done, for "do it again" and "not that one". What you
        asked of your own model is not told to one in the cloud."""
        now, brain = time.monotonic(), self.cfg["brain"]
        return [f"- {what}" for when, who, what in self.recent if now - when < REMEMBERS and who == brain]

    def choose(self, said, screen, go_on=lambda: None):
        said, key = said.strip(" .!"), ("choice", _same_words(said), screen.look)
        return self.known.get(key, lambda: self.chooser.choose(said, screen, go_on))

    def slider_for(self, said, screen):
        """(which slider, its new value) for "go to minute nine", or None. The small model on this Mac is asked."""
        sliders = [e for e in screen.elements if e.role == "slider" and e.limits]
        if not sliders:
            return None
        key = ("slider", _same_words(said), screen.look)
        return self.known.get(key, lambda: self.model.slider(said, sliders))

    def fields(self, screen):
        """The lines of a letter or a form, and its text. A field to search in is not to be filled in."""
        fields = [e for e in screen.elements if e.role in WRITES_IN and not e.secure and not gate.finds(e)]
        full = [e for e in fields if e.role == "textarea" and self.yours(e)]
        # "Make it Tuesday" is about the text where the cursor is, or the only one in the window.
        used = next((e for e in full if e.cursor), full[0] if len(full) == 1 else None)
        used = used if used and len(used.text) <= LONG_TEXT else None
        return [e for e in fields if (e is used or e not in full) and (e.label or e.role == "textarea")]

    def yours(self, el):
        """What you wrote there. Your signature and the mail that you answer are not for the model."""
        if el.role != "textarea":
            return el.value.strip()
        there = el.text.rstrip()
        return "" if nothing_written(el) else there.removesuffix(self.below.get(el.label, "")).rstrip()

    def written_for(self, said, screen):
        """([(field, its new text)], what to do then) for "write to Ann that I am late". A text of more lines comes
        with None: text_for() writes it. The small model on this Mac is asked, once for the same words."""
        fields = self.fields(screen)
        if not fields:
            return [], ""

        def ask():
            found, then = self.model.written(said, [(e, self.yours(e)) for e in fields])
            texts = [e for e in fields if e.role == "textarea"]
            if not any(e in texts for e, _ in found):  # it sees only the title, or it forgot the letter itself
                found += [(e, None) for e in texts[:1] if not found or not self.yours(e)]
            return found, then

        return self.known.get(("written", _same_words(said), screen.look), ask)

    def text_for(self, said, el, screen):
        """What this text becomes, or an empty string when the words are not about it."""
        key = ("text", _same_words(said), screen.look, el.id)
        return self.known.get(key, lambda: self.model.text(said, el.name, self.yours(el), self.hands.language(said)))

    def new_text(self, said):
        """What these words want to have written, when nothing to write in is open. Mostly an empty string."""
        return self.known.get(
            ("new text", _same_words(said)), lambda: self.model.text(said, "Text", "", self.hands.language(said))
        )

    def aimed(self, said):
        """Is it already known what these words press?"""
        return self.aimed_at == _same_words(said) and self.seen_ahead[0] is not None

    def with_menus(self, screen):
        if screen.commands or screen.hidden:
            return screen
        whose, when, commands = self.menus
        if whose != (screen.pid, screen.title) or time.monotonic() - when > MENUS_LAST:
            commands = self.hands.commands(screen)
            self.menus = (screen.pid, screen.title), time.monotonic(), commands
        screen.commands = commands
        return screen

    # eyes and hands
    def glance(self):
        """The screen as it is now. When it was read a moment ago, that is good enough to start from: a button
        is always checked again just before it is pressed."""
        screen, when = self.seen_ahead
        self.seen_ahead = None, 0.0
        if screen is not None and time.monotonic() - when < FRESH and self.hands.same_window(screen):
            self.screen = screen
            return screen
        return self.see()

    def see(self):
        self.screen = self._look()
        return self.screen

    def _look(self):
        screen = self.hands.look()
        few = not screen.hidden and sum(e.role != "menu" for e in screen.elements) < FEW
        if few and self.cfg["see"] and (self.small or not brains.sees(self.cfg, self.cfg["brain"])):
            screen.elements += self.hands.words(screen)  # read from a picture on this Mac
        if new := {e.label: e.text.strip() for e in screen.elements if nothing_written(e)}:
            self.below = new
        return screen

    def find_places(self, m):
        """What a model means without a number: a point of the picture, or the place where the cursor is."""
        if self.screen.hidden:
            return
        if m.spot and m.id is None:
            m.id = self._place_at(m.spot, m.proof)
            m.spot = m.spot if m.id >= PLACES else None  # it is a button of the map
        if m.onto and not m.text:
            m.text = str(self._place_at(m.onto))
        if m.verb in ("type", "replace") and m.id is None and (el := self.hands.cursor(self.screen)):
            m.id = el.id or self.screen.add_place(el).id

    def _place_at(self, spot, called="", screen=None):
        screen = screen or self.screen
        at = screen.picture.point(spot) if screen.picture else None
        if at is None:
            raise RuntimeError("@{},{} is not in the picture. Use the number of something on the map".format(*spot))
        el = self.hands.what_is_at(screen, at, called)
        return el.id or screen.add_place(el).id

    def _where_it_is_now(self, old, el):
        """A page that draws itself again has a new button with the same name. In another window, the same name may do
        something else."""
        if el.role == "command" or el.id >= PLACES or not el.label:
            return None
        new = self.see()
        if (new.app, new.title) != (old.app, old.title):
            return None
        same = [e for e in new.elements if (e.role, e.label) == (el.role, el.label)]
        same = same if len(same) == 1 else [e for e in same if e.rect == el.rect]
        return same[0] if len(same) == 1 else None

    def move(self, m, again=True):
        """Check one move and do it. Returns (worked, note). `again`: a button that was drawn again meanwhile is looked
        for once. Not after a question: your yes was for the one that you saw."""
        screen = self.screen
        self.what_quits(m)
        self._name_the_app(m)  # before the gate, so a nickname cannot hide a password app
        there = self._keys_go_there(m, screen)
        verdict, why = self.verdict(m, screen, self._written_in(m, screen, there))
        if verdict == gate.NO:
            return False, f"refused: {why}"
        el = screen.find(m.id) if m.id is not None else None
        name = f"{m} ({el.name})" if el else str(m)
        if not self.acting:
            return True, f"would do: {name}" + (f", after asking you ({why})" if why else "")
        if verdict == gate.ASK:
            if el:
                self.hands.point(el)  # you see what the question is about
            asked_about = self.hands.look().written()
            answer = self.ask("confirm", *self._explain(m, el, screen.app, why))
            if self.stopping.is_set():
                return False, "stopped"
            if answer is not True:
                return False, SAID_NO
            # The yes was for this app with this text in it, and for nothing else.
            if self.hands.look().written() != asked_about:
                return False, "not done, the screen changed while the owner was deciding"
            self.approved.append(el.name if el else str(m))
        if el is None:
            self.hands.point_at_nothing()
        if m.verb not in (*CERTAIN, "read"):  # these do not need your mouse, or wait for it themselves
            self.hands.wait_for_owner(self.stopping, el if m.verb == "click" else None)
        # Last checks, as late as possible: the owner may have taken a while to answer.
        if el and not self.hands.still_there(el):
            new = self._where_it_is_now(screen, el) if again and verdict != gate.ASK and m.verb != "drag" else None
            return self.move(replace(m, id=new.id), again=False) if new else (False, GONE)
        if there and not self._keys_go_there(m, screen):
            return False, NOT_IN_IT
        if self.stopping.is_set() or not self.on:
            return False, "stopped"
        if verdict == gate.ASK:
            self.passing_on = "", 0.0  # it went out, so the next "Forward" is about another message
        elif el and gate.passes_on(screen.app, el):
            self.passing_on = screen.app, time.monotonic()
        self.status = name
        self.seen_ahead = None, 0.0  # that look is old now
        return True, self._do(m, screen, el) or "done"

    def _command_with(self, m, screen):
        """What a shortcut does in this app stands in its menus, in whatever language: "Message > Send". On a PC, a
        button of the window can say itself which keys press it."""
        keys = shortcut(m.text) if m.verb == "press" else ""
        if not keys or keys in system.HERE.safe_keys:
            return None
        if el := next((e for e in screen.elements if keys in e.keys.split()), None):
            return el
        if gate.is_free(keys):
            return None
        return next((c for c in self.with_menus(screen).commands if self.hands.keys_of(c) == keys), None)

    def verdict(self, m, screen, written_in=None):
        """May it do that: yes, no, or only when you allow it? And why. The words of gate.py are certain. What they do
        not know, such as a name in another language, the model on this Mac reads."""
        does = self._command_with(m, screen)
        verdict, why = gate.check(m, screen, self.goal, written_in, self.cfg["ask"], does)
        el = does or screen.find(int(m.text) if m.verb == "drag" else m.id)
        if el and verdict == gate.ASK and self._is_harmless(el, screen):
            return gate.OK, ""
        if verdict in (gate.NO, gate.ASK) or el is None:
            return verdict, why
        by_name = does or m.verb in ("click", "double") and gate.may_act(el, screen)
        if (verdict == gate.LOOK or by_name) and self._is_for_good(el, unclear=verdict == gate.LOOK):
            return gate.ASK, why or f"the button says “{el.label}”"
        app, when = self.passing_on
        if app == screen.app and time.monotonic() - when < PASSES_ON and gate.passes_on(app, el):
            return gate.ASK, f"“{el.label}” may send it now"
        return gate.OK, ""

    def _is_harmless(self, el, screen):
        """A menu command that does the same as cmd+z is "Undo", also when it is called "Undo Delete". In a terminal
        you are asked about everything, and elsewhere too when you want that."""
        if self.cfg["ask"] == "always" or gate.is_terminal(screen.app):
            return False
        return el.role in ("command", "menuitem") and self.hands.keys_of(el) in system.HERE.safe_keys

    def _is_for_good(self, el, unclear):
        """May a press on this send, pay, publish or delete something? `unclear`: its name does not tell. "OK" gives a
        folder its new name, or deletes it, so what you said is read too. Without a model, you are asked."""
        if not self.listens:
            return unclear
        try:
            if self.acting and not unclear and self.known.ready(("does", el.label)) is None:
                self.hands.point(el)  # it gets there meanwhile
            does = "" if unclear else self._does(el)
            if does == prompts.AGREES:
                return not gate.you_said(el.label, self.goal)
            if does == prompts.ENDS:  # a page or an app opens again. The whole Mac is another thing
                return el.label.startswith(OF_THE_MAC)
            if does and does != prompts.DEPENDS:
                return does in prompts.CANNOT_BE_UNDONE
            written = f'"{short(self.typed[-1], 60)}" is written' if self.typed else "nothing is written yet"
            thing = f'the button "{el.label}"' if el.label.strip() else "a button without a name"
            return not self.goal or self._cannot_be_undone(self.goal, f"{thing}, and {written}")
        except (brains.BrainError, RuntimeError):
            return unclear

    def _does(self, el):
        return self.known.get(("does", el.label), lambda: self.model.does(el.label))

    def _keys_go_there(self, m, screen):
        """Does a key still go to the field that was written in?"""
        return m.verb == "press" and self.last_typed is not None and self.hands.still_writes_in(screen, self.last_typed)

    def _written_in(self, m, screen, there):
        """The field where Enter would go now. In a mail or chat app, macOS has to confirm that: a list of
        results, or you, may have moved to the message meanwhile."""
        if m.verb == "press" and shortcut(m.text).endswith(system.HERE.deletes):  # a letter, or all that is selected
            return self.hands.cursor(screen)
        return self.last_typed if there or m.verb != "press" or not gate.is_chat(screen.app) else None

    def _explain(self, m, el, app, why):
        """The owner may be away from the Mac, so say what is about to happen in full."""
        if m.verb in ("click", "double", "right"):
            what = f"{'Click' if m.verb == 'click' else m.verb.capitalize() + '-click'} “{el.name}”"
        elif m.verb == "drag":
            what = f"Drag “{el.name}” onto “{self.screen.find(int(m.text)).name}”"
        elif m.verb == "type":
            what = f"Type “{m.text}” into {el.name}"
        elif m.verb == "replace":
            what = f"Put “{m.text}” in the place of {f'“{m.old}”' if m.old else 'all the text'} in {el.name}"
        elif m.verb == "set":
            what = f"Move the slider “{el.name}” to {m.text}"
        elif m.verb == "press" and gate.is_chat(app) and shortcut(m.text).endswith("enter"):
            what = "Send the message"  # and "send it" allows it
        else:
            what = f"{m.verb.capitalize()} {m.text}"
        if (el.name if el else str(m)) in self.approved:
            why += ". You already allowed this once in this dive"
        written = "\n".join(f"“{t}”" for t in self.typed)
        # The title of a chat app is often only its own name. The line that is selected says who reads it.
        chosen = [e.label for e in self.screen.elements if e.role in CONTENT and e.value == "selected"][:1]
        chosen = short((chosen or [self.went_to])[0])
        app = f"{app}, “{chosen}”" if chosen else app
        text = f"{what}\n\nIn: {app}\nWhy I ask: {why}" + (f"\n\nWritten so far:\n{written}" if written else "")
        return text, {"what": what, "app": app, "why": why, "written": list(self.typed)}

    def _do(self, m, screen, el):
        """Returns a note when the result is not certain."""
        note = None
        if m.verb == "click":
            note = UNSURE if self.hands.click(screen, el) == "unsure" else None
        elif m.verb in ("double", "right"):
            self.hands.click(screen, el, m.verb)
        elif m.verb == "drag":
            self.hands.drag(screen, el, screen.find(int(m.text)))
        elif m.verb == "type":
            above = m.top or self.small and nothing_written(el)
            self.hands.type(screen, el, m.text, **({"top": True} if above else {}))
        elif m.verb == "replace":
            self.hands.replace(screen, el, m.old, m.text)
        elif m.verb == "set":
            note = f"done, it is at {self.hands.set(screen, el, m.text)} now"
        elif m.verb == "show":
            self.hands.point(el)
        elif m.verb == "read":
            self.whole_text = self.hands.read(screen)
            note = "done" if self.whole_text else "there is no text that can be read"
        elif m.verb == "press":
            self.hands.press(screen, m.text)
        elif m.verb == "scroll":
            self.hands.scroll(screen, m.text, *([el] if el else []))
        elif m.verb == "open":
            self.hands.open(m.text)
        elif m.verb == "quit":
            note = self.hands.quit(m.text)
            self.last_typed = None
        elif m.verb == "wait":
            self.stopping.wait(float(m.text))
        if m.verb in ("type", "replace"):
            self.last_typed = el
            self.typed.append(m.text)
        elif m.verb not in ("wait", *CERTAIN, "read") and not (m.verb == "press" and m.text in ("up", "down")):
            self.last_typed = None  # also after a key: Tab or the first Enter may move to another field
        return note


class Dive:
    MAX_MOVES = 5  # per answer of a brain in the cloud, where each answer takes about a second
    PATIENCE = 3  # failed turns before asking for help

    def __init__(self, diver, goal, before=None, goes_on=True):
        """`before`: the dive before this one, and `goes_on`: it was an earlier step of the same request."""
        self.d, self.goal, self.cfg = diver, goal, diver.cfg
        self.texts = []  # what it wrote or wanted to write. Never saved
        self.seen = []  # what the last remembered step changed
        self.effect, self.refused = "", False  # the last thing that a move changed, and did the owner say no
        self.opened = self.empty_form = False  # did a button of this dive bring something to write in, still empty
        self.says = ""  # the words of the model itself, for you
        self.told = []  # the sentences of an explanation, so far
        self.then = ""  # "and send it", when the words before it were a text to write
        self.invented = set()  # addresses that nobody gave
        self.pressed, self.worked = "", set()  # the button of the last move, and those that changed something
        self.looked = None, b""  # what was pressed last, and what it looked like before
        self.finished = [*before.finished, before.goal] if before and goes_on else []  # earlier steps
        self.reached_goal, self.noted = False, 0
        self.saw_nothing = False  # it pressed the button, and the window stayed as it was
        diver.goal, diver.last_typed = goal, None
        self.history, self.route = [], []
        self.advice, self.coached, self.trouble = "", False, 0
        self.previous, self.same = None, False
        self.started, self.first_move = time.monotonic(), None
        self.start_facts = None  # the screen before the first move
        self.doubted = False  # it claimed success once without proof
        self.all_steps_done = False
        self.not_now = set()  # clicks that are not offered in the next answer
        self.form = before.form if before else set()  # fields that just opened
        self.wrote = set()  # (field, text) already written
        self.reached, self.changed = False, ""  # the goal looks reached, and what showed it
        # (screen, move) pairs, to notice a model that goes round in circles
        self.tried = set(before.tried) if before and goes_on else set()
        self.trying = None  # the last of them
        self.asked = self.driver = diver.cfg["brain"]  # your choice, and who drives
        self.problem, self.took_over = "", False  # why it is not your choice
        self.reading = None  # the answer of a big model, while it is being written
        self.mistake = ""  # a line of its last answer that was no move
        self.missed = []  # the moves that did not work, and why. The journal keeps them
        self.not_done = self.reminded = False  # was the last move one of them, and does the model know that
        self.unseen = False  # the last move only put the cursor somewhere, and no window shows that
        self.certain = ""  # what the last move did, when no look at the window is needed to know it
        self.small = diver.small
        self.maybe = []  # what the small model hesitated about
        self.looked_for = ""  # the words that it searched for, because what you named was not on the screen
        self.typed_it = False  # did it write them in a field for that
        self.whom = ""  # for whom the text is, when the conversation with them is not the one that is open
        self.ended = False  # the big model said that its moves finish the job
        self.answer = ""  # and what it told you
        last = before.route[-1] if before and before.route else ""
        self.new_page = last.removeprefix("open ") if re.match(r"open \S+://", last) else ""  # it may still be loading
        diver.last_proof = ""

    def run(self):
        try:
            result = self._run()
        except Exception as e:
            result = f"The dive failed: {e}"
        if result in NOT_FOR_US:
            return result  # what people say to each other is not written down
        if self.took_over:
            result += f"\n\nYour local model did this, because {self.problem}"
        self.d.log.record(
            goal=self.goal,
            result=self._without_texts(result.splitlines()[0], self._last_move())[:200],
            brain=self.driver,
            mode=self.cfg["mode"],
            moves=self.route,
            **({"missed": [self._without_texts(m)[:160] for m in self.missed]} if self.missed else {}),
            proof=self._without_texts(self.d.last_proof)[:200],
            first_move=self.first_move and round(self.first_move, 2),
            seconds=round(time.monotonic() - self.started, 1),
        )
        if self.reached_goal and self.d.acting and not (self.small or self.told or isinstance(self.goal, Perhaps)):
            self.d.phrases.learn(self.goal, self.route)
        if self.d.acting or self.told:
            did = ", ".join(name_step(step) for step in self.route[-4:]) or "nothing"
            what = f"“{self.goal}”. You did: {did}. Result: {self._without_texts(result, self._last_move())[:160]}"
            if self.told:
                what = f"“{self.goal}”. You explained: {' '.join(self.told)[:1500]}"
            self.d.recent.append((time.monotonic(), self.asked, what))
        return result

    def _without_texts(self, said, instead=""):
        """What was typed is not kept, only what you asked for. `instead`: when it is told in other words."""
        for text in sorted(self.texts, key=len, reverse=True):
            if text not in self.goal:
                said = said.replace(json.dumps(text, ensure_ascii=False)[1:-1], "…").replace(text, "…")
        yours = _own_words(" ".join(self.texts)) - _own_words(" ".join([self.goal, *self.route]))
        return instead if yours & _own_words(said) else said

    def _last_move(self):
        return f"{len(self.route)} moves, the last one: {name_step(self.route[-1])}" if self.route else "…"

    def _run(self):
        if isinstance(self.goal, Perhaps):
            self.start_facts = self.d.glance().facts()
            return self._press_what_does_it() if self.small else self._perhaps_an_order()
        taught = self.d.taught(self.goal)
        if not taught and (move := self._needs_no_look()):
            return self._open_at_once(move)
        self.d.status = "looking"
        self.start_facts = self.d.glance().facts()
        if not taught and (done := self._do_what_is_clear() or self._search()):
            return done
        if taught and self.d.acting and (refusal := self._from_memory(taught)):
            return refusal
        self.d.plan = []  # from here the brain decides, so nothing ahead is known
        if self.new_page and not self.small and self.d.acting:
            self._let_the_page_load()
        if self.small and not self.all_steps_done and (done := self._press_what_does_it()):
            return done
        try:
            return self._think()
        except brains.BrainError:
            if self.all_steps_done:
                return "I did every step you taught me. No model was running to check the result."
            raise

    def _needs_no_look(self):
        """An app, a site, or a search on the site that was opened just now."""
        if words := getattr(self.goal, "words", ""):
            return self.d.phrases.look_for(words, self.new_page) if self.new_page else None
        move = self.d.phrases.move(self.goal, page=self.new_page)
        return move if move and move.verb in AT_ONCE else None

    @property
    def page(self):
        """The address in front of you, or the one that was opened just now."""
        return self.new_page or self.d.screen.page

    def _search(self):
        """ "Search for cats": where this site searches, or in a search field. When a line has that very name, it is
        what you look for: "go to the chat with Lina". Without any place to search, it is a question for the web."""
        words = getattr(self.goal, "words", "")
        if not words:
            return None
        if self.small and (done := self._answer_you() or self._open_what_is_there(str(self.goal))):
            return done
        if move := self.d.phrases.look_for(words, self.page):
            return self._do_it(move)
        lines = [e for e in self.d.screen.elements if e.role in CONTENT and holds(e.label, words) >= 0.99]
        if len(lines) == 1:
            return self._press(Move("click", lines[0].id))
        field = self._search_field()
        if field is None and self.d.listens and self.d.acting:
            choice = self._choose(str(self.goal))
            if choice.sure and self._perform(Move("click", choice.element.id))[0]:
                self._watch(USUAL)
                field = self._search_field()
        if field is None:
            return self._do_it(self.d.phrases.on_the_web(words))
        good, note = self._perform(Move("type", field.id, words))
        if good and self.d.acting:
            good, note = self._perform(Move("press", text="enter"))
        return self._after_writing(good, note, f"Searched: {words}")

    def _open_what_is_there(self, said):
        """ "Open the grey shoes" while you look at them needs no search."""
        try:
            if self.new_page or self.d.asks(said) or not self.d.may_be_there(said):
                return None
            choice = self.d.or_what_you_see(said, self._choose(said), self.d.screen, only=True)
            return self._get_there(said, choice.element) if choice.sure else None
        except brains.BrainError:
            return None

    def _search_field(self, everywhere=True):
        """Of the page or the app. The line with the address is only the last choice, and searches `everywhere`."""
        host = host_of(self.d.screen.page)
        fields = [e for e in self.d.screen.elements if gate.finds(e) and not e.secure]
        if not everywhere:
            fields = [e for e in fields if not self.d.screen.browser or "." in host and host not in e.value]
        return min(fields, key=lambda e: bool(host) and host in e.value, default=None)

    def _do_it(self, move):
        """What needs no look at the result."""
        good, note = self._perform(move)
        self.reached_goal = good
        if not self.d.acting:
            return self._practice()
        return self.certain or (f"Done: {self.goal}" if note == "done" else note)

    def _fill_the_new_form(self):
        """The last press opened something to write in. The same words may say what goes there."""
        self.opened = False
        said = str(self.goal)
        try:
            return self._write_in(said) if self.d.acting and not self.d.asks(said) else None
        except brains.BrainError:
            return None

    def _perhaps_an_order(self):
        """The model on this Mac heard no order, and it is wrong once in twenty times. The big one only gets what
        comes after the name. The rest stays on this Mac: it may be a talk between people, or the name of a button."""
        named = self.goal.named
        if done := self._do_what_is_clear(room=not named):
            return done
        return self._think() if named else self._press_what_does_it() or NOT_AN_ORDER

    def _press_what_does_it(self):
        """Everything that this app can do is a button, a line of a list or a menu command. The model on this
        Mac says which one you mean (see choose.py). Nothing about any app is written in Echodive. When a big
        model does the work, this is only asked about words that did not sound like an order."""
        perhaps, said = isinstance(self.goal, Perhaps), str(self.goal)
        self.d.status = "looking for it"
        if self.small and not perhaps and (done := self._quit_what_you_named(said)):
            return done
        if self.small and (done := self._answer_you(perhaps) or self._change_what_is_there(perhaps)):
            return done
        if not self.d.listens:
            return None
        try:
            if self.whom:
                return self._write_to_them(said)
            choice, comes = self._choose(said), False
            if perhaps and not self.goal.named and not (choice.sure and says_its_name(said, choice.element)):
                return NOT_AN_ORDER  # it did not sound like one, and it is not a name on the screen either
            asks = self.small and self.d.asks(said)  # and the answer is not here
            if asks and not choice.named:
                choice = replace(choice, sure=False)  # "how long do they live?" does not ask for a press on "About"
            if not (choice.sure or asks) and self.d.acting:
                comes = self.d.comes_later(said)
            if not comes:
                choice = self._or_seen(said, choice)
            if not (choice.sure or asks) and self.d.acting:
                if self.small and self.new_page and not (perhaps or comes):
                    self._look_it_up(said, there=False)
                if comes or self.new_page:
                    choice = self._or_seen(said, self._wait_for_it(said) or choice)
        except brains.BrainError:
            if perhaps:
                raise
            return None  # the next question meets the same problem, and explains it
        if choice.sure and asks:
            return self._ask_there(said, choice.element)
        if choice.sure and (choice.named or perhaps or not self.small):
            return self._press(Move("click", choice.element.id))
        if self.d.stopping.is_set():
            return "Stopped."
        if not choice.sure and (perhaps or comes):
            return NO_BUTTON
        done = None
        if self.small and choice.sure:
            done = self._get_there(said, choice.element)
        elif self.small and not asks:  # a question is no reason to guess what to press
            done = self._write_something_new(said)
            if not done and self.d.new_text(said) and (seen := self.d.seen_at(said, self.d.screen)):
                done = self._get_there(said, seen)  # "I like this song" is not a text here, but a heart
            done = done or self._get_there(said, None)
            if not done and self.d.new_text(said) and not self.d.meant_for(said):
                return NO_PLACE
        if not done and self.small and not asks and (self.looked_for or self._look_it_up(said)):
            if not self.d.acting:
                return self._practice()
            choice = self._wait_for_it(said)
            done = self._get_there(said, choice and choice.element)
            done = done or self._not_found(NOT_FOUND.format(self.looked_for))
        if done or self.small and getattr(self.d.model.brain, "grammar", False):
            return done or (NOT_HERE if asks else NO_BUTTON) + (NO_ROOM if self.d.sight.no_room else "")
        # A model in the cloud looks at it now, and knows what it could be. So does one on this Mac that runs in a
        # program where its short answers may be anything.
        self.maybe = [e for e in (choice.element, *choice.others) if e is not None]
        return None

    def _quit_what_you_named(self, said):
        """ "Close WhatsApp" while you look at Notes: nothing in this window does that, and a small model would press
        what looks a little like it."""
        apps = self.d.phrases.apps_in(said) - {system.HERE.always_open}
        one = len(apps) == 1 and self.d.listens and self.d.quits(said)
        return self._do_it(Move("quit", text=apps.pop())) if one else None

    def _or_seen(self, said, choice):
        """What has no name, or not the one that you said: the model on this Mac that looks at pictures finds it.
        "Add bread to my list" is more than a press on the list, and a question is none."""
        if not self.small or self.d.asks(said) or self.d.new_text(said):
            return choice
        self.d.status = "looking at the picture"
        return self.d.or_what_you_see(said, choice, self.d.screen)

    def _write_to_them(self, said):
        """ "Tell Karim that I am late" while the chat with Lina is open: his comes first. It is looked for when it is
        not in the list, as you would do."""
        theirs = f"open the conversation with {self.whom}"
        el = self.d.chooser.way(theirs, self.d.screen)
        if el is None and self._look_it_up(said, self.whom):
            if not self.d.acting:
                return self._practice()
            el = self.d.chooser.way(theirs, self._when_it_is_there())
        if el is None:
            return self._not_found(NO_CONVERSATION.format(self.whom))
        return self._open_and_write(el, said) or NO_CONVERSATION.format(self.whom)

    def _open_and_write(self, el, said):
        """Another conversation or another note first, and then the text."""
        wrote = len(self.texts)
        done = self._press(Move("click", el.id), guess=True)
        if not self.reached_goal or len(self.texts) > wrote:
            return done
        self.d.went_to = el.label
        self._when_it_is_there()
        self.reached_goal = False
        return self._write_in(said, there=True)

    def _named_line(self, said):
        """ "Add eggs to my shopping list", and another note is open. A name that the text itself has, as in "write that
        I did the shopping", is no place to write in."""
        text, title = self.d.new_text(said), self.d.screen.title
        lines = []
        for e in self.d.screen.elements:
            name = e.label.partition(",")[0]
            if e.role in CONTENT and holds(said, name) >= 0.99 and holds(text, name) < 0.99:
                lines.append((e, e.value == "selected" or holds(title, name) >= 0.99))
        return lines[0][0] if text and len(lines) == 1 and not lines[0][1] else None

    def _write_something_new(self, said):
        """ "Note that I have to call the bank", and nothing is open to write in: a new note comes first, or the one
        that you name."""
        if not self.d.new_text(said):
            return None
        if line := self._named_line(said):
            return self._open_and_write(line, said)
        el = self._leads_there(SOMETHING_NEW, self.d.screen)
        return self._press(Move("click", el.id), guess=True) if el else None

    def _leads_there(self, said, screen):
        """What opens the place for it. Never what closes the window, or words that are only written there."""
        el = self.d.chooser.way(said, screen)
        if el and (el.label == CLOSE_WINDOW or self.d.only_read(el) and not says_its_name(said, el)):
            return None
        return el

    def _way(self, said, screen):
        """The same, but a text does not belong into a file, a song or what somebody else wrote, as long as you do not
        name it or them."""
        el = self._leads_there(said, screen)
        if el is None or el.role not in CONTENT or not self.d.new_text(said) or self.d.meant_for(said):
            return el
        return el if any(holds(said, word) for word in words_of(el.label.partition(",")[0])) else None

    def _answer_you(self, perhaps=False):
        """ "Who wrote last?" and "how much is it?" are no buttons: the model on this Mac reads the window and tells
        you."""
        said = str(self.goal)
        try:
            if perhaps and not (self.goal.named or self.d.is_for_me(said)):
                return ""
            if self.d.wonders(said) and (told := self._explain_it(said)):
                return told
            if not self.d.asks(said):
                return ""
            answer = self._what_you_ask(said)
            if not answer and self.new_page and self.d.acting:
                answer = next(filter(None, (self._what_you_ask(said) for _ in self._news(page=True))), "")
        except brains.BrainError:
            return ""  # the next question meets the same problem, and explains it
        self.reached_goal = bool(answer)
        return self._tell(answer)

    def _explain_it(self, said):
        """What you do not understand, sentence by sentence. The next one is written while you hear this one."""
        for el, text in self.d.explain(said, self.d.screen):
            thing = el if el.rect[2] and el.rect[3] else None
            if not self._explain(text, thing, f'say "{text}"'):
                break
        if self.d.stopping.is_set():
            return "Stopped."
        self.reached_goal = bool(self.told)
        return self._all_told()

    def _ask_there(self, said, el):
        """ "What is in the readme?" and "how many tags are there?": it opens what you named, and reads the answer
        there."""
        done, answer = self._press(Move("click", el.id)), ""
        if not (self.reached_goal and self.d.acting):
            return done
        try:
            answer = self._what_you_ask(said)
            answer = answer or next(filter(None, (self._what_you_ask(said) for _ in self._news(page=True))), "")
        except brains.BrainError:
            pass  # what you asked about is open, so you can read it yourself
        return self._tell(answer) or done

    def _what_you_ask(self, said):
        """From the text of the window, or else from its picture."""
        return self.d.answer_to(said, self.d.screen) or self.d.shown_answer(said, self.d.screen)

    def _get_there(self, said, el):
        """What you want may be a few presses away: the settings open first, then a page of them. `el` does it as far as
        the model on this Mac can see. With None, it says what opens the place for it. After each press it looks at
        what is new there: did that do it, or what has to be pressed now?"""
        guess, result, screen = el is None, None, self.d.screen
        for _ in range(DEEP):
            if el is None:
                el = self._way(said, screen)
                if el is None or self.d.verdict(Move("click", el.id), screen)[0] != gate.OK:
                    break  # a guess is never a reason to ask you for permission
                if self.d.chooser.opposite(said, el):
                    self.reached_goal = True
                    return self._tell(ALREADY.format(short(el.label, 40)))
            before, known, wrote, self.reached_goal = screen, screen.keys(), len(self.texts), False
            done = self._press(Move("click", el.id), guess)
            if not self.reached_goal or len(self.texts) > wrote or self.hurried or self.saw_nothing:
                return done
            if self.opened and (written := self._fill_the_new_form()):
                return written  # "add bread to my list" opened the list
            result, screen = done, self._when_it_is_there()
            if self._was_behind(el.label, before):
                break
            new = [e for e in screen.elements if (e.role, e.label) not in known and e.role not in (*FIELDS, "slider")]
            whole_page = len(new) > MOST_NEW
            if whole_page:
                there = self._choose(said).element
                new = [e for e in new if there is not None and e.id == there.id]
            pressed, el = el, self.d.chooser.next(said, el.label, new) if new else None
            if el is None and not (guess and whole_page):
                break
            if el and _one_more(pressed.url, el.url, guess):
                break
        return result

    def _look_it_up(self, said, words="", there=True):
        """ "Play the first video about cats", and no cat is on the screen. You would look for cats there first, and so
        does this: with the address where this site searches, or in a search field. Only in the app or on the site in
        front, never on the web, because you did not ask for that. `there`: the page is, so its search field counts."""
        words = words or self.d.sought(said)
        move = self.d.phrases.look_for(words, self.page) if words else None
        field = self._search_field(everywhere=False) if words and there and not move else None
        if not move and not field:
            return False
        good, _ = self._perform(move or Move("type", field.id, words))
        if good and field and self.d.screen.browser:
            good, _ = self._perform(Move("press", text="enter"))
        self.looked_for, self.typed_it = words if good else "", bool(good and field)
        return good

    def _not_found(self, why):
        """The words that it typed to look for it do not stay there."""
        if self.looked_for and self.typed_it:
            self._perform(Move("press", text="escape"))
        return why

    def _when_it_is_there(self):
        """What a press opened may come in pieces."""
        self._let_the_page_load()
        self.d.status = "looking for it"
        return self.d.screen

    def _change_what_is_there(self, perhaps):
        """ "Go to minute nine", "a little louder", "make it Tuesday" and "write to Ann that I am late" are no buttons.
        The model on this Mac says which slider and where to, writes the text again, or says what goes into which
        empty field. A question changes nothing. Anything that goes wrong here is left to the next question."""
        said, screen = str(self.goal), self.d.screen
        writes = bool(self.d.fields(screen))
        if not writes and not any(e.role == "slider" and e.limits for e in screen.elements):
            return None
        try:
            if self.d.asks(said) or perhaps and not self.goal.named and not self.d.is_for_me(said):
                return None
            if found := self.d.slider_for(said, screen):
                good, _ = self._perform(Move("set", found[0].id, found[1]))
                self.reached_goal = good
                return self.certain or (self._practice() if not self.d.acting else None)
            return self._write_in(said) if writes else None
        except brains.BrainError:
            return None  # the next question meets the same problem, and explains it

    def _write_in(self, said, there=False):
        """ "Write to Ann that I will be late" in a new letter: who it is for, the title and the text at once. And
        "make it Tuesday" in the letter that you are writing. `there`: it is the right conversation."""
        found, self.then = self.d.written_for(said, self.d.screen)
        yours = before(said, self.then)
        texts = [e for e, text in found if text is None and self.d.text_for(yours, e, self.d.screen)]
        if texts and self.d.listens:
            # A letter has a line for who it is for. A chat has none, so telling somebody something means sending it.
            chat = all(e.role == "textarea" for e in self.d.fields(self.d.screen))
            whom = self.d.meant_for(said) if chat else ""
            if whom and not there and not self._is_open(whom, texts[0]):
                self.whom = whom
                return None
            if chat and not (whom or there) and (line := self._named_line(said)):
                return self._open_and_write(line, said)
            if not self.then and not self.d.yours(texts[0]) and (whom or self.d.sends(said)):
                self.then = SEND_IT
        good, note, wrote = True, "", []
        for el, text in found:
            move = Move("type", el.id, text) if text else self._new_text(el, yours)
            if move is None:
                continue
            good, note = self._perform(move)
            if not good and move.old and note.startswith("failed"):  # some apps do not let anybody mark a part of it
                whole = el.text.rstrip()
                good, note = self._perform(Move("replace", el.id, whole.replace(move.old, move.text, 1)))
            wrote.append(el)
            if not good or not self.d.acting:
                break
        words = {w for w in _simple(self.then).split() if len(w) > 2}
        empty = [e for e, text in found if text is None and e not in wrote and not self.d.yours(e)]
        if empty or words & set(_simple(" ".join(self.texts)).split()):
            self.then = ""  # an empty letter is not sent, and "add Tom in copy" is one thing, which is done now
        if not wrote:
            return None
        return self._after_writing(good, note, "Written: " + ", ".join(e.name for e in wrote))

    def _is_open(self, whom, field):
        """Is this the conversation with them? The window says so, the line that is selected, or the field itself."""
        lines = [e.label for e in self.d.screen.elements if e.role in CONTENT and e.value == "selected"]
        return any(holds(name, whom) >= 0.99 for name in (self.d.screen.title, field.label, *lines))

    def _new_text(self, el, said):
        """The model writes a text, or the one that is there again, and code finds what has to change for that."""
        there, yours = el.text.rstrip(), self.d.yours(el)
        new = self.d.text_for(said, el, self.d.screen)
        if new and not yours:
            if _simple(said) in _simple(new) and self.d.is_for_me(said):
                return None  # "close this letter" is not what you want to write in it
            return Move("type", el.id, new)
        change = correction(there, new + there[len(yours) :]) if new else None
        return Move("replace", el.id, change[1], old=change[0]) if change else None

    def _after_writing(self, good, note, result):
        if note == SAID_NO:
            return self._refused()
        if not self.d.acting:
            return self._practice()
        if not good:
            return None
        self._watch(USUAL)
        self.reached_goal = True
        return result

    def _choose(self, said):
        """From the window and the menus."""
        return self.d.choose(said, self.d.with_menus(self.d.screen))

    def _press(self, move, guess=False):
        """Do it, and look what it did. It is done once: when nothing happens, you hear that. `guess`: it may only be
        the way there."""
        screen = self.d.screen
        el = screen.find(move.id)
        good, note = self._perform(move)
        if note == SAID_NO:
            return self._refused()
        if not self.d.acting:
            return self._practice()
        if not good:
            return note if guess or isinstance(self.goal, Perhaps) else None
        changed = self._watch(ANSWERS.get(el.role, USUAL))[1]
        if not changed and el.role == "place":  # what has no name may change without a word as well
            now = self.d.with_picture(self.d.screen, self.d.sight).picture
            changed = bool(screen.picture and now and now.differs(screen.picture))
        if note == UNSURE:
            return f"I pressed “{el.label}”, but the app did not confirm it."
        self.reached_goal, self.saw_nothing = True, not changed and not self.hurried
        name = short(el.label, 50)
        if self.small and self.empty_form and (done := self._fill_the_new_form()):
            return done  # "a note that says call the bank"
        if self.hurried and not changed or guess and changed:
            return f"I pressed “{name}”."
        return f"Done: {name}" if changed else f"I pressed “{name}”. I see no change in the window."

    def _watch(self, seconds):
        """Look until the window answers the last move. Returns what is new, and whether anything changed. Your
        next order makes this shorter: then nobody knows whether it would still have changed. When a voice message
        plays, all names stay the same, but its button looks different."""
        before, start, news = self._here(), time.monotonic(), []
        while True:
            self.d.hands.settle()
            news = self._see_what_changed() or news
            changed, waited = self._here() != before, time.monotonic() - start
            self.hurried = self.d.next_order
            enough = waited > (min(seconds, SOON) if self.hurried else seconds)
            if changed or enough or self.d.stopping.is_set() or len(self.d.notes) > self.noted:
                el, looked = self.looked
                return news, changed or bool(looked) and looks_new(looked, self.d.close_up(el))

    def _wait_for_it(self, said):
        """Ask again when the window shows something new."""
        page = bool(self.new_page or self.looked_for)
        for new in self._news(page):
            found = self._choose(said)
            if found.sure and (page or (found.element.role, found.element.label) in new):
                return found
        return None

    def _news(self, page):
        """What is new in the window, each time that something is. It ends when the page is all there, when no button
        comes, and with another order from you."""
        known, now = self.d.screen.keys(), time.monotonic()
        end, calm = now + (PAGE_LOADS if page else APPEARS), now + STILL
        self.d.status = "waiting for the page" if page else "waiting for the button"
        while time.monotonic() < end and not self.d.stopping.is_set() and not self.d.next_order:
            self.d.hands.settle()
            new = self.d.see().keys() - known
            known |= new
            if new:
                yield new
                calm = time.monotonic() + STILL
            elif page and time.monotonic() > calm:
                return

    def _let_the_page_load(self):
        """The first of the results is only known when they are all there: two looks that show the same."""
        self.d.status, end = "waiting for the page", time.monotonic() + PAGE_CALMS
        known = self.d.screen.keys()
        while time.monotonic() < end and not self.d.stopping.is_set():
            self.d.hands.settle()
            new = self.d.see().keys() - known
            if not new:
                return
            known |= new

    def _wait_for_news(self):
        """The big model waits for a page, or for a button that comes by itself. Another order ends the waiting."""

        def names():  # a clock and "Skip in 5" count down all the time, and that is nothing new
            shown = (e for e in self.d.screen.elements if not re.fullmatch(CLOCK, e.label))
            return collections.Counter((e.role, re.sub(r"\d+", "0", e.label)) for e in shown)

        known, end = names(), time.monotonic() + APPEARS
        self.d.status = "waiting for the window"
        new = None
        while not new and time.monotonic() < end and not self.d.stopping.is_set() and not self.d.next_order:
            self.d.hands.settle()
            before = self.d.screen
            self.d.see()
            new = names() - known
        if new:
            self.seen = self.d.screen.news(before)[:3]
        self.history.append("wait: " + (f"done{CHANGED}{', '.join(self.seen)}" if new else "nothing new came"))
        return bool(new)

    def _do_what_is_clear(self, room=False):
        """ "Click on Send", "scroll down" and "open the note" need no model: code knows how that is said, and one thing
        has that name. `room`: it did not sound like an order, so only a button that you see and call by its whole name
        may be meant. "Sleep" is a command of every app."""
        said, screen, phrases = str(self.goal), self.d.screen, self.d.phrases
        move = None if room else phrases.move(said, screen, self.page)
        if move is None and len(said.split()) <= SHORT:
            el = exactly_named(said, screen if room else self.d.with_menus(screen), not room)
            move = el and Move("click", el.id)
        if move is None and not room:
            move = phrases.move(said, screen, self.page, close=True)
        if move is None or move.id is not None:
            return move and self._press(move)
        done = self._do_it(move)
        if move.verb == "open" and not self.reached_goal and done.startswith("failed"):
            self.history.clear()  # it was no app after all: let the brain read it
            return None
        return done

    def _stand_in(self, problem):
        """When a cloud brain fails, your local model takes over. Never the other way round:
        the text of your screen must not start leaving the Mac by itself."""
        if self.problem:  # the local one does not work either, so say what went wrong first
            here = system.HERE.computer
            raise brains.BrainError(f"{self.problem}\n\nNo model on this {here} could take over: {problem}")
        if brains.on_this_mac(self.cfg, self.driver) or not brains.on_this_mac(self.cfg, "local"):
            raise problem
        self.driver, self.problem, self.small = "local", str(problem), True
        return self.d.make_brain(self.cfg, "local")

    def _think(self):
        brain = self.d.make_brain(self.cfg, self.driver)
        for step in range(self.cfg["max_steps"]):
            if self.d.stopping.is_set():
                return "Stopped."
            if time.monotonic() - self.started > self.cfg["max_seconds"]:
                return "Out of air: time limit reached."
            if step or self.history:
                news = self._see_what_changed() or self.seen
                self.seen = []
                self.changed = news[0] if news else ""
                self.effect = self.changed or self.effect
                if self.small and self.opened and news and (done := self._fill_the_new_form()):
                    return done
                self.reached = self.small and bool(news and self.route) and self._judge(brain, news)
            prompt = self._prompt(brain)
            try:
                answer, worked = self._turn(brain, prompt)
            except brains.BrainError as e:
                brain = self._stand_in(e)
                if not self.route and (done := self._press_what_does_it()):
                    self.took_over = True
                    return done
                continue
            self.took_over = bool(self.problem)
            if answer is not None:
                return answer
            if self.ended and (done := self._it_ended()):
                return done
            self.trouble = 0 if worked and not self.same else self.trouble + 1
            lost = self.small and self.effect and self.trouble >= self.PATIENCE - 1  # it did something, then nothing
            if (lost or self.trouble >= self.PATIENCE) and not self._get_advice(prompt):
                return self._stuck()
            self.d.hands.settle()
        return "Out of air: step limit reached."

    def _it_ended(self):
        """The big model says that this finishes the job. Did the window show it? If not, it is asked once more:
        a second time without a change, it knows, and so will you."""
        self.ended, looked_before = False, self.saw_nothing
        if not self.route and self.history and self.history[-1].endswith(NO_MOVE):
            return self._stuck()  # it believes that it was done
        if self.not_done and not self.reminded:
            self.reminded = True
            self.history.append(STILL_TO_DO)
            return None
        if self.told and not self.moved:
            self.reached_goal = True
            self._tell(self.answer)
            return self._all_told()
        only_looked = all(step.partition(" ")[0] in LOOKS for step in self.route)
        if self.answer and only_looked or self.certain:
            self.reached_goal = True
            return self._tell(self.answer) or self.certain
        self.hurried = False
        if self.moved:
            news, changed = self._watch(SOON)
            if not changed and not self.hurried and not self.d.stopping.is_set():
                news, changed = self._watch(GROWS - SOON)
        else:  # nothing more to do. After a press without an answer, only what came since counts
            news, changed = [], bool(self.changed if looked_before else self.effect)
        self.seen = news
        self.effect = (news[0] if news else self.d.screen.title) if changed else self.effect
        if self.d.stopping.is_set():
            return "Stopped."
        if len(self.d.notes) > self.noted:
            return None  # "no, the second one"
        last = self._named(self.route[-1]) if self.route else "it was done already"
        last = last[:1].upper() + last[1:]
        if not changed and self.hurried:
            self.reached_goal = True
            return f"{last}. I went on with your next order."
        self.saw_nothing = not changed
        if not changed and not looked_before:
            return None
        self.reached_goal = True
        if not changed:
            return f"{last}. I see no change in the window."
        return self._tell(self.answer) or f"Done: {short(self._named(self.route[-1]) if self.route else last, 60)}"

    def _named(self, step):
        """A step in a few words. An address is long, and nobody says it."""
        verb, _, address = step.partition(" ")
        return f"Open {self.d.phrases.site_at(address)}" if verb == "open" and "://" in address else name_step(step)

    def _stuck(self):
        """It may have done the job without noticing, so say what was really done."""
        if not self.route:
            return "I got stuck. Last: " + (self.history[-1] if self.history else "no valid move")
        steps = ", ".join(self._named(step) for step in self.route[-3:])
        return f"I got stuck and stopped. Please check the result. Last steps: {steps}"

    def _open_at_once(self, move):
        """An app or a site by its name: no need to look first, which takes a second on a big page."""
        self.d.status = f"{'opening' if move.verb == 'open' else 'quitting'} {move.text}"[:50]
        self.d.screen = self.d.screen or Screen("Desktop")
        try:  # "open YouTube, search for YouTube": you are there
            self.reached_goal, note = (True, "done") if move.text == self.new_page else self.d.move(move)
        except Exception as e:
            self.reached_goal, note = False, f"failed: {e}"
        if not self.d.acting:
            self.history.append(note)
            return self._practice()
        if self.reached_goal:
            self._did(move, None, note)
        if move.verb == "quit":
            return _quit_it(move.text, note)
        if note != "done":
            return note
        if "://" not in move.text:
            return f"Opened: {move.text}"
        results = bool(urlparse(move.text).query)  # a search is told in your words, a site by its name
        return f"Done: {self.goal}" if results else f"Opened: {self.d.phrases.site_at(move.text)}"

    def _from_memory(self, steps):
        self.d.plan = [name_step(step) for step in steps]
        for step in steps:
            move = None
            for _ in range(4):  # the last step may still be loading
                if self.d.stopping.is_set():
                    return "Stopped."
                move = remembered(step, self.d.screen)
                if move or not step.startswith(("click", "type")):
                    break
                self.d.hands.settle()
                self.d.see()
            if move and move.verb == "type" and not move.text:
                move.text = self._words_for(self.d.screen.find(move.id))
                if self.d.stopping.is_set():
                    return "Stopped."
                if not move.text:
                    return None
            if move is None or step == THINK:
                return None
            good, note = self._perform(move)
            if note == SAID_NO:
                return self._refused()
            if not good or note == UNSURE:
                return None
            self.d.hands.settle()
            self.seen = self._see_what_changed()
        self.all_steps_done = True
        return None

    def _words_for(self, el):
        """One small question to the brain, much easier than planning a whole dive."""
        self.d.status = "writing"
        ask = prompts.words_for(self.goal, el.name, self.d.screen.render())
        try:
            return words_only(self._ask(self.d.make_brain(self.cfg, self.driver), prompts.WRITE, ask, WORDS_ONLY))
        except brains.BrainError as e:
            return words_only(self._ask(self._stand_in(e), prompts.WRITE, ask, WORDS_ONLY))

    def _refused(self):
        self.refused = True
        return "Stopped: you said no to " + self.history[-1].removesuffix(": " + SAID_NO)

    def _cloud_prompt(self, brain):
        """The same question that may have been asked while you were still talking (see Diver.first_question)."""
        screen, before = self.d.with_menus(self.d.screen), self.previous
        self.same = bool(before) and before.steady() == screen.steady()
        self.previous, self.noted = screen, len(self.d.notes)
        if self.d.notes:
            self.d.goal = " ".join([self.goal, *self.d.notes])
        if not (self.history or self.d.notes or self.finished):
            if self.d.early and self.d.early.said == _same_words(self.goal):
                return ""  # it was asked already. When its answer does not fit any more, _read() asks again
            return self.d.first_question(self.goal, screen, brain)
        self.d.with_picture(screen, brain)
        return prompts.cloud_turn(
            self.d.log.about(screen.app), prompts.map_for_cloud(screen, before), self.goal, self.history,
            self.d.notes, self.d.just_before(), self.finished, self.advice,
            self.same and bool(self.history) and not (self.unseen or self.certain or self.told or self.not_done),
            self.d.whole_text,
            self.d.this(screen) if self.d.notes or not self.history else "",
        )  # fmt: skip

    def _prompt(self, brain):
        if not self.small:
            return self._cloud_prompt(brain)
        screen = self.d.screen
        view = screen.render(self.previous)
        plain_view = screen.render()
        self.same = bool(self.previous) and self.previous.render() == plain_view
        self.previous = screen
        if self.d.notes:
            self.d.goal = " ".join([self.goal, *self.d.notes])
        self.noted = len(self.d.notes)
        context = self.d.log.context(self.goal, screen.app)
        if self.maybe and not self.history:
            context += "\n\nMAY FIT, look well before you click one: " + "; ".join(e.line() for e in self.maybe)
        empty = [e.line() for e in screen.elements if (e.role, e.label) in self.form and not e.value and not e.secure]
        return prompts.turn(
            context, view, self.history, self.d.notes, self.advice, self.goal, self.same, self.reached, empty,
            self.finished,
        )  # fmt: skip

    def _turn(self, brain, prompt):
        """One answer from the brain. Returns (final result or None, did anything work)."""
        self.d.status = "thinking"
        asked, count, worked = time.monotonic(), 0, False
        # A local model answers in a moment and plans badly: one move, then look at what it did.
        most = 1 if self.small else self.MAX_MOVES
        here = self._here()
        tried = {move for screen, move in self.tried if screen == here} | self.not_now
        self.not_now = set()
        if self.small:  # writing puts the cursor there by itself, and after an idle click it gets lost
            tried |= {f"click {e.id}" for e in self.d.screen.elements if e.role in ("textfield", "textarea")}
            tried |= {f"click {e.id}" for e in self.d.screen.elements if self._did_its_work(e)}
            tried |= {f"type {e.id}" for e in self.d.screen.elements if self._is_filled_in(e)}
            if self.same:  # the last move did nothing: do not wander through the menu bar
                tried |= {f"click {e.id}" for e in self.d.screen.elements if e.role == "menu"}
        self.ended = self.moved = look_first = False
        self.mistake, only_told, about = "", False, None
        for line in lines(self._answer(brain, prompt, tried, most)):
            if self.d.stopping.is_set():
                return "Stopped.", worked
            move = parse(line)
            if move is None and not self.small and failed_move(line):
                self.mistake = line.strip()[:80]
                break  # it believes that this was done, and what follows needs it
            if move is None or self.small and move.verb in ("end", "nothing"):  # only big models know these two
                continue
            if move.verb in (*SAYS, EXPLAINS) and self._is_old(self.reading):
                self.history.append("your answer was not used, the text on the screen changed meanwhile. Answer again")
                return None, worked
            if move.verb == "end":
                self.ended, self.answer = True, move.text
                break
            if look_first:
                break
            if self.first_move is None:
                self.first_move = time.monotonic() - asked
            if move.verb == EXPLAINS and not self.small:
                about, only_told = move, not count
                el = self.d.thing_of(move)
                line = self._told(move, el if el and el.id else None)
                if self._explain(move.text, el, line) and len(self.told) < MOST_SAID:
                    continue
                if self.d.stopping.is_set():
                    return "Stopped.", True
                if len(self.d.notes) > self.noted:
                    return None, True
                self.reached_goal = True
                return self._all_told(), True
            if move.verb == "wait" and only_told:
                if not self._wait_for_you(about):
                    return self._not_yet()
                return None, True
            only_told = False
            count += 1
            if move.verb == "nothing":
                return (self._stuck() if self.route else NOT_AN_ORDER), worked
            if move.verb == "done":
                if count > 1:  # a claim made before seeing the result does not count
                    break
                return self._finish(move), worked
            if move.verb == "ask":
                result, worked = self._question(move)
                if result:
                    return result, worked
                break
            if move.verb == "wait" and not self.small and self.d.acting:
                worked = self._wait_for_news()
                if self.d.next_order and not worked:
                    return "I stopped waiting for it, because you asked for something else.", worked
                break
            self.mistake = self._other_name(move)
            if self.mistake:
                break
            good, note = self._perform(move)
            if note == SAID_NO:
                return self._refused(), worked
            if not good:
                break
            worked = self.moved = True
            if note == UNSURE or len(self.d.notes) > self.noted:
                break
            if count == most or self._needs_a_look(move):
                if self.small:
                    break
                look_first = True  # only "end" may still follow
        if self.d.stopping.is_set():
            return "Stopped.", worked
        if only_told and not self.mistake:
            self.ended = True  # also when it forgot to say so
            return None, True
        if not self.d.acting:
            told = self._tell(self.answer) if self.answer and not self.history else ""
            return told or self._practice(), worked  # an answer touches nothing
        if self.mistake:
            self.history.append(f"{self.mistake}: {NO_MOVE}")
        elif not count and not self.ended:
            self.history.append("your last answer was not a valid move")
        return None, worked

    def _answer(self, brain, prompt, tried, most):
        if self.small:
            return brain.think(prompts.RULES, prompt, grammar(self.d.screen, tried, self.reached, most))
        return self._read(brain, prompt)

    def _read(self, brain, prompt):
        """The answer of a big model, perhaps begun while you were still talking. You can stop it at any time."""
        early = self.d.early_answer(self.goal) if not (self.history or self.d.notes or self.finished) else None
        if early is None:
            early = self._asked(brain, prompts.HANDS, prompt or self.d.first_question(self.goal, self.d.screen, brain))
        yield from self._until_stopped(brain, early)

    def _ask(self, brain, *question):
        """The same for a small question."""
        return self._until_stopped(brain, self._asked(brain, *question))

    def _asked(self, brain, system, prompt, *more):
        """With the picture that the map was written for, when this brain can look at it."""
        picture = self.d.screen.picture if system in (prompts.HANDS, prompts.COACH) else None
        seen = {"picture": picture} if picture and getattr(brain, "sees", False) else {}
        return Answer(brain.think(system, prompt, *more, **seen), getattr(brain, "cancel", None))

    def _tell(self, text):
        """What the model says to you itself, such as the answer to a question."""
        if text:
            self.says = text
            self.d.on_answer(text, True)
        return text

    def _until_stopped(self, brain, answer):
        self.reading, patience, written = answer, FIRST_WORD if getattr(brain, "quick", False) else None, ""
        try:
            for part in answer.until(self.d.stopping.is_set, patience):
                written += part
                if '"' in written and (says := answer_so_far(written)) and not self._is_old(answer):
                    self.d.on_answer(says, False)  # the first sentence of a long answer does not wait for the last
                yield part
        except Silent:
            raise brains.BrainError(f"{self.driver} did not answer for {FIRST_WORD} seconds.") from None
        finally:
            answer.drop()  # it may go on writing after its last move

    def _is_old(self, answer):
        """Was "there are 2 items" written while there were 2, and are there 3 now? The buttons are the same."""
        early = isinstance(answer, Early) and not self.route
        return early and not self.told and answer.facts != self.d.screen.steady()

    def _explain(self, text, el, line):
        """One sentence of an explanation. It touches nothing, so practice mode does it too. False: that is enough."""
        self.d.status = "explaining"
        self.told.append(text)
        self.history.append(f"{line}: said")
        return self.d.says(text, el)

    def _all_told(self):
        """All of an explanation, to read it again. It was said out loud already."""
        self.says = " ".join(filter(None, [*self.told, self.answer]))
        return self.says

    def _wait_for_you(self, move):
        """You want to do it yourself, so now it is your turn. It goes on when the window has changed because of you."""
        old, began, looked, notes = self.d.screen, time.monotonic(), 0.0, len(self.d.notes)
        self.d.status = "your turn"
        try:
            while time.monotonic() - began < YOUR_TURN and not self.d.next_order and len(self.d.notes) == notes:
                if self.d.stopping.wait(0.1):
                    return False
                now, idle = time.monotonic(), self.d.hands.idle()
                if not RESTS <= idle <= now - began or now - looked < LOOKS_AGAIN:
                    continue  # you did nothing yet, or you are doing it now
                looked = now
                if self.d.see().steady() != old.steady():
                    self.d.hands.settle()
                    self.seen = self.d.see().news(old)[:3]
                    self.history.append(f"wait: they did something{CHANGED}{', '.join(self.seen)}")
                    return True
                el, before = self.d.screen.find(move.id), old.find(move.id)
                if el and before and el.label == before.label and el.rect != before.rect:
                    self.d.hands.point(el, move.text)
            return False
        finally:
            self.started += time.monotonic() - began  # your time is not its time

    def _not_yet(self):
        """You did not do the step."""
        if self.d.stopping.is_set():
            return "Stopped.", True
        if len(self.d.notes) > self.noted:
            return None, True
        self.reached_goal = True
        return self._all_told() if self.d.next_order else YOU_STOPPED, True

    def _other_name(self, move):
        """It wrote a name behind the number, and that is not the name of this thing. "The Skip button" is."""
        el = self.d.screen.find(move.id) if move.proof and move.id is not None else None
        name, label = _simple(move.proof), _simple(el.label) if el else ""
        if el is None or name in label or set(label.split()) <= set(name.split()):
            return ""
        return f'{move} "{move.proof}", but [{move.id}] is "{el.label}"'

    def _needs_a_look(self, move):
        """After a button, the rest of an answer was written for a screen that is gone."""
        if move.verb in ("double", "right", "drag", "scroll", "read"):
            return True
        if move.verb == "click":
            el = self.d.screen.find(move.id)
            return el is None or el.role not in FIELDS
        return move.verb in (*AT_ONCE, "wait") or move.verb == "press" and not moves_focus(move.text)

    def _in_circles(self, move, el):
        """Why this move is pointless, or an empty string. Small models repeat themselves."""
        if move.verb == "type" and el:
            text = " ".join(move.text.split())
            again = not self.small and gate.finds(el)  # the same search once more is a new search
            there = el.value == text[:80] or (el.label, text) in self.wrote and text[:40] in el.value
            if el.value and there and not again:
                return WRITTEN
            self.wrote.add((el.label, text))
        if move.verb not in ("click", "type", "press", *AT_ONCE):
            return ""
        if self.small and move.verb == "click" and el and self._did_its_work(el):
            return ENOUGH
        now = self.trying = (self._here(), str(move))
        if now in self.tried:
            return AGAIN
        self.tried.add(now)
        return ""

    def _made_up(self, move):
        """An address that nobody said and that the window does not show. A model would rather invent one than ask,
        and the mail goes to a stranger. A big model may have read it in the picture, so it can insist."""
        found = re.findall(ADDRESS, plain(move.text)) if move.verb in ("type", "replace") else []
        if not found:
            return ""
        seen = [t for e in self.d.screen.elements for t in (e.label, e.value, e.text)]
        shown = plain(" ".join([*seen, self.d.whole_text, *self.d.typed, self.d.log.context(self.goal, "") or ""]))
        said = set(re.findall(r"\w+", plain(" ".join([self.goal, *self.d.notes, *self.finished]))))
        for address in found:
            told = address in shown or all(w in said for w in re.findall(r"\w{3,}", address))
            if not told and (self.small or address not in self.invented):
                self.invented.add(address)
                return f"refused: nobody gave you the address {address}. {DOUBTED}"
        return ""

    def _quits_another(self, move, in_front):
        """After "close WhatsApp" the app behind it is in front, and cmd+q would quit that one. Nobody named it. A big
        model that writes the name of an app does mean it: "close all but WhatsApp"."""
        if move.verb != "quit" or not (in_front or self.small):
            return ""
        app = self.d.hands.app_name(move.text, exact=True) or move.text
        meant = self.d.phrases.apps_in(" ".join([self.goal, *self.d.notes]))
        if not meant or app in meant or f"open {app}" in self.route:
            return ""
        return f"refused: this quits {app}, and the owner named {' and '.join(sorted(meant))}. {BY_NAME}"

    def _did_its_work(self, el):
        """A button that already changed something. Without this a cart fills up: each time it is a new screen."""
        return el.role == "button" and el.label in self.worked and not ONCE_MORE & set(_simple(el.label).split())

    def _is_filled_in(self, el):
        """It holds what this dive wrote, such as the address of a mail. A small model likes to write it twice."""
        there = el.value + el.text
        return el.role in ("textfield", "textarea") and any(n == el.label and t[:40] in there for n, t in self.wrote)

    def _here(self):
        return self.d.screen.steady()

    def _see_what_changed(self):
        """Look again, and write next to the last move what it did. A small model needs to be told."""
        before = self.d.screen
        news = self.d.see().news(before)
        if news and len(self.pressed) > 1 and not re.search(_AGAIN, plain(self.goal)):
            self.worked.add(self.pressed)
        if news and self.history and self.history[-1].endswith((": done", UNSURE)):
            self.history[-1] += CHANGED + ", ".join(news[:3])
        self._leave_the_opener(before)
        return news[:3]

    def _leave_the_opener(self, before):
        """A button that just opened a form has done its work: the next step is in the form."""
        screen, known = self.d.screen, before.keys()
        verb, label, _ = (self.route and read_step(self.route[-1])) or ("", "", "")
        opened = [e for e in screen.elements if e.role in FIELDS and (e.role, e.label) not in known]
        if verb == "click" and opened and not self._was_behind(label, before):
            self.form, self.opened = {(e.role, e.label) for e in opened}, True
            self.empty_form = not any(e.value and not nothing_written(e) for e in opened)
            if self.empty_form:  # an empty form: for one turn, only offer what is in it
                self.not_now = {f"click {e.id}" for e in screen.elements if (e.role, e.label) in known}
            self.tried |= {(self._here(), f"click {e.id}") for e in screen.elements if e.label == label}

    def _was_behind(self, pressed, before):
        """Is what you see now only what was behind a window that was closed? You did not speak of that."""
        return pressed == CLOSE_WINDOW and self.d.screen.app != before.app

    def _judge(self, brain, news):
        """Ask one small question after each change: is it done? Small models do the right thing and
        then forget to stop, but they answer this well. Bigger ones need no help, and are slower."""
        moves = [line.partition(": done")[0] for line in self.history[-8:] if CHANGED in line]  # not the idle ones
        try:
            question = prompts.reached(" ".join([self.goal, *self.d.notes]), moves, news)
            return "".join(brain.think(prompts.JUDGE, question, YES_OR_NO)).strip().lower().startswith("yes")
        except brains.BrainError:
            return False  # the next turn meets the same problem and explains it

    def _perform(self, move):
        el, self.certain = None, ""
        try:
            self.d.find_places(move)
            in_front = self.d.what_quits(move)
            el = self.d.screen.find(move.id) if move.id is not None else None
            wrong = self._made_up(move) or self._quits_another(move, in_front)
            wrong = wrong or (self._in_circles(move, el) if self.d.acting else "")
            pressed = el and self.d.acting and not wrong and move.verb in ("click", "double")
            self.looked = (el, self.d.close_up(el)) if pressed else (None, b"")
            good, note = (False, wrong) if wrong else self.d.move(move)
        except Exception as e:
            good, note = False, f"failed: {e}"
        self.not_done = not good and note.startswith(("not done", "failed"))
        if not good:
            what = f'{move.verb} "{el.label}"' if el else move.verb
            self.missed.append(f"{what}: {note}")
        if self.not_done and (note == GONE or not self.small):
            self.tried.discard(self.trying)  # it did not happen, so to do it now is not to do it twice
        self.texts += [t for t in (move.text, move.old) if t and move.verb in ("type", "replace")]
        if good and self.d.acting and move.verb in CERTAIN:
            what = f"Done: {el.name}, {note.removeprefix('done, ')}" if move.verb == "set" else ""
            what = what or (f"Here: {el.name}" if move.verb == "show" else _quit_it(move.text, note))
            self.certain = self.effect = what
        if good and self.d.acting:
            self._did(move, el, note)
        else:
            self.history.append(f"{self._told(move, el)}: {note}" if self.d.acting else note)
        return good, note

    @staticmethod
    def _told(move, el):
        """The move with the name of what it was about. A long text is on the map already."""
        if move.verb in ("type", "replace"):
            move = replace(move, text=short(move.text, 200), old=short(move.old, 200))
        return f'{move} "{el.label}"' if el and not move.spot else str(move)

    def _did(self, move, el, note="done"):
        self.history.append(self._told(move, el) + ": " + note)
        self.pressed = el.label if el and move.verb == "click" else ""
        in_field = move.verb == "click" and el and el.role in FIELDS
        self.unseen = bool(in_field or move.verb == "press" and moves_focus(move.text))
        # The route keeps button names, never the text that was typed.
        self.route.append(f"{move.verb} " + (quote(el.label) if el else move.text))
        self.d.done = [*self.d.done, name_step(self.route[-1])]

    def _question(self, move):
        if not self.d.acting:
            self.history.append("would ask you: " + move.text)
            return self._practice(), True
        answer = self.d.ask("text", move.text)
        if answer is None:
            return "Stopped: no answer to: " + move.text, False
        self.history.append(f"asked {move.text!r}, the owner said {answer!r}")
        return None, True

    def _finish(self, move):
        """Accept "done" only with proof. Returns None to send the brain back to work."""
        text = move.text or "Done."
        if not self.d.acting:
            return text
        proven = move.proof if self._proves(move.proof) else self.changed if self.reached else ""
        self.reached_goal = bool(proven) or self.doubted
        if proven:
            self.d.last_proof = proven
            if self.route:
                self.d.log.learn(self.goal, self.route)
            return self._tell(move.text) or text
        if self.doubted:
            return "Probably done, but I could not prove it: " + text
        self.doubted = True
        self.history.append(
            f"done refused: {move.proof!r} is not new on the screen. Name exact words that appeared, or continue"
        )
        return None

    def _proves(self, words):
        """The words must be on the screen now and, after a move, in something that changed.
        So a button that was there all along can never count as proof."""
        words = _simple(re.sub(r"^\s*\[\d+\]\*?", "", words))  # models like to quote the number too
        now = self.d.screen.facts()
        if len(words) < 2 or words in {_simple(fact[0]) for fact in now}:
            return False
        if self.route:
            now -= self.start_facts
        return any(words in _simple(" ".join(fact if len(fact) > 2 else fact[1:])) for fact in now)

    def _get_advice(self, prompt):
        """Ask the deep brain once. Returns False when there is no help left."""
        if self.coached or not self.cfg["deep"]:
            return False
        self.d.status = "asking " + self.cfg["deep"]
        deep = self.d.make_brain(self.cfg, self.cfg["deep"])
        self.advice = "".join(self._ask(deep, prompts.COACH, prompt)).strip()[:600]
        self.coached, self.trouble = True, 0
        return True

    def _practice(self):
        moves = "\n".join(self.history or ["no valid move"])
        return "Practice mode: nothing was touched. Untick it in the menu to do this for real.\n" + moves
