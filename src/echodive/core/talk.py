"""One spoken sentence, followed while it is being said.

"Open Chrome, then open YouTube and search for cats": Chrome opens while you say "YouTube".
A step is given to the Diver as soon as the next one begins, and the last one when you stop talking. Apps and sites
that code knows are opened at once. What the rest means, and whether it is for the Mac at all, is decided by the model
on this Mac (see meaning.py).
"""

import difflib
import re

from .choose import NEEDS_NAME, NOT_AN_ORDER, Perhaps
from .echo import overlaps, without
from .gate import plain
from .instinct import is_stop
from .meaning import DO_IT, NO, ONLY_YES
from .spoken import heard, joined, unfinished

HOW_TO_ALLOW = "To allow it, say “yes, do it”."
SAY_IT = "Say “yes, do it” or “no”."


def _simple(text):
    return " ".join(re.findall(r"\w+", plain(text)))


def after_name(words, anywhere=False):
    """What follows "Echodive", or None. Whisper may write "Echo Dive" or "Exhadive"."""
    parts = words.split()
    for start in range(len(parts) if anywhere else 1):
        for n in (1, 2, 3, 4):
            name = re.sub(r"[^a-z ]", "", plain(" ".join(parts[start : start + n])))
            name = re.sub(r"^(?:hey|eh|ok|okay|dis) ", "", name).replace(" ", "")
            if difflib.SequenceMatcher(None, name, "echodive").ratio() >= 0.75:
                return " ".join(parts[start + n :]).strip(" ,.!?")
    return None


def _after(step, order):
    """The words of the sentence that come after this step."""
    last = _simple(step).split()[-1:]
    ends = [m.end() for m in re.finditer(r"\w+", order) if [_simple(m[0])] == last]
    rest = order[ends[0] :].lstrip(" .,!?;:") if ends else ""
    return rest[joined(rest) :]


class Talk:
    def __init__(self, diver, live=False, loud=False, voice=None, call=False):
        """`live`: nobody holds a key, so only clear orders count. `loud`: another app plays sound. `voice`: that of
        Echodive itself, which the microphone hears too. `call`: you talk to other people, so orders need the name."""
        self.diver, self.live, self.loud, self.voice, self.call = diver, live, loud, voice, call
        self.own = ""  # what Echodive said during this sentence
        self.given, self.before = [], []  # the steps that were given, and all of them in the reading before
        self.sure = not live  # a held key or the name: then it is not for somebody else in the room
        self.last = ""  # the words of the reading before this one
        self.mine = not (loud or call)  # see seems_yours()

    def yours(self, words):
        """Without what Echodive says itself. When you talk over it, it stops."""
        if self.voice is None:
            return words
        self.own = self.voice.recent() or self.own
        left = without(self.own, words) if self.own else words
        order = heard(after_name(left) or left)
        clear = is_stop(order) or after_name(left) is not None or bool(order) and self.diver.is_for_me(order)
        if clear and self.voice.busy:
            self.voice.stop()
        if clear or left == words or self.diver.question:
            return left
        # While it talks, the last word was cut in the middle. And "10" is how Whisper writes its "ten".
        return "" if self.voice.loud or len(left.split()) < 2 else left

    def partial(self, words, paused=False):
        """The words so far. `paused`: you said nothing since, so they may be all of them."""
        order = heard(self._for_us(words))
        if is_stop(order):
            self.diver.stop()
        elif order and not self.diver.question and self.diver.acting:
            self._follow(order)
            steady = paused or _simple(order) == self.last  # said twice the same: it will not change much
            self.last = _simple(order)
            if not self.given and (steady or len(order.split()) > 1) and not unfinished(words):
                done = paused or steady and not self.live  # with a key held it is for us, so guess a little earlier
                self.diver.ahead.do(self.last, lambda: self.diver.aim(order, steady, done))

    def ready(self, words):
        """Is it clear already what these words do? Then a shorter silence is enough to go."""
        order = heard(self._for_us(words))
        if not order or self.given or self.diver.question:
            return False
        return self.diver.sure(order) or self.diver.aimed(order)

    def _follow(self, order):
        if not self.given and self.diver.log.may_become(order):
            return  # a request that you taught is done as a whole
        steps = self.diver.cut(order, whole=False)
        before, self.before = self.before, steps
        if len(steps) < 2 or not self._is_order(order):
            return
        for n in range(len(self.given), len(steps) - 1):
            if steps[: n + 1] != before[: n + 1]:
                break  # Whisper may still change its mind, so it must say the same thing twice
            if not self.diver.sure(steps[n]) and not (self.live and n + 1 < len(before)):
                break  # while you hold Ctrl, a click would be another kind of click
            self._give([steps[n]])

    def final(self, words):
        """You stopped talking. Returns what to tell you at once, if anything."""
        if self.live and self.diver.phrases.is_quiet(heard(words)):
            return ""  # whoever holds the microphone switches it off
        order, named = heard(self._for_us(words, over=True)), self._named(words) is not None
        self.sure = self.sure or named
        if not order:
            said = heard(words) if self.call and not self.given else ""
            return NEEDS_NAME if said and self.diver.is_for_me(said) else ""
        if is_stop(order):
            self.diver.stop()
            return "Stopped."
        if question := self.diver.question:
            return self._answer(question, order, words)
        if not self._is_order(order):
            if self.loud and not named:
                return self.diver.deaf or NOT_AN_ORDER  # a video says many words that are the name of a button too
            return self._ask_the_model(self.diver.cut(order) if named else [order], named)
        if not self.live and not self.given and self.diver.todo is not None and self._is_a_note(order):
            return self.diver.tell(order)
        steps = self.diver.cut(order, whole=not self.given, think=True)
        if self.given and list(map(_simple, steps[: len(self.given)])) != list(map(_simple, self.given)):
            # The whole sentence is cut in another way. What was done stays done, so only the words after it count.
            steps = [*self.given, *self.diver.cut(_after(self.given[-1], order), whole=False, think=True)]
        if rest := [step for step in steps[len(self.given) :] if step]:
            self._give(self._judged(rest))
        return ""

    def _judged(self, rest):
        """After "open Notes" you may go on talking to somebody else. What follows an app or a site goes to a brain
        in the cloud only when it is an order too."""
        first = next((n for n, step in enumerate(rest) if not self.diver.sure(step)), len(rest))
        after = ", then ".join(rest[first:])
        judged = not self.given and not first  # as a whole, before it was cut
        if self.sure or self.diver.small or judged or not after or self.diver.is_for_me(after):
            return rest
        return [*rest[:first], *map(Perhaps, rest[first:])]

    def _ask_the_model(self, steps, named):
        """It does not sound like an order. Perhaps it is the name of a button in front of you: the model that
        does the work looks at them all, and the answer comes later, like any result."""
        if not named and (self.diver.deaf or not self.diver.listens):
            return self.diver.deaf or NOT_AN_ORDER
        perhaps = Perhaps(steps[0])
        perhaps.named = named
        rest = [step for step in steps[1:] if step]
        self.diver.add([perhaps, *(rest if named or self.diver.small else map(Perhaps, rest))], for_sure=named)
        return ""

    def _answer(self, question, order, words):
        """ "Send it", "click on it" and "oui, vas-y" all allow it. "Yes" alone may be for somebody on your
        phone, so with an open microphone it takes a little more."""
        if question.kind != "confirm":
            return self.diver.answer(order)
        if self.own and overlaps(self.own, order):
            return SAY_IT  # perhaps this was Echodive itself, and it never allows anything
        meaning = self.diver.meaning(question, order)
        if meaning == ONLY_YES and self.live and after_name(words) is None:
            return HOW_TO_ALLOW
        if meaning in (DO_IT, ONLY_YES, NO):
            question.put(meaning != NO)
            return ""
        return SAY_IT

    def _give(self, steps):
        self.diver.add(steps, bool(self.given), self.sure)
        self.given += steps

    def _is_order(self, order):
        """With a key held, everything you say is for Echodive. Without, it must sound like an order, or be about what
        was just done: "no, the other one". "Open Chrome" and "and then YouTube" are harmless, and need no model."""
        if not self.live or self.given or self.diver.sure(self.diver.phrases.leading(order)[0]):
            return True
        return self.diver.is_for_me(order) or self.diver.corrects(order)

    def _is_a_note(self, order):
        """ "No, the second one", while a step is under way, belongs to that step."""
        return not self.diver.sure(order) and not self.diver.is_for_me(order)

    def _named(self, words):
        """The words after the name. A video or somebody in a call may have been talking before it."""
        return after_name(words, anywhere=self.loud or self.call)

    def _for_us(self, words, over=False):
        """You may always say the name. Only in a call you must."""
        rest = self._named(words)
        if rest is not None:
            return rest
        return "" if self.call and not (over and is_stop(heard(words))) else words

    def seems_yours(self, words):
        """Are these your words to the Mac, and not those of a video or of a call, as far as anybody can tell? It is
        asked until it is a yes, and then the rest of the sentence is yours too."""
        order = heard(words)
        self.mine = self.mine or self._named(words) is not None
        self.mine = self.mine or not self.call and bool(order) and self.diver.is_for_me(order)
        return self.mine
