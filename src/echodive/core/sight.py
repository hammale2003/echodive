"""What the window looks like, for what has no name.

macOS names nearly everything that can be pressed, and the model on this Mac works with those names (see choose.py).
A photo, a symbol, a game or a drawing may have none. Then a model that looks at pictures gets the picture of the
window (see mac/eyes.py) and a few small questions: is there something to click on for these words, where is it, and
what do you want to know? It runs on this Mac too, so the picture stays here.
"""

import re
import time

from ..brains.base import NoRoom
from . import prompts
from .picture import a_dot

GRID = 1000  # such a model counts the places in a picture from 0 to 1000 in both directions, whatever its size
THERE = 0.5  # how likely a yes has to be
CLOSE = 30  # how far from the middle of the dot a model may point, of those 1000
A_WHILE = 60  # seconds before it is asked again, when too little memory was free for it
_YES_OR_NO = 'root ::= "yes" | "no"'
_NUMBER = "[0-9] [0-9]? [0-9]? [0-9]?"
_POINT = f'root ::= "{{\\"label\\": \\"" [^"\\n]{{2,40}} "\\", \\"point_2d\\": [" n ", " n "]"\nn ::= {_NUMBER}'


class Sight:
    """`brain` is the model that listens. It knows whether it can look at pictures itself, or who can."""

    def __init__(self, brain):
        self.brain, self.points = brain, None
        self.has_eyes, self.back = hasattr(brain, "eyes"), 0.0

    @property
    def sees(self):
        return self.has_eyes and not self.no_room

    @property
    def no_room(self):
        """There is a model that looks at pictures, and a moment ago too little memory was free for it."""
        return time.monotonic() < self.back

    def read(self, picture):
        """Look at it before you ask something, so that only your words are left."""
        self.can_point()
        self._ask(picture, "", most=0)

    def find(self, said, picture):
        """(what it is, where it is in the picture) for the one thing that these words mean, or None when it is not
        there."""
        if not self.can_point() or self._yes(picture, prompts.is_it_there(said)) < THERE:
            return None
        name, spot = self._point(said, picture)
        return (name, picture.at(*spot, GRID)) if spot else None

    def tell(self, said, picture, language=""):
        """The answer to a question about what the picture shows, or an empty string."""
        answer = self._ask(picture, prompts.what_does_it_show(said, language), most=120).text.strip()
        return "" if answer.lower().strip(" .") == prompts.NOTHING else answer

    def _point(self, said, picture):
        answer = self._ask(picture, prompts.where_is_it(said), _POINT, most=60).text
        m = re.search(r'"label": "(.*)", "point_2d": \[(\d+), (\d+)\]', answer)
        if not m:
            return "", None
        name = m[1].strip()
        return ("" if name == prompts.ITS_NAME else name) or said, (int(m[2]), int(m[3]))

    def can_point(self):
        """Not every model that looks at pictures can say where something is, and some count in another way. So it is
        shown a red dot first. One that does not find it only answers questions."""
        if self.points is None:
            dot, (x, y) = a_dot()
            spot = self._point("click on the red dot", dot)[1]
            self.points = spot is not None and max(abs(spot[0] - x), abs(spot[1] - y)) <= CLOSE
        return self.points

    def _yes(self, picture, question):
        """How likely a yes is. It counts "Yes" as well, which it may not write here."""
        answer = self._ask(picture, question, _YES_OR_NO, chances=6, most=1)
        said = [(word.strip().lower(), chance) for word, chance in answer.words[0][1].items()] if answer.words else []
        yes, no = (sum(chance for word, chance in said if word == w) for w in ("yes", "no"))
        return yes / (yes + no) if yes + no else float(answer.text == "yes")

    def _ask(self, picture, question, grammar="", chances=0, most=160):
        eyes = None
        try:
            eyes = self.brain.eyes()
            return eyes.ask(prompts.about_picture(picture.url, question), grammar, None, chances, most)
        except NoRoom:
            self.back = time.monotonic() + A_WHILE
            raise
        except Exception:
            self.has_eyes = eyes is not None  # when there is none on this Mac, it is not looked for again and again
            raise
