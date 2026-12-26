"""The model on this Mac that looks at pictures: what it is asked, and what code makes of its short answers."""

import re
import time

import pytest

from echodive.brains import BrainError
from echodive.brains.base import NoRoom
from echodive.brains.openai import Answer
from echodive.core import prompts
from echodive.core.diver import NO_BUTTON, NO_ROOM, SOMETHING_NEW
from echodive.core.picture import Picture
from echodive.core.screen import CLOSE_WINDOW, Element, Screen
from echodive.core.sight import Sight
from echodive.sim import PretendMac, ScriptedBrain

WINDOW = Picture(b"jpeg", (1440, 900), (0, 0, 1440, 900))


class Eyes:
    """What it sees, as a script. `things`: your words, and the name and the place of that thing, counted to 1000."""

    def __init__(self, things=None, tells=None, dot=(750, 250)):
        self.things, self.tells, self.dot = things or {}, tells or {}, dot
        self.asked = []

    def eyes(self):
        return self

    def ask(self, turns, grammar="", slot=None, chances=0, most=160):
        picture, question = (part for part in turns[-1]["content"])
        assert picture["image_url"]["url"].startswith("data:image/")
        self.asked.append(question["text"])
        if not most:
            return Answer()
        said = re.search(r'(?:says|asks)(?: in \w+)?: "(.*?)"\n', question["text"])[1]
        if "yes or no" in question["text"]:  # it would rather write "Yes"
            sure = 0.8 if said in self.things else 0.1
            return Answer("no", [("no", {"Yes": sure, " yes": 0.1, "no": 0.9 - sure})])
        if "Point at" in question["text"]:
            name, *spot = ("the red dot", *self.dot) if said.endswith("red dot") else self.things[said]
            return Answer(f'{{"label": "{name}", "point_2d": [{spot[0]}, {spot[1]}]}}')
        return Answer(self.tells.get(said, "Nothing."))


def test_a_thing_without_a_name_is_found():
    eyes = Eyes({"the red car": ("a red car", 500, 250)})
    assert Sight(eyes).find("the red car", WINDOW) == ("a red car", (720, 225))


def test_what_is_not_there_is_not_looked_for():
    eyes = Eyes()
    assert Sight(eyes).find("the green car", WINDOW) is None
    assert eyes.asked[-1] == prompts.is_it_there("the green car")


def test_a_name_that_only_repeats_the_question_says_nothing():
    eyes = Eyes({"the red car": (prompts.ITS_NAME, 500, 250)})
    assert Sight(eyes).find("the red car", WINDOW)[0] == "the red car"


@pytest.mark.parametrize("dot", [(250, 750), (480, 100)])  # it counts in another way, such as the pixels
def test_a_model_that_cannot_point_only_answers(dot):
    eyes = Eyes({"the red car": ("a red car", 500, 250)}, {"what do you see?": "A red car."}, dot)
    sight = Sight(eyes)
    assert sight.find("the red car", WINDOW) is None and sight.tell("what do you see?", WINDOW) == "A red car."
    assert len(eyes.asked) == 2  # the dot was enough


def test_the_picture_is_read_ahead():
    eyes = Eyes({"the red car": ("a red car", 500, 250)})
    sight = Sight(eyes)
    sight.read(WINDOW)
    sight.read(WINDOW)
    assert [q for q in eyes.asked if q] == [prompts.where_is_it("click on the red dot")] and eyes.asked[-1] == ""


def test_an_answer_or_nothing():
    sight = Sight(Eyes(tells={"what colour is it?": "It is red."}))
    assert sight.tell("what colour is it?", WINDOW, "English") == "It is red."
    assert sight.tell("who took this?", WINDOW, "English") == ""


def test_a_mac_without_such_a_model():
    class Blind:
        def eyes(self):
            raise BrainError("No model on this Mac looks at pictures.")

    assert not Sight(object()).sees  # a model that only answers in its own way
    sight = Sight(Blind())
    assert sight.sees
    with pytest.raises(BrainError):
        sight.read(WINDOW)
    assert not sight.sees  # it is not looked for again and again


def test_when_too_little_memory_is_free_it_is_asked_again_later():
    eyes = Eyes(tells={"what colour is it?": "It is red."})
    sight, there = Sight(eyes), eyes.eyes

    def full():
        raise NoRoom("It needs 5 GB of memory, and too little is free now.")

    eyes.eyes = full
    with pytest.raises(NoRoom):
        sight.read(WINDOW)
    assert sight.no_room and not sight.sees
    eyes.eyes, sight.back = there, 0.0  # a while later
    assert sight.sees and sight.tell("what colour is it?", WINDOW, "English") == "It is red."


# with the names of the window
class Album(PretendMac):
    """macOS knows a button and a search field by name. The photos below them have none."""

    app = "Album"

    def __init__(self, yes=True):
        super().__init__(yes)
        self.app, self.light, self.more = "Album", 200, []

    def look(self):
        share = Element(1, "button", "Share", rect=(0, 0, 40, 20))
        search = Element(2, "searchfield", "Search", rect=(100, 0, 200, 20))
        screen = Screen("Album", 1, "Holidays", [share, search, *self.more])
        screen.bounds = (0, 0, 400, 500)
        return screen

    def picture(self, screen):
        return Picture(b"%d" % self.light, (800, 1000), (0, 0, 400, 500), small=bytes([self.light]) * 100)

    def what_is_at(self, screen, at, called=""):
        return Element(0, "place", called, rect=(at[0] - 4, at[1] - 4, 8, 8))

    def click(self, screen, el, how="click"):
        super().click(screen, el, how)
        self.where = el.rect[0] + 4, el.rect[1] + 4


BOAT = "open the one with the boat"
SEEN = {BOAT: ("a boat", 500, 500)}


@pytest.fixture
def album(diver):
    def make(things=None, tells=None, yes=True, **model):
        brain = ScriptedBrain([["wait 0"]], model.pop("picks", {}))
        brain.grammar, brain.seeing = True, Eyes(things, tells)
        brain.eyes = brain.seeing.eyes
        for name, value in model.items():
            setattr(brain, name, value)
        return diver(brain, Album(yes), driver="local")

    return make


def looked_for(d):
    return [q for q in d.brain.seeing.asked if "yes or no" in q]


def test_a_photo_is_pressed_that_only_the_picture_shows(album):
    d = album(SEEN)
    d.dive(BOAT)
    assert d.hands.did == [("click", "a boat")] and d.hands.where == (200, 250)


def test_without_free_memory_the_names_still_work_and_you_hear_why(album):
    def full():
        raise NoRoom("It needs 5 GB of memory, and too little is free now.")

    d = album(SEEN, picks={"share": "Share"}, plans={SHOES: "FIND grey shoes"}, names={SHOES})
    d.brain.eyes = full
    assert d.dive(BOAT) == NO_BUTTON + NO_ROOM and not d.hands.did
    d.dive("share")
    assert d.hands.did == [("click", "Share")]
    d.dive(SHOES)  # whether they are there cannot be seen
    assert ("type", "Search", "grey shoes") in d.hands.did


def test_the_picture_goes_before_a_name_that_you_did_not_say(album):
    d = album(SEEN, picks={BOAT: "Share"})
    d.dive(BOAT)
    assert d.hands.did == [("click", "a boat")]
    d = album({}, picks={BOAT: "Share"})  # it is not there: the names are all there is
    d.dive(BOAT)
    assert d.hands.did == [("click", "Share")]


def test_a_name_that_you_say_needs_no_picture(album):
    d = album({"share": ("a boat", 500, 500)}, picks={"share": "Share"})
    d.dive("share")
    assert d.hands.did == [("click", "Share")] and not looked_for(d)
    d = album({"share it": ("a boat", 500, 500)}, picks={"share it": "Share"})
    d.dive("share it")
    assert d.hands.did == [("click", "Share")] and not looked_for(d)


def test_a_place_in_a_text_field_does_nothing(album):
    d = album({"give it to Ann": ("the search bar", 500, 20)}, picks={"give it to Ann": "Share"})
    d.dive("give it to Ann")
    assert d.hands.did == [("click", "Share")]


def test_words_that_are_only_written_there_are_no_button(album):
    said, words = "take the green star", Element(3, "words", "Holidays in Rome", rect=(0, 60, 90, 10))
    d = album({}, picks={said: "Holidays in Rome"})  # neither the thing itself nor the way to it
    d.hands.more = [words]
    assert d.dive(said) == NO_BUTTON and not d.hands.did
    d = album({}, picks={"holidays in Rome": "Holidays in Rome"})  # but you may say them
    d.hands.more = [words]
    d.dive("holidays in Rome")
    assert d.hands.did == [("click", "Holidays in Rome")]


@pytest.mark.parametrize("said, does", [("click on the bin", {"click on the bin": "deletes"}), ("delete the boat", {})])
def test_what_cannot_be_undone_is_asked_first(album, said, does):
    d = album({said: ("a round symbol", 500, 500)}, yes=False, does=does)
    assert "you said no" in d.dive(said) and d.hands.asked and not d.hands.did
    d = album({said: ("a round symbol", 500, 500)}, does=does)
    d.dive(said)
    assert d.hands.did == [("click", "a round symbol")]


def test_words_that_are_only_written_there_are_no_new_note(album):
    said, words = "turn it to the right", Element(3, "words", "Holiday photos 7", rect=(0, 60, 90, 10))
    d = album({}, ways={SOMETHING_NEW: ["Holiday photos"]}, changes={(prompts.TEXT, said): "Turn it to the right."})
    d.hands.more = [words]
    assert d.new_text(said) and not d.dive(said).startswith("I pressed") and not d.hands.did


def test_what_is_not_there_never_closes_the_window(album):
    said = "click on the black triangle"
    d = album({}, ways={said: [CLOSE_WINDOW]})
    d.hands.more = [Element(4, "button", CLOSE_WINDOW, rect=(0, 30, 14, 14))]
    assert d.dive(said) == NO_BUTTON and not d.hands.did
    d = album({}, picks={"close this": CLOSE_WINDOW})  # but you may ask for it
    d.hands.more = [Element(4, "button", CLOSE_WINDOW, rect=(0, 30, 14, 14))]
    d.dive("close this")
    assert d.hands.did == [("click", CLOSE_WINDOW)]


SHOES = "open the grey shoes"


def test_it_looks_before_it_searches(album):
    grey = {SHOES: ("grey shoes", 500, 500)}
    d = album(grey, plans={SHOES: "FIND grey shoes"}, names={SHOES})
    d.dive(SHOES)
    assert d.hands.did == [("click", "grey shoes")]
    d = album(grey, plans={SHOES: "FIND grey shoes"}, names={SHOES})  # the cursor too
    d.look_ahead()
    d.aim(SHOES)
    assert d.hands.pointed == ["grey shoes"]
    d = album({}, plans={SHOES: "FIND grey shoes"}, names={SHOES}, picks={SHOES: "Share"})  # they are not there
    d.dive(SHOES)
    assert d.hands.did[0] == ("type", "Search", "grey shoes")
    d = album(grey, plans={SHOES: "FIND grey shoes"})  # you want to search
    d.dive(SHOES)
    assert d.hands.did[0] == ("type", "Search", "grey shoes") and not looked_for(d)


def test_the_cursor_goes_there_while_you_talk(album):
    d = album(SEEN, picks={BOAT: "Share"})
    d.look_ahead()
    d.aim(BOAT)
    assert d.hands.pointed == ["a boat"] and d.aimed(BOAT)
    asked = len(looked_for(d))
    d.dive(BOAT)
    assert d.hands.did == [("click", "a boat")] and len(looked_for(d)) == asked == 1  # it was known already


def test_a_window_that_looks_the_same_is_not_read_again(album):
    d = album(SEEN)

    def looks():
        time.sleep(0.02)  # the clock of a PC goes in steps of 16 milliseconds
        d.look_ahead()
        while d.looking.running:
            pass
        return d.seen_ahead[0].picture

    first = looks()
    assert looks() is first
    d.hands.light = 90
    assert looks() is not first


def test_what_changes_after_a_press_is_told(album):
    d = album(SEEN)
    assert "I see no change" in d.dive(BOAT)
    d = album(SEEN)
    click = d.hands.click

    def turns_dark(screen, el, how="click"):
        click(screen, el, how)
        d.hands.light = 20

    d.hands.click = turns_dark
    assert "I see no change" not in d.dive(BOAT) and d.hands.did == [("click", "a boat")]


def test_a_question_that_only_the_picture_answers(album):
    said, told = "what is on the first photo?", []
    d = album(tells={said: "A boat."}, answers={said: "nothing"})
    d.on_answer = lambda text, whole: told.append(text)
    assert d.dive(said) == "A boat." and told[-1] == "A boat." and not d.hands.did


SCARF = "What colour is the scarf of the dog?"


@pytest.mark.parametrize(
    "plan", ["FIND the scarf of the dog\nDO what colour is", "FIND what colour is the scarf of the dog"]
)
def test_a_question_about_a_thing_is_no_search_for_it(album, plan):
    d = album(tells={SCARF: "It is orange."}, plans={SCARF: plan}, answers={SCARF: "nothing"})
    assert d.dive(SCARF).endswith("It is orange.") and not d.hands.did
    d = album(plans={SCARF: plan}, answers={SCARF: "nothing"})  # there is no dog
    d.look_ahead()
    d.aim(SCARF)
    assert not d.hands.pointed


def test_a_search_with_a_question_after_it_is_still_a_search(album):
    said = "search for grey shoes and tell me the price"
    d = album(plans={said: "FIND grey shoes\nDO tell me the price"}, answers={said: "nothing"})
    assert d.cut(said, think=True) == ["search for grey shoes", "tell me the price"]
    said = "play the first film about boats"
    d = album(plans={said: "FIND about boats\nDO play the first film"})
    assert d.cut(said, think=True) == ["search for about boats", "play the first film"]


def test_what_may_be_a_question_does_not_start_while_you_talk(album):
    said = "play the first film about boats"
    d = album(plans={said: "FIND about boats\nDO play the first film"})
    assert d.known.get(("plan", said, d._front()), lambda: d.model.plan(said, d.phrases.names(), d._front()))
    assert d.cut(said, whole=False) == [said]
    assert d.cut(said, think=True) == d.cut(said, whole=False) == ["search for about boats", "play the first film"]


def test_trouble_with_the_eyes_leaves_the_names(album, capsys):
    d = album(SEEN, picks={BOAT: "Share"})

    def broken():
        raise BrainError("No model on this Mac looks at pictures.")

    d.brain.eyes = broken
    d.dive(BOAT)
    assert d.hands.did == [("click", "Share")] and "looks at pictures" in capsys.readouterr().out
