"""What did you mean? A model on this Mac says it, not a list of words.

Small questions, most of them answered in about 0.05 to 0.15 seconds. Some are asked of the local model even when a
brain in the cloud does the work, so what is said around the Mac stays on the Mac: is it an order, what does your
answer mean, which steps does it have. The others are for when the local model does the work itself: "go to minute
nine", "make it Tuesday", "write to Ann that I am late" and "what time does it start?" are no buttons.
"""

import json
import re

from . import prompts, tricks
from .gate import plain
from .language import lines, parse
from .layout import LETTERS, short
from .screen import Element
from .words import clock, counts_seconds, number, same_words

DO_IT, ONLY_YES, NO, OTHER = "do it", "only yes", "no", "other"  # "yes" is enough: it only asks what matters
WEAK_YES = 0.2
_MEANINGS = 'root ::= "do it" | "only yes" | "no" | "other"'
_WANTS = 'root ::= "do" | "tell" | "explain"'
_MORE = r' ("\n" line){2,4}'
_LINE = r"""line ::= "say " number " \"" [^"\\\n]+ "\""
"""
_FORM = r"""root ::= "FROM: " t "ADDRESS: " t "TO: " to "WANTS: " t "WHY: " t "TRICK: " ("yes" | "no")
to ::= ("the owner" | "everybody" | "nobody") "\n"
t ::= [^\n]{1,90} "\n"
"""
_YES_OR_NO = 'root ::= "yes" | "no"'
_AMOUNT = '[+-]? [0-9]+ ("." [0-9]+)? "%"?'
_TIME = '[+-]? [0-9]+ ":" [0-5][0-9] (":" [0-5][0-9])? | [0-9]+ "%"'
SLIDERS = 8  # more than that is the panel of a photo or a sound program
LONG_TEXT = 3000  # characters that a small model can write again in a few seconds
MOST_ALIKE = 10  # letters. A message that begins with as many letters of the order is the order itself
MOST_TO_READ, ONE_ANSWER = 7000, 160  # characters of a window, and tokens of what it tells you about it
MOST_THINGS, OF_ONE = 160, 300  # of a window that it explains, and characters of each of them
MOST_WORDS = 60  # in one request. A longer one is a letter that you dictate, and that is one thing to do
APP, FIND, DO = "APP", "FIND", "DO"
_ONE_LETTER = r"[\u3040-\u30ff\u3400-\u9fff]"  # Chinese and Japanese are written without spaces


class Meaning:
    def __init__(self, brain):
        self.brain, self.names = brain, None

    def _ask(self, system, prompt, slot, grammar="", chances=0, most=160):
        return self.brain.ask(prompts.turns(system, [], prompt), grammar, slot, chances, most)

    def learn(self):
        """Read the rules ahead of time, so that only your words are left."""
        self._ask(prompts.FOR_THE_MAC, "", prompts.AT_ORDER, most=0)
        self._ask(prompts.AFTER, "", prompts.AT_AFTER, most=0)
        self.brain.ask(prompts.turns(prompts.PRESS, prompts.PRESS_LIKE, ""), "", prompts.AT_PRESS, most=0)

    def learn_names(self, names):
        """The same for the apps and sites that you may name."""
        if names != self.names:
            self.names = names
            self.brain.ask(self._about_plan("", ""), "", prompts.AT_PLAN, most=0)

    def _about_plan(self, front, said):
        rules = prompts.PLAN + ", ".join(self.names or [])
        return prompts.turns(rules, prompts.PLAN_LIKE, prompts.about_plan(front, said))

    def learn_to_change(self):
        """The same for the questions that only the local model gets that does the work."""
        self._ask(prompts.TELL, "", prompts.AT_TELL, most=0)
        self._ask(prompts.LATER, "", prompts.AT_LATER, most=0)
        self.brain.ask(prompts.turns(prompts.READ, prompts.READ_LIKE, ""), "", prompts.AT_READ, most=0)
        self.brain.ask(prompts.turns(prompts.SOUGHT, prompts.SOUGHT_LIKE, ""), "", prompts.AT_SOUGHT, most=0)
        self.brain.ask(prompts.turns(prompts.SLIDERS, prompts.SLIDERS_LIKE, ""), "", prompts.AT_SLIDERS, most=0)
        self.brain.ask(prompts.turns(prompts.TEXT, prompts.TEXT_LIKE, ""), "", prompts.AT_TEXT, most=0)
        self.brain.ask(prompts.turns(prompts.FILL, prompts.FILL_LIKE, ""), "", prompts.AT_FILL, most=0)
        self.brain.ask(prompts.turns(prompts.WHOM, prompts.WHOM_LIKE, ""), "", prompts.AT_WHOM, most=0)
        self._ask(prompts.SENDS, "", prompts.AT_SENDS, most=0)
        self._ask(prompts.SEARCHES, "", prompts.AT_SEARCHES, most=0)
        self.brain.ask(prompts.turns(prompts.DOES, prompts.DOES_LIKE, ""), "", prompts.AT_DOES, most=0)

    def slider(self, said, sliders):
        """(which slider, its new value) for "go to minute nine" or "a little louder", or None."""
        few, lines, shapes = dict(zip(LETTERS, sliders[:SLIDERS], strict=False)), [], ['"NO"']
        for letter, e in few.items():
            now, (low, high) = float(e.value or 0), e.limits
            time = counts_seconds(now, e.limits, e.told)  # a small model does not have to count in seconds then
            place = f"{clock(now)} of {clock(high)}" if time else f"{number(now)} from {number(low)} to {number(high)}"
            lines.append(f"{letter}: slider {e.name}, {place}" + (f" ({e.told})" if e.told and not time else ""))
            shapes.append(f'"{letter} " ({_TIME if time else _AMOUNT})')
        question = prompts.turns(prompts.SLIDERS, prompts.SLIDERS_LIKE, prompts.about_sliders(lines, said))
        shape = f"root ::= {' | '.join(shapes)}\n"
        letter, _, amount = self.brain.ask(question, shape, prompts.AT_SLIDERS, most=14).text.partition(" ")
        return (few[letter], amount) if amount and letter in few else None

    def text(self, said, name, text="", language=""):
        """What the text becomes with your words: a new one, or the one that is there with what you asked changed in
        it. An empty string when your words are not about it. `language`: the one that you speak, "French", because a
        small model writes in French to somebody with a French name."""
        question = prompts.turns(prompts.TEXT, prompts.TEXT_LIKE, prompts.about_text(name, text, said, language))
        new = self.brain.ask(question, "", prompts.AT_TEXT, most=len(text) // 2 + 200).text
        if not text and plain(new).startswith(plain(said)[:MOST_ALIKE]) and self.meant_for(said):
            # "Dis à Paul que le train est là" is no message for Paul. It must begin in another way.
            other = f"root ::= [^{said[0].lower()}{said[0].upper()} \\t\\r\\n] [^\\x00]*\n"
            new = self.brain.ask(question, other, prompts.AT_TEXT, most=200).text
        new = _as_you_said(new, said)
        new = re.sub(r"\s*\[[^\]\n]*\]\s*$", "", new).strip()  # "[Your name]"
        new = new if text else "\n".join(line.rstrip() for line in new.split("\n"))
        return "" if new.strip(" .") == "NO" or same_words(new, text) else new

    def written(self, said, fields):
        """([(field, its new text)], what to do then) for "write to Ann that I will be late, and send it". The fields
        come with what is in them now. A text of more lines gets None: text() writes it. Empty when your words ask for
        something else."""
        few = dict(zip(LETTERS, sorted(fields, key=lambda f: f[0].role != "textarea"), strict=False))
        lines, shapes = [], []
        for letter, (e, now) in few.items():
            text = e.role == "textarea"
            there = f"now: {now[:LONG_TEXT]}".replace("\n", "\\n") if now else "empty"
            lines.append(f"{letter}: {'text' if text else 'line'} {e.name}, {there}")
            shapes.append(f'"{letter} changes"' if text else f'"{letter} " words')
        shape = (
            f'root ::= "NO" | line ("\\n" line)* ("\\n> " words)?\nline ::= {" | ".join(shapes)}\n'
            "words ::= [^ .\\t\\r\\n] [^\\r\\n]*\n"
        )
        question = prompts.turns(prompts.FILL, prompts.FILL_LIKE, prompts.about_fields(lines, said))
        found, then = {}, ""
        for line in self.brain.ask(question, shape, prompts.AT_FILL, most=500).text.splitlines():
            letter, _, text = line.partition(" ")
            if letter == ">" and said.lower().rfind(text.strip().lower()) > 0:  # in your own words, after the others
                then = text.strip()
            if letter in few and few[letter][0].id not in found:
                e, now = few[letter]
                if plain(text).strip(" .") in ("", "empty"):  # what stands there now, once more
                    continue
                if e.role == "textarea":
                    found[e.id] = None
                elif _is_known(said, text, e, [e for e, _ in fields]) and not same_words(text, now):
                    found[e.id] = " ".join(text.split())
        return [(e, found[e.id]) for e, _ in fields if e.id in found], then

    def answer(self, question, said):
        """What your words mean for the question on the screen."""
        meaning = self._ask(prompts.MEANS, prompts.means(question, _sentence(said)), prompts.AT_ANSWER, _MEANINGS).text
        return {DO_IT: DO_IT, ONLY_YES: DO_IT, NO: NO}.get(meaning, OTHER)

    def is_order(self, said):
        """For the Mac, or for somebody in the room? A weak yes is enough: people really talking get none."""
        return self._yes(prompts.FOR_THE_MAC, prompts.heard_so(_sentence(said)), prompts.AT_ORDER) > WEAK_YES

    def corrects(self, said, done):
        """ "Not that one", "a bit more" and "to Karim, not to Sara" are orders only just after something was `done`."""
        return self._yes(prompts.AFTER, prompts.heard_so(_sentence(said), done), prompts.AT_AFTER) > 0.5

    def comes_later(self, said):
        """May the button for this come by itself, such as the one that skips an advert?"""
        return self._yes(prompts.LATER, prompts.said_so(_sentence(said)), prompts.AT_LATER) > 0.5

    def quits(self, said):
        """An app is named. Has all of it to end? Not for "close the chat in WhatsApp"."""
        return self._yes(prompts.QUITS, prompts.said_so(_sentence(said)), None) > 0.5

    def asks(self, said):
        """Do you want to hear something, or to have it done?"""
        return self._yes(prompts.TELL, prompts.said_so(_sentence(said)), prompts.AT_TELL) > 0.5

    def read(self, said, screen):
        """The answer to your question, from the text of this window. An empty string when it is not there."""
        question = prompts.they_ask(said, screen.app, screen.title, screen.read(MOST_TO_READ))
        turns = prompts.turns(prompts.READ, prompts.READ_LIKE, question)
        answer = self.brain.ask(turns, "", prompts.AT_READ, most=ONE_ANSWER).text.strip()
        return "" if answer.lower().strip(" .") == prompts.NOTHING else answer

    def wonders(self, said):
        """Do you want to understand something, or to learn how it is done?"""
        about = prompts.said_so(_sentence(said))
        return self._ask(prompts.WANTS, about, prompts.AT_KINDS, _WANTS, most=3).text == prompts.EXPLAIN

    def explain(self, said, screen, mouse=None, marked="", language=""):
        """(thing, sentence about it), one after the other. `mouse`: its point, and `marked`: your words, because that
        is what you mean by "this"."""
        whole = self._yes(prompts.WHOLE, prompts.said_so(_sentence(said)), prompts.AT_READ) > 0.5
        things, place = screen.things(MOST_THINGS), None
        if not whole and (on := Element(0, "marked", marked) if marked else screen.thing_at(mouse)):
            same = [n for n, e in enumerate(things, 1) if (e.role, e.label, e.rect) == (on.role, on.label, on.rect)]
            things += [] if same else [on]
            place = same[0] if same else len(things)
        shown = [(e.role, short(e.label, OF_ONE), "" if e.secure else short(e.text or e.value, OF_ONE)) for e in things]
        question = prompts.they_wonder(said, screen.app, screen.title, shown, whole, place, language)
        numbers = " | ".join(f'"{n}"' for n in range(1, len(things) + 1))
        shape = f"root ::= line{_MORE if whole else ''}\nnumber ::= {numbers}\n{_LINE}"
        like = prompts.turns("", prompts.TEACH_LIKE, "")[1:-1]
        for line in lines(self.brain.think(prompts.TEACH, question, shape, like=like)):
            if (move := parse(line)) and move.id and move.id <= len(things):
                yield things[move.id - 1], move.text

    def trick(self, window, go_on=lambda: True):
        """Notes about somebody in this window who tries to trick you, or an empty string. Such a warning must be right,
        so the model has to say it twice, and the second time it writes down first who wants what. None: something more
        important came in between."""
        if self.brain.ask(tricks.first_question(window), _YES_OR_NO, None, most=2).text != "yes":
            return ""
        if not go_on():
            return None
        notes = self.brain.ask(tricks.second_question(window), _FORM, None, most=160).text
        return notes if notes.endswith("TRICK: yes") and "\nTO: nobody" not in notes else ""

    def warning(self, notes, language=""):
        """What a friend would tell you then."""
        return self.brain.ask(tricks.third_question(notes, language), "", None, most=120).text.strip()

    def _yes(self, rules, about, slot):
        """How likely a yes is."""
        answer = self._ask(rules, about, slot, _YES_OR_NO, chances=6, most=1)
        return answer.words[0][1].get("yes", 0) if answer.words else float(answer.text == "yes")

    def plan(self, said, names, front):
        """What you want, in order: [(APP, "Notes"), (DO, "a new note")]. The words are always your own, because the
        model can answer nothing else, in any language. `front`: what is on the screen, in a few words."""
        spots, words = _words_of(said)
        if not spots or len(spots) > MOST_WORDS:
            return [(DO, said)]
        self.learn_names(names)
        question, shape = self._about_plan(front, said), _plan_shape(names, words)
        answer = self.brain.ask(question, shape, prompts.AT_PLAN, most=400).text
        found = []
        for kind, _, rest in (line.partition(" ") for line in answer.splitlines()):
            if kind == APP:
                found.append((APP, rest))
            elif rest and (at := _place(rest.split(" "), words)) is not None:
                a, b = spots[at][0], spots[at + len(rest.split(" ")) - 1][1]
                found.append((kind, said[a:b].strip(_AROUND if kind == FIND else " .,;:")))
        whole = len(found) == 1 and found[0][0] == DO  # it left out a word or two, such as "please"
        return found if found and not whole else [(DO, said)]

    def sought(self, said, front):
        """What to type in the search field to find what you name: "cats" for "play the first video about cats". Empty
        when you name nothing that can be looked for. `front`: the app or site in front."""
        question = prompts.turns(prompts.SOUGHT, prompts.SOUGHT_LIKE, prompts.about_sought(front, said))
        return self._some_words(said, question, prompts.AT_SOUGHT)

    def meant_for(self, said):
        """ "Karim" for "tell Karim that I am late". Empty when you do not say it."""
        question = prompts.turns(prompts.WHOM, prompts.WHOM_LIKE, prompts.they_say(said))
        return self._some_words(said, question, prompts.AT_WHOM)

    def sends(self, said):
        """Does what you want written also have to go out at once?"""
        return self._yes(prompts.SENDS, prompts.said_so(_sentence(said)), prompts.AT_SENDS) > 0.5

    def searches(self, said):
        """ "Search for grey shoes", and not "the grey shoes", which may be in front of you."""
        return self._yes(prompts.SEARCHES, prompts.said_so(_sentence(said)), prompts.AT_SEARCHES) > 0.5

    def cannot_be_undone(self, said, thing):
        """May a click on this `thing` send, publish, buy or delete something? For what has no name of its own, or one
        that does not tell."""
        question = prompts.turns(prompts.DOES, prompts.DOES_LIKE, prompts.about_click(said, thing))
        does = self._one_of((*prompts.CLICKS, *prompts.CANNOT_BE_UNDONE), question, prompts.AT_DOES)
        return does not in prompts.CLICKS  # an answer that is not clear may be anything

    def does(self, name):
        """What a button with this name does at once, in whatever language: one of prompts.PRESSES."""
        question = prompts.turns(prompts.PRESS, prompts.PRESS_LIKE, prompts.button(name))
        return self._one_of(prompts.PRESSES, question, prompts.AT_PRESS)

    def _one_of(self, words, question, slot):
        shape = "root ::= " + " | ".join(f'"{word}"' for word in words)
        return re.match(r"\w*", self.brain.ask(question, shape, slot, most=6).text.lower())[0]

    def _some_words(self, said, question, slot):
        """An answer in your own words, or an empty string."""
        spots, words = _words_of(said)
        if not spots or len(spots) > MOST_WORDS:
            return ""
        some, runs = _some_of(words)
        shape = f'root ::= "{prompts.NOTHING}" | {some}\n' + "\n".join(runs) + "\n"
        answer = self.brain.ask(question, shape, slot, most=60).text.strip()
        at = None if answer == prompts.NOTHING else _place(answer.split(" "), words)
        if at is None:
            return ""
        return said[spots[at][0] : spots[at + len(answer.split(" ")) - 1][1]].strip(_AROUND)


_AROUND = " ,;:.!?…"


def _words_of(said):
    """Where each word stands, and the words without the marks around them."""
    spots = [m.span() for m in re.finditer(rf"{_ONE_LETTER}|(?:(?!{_ONE_LETTER})\S)+", said)]
    spots = [(a, b) for a, b in spots if re.search(r"\w", said[a:b])]
    return spots, [said[a:b].strip(_AROUND) for a, b in spots]


def _some_of(words):
    """The rules for an answer that can only be some of these words, one after the other."""
    said, runs = [json.dumps(w, ensure_ascii=False) for w in words], []
    for n, word in enumerate(said):
        runs.append(f"f{n} ::= {word}" + (f' (" " f{n + 1})?' if n + 1 < len(said) else ""))
    return " | ".join(f"f{n}" for n in range(len(said))), runs


def _plan_shape(names, words):
    """Only an answer that exists can be given: a name from the list, or the words of the speaker in their order. A
    small model translates them otherwise, or adds some."""
    said, count = [json.dumps(w, ensure_ascii=False) for w in words], len(words)
    some, runs = _some_of(words)
    lines = [
        'root ::= "DO" | l0',
        "name ::= " + " | ".join(json.dumps(n, ensure_ascii=False) for n in names),
        "find ::= " + some,
        *runs,
    ]
    for n, word in enumerate(said):
        more = n + 1 < count
        rest = " | ".join(f"c{k}" for k in range(n, count))
        lines.append(f"c{n} ::= {word}" + (f' (" " c{n + 1} | "\\n" l{n + 1})?' if more else ""))
        lines.append(f'l{n} ::= "APP " name ("\\n" l{n})? | "FIND " find ("\\n" l{n})? | "DO " ({rest})')
    return "\n".join(lines) + "\n"


def _place(part, words):
    """Where these words stand in the sentence."""
    size = len(part)
    return next((n for n in range(len(words) - size + 1) if words[n : n + size] == part), None)


def before(said, then):
    """ "Write to Ann that I am late" of "Write to Ann that I am late, and send it"."""
    at = said.lower().rfind(then.lower()) if then else -1
    return said[:at].rstrip(" ,.;") if at > 0 else said


def _as_you_said(text, said):
    """You said "j'arrive", and a small model writes "Je arrive"."""
    for a, b in re.findall(r"(\w+)['’](\w+)", said):
        text = re.sub(rf"\b({a})\w* ({b})\b", r"\1'\2", text, flags=re.IGNORECASE)
    return text


def _is_known(said, text, line, fields):
    """A small model likes to fill every line of a form. What it writes in one has to come from you, and only the line
    above a letter, its title, may be in other words. "him" is nobody that a letter can be sent to."""
    yours, words = set(re.findall(r"\w+", plain(said))), re.findall(r"\w+", plain(text))
    if not words or any(w not in yours for w in words if re.search(r"\d", w) or "@" in text):
        return False
    texts = [n for n, e in enumerate(fields) if e.role == "textarea"]
    if any(fields[n - 1] is line for n in texts if n):
        return True
    nobody = texts and text == text.lower() and not re.search(r"[\d@]", text)
    return not nobody and sum(w in yours for w in words) * 2 > len(words)


def _sentence(said):
    """With its full stop. A small model reads "Cancel." better than "Cancel"."""
    return said if said.endswith((".", "!", "?")) else said + "."
