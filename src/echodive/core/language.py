"""The tiny language every brain speaks: one move per line."""

import json
import re
from dataclasses import dataclass

from .screen import FIELDS

SAYS = ("ask", "done", "end", "nothing")  # words for Echodive itself: they touch nothing
EXPLAINS = "say"  # one sentence out loud, while the cursor is on what it is about
PRESSES = ("click", "double", "right")
AT_ONCE = ("open", "quit")  # an app by its name: that needs no look at the window
VERBS = {
    *PRESSES,
    *AT_ONCE,
    "drag",
    "set",
    "type",
    "replace",
    "press",
    "scroll",
    "show",
    "read",
    "wait",
    EXPLAINS,
    *SAYS,
}
QUITS = "cmd+q"
_ALIKE = {"command": "cmd", "option": "alt", "opt": "alt", "control": "ctrl", "return": "enter", "backspace": "delete",
          "esc": "escape"}  # fmt: skip
_NAMED = r"\"[^\"]*\"|“[^”]*”|\([^)]*\)"  # models like to add the name: click 12 "Reply"
_NUMBER = r"\[?(\d+)\]?"
_SPOT = r"@?\(?(\d+) ?, ?(\d+)\)?"  # a point of the picture
_QUOTE = r'"(?:[^"\\]|\\.)*"'
AMOUNT = r"[+-]?\d+(?:[.,]\d+)?%?"  # 540, 50% or +30


@dataclass
class Move:
    verb: str
    id: int | None = None
    text: str = ""
    proof: str = ""  # for done: words on the screen that show it. For a click: the name that the model gave
    spot: tuple | None = None  # a point of the picture, for what has no number
    onto: tuple | None = None  # for drag: the point where it ends
    old: str = ""  # for replace: the words that go. Empty means all of the text
    top: bool = False  # for type: before the text that is there, such as a signature
    risky: bool = False  # the model says that this sends, pays or deletes something, in whatever language
    known: bool = False  # for open: code made this address, from your words and a site that you use. No model did

    def __str__(self):
        parts = [self.verb]
        if self.spot:
            parts += ["@{},{}".format(*self.spot), *([_quoted(self.proof)] if self.proof else [])]
        elif self.id is not None:
            parts.append(str(self.id))
        if self.verb == "replace":
            return " ".join([*parts, _quoted(self.old) if self.old else "all", "with", _quoted(self.text)])
        if self.onto:
            return " ".join([*parts, "to @{},{}".format(*self.onto)])
        if self.top:
            parts.append("top")
        if self.text:
            parts.append(_quoted(self.text) if self.verb in ("type", EXPLAINS, *SAYS) else self.text)
        return " ".join(parts)


def shortcut(keys):
    """One spelling for the same keys: "shift+command+d" is "cmd+shift+d"."""
    *held, key = (_ALIKE.get(part, part) for part in keys.lower().split("+"))
    return "+".join([*sorted(held), key])


def _quoted(text):
    return json.dumps(text, ensure_ascii=False)


def _unquote(s):
    s = s.strip()
    if len(s) > 1 and s[0] == '"' and s[-1] == '"':
        try:
            return json.loads(s)
        except ValueError:
            return s[1:-1]
    return s


# "click 12 !" and "press return !". But "press !" is a key, and "Bonjour !" is a text
_RISKY = dict.fromkeys((*PRESSES, "press", "drag", "set"), r"(.*[^+\s])\s*!") | dict.fromkeys(
    ("type", "replace"), r'(.*")\s*!'
)


def parse(line):
    """Return a Move, or None when the line is not a valid move."""
    line = re.sub(r"^\s*(?:[-*>]\s+|\d+[.)]\s+)?", "", line).strip().strip("`").strip()
    line = re.sub(r"^\*\*(.+)\*\*$", r"\1", line)
    verb, _, rest = line.partition(" ")
    verb, rest = verb.lower().rstrip(".:"), rest.strip()
    if verb not in VERBS:
        return None
    risky = re.fullmatch(_RISKY.get(verb, "(?!)"), rest, re.S)
    move = _parse(verb, risky[1] if risky else rest)
    if move and risky:
        move.risky = True
    return move


def _parse(verb, rest):
    if verb == "drag":
        return _drag(rest)
    if verb in (*PRESSES, "show"):
        return _press(verb, rest)
    if verb == EXPLAINS:
        return _say(rest)
    if verb == "set":
        m = re.fullmatch(rf"{_NUMBER}(?: to)? \"?({AMOUNT})\"?", rest)
        return Move(verb, int(m[1]), m[2]) if m else None
    if verb == "replace":
        m = re.fullmatch(rf"(?:{_NUMBER}\s+)?(?:(?:all|({_QUOTE}))\s+)?(?:with|by)\s+({_QUOTE})", rest, re.S)
        return Move(verb, m[1] and int(m[1]), _unquote(m[3]), old=_unquote(m[2] or "")) if m else None
    if verb == "read":
        return Move(verb) if re.fullmatch(rf"(?:{_NUMBER})?[ .]*", rest) else None  # always the whole window
    if verb == "type":
        if re.fullmatch(_QUOTE, rest, re.S):
            return Move(verb, text=_unquote(rest))  # where the cursor is
        m = re.match(rf"{_NUMBER}[,:]?\s*(top\s+(?=\"))?(.*)$", rest, re.S)
        return Move(verb, int(m[1]), _unquote(m[3]), top=bool(m[2])) if m and m[3] else None
    if verb == "done" and (m := re.fullmatch(r'("(?:[^"\\]|\\.)*")\s+seen\s+(.+)', rest)):
        return Move(verb, text=_unquote(m[1]), proof=_unquote(m[2]))
    text = _unquote(rest)
    if verb == "nothing":  # alone. "Nothing is left to do" is talk
        return Move(verb) if not text.strip(" .!") else None
    if verb == "scroll":  # "scroll 12 down": what is under [12], for a list of its own
        m = re.fullmatch(rf"(?:{_NUMBER} )?(up|down)(?: {_NUMBER})?", text.lower())
        return Move(verb, int(m[1] or m[3]) if m[1] or m[3] else None, m[2]) if m else None
    if verb == "wait":
        try:
            return Move(verb, text=str(max(0.0, min(5.0, float(text or 1)))))
        except ValueError:
            return None
    if verb == "press":
        text = text.lower().replace(" ", "")
        if text.isdigit() or "[" in text[:-1]:  # "press 4" means an element, and that is click
            return None
    if verb == "quit" and text.isdigit():
        return None
    return Move(verb, text=text) if text or verb in ("done", "end") else None


def answer_so_far(text):
    """What a model says to you in the line that it is still writing, or an empty string."""
    m = re.match(r'end\s+("(?:[^"\\]|\\.)*)', text.rpartition("\n")[2].lstrip())
    return _unquote(m[1] + '"') if m else ""


def _press(verb, rest):
    """A number, or a point of the picture: click @412,300 "the red circle"."""
    if m := re.match(rf"{_SPOT}\s*(.*)$", rest, re.S):
        where, name = {"spot": (int(m[1]), int(m[2]))}, m[3]
    elif m := re.match(rf"{_NUMBER}\s*(.*)$", rest, re.S):
        where, name = {"id": int(m[1])}, m[2]
    else:
        return None
    name = "" if name.startswith("#") else name  # "click 12  # skip the ad"
    if name and not re.fullmatch(_NAMED, name):
        return None
    return Move(verb, **where, proof=name[1:-1])


def _say(rest):
    """say 12 "Here you pay.", say @412,300 "This is the moon." or say "It is a letter." """
    m = re.fullmatch(rf"(?:(?:{_SPOT}|{_NUMBER})[,:]?\s*(?:{_QUOTE}\s+)?)?({_QUOTE})", rest, re.S)
    if not m or not (text := _unquote(m[4]).strip()):
        return None
    return Move(EXPLAINS, m[3] and int(m[3]), text, spot=(int(m[1]), int(m[2])) if m[1] else None)


def _drag(rest):
    m = re.fullmatch(rf"(?:{_SPOT}|{_NUMBER})(?: {_NAMED})?(?: to| onto)? (?:{_SPOT}|{_NUMBER})(?: {_NAMED})?", rest)
    if not m:
        return None
    start = {"spot": (int(m[1]), int(m[2]))} if m[1] else {"id": int(m[3])}
    return Move("drag", **start, onto=(int(m[4]), int(m[5]))) if m[4] else Move("drag", **start, text=m[6])


def failed_move(line):
    """Is it a move with a mistake in it, and not only talk?"""
    first = line.strip(" `*-").partition(" ")[0].lower()
    return first in VERBS - set(SAYS) and parse(line) is None


def lines(chunks):
    """Turn streamed text into full lines at once, dropping <think> blocks."""
    buf, thinking = "", False
    for chunk in chunks:
        buf += chunk
        while True:
            if thinking:
                end = buf.find("</think>")
                if end < 0:
                    buf = buf[-8:]
                    break
                buf, thinking = buf[end + 8 :], False
            start, nl = buf.find("<think>"), buf.find("\n")
            if start >= 0 and (nl < 0 or start < nl):
                buf, thinking = buf[start + 7 :], True
                continue
            if nl < 0:
                break
            line, buf = buf[:nl], buf[nl + 1 :]
            if line.strip():
                yield line
    if buf.strip() and not thinking:
        yield buf


_WORDS = [
    'done ::= "done " string " seen " string',
    r'string ::= "\"" char+ "\""',
    r'char ::= [^"\\\n] | "\\" ["\\n]',
]
WORDS_ONLY = r"""root ::= "\"" char+ "\""
char ::= [^"\\\n] | "\\" ["\\n]
"""


def words_only(chunks):
    """The answer to "what should be written here": one quoted text."""
    line = next(lines(chunks), "").strip()
    return _unquote(line)[:2000] if line else ""


YES_OR_NO = 'root ::= "yes" | "no"\n'
KEYS = ("enter", "tab", "escape", "space", "delete", "up", "down", "left", "right", "pageup", "pagedown", "home", "end")


def grammar(screen, tried=(), reached=False, most=4):
    """A GBNF grammar for this exact screen. llama.cpp then cannot write an invalid move, press
    a button that is not on the map or was already tried here, or type into a password field."""
    if reached:
        return "root ::= done\n" + "\n".join(_WORDS) + "\n"
    sliders = [e.id for e in screen.elements if e.role == "slider" and e.limits]  # pressing one means its middle
    ids = [e.id for e in screen.elements if f"click {e.id}" not in tried and e.id not in sliders]
    fields = [e for e in screen.elements if e.role in FIELDS and not e.secure]
    writable = [e.id for e in fields if f"type {e.id}" not in tried]
    written = [e.id for e in fields if e.role == "textarea" and e.text.strip()]
    if len(writable) > 1:  # typing goes to its field by itself, so tab would only waste a move
        tried = {*tried, "press tab"}
    moves = ["press", "scroll", *AT_ONCE, "wait", "ask", "done"]
    rules = [
        r'press ::= "press " (named | (mod "+")+ (named | [a-z0-9,./=\[\]-]))',
        'mod ::= "cmd" | "shift" | "ctrl" | "alt"',
        "named ::= " + " | ".join(f'"{key}"' for key in KEYS if f"press {key}" not in tried),
        'scroll ::= "scroll " ("up" | "down")',
        *(rf'{verb} ::= "{verb} " [^"\n]+' for verb in AT_ONCE),
        'wait ::= "wait " [1-5]',
        'ask ::= "ask " string',
        *_WORDS,
    ]
    tails = {"set": ' " " [+-]? [0-9]+ ("." [0-9]+)?', "replace": ' " " string " with " string', "type": ' " " string'}
    for verb, allowed in (("set", sliders), ("replace", written), ("type", writable), ("click", ids)):
        tail = tails.get(verb, "")
        if allowed:
            moves.insert(0, verb)
            options = " | ".join(f'"{i}"' for i in allowed)
            rules.append(f'{verb} ::= "{verb} " ({options}){tail}')
    more = ' ("\\n" move)?' * (most - 1)
    head = [f'root ::= move{more} "\\n"?', "move ::= " + " | ".join(moves)]
    return "\n".join(head + rules) + "\n"
