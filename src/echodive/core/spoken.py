"""From a transcript to words that Echodive can follow. Plain code, no model.

heard       drops noise, "euh" and "could you please"
yes_or_no   an answer to "Send it?", said out loud
unfinished  "open Chrome and" goes on
closest     "note" or "Calendrier" is an app on this Mac, whatever its exact name
"""

import difflib
import re

from .book import BOOK, WORDS, flat, one_of, simple
from .text import plain

_NOISE = {simple(words) for words in WORDS["noise"]}
_TAGS = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|[♪♫]+")
_HESITATION = re.compile(r"\b(?:e+u+h+|h+e+u+|h+u+m+|u+h+|u+m+|h+m+)\b[ ,.…]*", re.I)
_POLITE = re.compile(rf"(?:(?:hey|he|ok|okay) \w+(?=,)|{one_of(WORDS['polite'])}\b)[ ,.!]*")  # "Hey Echidai, …"
_POLITE_END = re.compile(rf"(?:[ ,]*\b{one_of(WORDS['please'])}|[,.;!] *{one_of(WORDS['thanks'])})[ .!?]*$")
_BETWEEN = re.compile(rf" *{one_of(WORDS['between'])}(?!\w)[ ,]*")
_AT = re.compile(
    r"\b([\w.-]+)[, ]+(?:at|arobase|arrobase|@)[, ]+((?:[\w-]+(?:\.|[, ]+(?:dot|point) +))+[a-z]{2,6})\b", re.I
)
_SMALL = re.compile(r"^(?:{0} +)+|(?: +{0})+$".format(one_of(WORDS["small"])))
_KIND = [re.compile(way.format(one_of(WORDS["kinds"]))) for way in (r"^{0} +", r" +{0}$")]
_NAMES = {simple(said): simple(name) for said, name in BOOK["names"].items()}
_UNFINISHED = {word for words in WORDS["unfinished"] for word in simple(words).split()}
_ORDERS = {simple(word) for word in WORDS["orders"]}

# These answer a question about something that cannot be undone, so nobody can add to them.
_YES = {"yes", "yeah", "yep", "ok", "okay", "do it", "go", "go ahead", "send it", "confirm", "sure",
        "oui", "ouais", "vas y", "d accord", "fais le", "envoie", "envoie le", "confirme", "c est bon"}  # fmt: skip
_NO = {"no", "nope", "don t", "do not", "don t do it", "don t send it", "non", "non merci", "surtout pas",
       "ne le fais pas", "n envoie pas", "pas maintenant", "not now"}  # fmt: skip


def heard(text):
    """What was really asked, or an empty string when it was only noise."""
    text = " ".join(_TAGS.sub(" ", text or "").split())
    if not simple(text) or simple(text) in _NOISE:
        return ""
    text = _HESITATION.sub("", text).strip(" ,")
    text = _AT.sub(lambda m: m[1] + "@" + re.sub(r"[, ]+(?:dot|point) +", ".", m[2]), text)
    return without_politeness(text)


def without_politeness(text):
    """ "Can you open Notes please?" is "open Notes"."""
    while (m := _POLITE.match(flat(text))) and text[m.end() :].strip(" ,.!"):
        text = text[m.end() :]
    end = _POLITE_END.search(flat(text))
    return (text[: end.start()] if end and simple(text[: end.start()]) else text).strip()


def yes_or_no(text):
    """True, False, or None when it is neither."""
    said = simple(heard(text) or text)
    if said in _YES or said.split(" ")[0] in ("yes", "oui") and len(said.split()) < 4:
        return True
    return False if said in _NO or said.split(" ")[0] in ("no", "non") else None


def unfinished(words):
    """Does the sentence stop in the middle? "Open Chrome and", "write", "search for"."""
    said = simple(words).split()
    return bool(said) and (said[-1] in _UNFINISHED or words.rstrip().endswith(("...", "…", ",")))


def joined(words):
    """Where the words after "and then" start, or 0 when they start with nothing like it."""
    m = _BETWEEN.match(flat(words))
    return m.end() if m else 0


def like_an_order(said):
    """Only for a Mac without a model that can tell: does it start as orders usually do?"""
    return (simple(said[joined(said) :]).split() or [""])[0] in _ORDERS


def bare(name):
    """ "The Mail app" is "mail"."""
    name = " ".join(flat(name).split()).strip(" .!?")
    return _SMALL.sub("", name) or name


def bare_kinds(name):
    """The same for something in a window: "the New Note button" is "new note"."""
    return {kind.sub("", bare(name)) for kind in _KIND}


def closest(name, names, exact=False):
    """The one of these names that is meant, or None. Speech gives "note" for Notes and "teams" for Microsoft
    Teams."""
    said = plain(name).strip(" .!?")
    asked, known = bare(said), {plain(n): n for n in names}
    wanted = _NAMES.get(asked, asked)
    if not wanted:
        return None
    joined = {re.sub(r"[ '’-]", "", k): n for k, n in known.items()}
    for same in (wanted, said, asked):  # all of them, for "Whats App", and for "the settings" on a PC
        if found := known.get(same) or joined.get(re.sub(r"[ '’-]", "", same)):
            return found
    if exact:
        return None
    alike = [k for k in difflib.get_close_matches(wanted, known, 1, 0.8) if k[0] == wanted[0]]
    if alike:
        return known[alike[0]]
    inside = [k for k in known if set(wanted.split()) <= set(k.split())]
    if len(inside) > 1:
        inside = [k for k in inside if k.endswith(" " + wanted)]
    return known[inside[0]] if len(inside) == 1 else None
