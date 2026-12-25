"""Teach by showing. You do a task once, then say in one sentence what you did.

The words you typed that also appear in your sentence become blanks:

    you did     To: Sam     Body: I am late     (click Send)
    you say     write to Sam that I am late
    it learns   write to {to} that {body}

After that, "write to Lea that the meeting moved" just works. No model is needed to learn
or to repeat a lesson, no picture of the screen is taken, and keys are never logged.
"""

import json
import re

from .gate import plain

THINK = "think"  # a step that could not be read: the brain takes over from there
_STEP = re.compile(r'(\w+) ("(?:[^"\\]|\\.)*")(?: = ("(?:[^"\\]|\\.)*"))?')


def quote(text):
    return json.dumps(text, ensure_ascii=False)


def read_step(step):
    """(verb, label, text). Text is None when the step does not say what to write."""
    m = _STEP.fullmatch(step)
    if not m:
        return None
    return m[1], json.loads(m[2]), json.loads(m[3]) if m[3] else None


def name_step(step):
    """A step in a few plain words, for showing progress."""
    if known := read_step(step):
        verb, label, _ = known
        return (label or "Click") if verb == "click" else f"Write {label}".strip()
    verb, _, rest = step.partition(" ")
    return "Think" if verb == THINK else f"{verb.capitalize()} {rest}".strip()


def _whole(text):
    return re.compile(rf"(?<!\w){re.escape(text)}(?!\w)", re.I)


class Lesson:
    def __init__(self):
        self.app, self.steps = None, []  # each step is [verb, target, text]

    def _in(self, app):
        if app != self.app:
            self.app = app
            self.steps.append(["open", app, ""])

    def click(self, app, label, field=False):
        self._in(app)
        self.steps.append(["field" if field else "click", label, ""] if label or field else [THINK, "", ""])

    def type(self, app, label, text):
        self._in(app)
        if self.steps[-1][:2] == ["field", label]:
            self.steps.pop()  # typing goes to the field by itself
        self.steps.append(["type", label, text.strip()])

    def press(self, app, keys):
        self._in(app)
        self.steps.append(["press", keys, ""])

    def unclear(self, app):
        self._in(app)
        self.steps.append([THINK, "", ""])

    @property
    def empty(self):
        return not any(verb != "open" for verb, _, _ in self.steps)

    def learn(self, sentence):
        """Returns (sentence with blanks, steps, words that are the same every time)."""
        template = re.sub(r"[{}]", "", " ".join(sentence.split())).rstrip(".!")
        blanks = {}
        written = [(label, text) for verb, label, text in self.steps if verb == "type" and len(text) > 1]
        for label, text in sorted(written, key=lambda w: -len(w[1])):
            if text.lower() in (v.lower() for v in blanks.values()):
                continue
            found = _whole(text).search(template)
            if not found or "{" in found[0]:
                continue
            base = "_".join(re.findall(r"[a-z0-9]+", plain(label))[:2]) or "text"
            name, n = base, 2
            while name in blanks:
                name, n = f"{base}_{n}", n + 1
            candidate = template[: found.start()] + "{" + name + "}" + template[found.end() :]
            if re.search(r"\w{3}", re.sub(r"\{\w+\}", "", candidate)):  # some of your own words must remain
                template, blanks[name] = candidate, text
        steps, fixed = [], []
        for verb, target, text in self.steps:
            if verb == "type":
                said = text.replace("{", "(").replace("}", ")")
                for name, value in blanks.items():
                    said = _whole(value).sub("{" + name + "}", said)
                if said and re.sub(r"\{\w+\}", "", said).strip():
                    fixed.append(text)
                steps.append(f"type {quote(target)}" + (f" = {quote(said)}" if said else ""))
            elif verb in ("click", "field"):
                steps.append(f"click {quote(target)}")
            else:
                steps.append(f"{verb} {target}".strip())
        return template, steps, fixed


def without_words(steps):
    """Keep only the blanks. Everything else will be written fresh each time."""
    out = []
    for step in steps:
        verb, label, text = read_step(step) or (None, None, None)
        only_blank = text and re.fullmatch(r"\{\w+\}", text)
        out.append(f"type {quote(label)}" if verb == "type" and text and not only_blank else step)
    return out


def match(template, goal):
    """The words for each blank when this request fits the lesson, else None."""
    pattern, names = "", []
    for part in re.split(r"(\{\w+\})", template):
        if re.fullmatch(r"\{\w+\}", part):
            name = part[1:-1]
            pattern += rf"(?P={name})" if name in names else rf"(?P<{name}>.+?)"
            names.append(name)
        else:
            pattern += r"\s+".join(re.escape(w) for w in re.split(r"\s+", part))
    m = re.fullmatch(pattern, " ".join(goal.split()).rstrip(".!"), re.I)
    return m.groupdict() if m else None


def parts(template, example):
    """Your own sentence in pieces, as [words, can this change]. For showing a lesson."""
    words = match(template, example)
    if words is None:
        return [[template, False]]
    pieces = [[words.get(p, p), i % 2 == 1] for i, p in enumerate(re.split(r"\{(\w+)\}", template))]
    return [p for p in pieces if p[0]]


def fill(steps, words):
    """The steps for this request."""
    out = []
    for step in steps:
        verb, label, text = read_step(step) or (None, None, None)
        if text:
            text = re.sub(r"\{(\w+)\}", lambda m: words.get(m[1], m[0]), text)
            step = f"{verb} {quote(label)} = {quote(text)}"
        out.append(step)
    return out
