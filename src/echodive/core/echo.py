"""While Echodive talks, the microphone hears it too. Its own words are known, so what is left is yours.

Without this you would have to wait until it is done. With it you can say "stop", or already ask for the next thing.
"""

import difflib
import re

from .gate import plain

ALIKE = 0.5  # how much alike two pieces must be: Whisper hears "blunder" for "Blender"
MUCH_ALIKE = 0.7  # the same, for a whole sentence without three right words in a row
RUN = 3  # as many of its words in a row are no coincidence


def _key(word):
    return re.sub(r"\W+", "", plain(word))


def _alike(a, b):
    return difflib.SequenceMatcher(None, "".join(a), "".join(b), autojunk=False).ratio()


def without(own, heard):
    """The words of `heard` that are not from `own`. You talk over it at most once in a sentence, so these are the
    longest piece that it did not say."""
    words = [w for w in heard.split() if _key(w)]
    said, keys = [k for w in own.split() if (k := _key(w))], [_key(w) for w in words]
    match = difflib.SequenceMatcher(None, said, keys, autojunk=False)
    blocks = [b for b in match.get_matching_blocks() if b.size]
    if not any(b.size >= RUN or b.size == len(keys) for b in blocks):
        parts = [said[n : n + len(keys)] for n in range(max(1, len(said) - len(keys) + 1))]
        same = max((_alike(part, keys) for part in parts), default=0) if len(keys) >= RUN else 0
        return "" if same > MUCH_ALIKE else heard
    yours, run = [], []
    for kind, a, b, c, d in match.get_opcodes():
        if kind in ("insert", "replace") and not (kind == "replace" and _alike(said[a:b], keys[c:d]) >= ALIKE):
            run += words[c:d]
        elif kind == "equal" and run and d - c < RUN and d < len(keys):
            run += words[c:d]  # "the", in the middle of what you say
        elif d > c:
            yours, run = max(yours, run, key=len), []
    return " ".join(max(yours, run, key=len))


def overlaps(own, heard):
    """Is any of these words one that Echodive said?"""
    said = {_key(w) for w in own.split()}
    return any(_key(w) in said for w in heard.split() if _key(w))
