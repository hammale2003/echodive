"""What Echodive can do without waiting for a model.

exactly_named  "Reply" is the whole name of one button
is_stop        "stop" must work even when it is typed or spoken
remembered     a step of an earlier dive, found again on today's screen

These only choose moves. Every one still goes through the gate.
"""

import re

from .language import AT_ONCE, Move, parse
from .lesson import read_step
from .screen import FIELDS
from .text import plain

_STOP = {"stop", "stop it", "cancel", "arrete", "arrete toi", "annule", "stoppe"}


def _words(text):
    return " ".join(re.findall(r"\w+", plain(text)))


def exactly_named(said, screen, menus=True):
    """The button or command whose whole name is what you said: "Reply", "Video call", "Enter Full Screen". Only
    when one thing has that name, so there is nothing to understand. `menus`: commands count too, and not only
    what you see."""
    said = _words(said)
    found = [e for e in screen.elements if e.role not in FIELDS] + (screen.commands if menus else [])
    names = [(e, e.label.split(" > ")[-1]) for e in found]
    same = [e for e, name in names if said in (_words(name), _words(re.sub(r"\([^)]*\)$", "", name)))]  # "Pause (k)"
    in_window = [e for e in same if e.role not in ("command", "menu")]
    same = in_window or [e for e in same if e.role == "command"]
    return same[0] if said and len(same) == 1 else None


def is_stop(text):
    return plain(text).strip(" .!,").replace("-", " ") in _STOP


def same_goal(a, b):
    return re.findall(r"\w+", plain(a)) == re.findall(r"\w+", plain(b))


def remembered(step, screen):
    """Turn a saved step into a move for this screen, or None when that is not certain.
    A type move without text means: the words still have to be found."""
    if known := read_step(step):
        verb, label, text = known
        if verb == "type":
            found = [e.id for e in screen.elements if e.role in FIELDS and e.label == label]
        elif verb == "click":
            found = [e.id for e in screen.elements if label and e.label == label]
        else:
            return None
        return Move(verb, found[0], text or "") if len(found) == 1 else None
    return parse(step) if step.partition(" ")[0] in (*AT_ONCE, "press", "scroll", "wait") else None
