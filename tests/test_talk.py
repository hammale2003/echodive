"""A sentence that is followed while it is being said."""

import threading
import time

import pytest

from echodive.core.prompts import SLIDERS
from echodive.core.question import Question
from echodive.core.screen import Element
from echodive.core.talk import NEEDS_NAME, NOT_AN_ORDER, SAY_IT, Talk
from echodive.sim import PretendDesk


@pytest.fixture
def desk(diver):
    def make(*answers, **settings):
        d = diver(list(answers), PretendDesk(), driver=settings.pop("driver", "local"), **settings)
        d.told = []
        d.on_result = d.told.append
        return d

    return make


def calm(d):
    end = time.monotonic() + 5
    while (d.todo is not None or d.busy.locked()) and time.monotonic() < end:
        time.sleep(0.005)
    return d.hands.did


def opened(d):
    return [what[1] for what in calm(d) if what[0] == "open"]


YOUTUBE = "https://www.youtube.com"


def test_each_step_starts_while_the_next_one_is_being_said(desk):
    d = desk()
    talk = Talk(d, live=True)
    talk.partial("Open")
    talk.partial("Open Chrome")
    assert opened(d) == []  # it could still be "open Chrome's settings"
    talk.partial("Open Chrome and then")
    assert opened(d) == ["Google Chrome"]
    talk.partial("Open Chrome and then YouTube, search")
    assert opened(d) == ["Google Chrome"]  # heard once: Whisper may still change its mind
    talk.partial("Open Chrome and then YouTube, search for")
    assert opened(d) == ["Google Chrome", YOUTUBE]
    talk.partial("Open Chrome and then YouTube, search for cats.")
    assert talk.final("Open Chrome and then YouTube, search for cats.") == ""
    assert opened(d) == ["Google Chrome", YOUTUBE, YOUTUBE + "/results?search_query=cats"]


@pytest.mark.parametrize(
    "said",
    [
        "Please can you open Chrome and then YouTube, search for YouTube.",  # word for word, from a real Mac
        "Ouvre Chrome puis YouTube.",
        "Can you open Chrome and YouTube?",
        "Open Chrome, YouTube.",
    ],
)
@pytest.mark.parametrize("live", [True, False])
def test_an_app_and_a_site_need_no_model(desk, said, live):
    d = desk()
    words = said.split()
    talk = Talk(d, live=live)
    for n in range(1, len(words) + 1):
        talk.partial(" ".join(words[:n]))
        calm(d)
    talk.final(said)
    assert opened(d) == ["Google Chrome", YOUTUBE] and d.brain.prompts == []


@pytest.mark.parametrize(
    "said",
    [
        "Ouvre Chrome, puis Youtube et cherche des chats.",  # as Whisper wrote it
        "Ouvre Chrome puis YouTube et cherche des chats.",
        "Ouvre Chrome, et ensuite YouTube, puis cherche des chats.",
        "Ouvre Chrome. Puis YouTube, et puis cherche des chats.",
    ],
)
def test_names_in_a_row_in_french(desk, said):
    d = desk()
    talk = Talk(d, live=True)
    for n in range(1, len(said.split()) + 1):
        talk.partial(" ".join(said.split()[:n]))
        calm(d)
    talk.final(said)
    assert opened(d) == ["Google Chrome", YOUTUBE, YOUTUBE + "/results?search_query=des+chats"]


def test_a_name_that_this_mac_does_not_know_is_left_whole(desk):
    d = desk()
    assert d.cut("open salt and pepper") == ["open salt and pepper"]
    assert d.cut("write bread and Notes") == ["write bread and Notes"]


def test_an_app_is_quit_at_once_and_without_a_question(desk):
    d = desk()
    talk = Talk(d, live=True)
    talk.partial("Quit Chrome")
    assert calm(d) == []  # it could still be "quit Chrome's download"
    talk.partial("Quit Chrome and")
    assert calm(d) == [("quit", "Google Chrome")] and d.brain.prompts == [] and d.told == ["Quit: Google Chrome"]
    talk.partial("Quit Chrome and Safari, then open Notes.")
    talk.final("Quit Chrome and Safari, then open Notes.")
    assert calm(d) == [("quit", "Google Chrome"), ("quit", "Safari"), ("open", "Notes")] and not d.hands.asked


def test_what_did_not_quit_is_told(desk):
    d = desk()
    d.hands.quit = lambda target: f"{target} was not open"
    assert d.dive("quit Notes") == "Notes was not open."

    def asks(target):
        raise RuntimeError(f"{target} is still open. It may be asking you something")

    d.hands.quit = asks
    assert d.dive("quit Notes") == "Notes is still open. It may be asking you something."


def test_a_step_that_is_not_an_opening_waits_until_whisper_is_sure(desk):
    d, given = desk(), []
    d.add = lambda steps, *_: given.extend(steps)
    said = "Click on New Note and then open Safari"
    d.brain.plans = {said: "DO Click on New Note\nAPP Safari"}
    talk = Talk(d, live=True)
    talk.partial("Click on Bill and then open")
    talk.partial(said)
    d.cut(said, think=True)  # the model has read this much of it
    talk.partial(said + " and")
    assert given == []  # cut like this once
    talk.partial(said + " and write")
    assert given == ["Click on New Note"]  # the last one may go on
    d.brain.plans[said + " and write hello."] = "DO Click on New Note\nAPP Safari\nDO write hello"
    talk.final(said + " and write hello.")
    assert given == ["Click on New Note", "open Safari", "write hello"]


def test_what_was_done_stays_done_when_the_sentence_is_read_in_another_way(desk):
    d, given = desk(), []
    d.add = lambda steps, *_: given.extend(steps)
    talk = Talk(d, live=True)
    talk.given = ["Click on New Note"]
    talk.final("Click on New Note, and write hello to Sam and to Ann.")  # one thing to do, says the model now
    assert given == ["write hello to Sam and to Ann."]


def test_with_the_keys_held_only_openings_start_early(desk):
    """While Ctrl is down, a click would be a right click."""
    d, given = desk(), []
    d.brain.plans = {"click on New Note and then open Notes": "DO click on New Note\nAPP Notes"}
    d.add = lambda steps, *_: given.extend(steps)
    talk = Talk(d)
    for _ in range(3):
        talk.partial("Open Safari, click on New Note and then open Notes")
    assert given == ["Open Safari"]
    talk.final("Open Safari, click on New Note and then open Notes")
    assert given == ["Open Safari", "click on New Note", "open Notes"]


def test_words_that_whisper_takes_back_do_nothing(desk):
    """What it really wrote for half a second of sound: the words it was given as an example."""
    d = desk()
    talk = Talk(d, live=True)
    talk.partial("Open Mail, then Notes, Safari, and")
    talk.partial("Open Chrome and then you")
    talk.partial("Open Chrome and then YouTube.")
    assert opened(d) == ["Google Chrome"]


def test_after_a_breath_the_request_goes_on(desk):
    d = desk()
    for said in ("Open Chrome.", "And then YouTube.", "And search for cats."):
        Talk(d, live=True).final(said)
    assert opened(d) == ["Google Chrome", YOUTUBE, YOUTUBE + "/results?search_query=cats"]


@pytest.mark.parametrize(
    "words",
    [
        "The weather is nice today.",
        "I told Sam to open it.",
        "Thank you.",
        "YouTube.",
        "",
        "Stop worrying about it.",
        "Passe-moi le sel.",
        "Skip school today.",
    ],
)
def test_without_a_key_only_orders_count(desk, words):
    d = desk()
    d.brain.means = dict.fromkeys(["Passe-moi le sel.", "Skip school today."], "no")  # a list of verbs is a bad judge
    talk = Talk(d, live=True)
    talk.partial(words)
    assert talk.final(words) in (NOT_AN_ORDER, "") and calm(d) == [] and not talk.given


@pytest.mark.parametrize("name", ["Echodive", "Hey, Echo Dive", "Ecodive", "Écodive", "Echo Drive", "OK Echodive"])
def test_in_a_call_its_name_is_needed(desk, name):
    d = desk()
    for said, told in (("Open Safari and then open Notes.", NEEDS_NAME), ("See you on Monday, and thanks.", "")):
        talk = Talk(d, live=True, loud=True, call=True)
        talk.partial(said)
        talk.partial(said)
        assert talk.final(said) == told and calm(d) == [] and not talk.seems_yours(said)
    talk = Talk(d, live=True, call=True)
    assert talk.seems_yours(f"So I told them. {name}, la la")
    talk.partial(f"So I told them. {name}, open Safari and")
    talk.final(f"{name}, open Safari.")
    assert opened(d) == ["Safari"]


def test_no_name_is_needed_while_a_video_plays(desk):
    d = desk()
    talk = Talk(d, live=True, loud=True)
    talk.partial("Open Safari")
    talk.partial("Open Safari and then")
    assert opened(d) == ["Safari"]  # at once, as in a quiet room
    assert talk.final("Open Safari and then open Notes.") == "" and opened(d) == ["Safari", "Notes"]
    assert not Talk(d, live=True, loud=True).seems_yours("La la la") and talk.seems_yours("Open Notes")
    d.is_for_me = None  # the rest of the sentence is yours too, and nothing is asked again
    assert talk.seems_yours("Open Notes and")


def test_the_name_is_found_while_a_video_is_talking(desk):
    d = desk()
    Talk(d, live=True, loud=True).final("and that is why you should decide today. Echodive, open Notes.")
    assert opened(d) == ["Notes"]


def test_the_name_may_be_said_in_a_quiet_room_too(desk):
    d = desk()
    Talk(d, live=True).final("Echodive, open Notes.")
    assert opened(d) == ["Notes"]


def test_stop_is_obeyed_before_the_sentence_is_over(desk):
    d = desk()
    d.stopping.clear()
    Talk(d, live=True).partial("Stop!")
    assert d.stopping.is_set()
    d.stopping.clear()
    talk = Talk(d, live=True, call=True)
    talk.partial("Stop")  # in a call this may be the start of "stop worrying"
    assert not d.stopping.is_set()
    assert talk.final("Stop.") == "Stopped." and d.stopping.is_set()


def test_a_spoken_yes_answers_the_question(diver):
    d = diver([["click 1\n"], ['type 3 "hi"\nclick 4\n'], ['done "sent" seen "Message sent"']])
    d.hands.ask = lambda question, stopping: Talk(d, live=True).final("Yes, send it.")
    assert d.dive("write to Sam") == "sent" and d.hands.sent


@pytest.mark.parametrize(
    "said, call, answer",
    [
        ("Yes.", False, True),
        ("Okay.", False, True),
        ("D'accord.", False, True),
        ("Oui, envoie.", False, True),
        ("No.", False, False),
        ("The weather is nice.", False, None),
        ("Yes.", True, None),  # in a call it is for somebody else
        ("Echodive, yes.", True, True),
    ],
)
def test_a_yes_is_enough_and_in_a_call_it_needs_the_name(desk, said, call, answer):
    d = desk()
    d.question = Question("confirm", "Send it?")
    told = Talk(d, live=True, call=call).final(said)
    assert d.question.answer is answer and (told == SAY_IT) == (answer is None and not call)


def test_orders_wait_for_their_turn(desk):
    d, gate, busy = desk(), threading.Event(), threading.Event()
    first = d.hands.open

    def slow(target):
        busy.set()
        gate.wait(5)
        first(target)

    d.hands.open = slow
    Talk(d, live=True).final("Open Safari.")
    assert busy.wait(5)
    Talk(d, live=True).final("Open Notes.")
    gate.set()
    assert opened(d) == ["Safari", "Notes"]


def slowly(d):
    """The first thing that is opened takes until `gate` is set."""
    gate, busy, first = threading.Event(), threading.Event(), d.hands.open

    def slow(target):
        busy.set()
        gate.wait(5)
        first(target)

    d.hands.open = slow
    return gate, busy


def test_a_sentence_that_fails_does_not_take_the_next_ones_with_it(desk):
    d = desk()
    gate, busy = slowly(d)
    slow = d.hands.open
    d.hands.open = lambda target: slow(target) if target != "Safari" else (busy.set(), gate.wait(5), 1 / 0)
    Talk(d, live=True).final("Open Safari and click on Nothing.")
    assert busy.wait(5)
    for said in ("The weather is nice.", "Open Notes.", "I like it.", "Open Mail and then open Notes."):
        assert Talk(d, live=True).final(said) == ""
    gate.set()
    assert opened(d) == ["Notes", "Mail", "Notes"]
    assert "went wrong" in d.told[0] or "failed" in d.told[0]
    assert d.told[1::2] == [NOT_AN_ORDER, NOT_AN_ORDER] and d.told[-1].startswith("Done, all 2 steps")


def test_stop_also_forgets_what_was_waiting(desk):
    d = desk()
    gate, busy = slowly(d)
    Talk(d, live=True).final("Open Safari.")
    assert busy.wait(5)
    Talk(d, live=True).final("Open Notes.")
    Talk(d, live=True).final("Stop.")
    gate.set()
    assert "Notes" not in opened(d)
    Talk(d, live=True).final("Open Mail.")
    assert opened(d)[-1] == "Mail"


def test_what_you_say_while_a_typed_request_is_done(desk):
    d = desk()
    gate, busy = slowly(d)
    typed = threading.Thread(target=d.dive, args=("open Safari",))
    typed.start()
    assert busy.wait(5)
    Talk(d, live=True).final("Open Notes.")
    gate.set()
    typed.join(5)
    assert opened(d) == ["Safari", "Notes"]


def test_after_a_step_that_failed_the_rest_of_the_sentence_is_dropped(desk):
    d = desk()

    def broken(target):
        raise RuntimeError("cannot open it")

    d.hands.open, good = broken, d.hands.open
    talk = Talk(d, live=True)
    for _ in range(2):
        talk.partial("Open Safari and then open Notes and")
    calm(d)
    d.hands.open = good
    talk.final("Open Safari and then open Notes and click on New Note.")
    assert calm(d) == [] and "cannot open it" in d.told[0]
    Talk(d, live=True).final("Open Notes.")  # a new sentence starts again
    assert opened(d) == ["Notes"]


def test_practice_shows_the_plan_and_touches_nothing(desk):
    d = desk(mode="practice")
    talk = Talk(d, live=True)
    for _ in range(2):
        talk.partial("Open Chrome and then YouTube and")
    talk.final("Open Chrome and then YouTube.")
    assert calm(d) == [] and "Practice mode" in d.told[0] and "2. open YouTube" in d.told[0]


def test_a_request_that_you_taught_is_done_as_a_whole(desk):
    d = desk()
    d.log.teach("open Safari and write my report", ["open Notes"])
    talk = Talk(d, live=True)
    talk.partial("Open Safari and write")
    assert calm(d) == []
    for _ in range(2):
        talk.partial("Open Safari and click on")
    assert opened(d) == ["Safari"]


def test_a_cloud_brain_gets_the_rest_in_one_piece(desk):
    d = desk(driver="codex")
    assert d.cut("open Notes, create a note, and write milk") == ["open Notes", "create a note, and write milk"]
    assert d.cut("create a note, and write milk") == ["create a note, and write milk"]


def test_with_a_cloud_brain_the_model_on_this_mac_only_says_what_opens_first(desk):
    d, said = desk(driver="codex"), "I need my notes and a new one that says milk"
    d.helper = "local"
    d.brain.plans = {said: "APP Notes\nDO a new one that says milk", "to the web please": "APP Safari"}
    assert d.cut(said, think=True) == ["open Notes", said]  # it gets your own words, all of them
    d.brain.plans[said] = "APP Mail\nDO a new one that says milk"
    d.known.forget()
    assert d.cut(said, think=True) == [said]  # you did not name that app


def test_an_app_that_was_just_opened_is_not_looked_at_in_between(desk):
    d, looks = desk(), []
    look = d.hands.look
    d.hands.look = lambda: looks.append(1) or look()
    d.dive("open Chrome and then YouTube and search for cats")
    assert len(calm(d)) == 3 and not looks


def watching(d):
    d.hands.app, d.hands.page = "Google Chrome", "https://www.youtube.com/watch?v=1 Video 1"
    d.hands.settle = lambda: None
    return d


@pytest.mark.parametrize("loud", [False, True])
def test_an_order_with_a_verb_that_no_list_has(desk, loud):
    d = watching(desk())
    d.brain.picks = {"Skip the ad": "Skip", "Embiggen": "Window > Zoom"}
    d.brain.means = {"Skip the ads.": "yes"}
    Talk(d, live=True, loud=loud).final("Skip the ads.")
    assert calm(d) == [("click", "Skip")] and d.told == ["Done: Skip"]
    Talk(d, live=True, loud=loud).final("Echodive, embiggen this.".replace("e, e", "e, E"))
    assert calm(d)[-1] == ("click", "Window > Zoom")


def test_the_slider_of_a_video_follows_you_while_it_plays(desk):
    d = watching(desk())
    d.brain.changes = {(SLIDERS, "Go to minute nine."): "A 9:00"}
    d.brain.means = {"Go to minute nine.": "yes"}
    Talk(d, live=True, loud=True).final("Go to minute nine.")
    assert calm(d) == [("set", "Seek slider", "9:00")]


def test_over_a_video_you_reach_everything(desk):
    d = watching(desk())
    d.brain.picks = {"Close": "File > Close Window", "Buy": "Buy now"}
    d.brain.means = {"Buy it.": "yes"}
    look = d.hands.look
    d.hands.look = lambda: (s := look()).elements.append(Element(70, "button", "Buy now")) or s
    Talk(d, live=True, loud=True).final("Buy it.")
    assert calm(d) and d.hands.asked  # what is risky asks first, as always
    Talk(d, live=True, loud=True).final("Close the window.")
    assert calm(d)[-1] == ("click", "File > Close Window")


def test_a_video_that_says_the_name_of_a_button_presses_nothing(desk):
    d = watching(desk())
    d.brain.picks, d.brain.means = {"skip": "Skip"}, {"You can skip this part.": "no"}
    talk = Talk(d, live=True, loud=True)
    assert talk.final("You can skip this part.") == NOT_AN_ORDER and calm(d) == []
    assert not talk.seems_yours("You can skip this part.") and Talk(d, live=True).seems_yours("You can skip this part.")
    d.is_for_me, d.deaf = lambda said: False, "The model on this Mac does not answer"
    assert talk.final("Skip it.") == d.deaf  # you hear why nothing happens, also while a video plays


def test_a_model_far_away_does_not_hear_your_conversation(desk):
    d = desk(driver="codex")
    assert Talk(d, live=True).final("The weather is nice today.") == NOT_AN_ORDER
    assert calm(d) == [] and d.brain.prompts == [] and d.told == []
