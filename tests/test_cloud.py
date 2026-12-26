"""A big model in the cloud decides everything from the first word on: what it gets, and what is done with it."""

import itertools
import threading
import time

import pytest

from echodive.brains import BrainError
from echodive.core.ahead import Early
from echodive.core.choose import NOT_AN_ORDER
from echodive.core.prompts import map_for_cloud
from echodive.core.screen import Element, Screen
from echodive.core.talk import Talk
from echodive.sim import PretendDesk, PretendMac

VIDEO = "https://www.youtube.com/watch?v=1 Video 1"


@pytest.fixture
def desk(diver):
    """Codex drives, and the model on this Mac listens."""

    def make(*turns, app="Google Chrome", page=VIDEO, **more):
        mac = PretendDesk()
        mac.app, mac.page, mac.ad = app, page, 0
        d = diver([[turn] for turn in turns], mac, driver="codex", **more)
        d.helper, d.told = "local", []
        d.on_result = d.told.append
        return d

    return make


def number(d, label):
    screen = d.with_menus(d.hands.look())
    return next(e.id for e in [*screen.elements, *screen.commands] if e.label == label)


def until(true, seconds=5):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.01)
    return true()


def calm(d):
    until(lambda: d.todo is None and not d.busy.locked())
    return d.hands.did


def test_one_answer_is_enough_when_the_window_shows_it(desk):
    d = desk("")
    d.brain.turns = [[f"click {number(d, 'Skip')}\nend"]]
    assert d.dive("get rid of the ad") == "Done: Skip"
    assert d.hands.did == [("click", "Skip")] and len(d.brain.prompts) == 1


def test_it_sees_the_commands_of_the_menus_but_not_your_files(desk):
    d = desk("")
    d.brain.turns = [[f"click {number(d, 'Window > Zoom')}\nend"]]
    d.dive("expand the window")
    assert d.hands.did == [("click", "Window > Zoom")]
    assert "Window: " in d.brain.prompts[0] and "] Zoom" in d.brain.prompts[0]
    names = ["File > New", *(f"File > Open Recent > letter {n}.pdf" for n in range(30)), "File > Share > Mail"]
    screen = Screen("Post", commands=[Element(1000 + n, "command", name) for n, name in enumerate(names)])
    shown = map_for_cloud(screen)
    assert "New" in shown and "Share > Mail" in shown and "letter" not in shown


def test_a_search_is_only_done_when_the_words_are_written(diver):
    answers = [['type 2 "ann@example.com"\npress return\nend'], ["end"]]
    d = diver(answers, PretendMac(), driver="codex")
    assert d.dive("look for ann.example.com").startswith("Press return")  # the pretend Mail shows no results
    assert d.hands.did[:2] == [("type", "Search", "ann@example.com"), ("press", "return")]
    assert d.hands.asked == []  # Enter in the search field of a mail app sends nothing


def test_when_nothing_changed_it_is_asked_once_more(desk):
    d = desk("")
    first, second = number(d, "Mute (m)"), number(d, "Pause (k)")
    d.brain.turns = [[f"click {first}\nend"], [f"click {second}\nend"]]
    assert d.dive("quiet please") == "Done: Pause (k)"
    assert "I see no change in the window" in d.brain.prompts[1]
    d = desk("")
    d.brain.turns = [[f"click {first}\nend"], ["end"]]
    assert d.dive("quiet please") == "Mute (m). I see no change in the window."
    assert d.hands.did == [("click", "Mute (m)")]  # not pressed again: it may be a switch


def redrawn(d, times=1):
    """The page draws itself again just before each of the first presses: the old button is not there any more."""
    gone = iter([False] * times)
    d.hands.still_there = lambda el: next(gone, True)


def test_a_button_that_was_drawn_again_is_found_again(desk):
    d = desk("")
    redrawn(d)
    d.brain.turns = [[f"click {number(d, 'Pause (k)')}\nend"]]
    assert d.dive("pause the video") == "Done: Pause (k)" and len(d.brain.prompts) == 1
    assert d.hands.did == [("click", "Pause (k)")] and "missed" not in d.log.history()[-1]


def without_it(screen):
    screen.elements = [e for e in screen.elements if e.label != "Pause (k)"]


def two_others(screen):
    without_it(screen)
    screen.elements += [Element(300 + n, "button", "Pause (k)", rect=(n, 5, 9, 9)) for n in (1, 2)]


@pytest.mark.parametrize("other", [
    lambda s: setattr(s, "title", "Another video"), lambda s: setattr(s, "app", "Mail"), without_it, two_others,
])  # fmt: skip
def test_the_same_name_somewhere_else_is_not_pressed(desk, other):
    d = desk("")
    pause, look, looks = number(d, "Pause (k)"), d.hands.look, []
    d.brain.turns = [[f"click {pause}\nend"], ["end"], ["end"]]

    def changed():
        screen = look()
        looks.append(screen)
        if len(looks) > 1:
            other(screen)
        return screen

    d.hands.look = changed
    redrawn(d)
    d.dive("pause the video")
    assert d.hands.did == []


def test_your_yes_was_for_the_button_that_you_saw(desk):
    d = desk("", app="Mail", page="")
    d.hands.mail = {"To": "ann@example.com", "Subject": "", "Message body": "hello"}
    d.brain.turns = [[f"click {number(d, 'Send')}\nend"], ["end"], ["end"]]
    redrawn(d)
    d.dive("send the mail")
    assert len(d.hands.asked) == 1 and d.hands.did == [] and "not done, it was gone" in d.brain.prompts[1]


def test_a_press_that_did_not_work_is_never_called_done(desk):
    """The note was "the screen changed", and the model answered "The video is paused." while it went on playing."""
    d = desk("")
    pause = number(d, "Pause (k)")
    redrawn(d, 2)  # also the new one
    d.brain.turns = [[f"click {pause}\nend"], ['end "The video is paused."'], [f"click {pause}\nend"]]
    assert d.dive("pause the video") == "Done: Pause (k)" and d.hands.did == [("click", "Pause (k)")]
    assert 'click 80 "Pause (k)": not done, it was gone' in d.brain.prompts[1].replace(f"click {pause}", "click 80")
    assert "your last move did not work" in d.brain.prompts[2]
    assert not any("I see no change" in prompt for prompt in d.brain.prompts)  # that says: it may have worked
    kept = d.log.history()[-1]
    assert kept["moves"] == ['click "Pause (k)"'] and kept["missed"][0].startswith('click "Pause (k)": not done')


def test_it_is_believed_the_second_time(desk):
    """You paused it yourself meanwhile."""
    d = desk("")
    redrawn(d, 2)
    d.brain.turns = [[f"click {number(d, 'Pause (k)')}\nend"], ['end "It is paused."'], ['end "It is paused."']]
    assert d.dive("pause the video") == "It is paused." and len(d.brain.prompts) == 3


def test_a_press_that_failed_may_be_tried_again(desk):
    d, click, tries = desk(""), None, []
    click, mute = d.hands.click, number(d, "Skip")

    def covered_at_first(*a):
        tries.append(a)
        if len(tries) == 1:
            raise RuntimeError("something covers that button")
        return click(*a)

    d.hands.click = covered_at_first
    d.brain.turns = [[f"click {mute}\nend"]] * 2
    assert d.dive("get rid of the ad") == "Done: Skip" and len(tries) == 2
    assert "refused" not in d.brain.prompts[1] and "something covers that button" in d.brain.prompts[1]


def test_the_journal_does_not_keep_what_you_wrote_when_it_failed(desk):
    d = desk("", app="Mail", page="")
    d.hands.mail = {"To": "", "Subject": "", "Message body": ""}

    def full(screen, el, text, **_):
        raise RuntimeError(f"no room for {text}")

    d.hands.type = full
    d.brain.turns = [[f'type {number(d, "Message body")} "the pancakes are ready"'], ["end"], ["end"]]
    d.dive("write to Ann about breakfast")
    kept = d.log.history()[-1]
    assert kept["missed"] and "pancakes" not in str(kept)


def test_an_address_is_told_by_its_name(desk):
    d = desk("open https://www.youtube.com/results?search_query=a+very+long+song+with+many+words\nend", page="")
    assert d.dive("that song with many words") == "Done: Open YouTube"


PLAIN, OTHER_ICON, MOUSE_OVER_IT = bytes(48), bytes(40) + b"\xc8" * 8, b"\x0c" * 48


@pytest.mark.parametrize("after, sees, told, questions", [
    (OTHER_ICON, True, "Done: Mute (m)", 1),
    (MOUSE_OVER_IT, True, "Mute (m). I see no change in the window.", 2),
    (PLAIN, True, "Mute (m). I see no change in the window.", 2),
    (OTHER_ICON, False, "Mute (m). I see no change in the window.", 2),  # you switched the pictures off
])  # fmt: skip
def test_a_button_that_looks_different_did_something(desk, after, sees, told, questions):
    """When a voice message plays, no name in the window changes. Only its "play" becomes "pause"."""
    d = desk("")
    d.cfg["see"] = sees
    d.brain.turns = [[f"click {number(d, 'Mute (m)')}\nend"], ["end"]]
    d.hands.close_up = lambda screen, el: after if d.hands.did else PLAIN
    assert d.dive("quiet please") == told and len(d.brain.prompts) == questions
    assert d.hands.did == [("click", "Mute (m)")]


def test_a_window_may_answer_late(desk, monkeypatch):
    """It is looked at once more before the brain is asked a second time."""
    monkeypatch.setattr("echodive.core.diver.GROWS", 1.0)
    d, pressed = desk(""), []
    d.brain.turns = [[f"click {number(d, 'Mute (m)')}\nend"], ["end"]]
    look, click = d.hands.look, d.hands.click

    def late():
        screen = look()
        if pressed and time.monotonic() - pressed[0] > 0.15:
            screen.elements.append(Element(300, "button", "Unmute (m)"))
        return screen

    d.hands.look = late
    d.hands.click = lambda *a: (click(*a), pressed.append(time.monotonic()))[0]
    assert d.dive("quiet please") == "Done: Mute (m)" and len(d.brain.prompts) == 1


def test_without_a_close_look_it_only_says_less(desk, capsys):
    def broken(screen, el):
        raise RuntimeError("the window is gone")

    d = desk("")
    d.hands.close_up = broken
    d.brain.turns = [[f"click {number(d, 'Mute (m)')}\nend"], ["end"]]
    assert d.dive("quiet please") == "Mute (m). I see no change in the window."
    assert "the window is gone" in capsys.readouterr().out


def test_a_button_that_you_name_is_looked_at_as_well(desk):
    d = desk("nothing")
    d.hands.close_up = lambda screen, el: OTHER_ICON if d.hands.did else PLAIN
    assert d.dive("Mute (m)") == "Done: Mute (m)" and d.brain.prompts == []


def test_a_window_that_grows_is_a_change():
    small, big = (Screen("Post", 1, "Inbox", bounds=(0, 0, w, 600)) for w in (800, 1600))
    assert big.news(small) == ["the window, now 1600 x 600, before 800 x 600"] and big.facts() != small.facts()


def test_the_clock_of_a_video_is_no_change(desk):
    d, clock = desk(""), itertools.count(10)
    look = d.hands.look

    def playing():
        screen = look()
        screen.texts = [*screen.texts, f"{next(clock)}:15 / 3:15:00"]
        screen.elements.append(Element(300, "slider", "Seek", f"{next(clock)} seconds"))
        return screen

    d.brain.turns = [[f"click {number(d, 'Mute (m)')}\nend"], ["end"]]
    d.hands.look = playing
    assert d.dive("quiet please") == "Mute (m). I see no change in the window."


def test_the_exact_name_of_a_button_needs_no_model(desk):
    d = desk("nothing")
    assert d.dive("Enter full screen.") == "I pressed “View > Enter Full Screen”. I see no change in the window."
    assert d.dive("skip") == "Done: Skip" and d.brain.prompts == []
    d = quick(desk("nothing"))
    Talk(d, live=True).partial("skip", paused=True)
    end = time.monotonic() + 3
    while not d.hands.pointed and time.monotonic() < end:
        time.sleep(0.01)
    assert d.hands.pointed == ["Skip"] and d.hands.did == [] == d.brain.prompts


def test_after_a_click_only_the_end_may_follow(desk):
    d = desk("")
    d.brain.turns = [[f"click {number(d, 'Pause (k)')}\nclick {number(d, 'Skip')}\nend"], ["end"]]
    d.dive("pause it")
    assert d.hands.did == [("click", "Pause (k)")]  # the second one was written for a window that is gone


def test_it_gets_your_own_words_and_a_page_that_is_complete(desk):
    d = desk("", page="")
    looks, look = [], d.hands.look

    def loading():  # the links come one look after the other
        looks.append(1)
        screen = look()
        links = [e for e in screen.elements if e.role == "link"]
        screen.elements = [e for e in screen.elements if e.role != "link"] + links[: max(0, len(looks) - 1)]
        return screen

    d.brain.turns = [["click 91\nend"], ["end"]]
    d.hands.look = loading
    d.dive("Open YouTube, play the first video about cats and skip the ads.")
    said = d.brain.prompts[0].rpartition("SAID: ")[2]
    assert said.startswith("play the first video about cats") and "skip the ads" in said and " on YouTube" not in said
    assert "Video 1" in d.brain.prompts[0] and "Video 2" in d.brain.prompts[0]


def test_it_answers_a_question_about_the_screen(desk):
    d = desk('end "It is about cats."')
    assert d.dive("what is this video about") == "It is about cats." and d.hands.did == []


def test_a_long_answer_is_told_while_it_is_written(desk):
    d = desk("")
    d.brain.turns = [['end "It is a ', "cat. It ", 'says \\"hello\\". And', ' it sleeps."\n']]
    told = []
    d.on_answer = lambda *a: told.append(a)
    assert d.dive("what is this video about?") == 'It is a cat. It says "hello". And it sleeps.'
    assert told[0] == ("It is a ", False) and told[-1] == ('It is a cat. It says "hello". And it sleeps.', True)
    assert ('It is a cat. It says "hello". And', False) in told
    assert d.hands.did == [] and d.latest.says == told[-1][0]


def test_a_move_is_not_told(desk):
    d = desk("")
    d.brain.turns = [[f"click {number(d, 'Skip')}\nend"]]
    d.on_answer = lambda *a: pytest.fail("nobody asked something")
    d.dive("get rid of the ad")


def test_a_question_is_answered_in_practice_mode_too(desk):
    d = desk('end "The video is by Blender."', mode="practice")
    assert d.dive("who made this video?") == "The video is by Blender."


def test_words_for_somebody_else_are_left_alone(desk):
    d = desk("nothing")
    Talk(d, live=True).final("open the window, it is hot in here")
    assert calm(d) == [] and d.told == [NOT_AN_ORDER] and d.log.history() == [] and not d.recent
    assert d.dive("open the window, it is hot in here").startswith("I do not see how")  # typed, so it is for the Mac


def test_it_waits_until_something_new_is_there(desk):
    d = desk("")
    skip = number(d, "Skip")
    d.hands.ad = 4  # the button comes after a few looks
    d.brain.turns = [["wait"], [f"click {skip}\nend"]]
    assert d.dive("skip the ad") == "Done: Skip" and len(d.brain.prompts) == 2


def test_it_remembers_what_you_asked_just_before(desk):
    d = desk("")
    d.brain.turns = [[f"click {number(d, 'Pause (k)')}\nend"], [f"click {number(d, 'Skip')}\nend"]]
    d.dive("pause the video")
    d.dive("no, the other thing")
    assert "SAID A MOMENT AGO" not in d.brain.prompts[0]
    assert "“pause the video”. You did: " in d.brain.prompts[1]
    d.cfg["brain"] = "glm"  # another company
    assert d.just_before() == []


def test_it_looks_each_time_instead_of_repeating_an_old_route(desk):
    d = desk("")
    d.log.learn("open the first video", ['click "Pause (k)"'])
    d.brain.turns = [[f"click {number(d, 'Skip')}\nend"]]
    d.dive("open the first video")
    assert d.hands.did == [("click", "Skip")]
    d.log.teach("pause my film", ['click "Pause (k)"'])  # what you showed it is done as you showed it
    d.brain.turns = [["end"]]
    d.dive("pause my film")
    assert d.hands.did[-1] == ("click", "Pause (k)")


def test_your_own_model_takes_over_when_the_cloud_fails(desk):
    d = desk("")
    d.helper, local = "local", d.brain

    class Fails:
        def think(self, *_):
            raise BrainError("no internet")
            yield

    d.make_brain = lambda cfg, name: local if name == "local" else Fails()
    local.picks = {"get rid of the ad": "Skip"}
    assert d.dive("get rid of the ad").startswith("Done: Skip")
    assert d.hands.did == [("click", "Skip")] and local.prompts == []


# while you talk
def quick(d):
    d.brain.quick = True
    d.look_ahead()
    return d


def test_it_begins_to_answer_in_your_pause(desk):
    d = quick(desk(""))
    d.brain.turns = [[f"click {number(d, 'Skip')}\nend"]]
    talk = Talk(d, live=True)
    talk.partial("click on the skip thing", paused=True)
    end = time.monotonic() + 3
    while not d.hands.pointed and time.monotonic() < end:
        time.sleep(0.01)
    assert d.hands.pointed == ["Skip"] and d.hands.did == []  # the cursor is there, and nothing is pressed
    assert talk.ready("click on the skip thing")
    talk.final("Click on the skip thing.")
    assert calm(d) == [("click", "Skip")] and len(d.brain.prompts) == 1  # not asked a second time


def test_other_words_get_another_answer(desk):
    d = quick(desk(""))
    d.brain.turns = [[f"click {number(d, 'Skip')}\nend"], [f"click {number(d, 'Pause (k)')}\nend"]]
    talk = Talk(d, live=True)
    talk.partial("click on the skip thing", paused=True)
    end = time.monotonic() + 3
    while not d.hands.pointed and time.monotonic() < end:
        time.sleep(0.01)
    talk.final("Click on the skip thing, no, on the pause thing.")
    assert calm(d) == [("click", "Pause (k)")]


def test_a_sentence_that_is_no_order_is_not_sent_early(desk):
    d = quick(desk("nothing"))
    Talk(d, live=True).partial("we could go to the sea tomorrow", paused=True)
    time.sleep(0.1)
    assert d.brain.prompts == [] and d.early is None


def test_the_big_model_does_what_you_say_over_a_video(desk):
    d = desk("")
    d.brain.means = {"Close it.": "yes", "Read me that mail.": "yes"}
    d.brain.turns = [[f"click {number(d, 'File > Close Window')}\nend"], ['end "It is from Lina."']]
    Talk(d, live=True, loud=True).final("Close it.")
    assert calm(d) == [("click", "File > Close Window")]
    Talk(d, live=True, loud=True).final("Read me that mail.")
    assert len(calm(d)) == 1 and d.told[-1] == "It is from Lina."


def test_an_answer_is_read_from_the_start_while_it_is_written():
    go, first = threading.Event(), []

    def answer():
        yield "click 1"
        yield "2\n"
        go.wait(3)
        yield "end"

    early = Early("x", Screen("Mail"), answer(), first.append)
    end = time.monotonic() + 3
    while not first and time.monotonic() < end:
        time.sleep(0.01)
    assert str(first[0]) == "click 12"  # and not 1, which was only the beginning
    go.set()
    assert "".join(early) == "click 12\nend" == "".join(early)


def test_a_problem_is_told_to_whoever_reads_it():
    def answer():
        yield "cl"
        raise BrainError("signed out")

    with pytest.raises(BrainError, match="signed out"):
        list(Early("x", Screen("Mail"), answer()))


def test_an_answer_that_nobody_needs_is_stopped():
    closed, go = threading.Event(), threading.Event()

    def answer():
        try:
            go.wait(3)
            yield "click 1\n"
            yield "click 2\n"
        finally:
            closed.set()

    first, stopped = [], []
    early = Early("x", Screen("Mail"), answer(), first.append, lambda: stopped.append(1))
    early.drop()
    go.set()
    assert closed.wait(3) and first == [] and stopped == [1]


# what two reviewers found in 0.12.0 before it was finished
class Chat(PretendMac):
    """Slack: a field to search in, and a message with a draft. The keys go where macOS says."""

    def __init__(self):
        super().__init__()
        self.app, self.focus = "Slack", ""

    def look(self):
        fields = [Element(1, "searchfield", "Search"), Element(2, "textarea", "Message", "I quit!")]
        return Screen(self.app, 1, "Ann" if self.focus == "Message" else "Chats", fields)

    def type(self, screen, el, text):
        super().type(screen, el, text)
        self.focus = el.label

    def press(self, screen, keys):
        super().press(screen, keys)
        self.focus = "Message"  # Tab, Escape and the first Enter all go there

    def still_writes_in(self, screen, el):
        return el.label == self.focus


@pytest.mark.parametrize("keys, asked", [("return", 0), ("tab\npress return", 1), ("return\n+press return", 1)])
def test_only_the_first_enter_in_a_search_is_free(diver, keys, asked):
    answers = [[answer] for answer in f'type 1 "Ann"\npress {keys}\nend'.split("+")]
    d = diver([*answers, ["end"]], Chat())
    d.dive("look for Ann")
    assert d.hands.did[0] == ("type", "Search", "Ann") and len(d.hands.asked) == asked
    assert all("may send a message" in question for question in d.hands.asked)
    assert d.hands.did.count(("press", "return")) == keys.count("return")


def test_enter_asks_when_you_clicked_in_the_message_meanwhile(diver):
    d = diver([["end"]], Chat())
    d.act('type 1 "Ann"')
    d.hands.focus = "Message"
    d.act("press return")
    assert len(d.hands.asked) == 1


@pytest.mark.parametrize("answer", ["quit Notes", "press cmd+q", "press command+Q !", "Notes > Quit Notes"])
def test_whatever_quits_the_app_is_the_same_move(desk, answer):
    d = desk("", app="Notes", page="Courses")
    d.brain.turns = [[(answer if " > " not in answer else f"click {number(d, answer)}") + "\nend"]]
    assert d.dive("can you get rid of this app?") == "Quit: Notes"
    assert d.hands.did == [("quit", "Notes")] and not d.hands.asked and len(d.brain.prompts) == 1


@pytest.mark.parametrize("answer", ["press cmd+q", "Notes > Quit Notes"])
def test_the_app_behind_the_one_you_named_is_not_quit(desk, answer):
    """After "close WhatsApp" another app is in front, and cmd+q would quit that one."""
    d = desk("", app="Notes", page="Courses")
    d.brain.turns = [[(answer if " > " not in answer else f"click {number(d, answer)}") + "\nend"], ["end"]]
    d.dive("can you close WhatsApp?")
    assert d.hands.did == [] and not d.hands.asked
    assert "quit Notes: refused: this quits Notes, and the owner named WhatsApp." in d.brain.prompts[1]


@pytest.mark.parametrize(
    "said, answers, did",
    [
        ("close all but Notes", ["quit Mail", "end"], [("quit", "Mail")]),  # it wrote the name, so it means that one
        ("get rid of WhatsApp", ["open WhatsApp", "press cmd+q\nend"], [("open", "WhatsApp"), ("quit", "WhatsApp")]),
        ("I need no Notes any more", ["press cmd+q\nend"], [("quit", "Notes")]),
    ],
)
def test_what_you_did_mean_is_quit(desk, said, answers, did):
    d = desk(*answers, app="Notes", page="Courses")
    d.dive(said)
    assert d.hands.did == did


def test_a_lesson_quits_what_you_quit_then(desk):
    d = desk("end", app="Notes", page="Courses")
    d.log.teach("make room for Notes", ["open Mail", "press cmd+q", "open Notes"])
    d.dive("make room for Notes")
    assert d.hands.did == [("open", "Mail"), ("quit", "Mail"), ("open", "Notes")]


def test_a_small_model_only_quits_what_you_named(diver):
    d = diver([["quit Mail"], ["quit WhatsApp"]], PretendDesk("Notes"), driver="local")
    d.dive("could you maybe close WhatsApp for me")
    assert d.hands.did == [("quit", "WhatsApp")]


def test_an_early_answer_keeps_the_numbers_of_its_own_menus(desk):
    d, names = desk("click 1001\nend", "end"), ["Window > Zoom", "Window > Minimize"]
    d.hands.commands = lambda screen: [Element(1001 + n, "command", name) for n, name in enumerate(names)]
    quick(d)
    Talk(d, live=True).partial("make the window bigger", paused=True)
    assert until(lambda: d.hands.pointed == ["Window > Zoom"])
    names.insert(0, "Edit > Copy")  # you marked a word, so this command is there now
    d.menus, d.seen_ahead = (None, 0.0, []), (d.seen_ahead[0], 0.0)  # both were read some time ago
    Talk(d, live=True).final("make the window bigger")
    assert calm(d) == [("click", "Window > Zoom")]


@pytest.mark.parametrize("loud, said", [(True, "Search for cheap pills."), (False, "Find your shoes, he is ill.")])
def test_a_search_that_nobody_ordered_is_not_opened(desk, loud, said):
    d = desk("nothing")
    d.brain.means[said] = "no"
    Talk(d, live=True, loud=loud).final(said)
    assert calm(d) == [] and d.log.history() == []


def test_a_command_of_the_mac_is_not_pressed_by_a_word_in_the_room(desk):
    d = desk("nothing")
    d.hands.commands = lambda screen: [Element(1001, "command", "Apple > Sleep")]
    d.brain.means = {"Sleep.": "no"}
    Talk(d, live=True).final("Sleep.")
    assert calm(d) == []
    assert d.dive("sleep").startswith("I pressed “Apple > Sleep”")  # typed, so it is meant


def test_the_cloud_only_gets_your_words_when_you_pause(desk):
    d = quick(desk("end"))
    talk = Talk(d, live=True)
    for _ in range(3):
        talk.partial("make the letters")
        until(lambda: not d.ahead.running)
    assert d.brain.prompts == []
    for words in ("make", "make the", "make the letters", "make the letters of", "make the letters of the page"):
        talk.partial(words + " bigger", paused=True)
        until(lambda: not d.ahead.running)
    until(lambda: len(d.brain.prompts) == 3, 1)
    assert len(d.brain.prompts) == 3  # not one for each pause


def test_after_an_app_you_may_talk_to_somebody_else(desk):
    d = desk("nothing")
    told = "tell your father that the test of Lea is positive"
    d.brain.means = {told + ".": "no"}
    Talk(d, live=True).final("Open Notes, then " + told)
    assert calm(d) == [("open", "Notes")] and d.brain.prompts == []
    assert "Lea" not in str(d.log.history()) + d.last_result and d.told[0].startswith("Opened: Notes. The rest")


def test_files_pages_and_windows_stay_here():
    names = ["History > Home", "History > Doctor Weber", "Window > Payslip of March"]
    commands = [Element(1000 + n, "command", name, yours=n > 0) for n, name in enumerate(names)]
    shown = map_for_cloud(Screen("Safari", commands=commands))
    assert "Home" in shown and "Weber" not in shown and "Payslip" not in shown


def test_what_was_typed_is_not_in_the_journal(diver):
    d = diver([['type 3 "my secret text"']], PretendMac(), ask="always")
    d.hands.writing, d.hands.yes = True, False
    assert "my secret text" in d.dive("write something nice")  # you hear it
    assert "secret" not in str(d.log.history()) + str(d.recent)


def test_a_request_to_your_own_model_is_not_told_to_the_cloud(desk):
    d = desk("click 1")
    d.cfg["brain"] = "local"
    d.brain.think = lambda *_, **__: d.cfg.update(brain="codex") or iter(["click 1"])  # changed in the menu meanwhile
    d.dive("tell my lawyer something")
    assert d.recent and d.just_before() == []


def test_a_click_may_carry_its_name_but_not_that_of_another_button(desk):
    d = desk("")
    skip, mute = number(d, "Skip"), number(d, "Mute (m)")
    d.brain.turns = [[f'click {skip} "Skip"\nend']]
    assert d.dive("get rid of it") == "Done: Skip"
    d = desk("")
    d.brain.turns = [[f'click {mute} "Skip"\nend'], [f"click {skip} now\nend"], [f"**click {skip}**\nend"]]
    assert d.dive("get rid of it") == "Done: Skip" and d.hands.did == [("click", "Skip")]
    assert 'is "Mute (m)"' in d.brain.prompts[1] and "no valid move" in d.brain.prompts[2]


def test_your_next_order_does_not_make_it_press_something_else(desk):
    d = desk("")
    d.brain.turns = [[f"click {number(d, 'Mute (m)')}\nend"], [f"click {number(d, 'Pause (k)')}\nend"]]
    click = d.hands.click

    def and_go_on(*what):
        click(*what)
        d.add(["open Notes"])

    d.hands.click = and_go_on
    d.add(["quiet please"])
    assert calm(d) == [("click", "Mute (m)"), ("open", "Notes")] and "your next order" in d.told[0]


def test_an_old_answer_is_not_told(desk):
    d = quick(desk('end "There are 0 items."', app="Safari", page=""))
    d.look_ahead()
    Talk(d, live=True).partial("show how many items there are", paused=True)
    assert until(lambda: d.early and d.early.over)
    d.hands.cart, d.seen_ahead = ["shoes"] * 3, (d.seen_ahead[0], 0.0)
    d.brain.turns = [['end "There are 3 items."']]
    Talk(d, live=True).final("show how many items there are")
    calm(d)
    assert d.told == ["There are 3 items."]
    d.look_ahead()
    Talk(d, live=True).partial("show how many items there are", paused=True)
    assert until(lambda: d.early and d.early.over)
    d.stop()
    assert d.early is None and not d.aimed("show how many items there are")


def test_stop_is_heard_while_the_model_is_silent(desk):
    d, go, stopped = desk(""), threading.Event(), []

    def think(*_):
        go.wait(5)
        yield "end"

    d.brain.think, d.brain.cancel = think, lambda: stopped.append(1) or go.set()
    d.add(["quiet please"])
    until(lambda: d.status == "thinking")
    start = time.monotonic()
    d.stop()
    calm(d)
    assert d.told == ["Stopped."] and time.monotonic() - start < 1 and stopped == [1]


def test_a_silent_cloud_gives_way_to_your_own_model(desk, monkeypatch):
    monkeypatch.setattr("echodive.core.diver.FIRST_WORD", 0.1)
    d, go = desk(""), threading.Event()
    skip, think = number(d, "Skip"), d.brain.think
    d.brain.quick = True
    d.brain.think = lambda system, *a: iter(lambda: go.wait(3), True) if "hands of" in system else think(system, *a)
    d.brain.picks = {"get rid of the ad": "Skip"}
    result = d.dive("get rid of the ad")
    go.set()
    assert d.hands.did == [("click", "Skip")] and "did not answer" in result and skip


def test_the_same_order_twice_is_done_twice(desk):
    d = desk("")
    d.brain.turns = [[f"click {number(d, 'Mute (m)')}\nend"], ["end"], [f"click {number(d, 'Mute (m)')}\nend"], ["end"]]
    d.add(["quiet please"])
    d.add(["quiet please"])
    assert calm(d) == [("click", "Mute (m)")] * 2 and "FINISHED" not in str(d.brain.prompts)


def test_a_press_without_an_answer_is_not_hidden_by_an_earlier_one(desk):
    d = desk("")
    pause, mute = number(d, "Pause (k)"), number(d, "Mute (m)")
    d.brain.turns = [[f"click {pause}"], [f"click {mute}\nend"], ["end"]]
    assert d.dive("silent and frozen") == "Mute (m). I see no change in the window."


def test_a_note_comes_before_the_end(desk):
    d = desk("")
    mute, pause = number(d, "Mute (m)"), number(d, "Pause (k)")
    d.brain.turns = [[f"click {mute}\nend"], [f"click {pause}\nend"]]
    click = d.hands.click
    d.hands.click = lambda *a: click(*a) or len(d.hands.did) == 1 and d.tell("no, the pause button")
    assert d.dive("quiet please") == "Done: Pause (k)" and "no, the pause button" in d.brain.prompts[1]


def test_a_countdown_is_nothing_new(desk):
    d, left = desk("wait"), itertools.count(10**9, -1)
    look = d.hands.look

    def counting():
        screen = look()
        names = (f"Skip in {next(left)}", f"0:{next(left) % 50 + 10}")
        screen.elements += [Element(300 + n, "button", name) for n, name in enumerate(names)]
        return screen

    d.hands.look = counting
    d.dive("skip the ad")
    assert len(d.brain.prompts) == 3  # three times nothing, and not a question for each second


def test_people_who_talk_are_no_next_order(desk, monkeypatch):
    monkeypatch.setattr("echodive.core.diver.APPEARS", 3)
    d = desk("wait", "end")
    d.hands.ad, d.hands.settle = 40, lambda: time.sleep(0.01)  # its button comes after some looks
    d.brain.means = {"We could go to the sea tomorrow.": "no", "Skip the ad.": "yes"}
    talk = Talk(d, live=True)
    talk.final("Skip the ad.")
    until(lambda: d.status == "waiting for the window")
    Talk(d, live=True).final("We could go to the sea tomorrow.")
    assert not d.next_order
    calm(d)
    assert "I stopped waiting" not in str(d.told) and d.told[-1] == NOT_AN_ORDER and len(d.brain.prompts) >= 2


@pytest.mark.parametrize("app, page, name, there, now", [
    ("Notes", "Courses", "Note text", "lait", "bread"),
    ("Mail", "", "Subject", "Old subject", "bread"),
])  # fmt: skip
def test_text_is_replaced_exactly_as_the_rules_say(desk, app, page, name, there, now):
    d = desk("", app=app, page=page)
    d.hands.mail = {"To": "", "Subject": there, "Message body": ""} if app == "Mail" else None
    n = number(d, name)
    d.brain.turns = [[f'click {n}\npress cmd+a\ntype {n} "bread"\nend']]
    assert d.dive("make it say bread") == f"Done: Write {name}" and len(d.brain.prompts) == 1
    assert (d.hands.mail or {}).get(name, d.hands.notes["Courses"]) == now


def test_putting_the_cursor_somewhere_is_not_told_as_a_failure(desk):
    d = desk("", app="Notes", page="Courses")
    n = number(d, "Note text")
    d.brain.turns = [[f"click {n}\npress cmd+a"], [f'type {n} "bread"\nend']]
    d.dive("make it say bread")
    assert "I see no change" not in d.brain.prompts[1] and d.hands.notes["Courses"] == "bread"


def test_what_follows_a_mistake_is_not_done(desk):
    d = desk("", app="Mail", page="")
    d.hands.mail = {"To": "", "Subject": "", "Message body": ""}
    to, body = number(d, "To"), number(d, "Message body")
    d.brain.turns = [[f'type "To" "ann@x.fr"\ntype {body} "Hello"\nend'], [f'type {to} "ann@x.fr"\nend']]
    d.dive("write hello to ann")
    assert d.hands.mail["To"] == "ann@x.fr" and "no valid move" in d.brain.prompts[1]
    d.brain.turns = [['type "To" "bob@x.fr"\nend'], ["end"]]
    assert "stuck" in d.dive("and to bob")  # not "Done"


def test_stop_is_heard_while_words_are_written_and_while_help_is_asked(desk):
    for name in ("words", "help"):
        d, go = desk(""), threading.Event()
        d.cfg["deep"] = "deepseek" if name == "help" else ""
        if name == "words":
            d.log.teach("answer the letter", ['type "Address"', "think"], "answer the letter")
        think = d.brain.think
        silent = "write in the" if name == "words" else "advice"

        def slow(system, *a, silent=silent, think=think, go=go):
            return iter(lambda: go.wait(5), True) if silent in " ".join(system.split()) else think(system, *a)

        d.brain.think, d.brain.turns = slow, [["hm"]] * 3
        done = threading.Thread(target=d.dive, args=("answer the letter",))
        done.start()
        assert until(lambda d=d: d.status == "writing" or d.status.startswith("asking"))
        d.stop()
        done.join(1)
        assert not done.is_alive()
        go.set()


def test_thinking_is_a_sign_of_life(desk, monkeypatch):
    monkeypatch.setattr("echodive.core.diver.FIRST_WORD", 0.3)
    d = quick(desk(""))
    skip = number(d, "Skip")

    def think(*_):
        for _ in range(6):
            time.sleep(0.1)
            yield ""
        yield f"click {skip}\nend"

    d.brain.think = think
    assert d.dive("get rid of the ad") == "Done: Skip"


def test_nothing_leaves_the_mac_while_its_model_is_loading(desk):
    d, go = desk("nothing"), threading.Event()
    d.helper, local = "", d.brain
    long = "Take your coat, we go to see your grandmother, she is very ill and does not know it."
    d.make_brain = lambda cfg, name: local if name != "local" else type("Slow", (), {"resolve": lambda _: go.wait(5)})()
    loading = threading.Thread(target=d.wake_model)
    loading.start()
    assert until(lambda: d.deaf)
    assert "still loading" in Talk(d, live=True).final(long) and d.brain.prompts == []
    go.set()
    loading.join()
    assert not d.deaf and d.helper == "local"

    def broken(*_, **__):
        raise BrainError("gone")

    d.make_brain, d._model = lambda cfg, name: local, (None, None, None)
    d.model.is_order = broken
    assert "does not answer" in Talk(d, live=True).final(long) and d.brain.prompts == []


@pytest.mark.parametrize("said", [
    "Also tell your father that the test of Lea is positive and she cries all day.",
    "In Notes, tell your father that the test of Lea is positive and she cries all day.",
])  # fmt: skip
def test_a_list_of_verbs_does_not_overrule_the_model(desk, said):
    d = desk("open Notes\nend", "end")
    d.brain.means = {said: "no"}
    Talk(d, live=True).final(said)
    calm(d)
    assert "Lea" not in str(d.brain.prompts) + str(d.log.history())


def test_you_move_to_your_message_just_before_enter(diver):
    d = diver([['type 1 "Ann"\npress return\nend'], ["press return\nend"], ["end"]], Chat())
    d.hands.yes = False

    def wait(stopping, el=None):
        if d.last_typed:
            d.hands.focus = "Message"  # you click there while it waits for you

    d.hands.wait_for_owner = wait
    d.dive("look for Ann")
    assert ("press", "return") not in d.hands.did and len(d.hands.asked) == 1


def test_the_journal_does_not_hold_what_was_written(desk):
    d = desk("", app="Notes", page="Courses")
    n = number(d, "Note text")
    d.brain.turns = [[f'type {n} "Dear Ann, the clinic says that it is cancer"\nend "I told Ann about the clinic."']]
    d.dive("write something to Ann")
    assert "clinic" not in str(d.log.history()) and "Write Note text" in str(d.log.history())


def test_with_a_key_held_the_same_words_twice_are_a_pause(desk):
    d = quick(desk("end"))
    talk = Talk(d)
    for _ in range(3):
        talk.partial("make the letters bigger")
        until(lambda: not d.ahead.running)
    assert until(lambda: len(d.brain.prompts) == 1, 1)


def test_an_old_look_is_not_kept_after_an_order(desk):
    d, reading, go = desk("end"), threading.Event(), threading.Event()
    commands = d.hands.commands

    def slow(screen):
        reading.set()
        go.wait(5)
        return commands(screen)

    d.hands.commands, d.menus = slow, (None, 0.0, [])
    look = threading.Thread(target=d.look_ahead)
    look.start()
    reading.wait(5)
    d.dive("open Notes")
    go.set()
    look.join()
    assert d.seen_ahead[0] is None


def test_your_own_order_is_never_dropped_without_a_word(desk):
    d = desk("nothing")
    result = d.dive("open Notes and then make the letters bigger")
    assert result.startswith("Step 2 of 2") and "I do not see how" in result and d.dives == 1


def test_the_first_problem_is_told_when_no_model_can_take_over(desk):
    d = desk("")

    def ask(*_, **__):
        raise BrainError("codex reached its limit")

    def think(*_, **__):
        ask()
        yield

    d.brain.think, d.brain.ask = think, ask
    d.helper = ""
    result = d.dive("get rid of the ad")
    assert "codex reached its limit" in result.splitlines()[0] and "Your local model did this" not in result
