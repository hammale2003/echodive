""" "Explain this to me": it talks like a friend beside you, and its cursor goes along with the words."""

import threading
import time

import pytest

from echodive.brains.openai import Answer
from echodive.core import prompts
from echodive.core.language import parse
from echodive.core.meaning import Meaning
from echodive.core.picture import Picture
from echodive.core.prompts import what_they_mean
from echodive.core.screen import Element, Screen
from echodive.core.talk import Talk
from echodive.sim import PretendMac


class Bill(PretendMac):
    """A bill in a browser. A press on "Pay" opens the next page."""

    def __init__(self):
        super().__init__()
        self.page, self.moved = "Bill", 0

    def look(self):
        if self.page == "Card":
            return Screen("Safari", 1, "Card", [Element(1, "textfield", "Number", rect=(10, 10, 200, 20))])
        found = [
            Element(1, "button", "Pay", rect=(10, 300 + self.moved, 80, 30)),
            Element(2, "textarea", "Note", rect=(0, 0, 900, 600)),
        ]
        screen = Screen("Safari", 1, "Bill", found, ["Total 78 €", "Taxes 21 €"], bounds=(0, 0, 900, 600))
        screen.spots = {"Total 78 €": (10, 100, 120, 20), "Taxes 21 €": (10, 140, 120, 20)}
        return screen


ALL = 'say 1 "Here you pay."\nsay @20,110 "This is what you owe."\nsay "It is due in January."\nend'


def until(true, seconds=5):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.01)
    return true()


@pytest.mark.parametrize("mode", ["act", "practice"])
def test_it_says_one_thing_after_the_other_and_points_at_each(diver, mode):
    d = diver([[ALL]], Bill(), mode=mode)
    said = []
    d.on_say = lambda text: said.append(text)
    result = d.dive("explain this bill to me")
    assert said == ["Here you pay.", "This is what you owe.", "It is due in January."]
    assert d.hands.explained == list(zip(["Pay", "Total 78 €", ""], said, strict=True))
    assert result == " ".join(said) and d.hands.did == []  # it touches nothing, so practice mode explains too
    assert d.latest.reached_goal and len(d.brain.prompts) == 1


def test_the_next_sentence_waits_until_this_one_was_said(diver):
    d = diver([[ALL]], Bill())
    said, over = [], threading.Event()
    d.on_say = lambda text: said.append(text) or (lambda: not over.is_set())
    work = threading.Thread(target=d.dive, args=("explain this bill",))
    work.start()
    assert until(lambda: said) and not time.sleep(0.2) and said == ["Here you pay."]
    over.set()
    work.join(5)
    assert len(said) == 3


@pytest.mark.parametrize("how", ["stop", "an order", "a note", "over it"])
def test_it_is_quiet_as_soon_as_you_want_something_else(diver, how):
    d = diver([[ALL], ['say 2 "Yes."']], Bill())
    said, going = [], [True]
    d.on_say = lambda text: said.append(text) or (lambda: going[0] if len(said) == 1 else False)
    talk = Talk(d)
    talk.final("explain this bill to me")
    assert until(lambda: said)
    if how == "stop":
        Talk(d).final("stop")
    elif how == "an order":
        d.add(["open Notes"], for_sure=True)
    elif how == "a note":
        d.tell("only the taxes")
    else:
        going[0] = None  # the voice was stopped, because these were words for the Mac
    assert until(lambda: d.todo is None and not d.busy.locked())
    assert said == (["Here you pay.", "Yes."] if how == "a note" else ["Here you pay."])
    assert ("open", "Notes") in d.hands.did if how == "an order" else d.hands.did == []
    if how == "a note":
        assert "only the taxes" in d.brain.prompts[1] and 'say 1 "Here you pay." "Pay": said' in d.brain.prompts[1]


@pytest.mark.parametrize("mode", ["act", "practice"])
def test_you_do_it_yourself_and_it_waits_for_you(diver, mode):
    d = diver([['say 1 "Press here first."\nwait'], ['say 1 "Now your number."\nend']], Bill(), mode=mode)
    work = threading.Thread(target=d.dive, args=("show me how to pay",))
    work.start()
    assert until(lambda: d.status == "your turn") and not time.sleep(0.2) and len(d.brain.prompts) == 1
    d.hands.moved = 50  # you scroll, and the cursor goes along
    assert until(lambda: len(d.hands.explained) == 1 and d.status == "your turn")
    d.hands.page = "Card"  # you pressed it
    work.join(5)
    assert [text for _, text in d.hands.explained][-1] == "Now your number."
    assert "they did something. Now on the map: " in d.brain.prompts[1] and d.hands.did == []


def test_it_does_not_wait_for_ever(diver, monkeypatch):
    monkeypatch.setattr("echodive.core.diver.YOUR_TURN", 0.2)
    d = diver([['say 1 "Press here first."\nwait']], Bill())
    d.hands.idle = lambda: 1000  # you went to get a coffee
    assert "go on" in d.dive("show me how to pay") and len(d.brain.prompts) == 1


def test_a_window_that_changes_by_itself_is_not_what_you_did(diver, monkeypatch):
    monkeypatch.setattr("echodive.core.diver.YOUR_TURN", 0.3)
    d = diver([['say 1 "Press here first."\nwait']], Bill())
    d.hands.idle = lambda: 1000
    threading.Timer(0.1, setattr, (d.hands, "page", "Card")).start()
    assert "go on" in d.dive("show me how to pay") and len(d.brain.prompts) == 1


def test_what_you_say_while_it_waits_changes_the_guide(diver):
    d = diver([['say 1 "Press here first."\nwait'], ['say 2 "Then the taxes."\nend']], Bill())
    work = threading.Thread(target=d.dive, args=("show me how to pay",))
    work.start()
    assert until(lambda: d.status == "your turn")
    d.tell("I did that already")
    work.join(5)
    assert "I did that already" in d.brain.prompts[1] and d.latest.told == ["Press here first.", "Then the taxes."]


def test_your_time_is_not_its_time(diver, monkeypatch):
    d = diver([['say 1 "Press here first."\nwait'], ["end"]], Bill(), max_seconds=0.4)
    d.hands.idle = lambda: 0.0 if time.monotonic() - began > 0.6 else 1000
    began = time.monotonic()
    d.hands.page = "Bill"
    threading.Timer(0.5, setattr, (d.hands, "page", "Card")).start()
    assert d.dive("show me how to pay") == "Press here first."


def test_it_knows_what_this_is(diver):
    d = diver([["end"]], Bill())
    d.hands.mouse, d.hands.marked = (30, 145), 'so "big"'
    d.dive("what is this")
    assert 'MOUSE: on text "Taxes 21 €", @30,145\nMARKED: "so \\"big\\""' in d.brain.prompts[0]
    assert "Total 78 € @70,110 | Taxes 21 € @70,150" in d.brain.prompts[0]  # so that it can point at a text
    screen = d.hands.look()
    assert what_they_mean(screen, (20, 310)) == 'MOUSE: on [1] button "Pay", @20,310'
    assert what_they_mean(screen, (2000, 310)) == "MOUSE: on @2000,310" and what_they_mean(screen) == ""
    screen.picture = Picture(b"", (450, 300), (0, 0, 900, 600))
    assert what_they_mean(screen, (20, 310)) == 'MOUSE: on [1] button "Pay", @10,155'  # as the model sees it


def test_a_mouse_that_nobody_can_find_is_no_problem(diver):
    d = diver([["end"]], Bill())
    d.hands.meant = lambda screen: 1 / 0
    d.dive("what is this")
    assert "MOUSE" not in d.brain.prompts[0]


def test_where_the_cursor_goes_for_a_sentence(diver):
    d = diver([], Bill())
    d.see()

    def goes(line):
        el = d.thing_of(parse(line))
        return el and (el.label, el.rect)

    assert goes('say 1 "x"') == ("Pay", (10, 300, 80, 30))
    assert goes('say @20,145 "x"') == ("Taxes 21 €", (10, 140, 120, 20))
    assert goes('say @500,400 "x"') == ("", (496, 396, 8, 8))  # not the middle of the whole page
    assert goes('say @5000,400 "x"') is None and goes('say 77 "x"') is None and goes('say "x"') is None


def test_you_can_go_on_asking_about_it(diver):
    """ "And the second one?" needs to know what was explained."""
    d = diver([[ALL]], Bill())
    said = []
    d.on_say = said.append
    d.dive("explain this bill")
    assert len(said) == 3 and d.recent[-1][2].startswith("“explain this bill”. You explained: Here you pay. This is")


@pytest.mark.parametrize(
    "line, move",
    [
        ('say 12 "Here you pay."', 'say 12 "Here you pay."'),
        ('say [12]: "a \\"b\\""', 'say 12 "a \\"b\\""'),
        ('say 12 "Reply" "It answers."', 'say 12 "It answers."'),
        ('say @412,300 "The moon."', 'say @412,300 "The moon."'),
        ('say "It is a letter."', 'say "It is a letter."'),
        ("say 12", "None"),
        ("say hello", "None"),
        ('say ""', "None"),
    ],
)
def test_the_line_for_a_sentence(line, move):
    assert str(parse(line)) == move


SMALL = {
    "explain this bill": [("Total", "This is what you owe."), ("Pay", "Here you pay.")],
    "how do I pay": [("Pay", "Press here, and the page for your card opens.")],
}


@pytest.mark.parametrize("mode", ["act", "practice"])
def test_the_model_on_this_mac_explains_too(diver, mode):
    d = diver([["end"]], Bill(), driver="local", mode=mode)
    d.brain.explains = SMALL
    assert d.dive("explain this bill") == "This is what you owe. Here you pay."
    assert d.hands.explained == [("Total 78 €", "This is what you owe."), ("Pay", "Here you pay.")]
    d.dive("how do I pay")  # and it does not pay
    assert d.hands.explained[-1][0] == "Pay" and d.hands.did == [] and d.latest.reached_goal


def test_the_model_on_this_mac_is_quiet_when_you_say_stop(diver):
    d = diver([["end"]], Bill(), driver="local")
    d.brain.explains = SMALL
    d.on_say = lambda text: d.stop()
    assert d.dive("explain this bill") == "Stopped." and len(d.hands.explained) == 1


class Teacher:
    """A model on this Mac that gives this answer."""

    def __init__(self, whole, *lines):
        self.whole, self.lines = whole, lines

    def ask(self, turns, grammar="", slot=None, chances=0, most=160):
        assert turns[0]["content"] == prompts.WHOLE
        return Answer(self.whole)

    def think(self, system, prompt, grammar="", picture=None, like=()):
        self.prompt, self.grammar, self.like = prompt, grammar, like
        yield from "\n".join(self.lines)


def test_all_of_a_window_is_three_to_five_things():
    brain = Teacher("yes", 'say 4 "The state takes this."', 'say 1 "Here you pay."', 'say 77 "Nothing."')
    told = list(Meaning(brain).explain("explain this bill", Bill().look(), (20, 145), "21 €", "French"))
    assert [(e.role, e.label, text) for e, text in told] == [
        ("text", "Taxes 21 €", "The state takes this."),
        ("button", "Pay", "Here you pay."),
    ]
    assert brain.prompt.startswith('Safari, Bill\n1 button "Pay"\n2 textarea "Note"\n3 text "Total 78 €"\n4 text')
    assert brain.prompt.endswith('\n\nThey ask: "explain this bill"\nAnswer about ALL, in French.')
    assert brain.grammar.startswith('root ::= line ("\\n" line){2,4}\nnumber ::= "1" | "2" | "3" | "4"\n')
    assert "MARKED" not in brain.prompt and "MOUSE" not in brain.prompt  # they only stand there by chance
    assert [turn["role"] for turn in brain.like] == ["user", "assistant"] * 5


def test_this_is_what_you_marked_or_what_is_under_your_mouse():
    screen, brain = Bill().look(), Teacher("no", 'say 4 "The state takes this."')
    assert [e.label for e, _ in Meaning(brain).explain("what is this", screen, (20, 145))] == ["Taxes 21 €"]
    assert '\n\nMOUSE: 4 text "Taxes 21 €"\nThey ask: "what is this"\nAnswer about ONE.' in brain.prompt
    assert brain.grammar.startswith('root ::= line\nnumber ::= "1" | "2" | "3" | "4"\n')
    list(Meaning(brain).explain("what is this", screen, (20, 145), "21 €"))
    assert '5 marked "21 €"\n\nMARKED: 5 marked "21 €"\n' in brain.prompt and "MOUSE" not in brain.prompt
    list(Meaning(brain).explain("what is this", screen, (5000, 145)))  # nothing is there
    assert "MOUSE" not in brain.prompt and "marked" not in brain.prompt


def test_a_long_page_leaves_room_for_buttons_and_texts():
    screen = Screen("Safari", 1, "Long", [Element(n, "link", f"Link {n}") for n in range(1, 301)])
    screen.texts = [f"Text {n}" for n in range(300)]
    assert [e.role for e in screen.things(100)] == ["link"] * 50 + ["text"] * 50
    screen.texts = ["Only one"]
    assert [e.role for e in screen.things(100)] == ["link"] * 99 + ["text"]


def test_a_password_is_never_explained():
    screen = Screen("Safari", 1, "Sign in", [Element(1, "textfield", "Password", "hunter2", secure=True)])
    brain = Teacher("yes")
    assert list(Meaning(brain).explain("explain it all", screen)) == [] and "hunter2" not in brain.prompt
