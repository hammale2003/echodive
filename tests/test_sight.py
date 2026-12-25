"""A big model that looks at the window: a place without a number, a slider, a text that is corrected, a long page."""

import pytest

from echodive.brains import BrainError
from echodive.core.gate import MOST_TEXT
from echodive.core.picture import Picture
from echodive.core.screen import Element, Screen
from echodive.sim import PretendMac, ScriptedBrain

MAIL = "Hello Karim,\n\nCan we meet on Monday?\n\nSara"


class Board(PretendMac):
    """A drawing with a red circle, a letter, and a slider. macOS only knows the last two by name."""

    app, body, volume, circle, found = "Board", MAIL, "20", "drawn", ""

    def __init__(self, yes=True):
        super().__init__(yes)
        self.app, self.body, self.pictures = "Board", MAIL, 0

    def look(self):
        letter = Element(1, "textarea", "Letter", self.body[:80], rect=(0, 300, 200, 100), text=self.body)
        letter.cursor = True
        sound = Element(2, "slider", "Volume", self.volume, rect=(0, 420, 200, 10), limits=(0, 100))
        screen = Screen("Board", 1, "Plan", [letter, sound, Element(3, "button", "Undo", rect=(300, 0, 40, 20))])
        screen.texts, screen.bounds = [f"circle {self.circle}"], (0, 0, 400, 500)
        return screen

    def picture(self, screen):
        self.pictures += 1
        return Picture(b"jpeg", (800, 1000), (0, 0, 400, 500))  # twice as fine as the screen counts

    def what_is_at(self, screen, at, called=""):
        self.did.append(("look at", at, called))
        mine = next((e for e in screen.elements if inside(at, e.rect)), None)
        return mine or Element(0, "place", called, rect=(*at, 8, 8), also=self.found)

    def click(self, screen, el, how="click"):
        super().click(screen, el, how)
        if el.role == "place":
            self.circle = "pressed"

    def type(self, screen, el, text, top=False):
        self.body += text

    def set(self, screen, el, to):
        self.volume = to
        return super().set(screen, el, to)

    def drag(self, screen, el, onto):
        super().drag(screen, el, onto)
        self.circle = "moved"

    def read(self, screen):
        return "All of the page, also what is scrolled away."


def inside(at, box):
    return box[0] <= at[0] < box[0] + box[2] and box[1] <= at[1] < box[1] + box[3]


class Seeing(ScriptedBrain):
    sees, grid = True, 0

    def think(self, system, prompt, grammar="", picture=None):
        self.pictures = [*getattr(self, "pictures", []), picture]
        yield from super().think(system, prompt, grammar)


@pytest.fixture
def board(diver):
    def make(*turns, brain=Seeing, yes=True, **more):
        d = diver(brain([[turn] for turn in turns]), Board(yes), **more)
        d.told = []
        d.on_answer = lambda text, whole: d.told.append((text, whole))
        return d

    return make


def test_it_presses_what_it_sees_and_what_macos_cannot_name(board):
    d = board('click @200,100 "the red circle"\nend')
    assert d.dive("press the red circle") == "Done: the red circle"
    assert d.hands.did == [("look at", (100, 50), "the red circle"), ("click", "the red circle")]
    assert d.brain.pictures[0].data == b"jpeg" and "@200,700" in d.brain.prompts[0]  # the middle of the letter
    assert d.hands.pointed == [] or "the red circle" in d.hands.pointed


def test_a_place_on_a_button_is_that_button(board):
    d = board("click @640,20\nend", "end")
    d.dive("take it back")
    assert d.hands.did[-1] == ("click", "Undo")


def test_what_stands_at_a_place_can_make_it_ask(board):
    d = board('click @200,100 "the red circle"\nend', yes=False)
    d.hands.found = "Pay 20 euros"
    assert "you said no" in d.dive("press the red circle")
    assert "Pay 20 euros" in d.hands.asked[0] and ("click", "the red circle") not in d.hands.did


def test_a_place_outside_of_the_picture_is_told_to_the_model(board):
    d = board("click @2000,100\nend", "click 3\nend", "end")
    d.dive("take it back")
    assert "is not in the picture" in d.brain.prompts[1] and d.hands.did == [("click", "Undo")]


def test_something_is_dragged_to_a_place(board):
    d = board('drag @200,100 "the red circle" to @400,200\nend')
    d.dive("move the red circle to the right")
    assert ("look at", (200, 100), "") in d.hands.did and d.hands.circle == "moved"
    assert d.hands.asked  # it may go into the wrong folder


@pytest.mark.parametrize("more", [{"brain": ScriptedBrain}, {"see": False}])
def test_without_eyes_or_without_your_leave_there_is_no_picture(board, more):
    d = board("click 3\nend", "end", **more)
    d.dive("take it back")
    assert d.hands.pictures == 0 and not any(getattr(d.brain, "pictures", []))


def test_the_map_is_enough_when_no_picture_can_be_made(board, monkeypatch):
    d = board("click 3\nend", "end")

    def broken(screen):
        raise ValueError("no picture today")

    monkeypatch.setattr(d.hands, "picture", broken)
    d.dive("take it back")
    assert d.hands.did == [("click", "Undo")] and d.brain.pictures[0] is None


def test_a_slider_is_moved_and_no_second_look_is_needed(board):
    d = board("set 2 40\nend")
    assert "it is at 40 now" in d.dive("the sound to forty") or d.hands.volume == "40"
    assert d.hands.did == [("set", "Volume", "40")] and len(d.brain.prompts) == 1


def test_a_text_is_corrected_and_the_rest_stays(board):
    d = board('replace 1 "Monday" with "Tuesday"\nend')
    d.dive("make it Tuesday")
    assert d.hands.body == MAIL.replace("Monday", "Tuesday") and len(d.brain.prompts) == 1
    assert "Can we meet on Monday?\\n" in d.brain.prompts[0]  # all of it, as one line that can be quoted


def test_where_the_cursor_is_needs_no_number(board):
    d = board('replace "Monday" with "Tuesday"\ntype " and Tom"\nend')
    d.dive("make it Tuesday, and add Tom")
    assert "Tuesday" in d.hands.body and d.hands.body.endswith("Sara and Tom")


def test_words_that_are_not_there_are_told_to_the_model(board):
    d = board('replace 1 "Friday" with "Tuesday"\nend', 'replace 1 "Monday" with "Tuesday"\nend')
    d.dive("make it Tuesday")
    assert "is not in that text" in d.brain.prompts[1] and "Tuesday" in d.hands.body


def test_a_long_text_is_not_written_over_when_only_a_part_was_seen(board):
    d = board('replace 1 all with "Hi"\nend', "end")
    d.hands.body = "A line of a long letter.\n" * (MOST_TEXT // 20)
    d.dive("shorter please")
    assert len(d.hands.body) > MOST_TEXT and "quote the words" in d.brain.prompts[1]


def test_it_reads_all_of_a_long_page_before_it_answers(board):
    d = board("read", 'end "It is about pages."')
    assert d.dive("what is this page about?") == "It is about pages."
    assert "also what is scrolled away" in d.brain.prompts[1] and "also what is scrolled away" not in d.brain.prompts[0]
    assert d.told[-1] == ("It is about pages.", True) and d.hands.did == []


def test_a_brain_in_the_cloud_sees_without_any_model_on_this_mac(board):
    d = board('click @200,100 "the red circle"\nend')
    make = d.make_brain

    def only_the_cloud(cfg, name):
        if name != cfg["brain"]:
            raise BrainError(f"There is no brain called {name!r} in config.toml.")
        return make(cfg, name)

    d.make_brain = only_the_cloud
    d.dive("press the red circle")
    d.dive("press the red circle again")
    assert [did for did in d.hands.did if did[0] == "click"] == [("click", "the red circle")] * 2


def test_it_shows_you_where_something_is_and_presses_nothing(board):
    d = board('show 3\nend "It is at the top right."')
    assert d.dive("where do I take that back?") == "It is at the top right."
    assert d.hands.pointed == ["Undo"] and d.hands.did == []
