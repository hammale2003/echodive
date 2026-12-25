"""The words that Echodive knows without a model. They stand in phrases.toml, and none of them stands in the code."""

import re
import tomllib
from importlib.resources import files

from .text import plain

BOOK = tomllib.loads((files("echodive") / "phrases.toml").read_text(encoding="utf-8"))
WORDS = BOOK["words"]


def flat(text):
    """Lower case, without accents, hyphens and apostrophes, and as long as before: a place in one is the same place
    in the other."""
    return "".join(" " if c in "'’-" else (plain(c) or " ")[0] for c in text)


def one_of(words):
    """A pattern for flat text: any of these words, the longest first."""
    return "(?:" + "|".join(re.escape(flat(w)) for w in sorted(words, key=len, reverse=True)) + ")"


def simple(text):
    """Only the words of it."""
    return " ".join(re.findall(r"\w+", plain(text)))
