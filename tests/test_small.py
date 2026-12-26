"""The small model on this Mac does the work alone: what code makes of its short answers. No app, no site and no
sentence is known in advance here: `ways`, `whom` and `changes` are what the model says."""

import pytest

from echodive.brains import BrainError
from echodive.brains.openai import Answer
from echodive.core import prompts
from echodive.core.diver import (
    ALREADY,
    NO_BUTTON,
    NO_CONVERSATION,
    NO_PLACE,
    NOT_FOUND,
    NOT_HERE,
    SOMETHING_NEW,
    Dive,
)
from echodive.core.meaning import Meaning
from echodive.core.phrases import to_open
from echodive.core.prompts import FILL, SLIDERS, TEXT
from echodive.core.screen import Element, Screen
from echodive.sim import PretendDesk, ScriptedBrain


@pytest.fixture
def small(diver):
    def make(app, page="", **model):
        brain = ScriptedBrain([["wait 0"]], {"send it": "Send"} | model.pop("picks", {}))
        brain.grammar = True  # as llama.cpp: it can answer nothing else than what is asked
        for name, value in model.items():
            setattr(brain, name, value)
        mac = PretendDesk(app)
        mac.page = page
        return diver(brain, mac, driver="local")

    return make


def theirs(name):
    return {f"open the conversation with {name}": [name]}


# to somebody
LATE = "tell Karim that I am late"


def test_a_message_goes_to_the_one_you_name(small):
    d = small("WhatsApp", whom={LATE: "Karim"}, ways=theirs("Karim"), changes={(TEXT, LATE): "I am late."})
    d.dive(LATE)
    assert d.hands.told == [("Karim Benali", "I am late.")]
    assert len(d.hands.asked) == 1 and "Karim Benali" in d.hands.asked[0]  # you see to whom, and allow it


def test_who_is_not_in_the_list_is_looked_for(small):
    said = "tell Yanis that I am late"
    d = small("WhatsApp", whom={said: "Yanis"}, ways=theirs("Yanis"), changes={(TEXT, said): "I am late."})
    d.dive(said)
    assert d.hands.did[0] == ("type", "Search", "Yanis") and d.hands.told == [("Yanis Roy", "I am late.")]
    assert "Yanis Roy" in d.hands.asked[0]


def test_nothing_is_written_to_somebody_else(small):
    said = "tell Zoe that I am late"
    d = small("WhatsApp", whom={said: "Zoe"}, changes={(TEXT, said): "I am late."})
    assert d.dive(said) == NO_CONVERSATION.format("Zoe")
    assert d.hands.did == [("type", "Search", "Zoe"), ("press", "escape")] and not d.hands.message


def test_the_conversation_that_is_open_is_not_opened_again(small):
    said = "tell Lina that I am late"
    d = small("WhatsApp", whom={said: "Lina"}, changes={(TEXT, said): "I am late."})
    d.dive(said)
    assert [what[1] for what in d.hands.did] == ["Compose message", "Send"]


def test_an_answer_is_written_and_only_sent_when_you_want_that(small):
    said = "answer that I agree"
    d = small("WhatsApp", changes={(TEXT, said): "I agree."})
    d.dive(said)
    assert d.hands.message == "I agree." and not d.hands.told
    d = small("WhatsApp", changes={(TEXT, said): "I agree."}, sends={said})
    d.dive(said)
    assert d.hands.told == [("Lina Haddad", "I agree.")] and len(d.hands.asked) == 1


def test_a_no_sends_nothing(small):
    d = small("WhatsApp", whom={LATE: "Karim"}, ways=theirs("Karim"), changes={(TEXT, LATE): "I am late."})
    d.hands.yes = False
    d.dive(LATE)
    assert not d.hands.told and d.hands.message == "I am late."


def test_an_app_behind_this_one_is_closed(small):
    d = small("Notes", "Courses", quits={"close WhatsApp?"}, picks={"close WhatsApp?": "Delete"})
    assert d.dive("Can you close WhatsApp?") == "Quit: WhatsApp"
    assert d.hands.did == [("quit", "WhatsApp")] and not d.hands.asked


def test_practice_closes_no_app(small):
    d = small("Notes", "Courses", quits={"close WhatsApp"})
    d.cfg["mode"] = "practice"
    assert "WhatsApp" in d.dive("close WhatsApp") and not d.hands.did


@pytest.mark.parametrize("said, quits", [
    ("close the chat with Lina in WhatsApp", set()),  # the model says that this is something else
    ("close Mail with WhatsApp", {"close Mail with WhatsApp"}),  # which one?
    ("close this", {"close this"}),  # no app is named
])  # fmt: skip
def test_no_other_app_is_closed(small, said, quits):
    d = small("Notes", "Courses", quits=quits)
    d.dive(said)
    assert not [what for what in d.hands.did if what[0] == "quit"]


def test_the_finder_is_always_open_so_its_window_is_closed(small):
    d = small("Finder", quits={"close the Finder"}, picks={"close the Finder": "File > Close Window"})
    d.dive("close the Finder")
    assert d.hands.did == [("click", "File > Close Window")]


def test_without_an_answer_no_app_is_closed(small):
    d = small("Notes", "Courses", quits={"close WhatsApp"})

    def broken(*_, **__):
        raise BrainError("the model has stopped")

    d.brain.ask = broken
    d.dive("close WhatsApp")
    assert not d.hands.did


def test_opening_a_conversation_writes_nothing(small):
    said = "open the conversation with Yanis"
    d = small("WhatsApp", whom={said: "Yanis"}, sought={said: "Yanis"}, ways=theirs("Yanis"))
    d.dive(said)
    assert d.hands.page == "Yanis Roy" and not d.hands.message and not d.hands.asked


# a note
BANK = "note that I have to call the bank"
NEW = {SOMETHING_NEW: ["New Note", "New Message"]}


def test_something_new_is_made_when_there_is_nothing_to_write_in(small):
    d = small("Notes", ways=NEW, changes={(TEXT, BANK): "I have to call the bank."})
    d.dive(BANK)
    assert d.hands.notes["New Note"] == "I have to call the bank."


def test_a_text_is_not_written_into_a_file(small):
    d = small("Finder", ways={BANK: ["Invoice March.pdf"]}, changes={(TEXT, BANK): "I have to call the bank."})
    assert d.dive(BANK) == NO_PLACE and not d.hands.did


@pytest.mark.parametrize("page, said, text, there", [
    ("Work", "add eggs to my Courses", "eggs", {"Courses": "lait\neggs", "Work": ""}),
    ("", "add eggs to my Courses", "eggs", {"Courses": "lait\neggs", "Work": ""}),  # nothing is open to write in
    ("Work", "write that I did the Courses", "I did the Courses.",
     {"Courses": "lait", "Work": "I did the Courses."}),
])  # fmt: skip
def test_the_note_that_you_name_is_opened_first(small, page, said, text, there):
    d = small("Notes", page=page)
    d.hands.notes["Work"] = ""

    ask = d.brain.ask

    def write(turns, *rest, **more):
        if turns[0]["content"] != TEXT:
            return ask(turns, *rest, **more)
        return Answer(f"lait\n{text}" if "lait" in turns[-1]["content"] else text)

    d.brain.ask = write
    d.dive(said)
    assert d.hands.notes == there


# a few presses away
def test_the_page_with_the_button_opens_first(small):
    said = "turn on dark mode"
    d = small("System Settings", ways={said: ["Appearance", "Dark mode"]})
    assert d.dive(said) == "I pressed “Dark mode”." and d.hands.dark
    assert [what[1] for what in d.hands.did] == ["Appearance", "Dark mode"]


def test_a_guess_never_asks_you_for_permission(small):
    said = "tidy this up"
    d = small("Notes", ways={said: ["Delete"]})
    assert d.dive(said) == NO_BUTTON and not d.hands.did and not d.hands.asked


def test_what_is_not_there_is_looked_for_where_you_are(small):
    said = "play the first video about cats"
    d = small("Google Chrome", page="https://www.youtube.com", sought={said: "cats"})
    ask = d.brain.ask

    def look(turns, *rest, **more):
        """Only when the results are there does the model find the video."""
        d.brain.picks = {said: "Video 1 about cats"} if d.hands.found == "cats" else {}
        return ask(turns, *rest, **more)

    d.brain.ask = look
    d.dive(said)
    assert d.hands.did[0] == ("open", "https://www.youtube.com/results?search_query=cats")
    assert d.hands.did[-1] == ("click", "Video 1 about cats") and "watch?v=1" in d.hands.page


def test_what_is_nowhere_is_said_and_the_search_field_is_empty_again(small):
    said = "open the chat about boats"
    d = small("WhatsApp", sought={said: "boats"})
    assert d.dive(said) == NOT_FOUND.format("boats")
    assert d.hands.did == [("type", "Search", "boats"), ("press", "escape")]


# a question
def test_a_question_about_the_window_is_answered(small):
    said, heard = "how much are the shoes?", []
    d = small("Safari", answers={said: "The blue shoes are 89 €."})
    d.on_answer = lambda text, whole: heard.append(text)
    assert d.dive(said) == "The blue shoes are 89 €." and not d.hands.did
    assert heard == ["The blue shoes are 89 €."]


def test_the_answer_is_found_while_you_still_ask(small):
    said = "how much are the shoes?"
    d = small("Safari", answers={said: "The blue shoes are 89 €."}, means={said: "yes"})
    d.look_ahead()
    d.aim(said)
    assert d.aimed("How much are the shoes?") and not d.hands.did and not d.hands.pointed
    d.cut(said, think=True)  # is it one thing or more? That was asked at the same time
    d.brain.ask = None  # nothing has to be asked any more
    assert d.dive(said) == "The blue shoes are 89 €."


def test_what_the_window_does_not_say(small):
    said = "who won the match?"
    d = small("Safari", answers={said: "nothing"})
    assert d.dive(said) == NOT_HERE and not d.hands.did


def test_a_question_without_an_answer_presses_nothing(small):
    said = "how much does the ticket cost?"
    more = {"answers": {said: "nothing"}, "changes": {(TEXT, said): "ticket"}, "sought": {said: "ticket"}}
    d = small("Notes", ways={said: ["Courses"], **NEW}, **more)
    d.comes_later = None  # and no button is waited for
    assert d.dive(said) == NOT_HERE and not d.hands.did
    d.brain.picks = {said: "Courses"}  # nor what the model only believes to be about it
    assert d.dive(said) == NOT_HERE and not d.hands.did
    d.brain.picks = {"open the courses": "Courses"}
    d.dive("open the courses")
    assert d.dive(said) == NOT_HERE and d.hands.notes == {"Courses": "lait"}  # and writes nothing in the open note
    d = small("Google Chrome", page="https://www.youtube.com", **more)
    assert d.dive(said) == NOT_HERE and not d.hands.did  # and it is no search either


def test_a_question_goes_to_what_it_names_and_reads_the_answer_there(small):
    said = "what is on the courses list?"
    d = small("Notes", picks={said: "Courses"}, answers={said: "nothing"})
    look = d.hands.look

    def looks():
        d.brain.answers = {said: "Milk." if d.hands.did else "nothing"}
        return look()

    d.hands.look = looks
    assert d.dive(said) == "Milk." and d.hands.did == [("click", "Courses")]
    assert d.hands.notes == {"Courses": "lait"}
    d = small("Notes", picks={said: "Courses"}, answers={said: "nothing"})
    assert d.dive(said) == "Done: Courses" and d.hands.did == [("click", "Courses")]  # it is open, so you can look


def test_what_a_question_opened_may_come_in_pieces(small):
    said, seen = "what is on the courses list?", []
    d = small("Notes", picks={said: "Courses"}, answers={said: "nothing"})
    look = d.hands.look

    def slow():
        screen = look()
        if d.hands.did:
            seen.append("Milk" if len(seen) > 5 else f"Loading {len(seen)}")
            screen.elements.append(Element(80, "button", seen[-1]))
            d.brain.answers = {said: "Milk." if seen[-1] == "Milk" else "nothing"}
        return screen

    d.hands.look = slow
    assert d.dive(said) == "Milk." and d.hands.did == [("click", "Courses")]


def test_a_question_waits_until_the_page_is_there(small):
    said, slow = "how many results are there?", iter([[], [], ["Loading"], ["Loading", "12 results"]])
    d = small("Google Chrome", page="https://www.youtube.com", answers={said: "nothing"})
    look = d.hands.look

    def looks():
        screen = look()
        for n, text in enumerate(next(slow, ["Loading", "12 results"])):
            screen.elements.append(Element(80 + n, "button", text))
        d.brain.answers = {said: "12." if any("12" in e.label for e in screen.elements) else "nothing"}
        return screen

    d.hands.look = looks
    assert d._one_by_one(["open YouTube", said]).endswith(" 12.")


def test_a_page_without_the_answer_is_not_waited_for_twice(small, monkeypatch):
    monkeypatch.setattr("echodive.core.diver.STILL", 0.05)
    said = "how many results are there?"
    d = small("Google Chrome", page="https://www.youtube.com", answers={said: "nothing"}, sought={said: "results"})
    waited, news = [], Dive._news
    monkeypatch.setattr(Dive, "_news", lambda self, page: waited.append(page) or news(self, page))
    assert NOT_HERE in d._one_by_one(["open YouTube", said]) and waited == [True]
    assert d.dive(said) == NOT_HERE and waited == [True]  # now the page was there before you asked
    assert d.hands.did == [("open", "https://www.youtube.com")]


# a slider
WATCH = "https://www.youtube.com/watch?v=1 Cats"
NINE = {(SLIDERS, "go to minute nine"): "A 9:00"}


def test_a_video_goes_to_the_minute_that_you_say(small):
    d = small("Google Chrome", page=WATCH, changes=NINE)
    assert "9 minutes 0 seconds" in d.dive("go to minute nine")
    assert d.hands.did == [("set", "Seek slider", "9:00")]


def test_the_cursor_goes_to_the_slider_while_you_talk_and_moves_nothing(small):
    d = small("Google Chrome", page=WATCH, changes=NINE)
    d.look_ahead()
    d.aim("go to minute nine")
    assert d.hands.pointed == ["Seek slider"] and not d.hands.did and d.aimed("Go to minute nine.")


def test_practice_moves_no_slider(small):
    d = small("Google Chrome", page=WATCH, changes=NINE)
    d.cfg["mode"] = "practice"
    assert "set" in d.dive("go to minute nine") and not d.hands.did


# a mail
ANN = "write to ann@example.com that I am late"
FILLED = {(FILL, ANN): "A changes\nB ann@example.com\nC Late", (TEXT, ANN): "Hello Ann,\n\nI am late."}


def test_a_whole_mail_from_one_sentence(small):
    d = small("Mail", changes=FILLED)
    d.hands.mail = {"To": "", "Subject": "", "Message body": ""}
    assert d.dive(ANN) == "Written: To, Subject, Message body"
    assert d.hands.mail == {"To": "ann@example.com", "Subject": "Late", "Message body": "Hello Ann,\n\nI am late."}
    assert not d.hands.sent and not d.hands.asked


def test_nobody_gave_that_address(small):
    said = "write to Ann that I am late"
    d = small("Mail", changes={(FILL, said): "A changes\nB ann@somewhere.com\nC Late", (TEXT, said): "I am late."})
    d.hands.mail = {"To": "", "Subject": "", "Message body": ""}
    d.dive(said)
    assert d.hands.mail == {"To": "", "Subject": "Late", "Message body": "I am late."}


def test_practice_writes_and_sends_nothing(small):
    d = small("Mail", changes=FILLED)
    d.hands.mail, d.cfg["mode"] = {"To": "", "Subject": "", "Message body": ""}, "practice"
    assert "would do" in d.dive(ANN) and not d.hands.did
    d = small("WhatsApp", whom={LATE: "Karim"}, ways=theirs("Karim"), changes={(TEXT, LATE): "I am late."})
    d.cfg["mode"] = "practice"
    d.dive(LATE)
    assert not d.hands.did and not d.hands.asked


SIGNED = "\n\n\nKind regards\nMourad Hammale\nEcho Company"


def test_a_letter_stands_above_the_signature_that_the_app_put_there(small):
    """macOS says that the field is full, but nobody has written in it."""
    d = small("Mail", changes=FILLED)
    d.hands.mail = {"To": "", "Subject": "", "Message body": SIGNED}
    d.dive(ANN)
    assert d.hands.mail["Message body"] == "Hello Ann,\n\nI am late." + SIGNED


def test_a_mail_is_corrected_by_voice_and_only_that_word_changes(small):
    said, mail = "make it Tuesday", "Hello Ann,\n\nCan we meet on Monday?\n\nThanks"
    changes = {(FILL, said): "A changes", (TEXT, said): mail.replace("Monday", "Tuesday")}
    d = small("Mail", changes=changes)
    d.hands.mail = {"To": "ann@example.com", "Subject": "Lunch", "Message body": mail}
    assert d.dive(said) == "Written: Message body"
    assert d.hands.did == [("replace", "Message body", "Monday?", "Tuesday?")]
    assert d.hands.mail["Message body"] == mail.replace("Monday", "Tuesday")


def test_an_app_that_lets_nobody_mark_a_part_gets_all_of_it(small):
    said, changes = (
        "make it Tuesday",
        {(FILL, "make it Tuesday"): "A changes", (TEXT, "make it Tuesday"): "On Tuesday?"},
    )
    d = small("Mail", changes=changes)
    d.hands.mail, real = {"To": "", "Subject": "", "Message body": "On Monday?"}, d.hands.replace

    def only_all(screen, el, old, new):
        if old:
            raise RuntimeError("the app does not let me mark these words")
        real(screen, el, old, new)

    d.hands.replace = only_all
    assert d.dive(said) == "Written: Message body" and d.hands.mail["Message body"] == "On Tuesday?"


def test_the_cursor_goes_to_the_letter_while_you_talk(small):
    d = small("Mail", changes=FILLED)
    d.hands.mail = {"To": "", "Subject": "", "Message body": ""}
    d.look_ahead()
    d.aim(ANN)
    assert d.hands.pointed == ["To"] and not d.hands.did and d.aimed(ANN)


def test_a_mail_that_has_to_go_out_is_shown_to_you_first(small):
    said = ANN + " and send it"
    changes = {(FILL, said): "A changes\nB ann@example.com\n> send it", (TEXT, f"{ANN} and"): "I am late."}
    d = small("Mail", changes=changes)
    d.hands.mail = {"To": "", "Subject": "", "Message body": ""}
    d.dive(said)
    assert d.hands.sent == [{"To": "ann@example.com", "Subject": "", "Message body": "I am late."}]
    assert len(d.hands.asked) == 1 and "Click “Send”" in d.hands.asked[0] and "I am late." in d.hands.asked[0]


# a search
def test_a_search_in_an_app_uses_its_own_field(small):
    d = small("Mail", plans={"search for Julie": "FIND Julie"})
    assert d.dive("search for Julie") == "Searched: Julie"
    assert d.hands.did == [("type", "Search", "Julie"), ("press", "enter")]


def test_a_line_with_that_very_name_is_what_you_look_for(small):
    d = small("WhatsApp", plans={"go to Famille": "FIND Famille"})
    d.dive("go to Famille")
    assert d.hands.did == [("click", "Famille, a photo")]


def test_without_a_field_to_search_in_it_is_a_question_for_the_web(small):
    d = small("Finder", plans={"search for cats": "FIND cats"})
    d.dive("search for cats")
    assert d.hands.did[0][0] == "open" and "cats" in d.hands.did[0][1] and "://" in d.hands.did[0][1]


# the model stops in the middle
@pytest.mark.parametrize("app, page, said, model", [
    ("WhatsApp", "", LATE, {"whom": {LATE: "Karim"}, "ways": theirs("Karim"), "changes": {(TEXT, LATE): "Late."}}),
    ("Google Chrome", WATCH, "go to minute nine", {"changes": NINE}),
    ("Mail", "", ANN, {"changes": FILLED}),
    ("Notes", "", BANK, {"ways": NEW, "changes": {(TEXT, BANK): "I have to call the bank."}}),
    ("System Settings", "", "turn on dark mode", {"ways": {"turn on dark mode": ["Appearance", "Dark mode"]}}),
    ("Safari", "", "how much is it?", {"answers": {"how much is it?": "89 €"}}),
])  # fmt: skip
def test_a_model_that_stops_answering_breaks_nothing(small, app, page, said, model):
    """At whichever question it happens: you hear that it does not answer, or it is done, and nothing is sent."""
    results = []
    for last in range(40):
        d, count = small(app, page=page, **{k: dict(v) for k, v in model.items()}), [0]
        d.hands.mail, d.hands.yes = {"To": "", "Subject": "", "Message body": ""} if app == "Mail" else None, False
        ask, think = d.brain.ask, d.brain.think

        def one_more(count=count, last=last):
            count[0] += 1
            if count[0] > last:
                raise BrainError("the model has stopped")

        d.brain.ask = lambda *a, ask=ask, one_more=one_more, **k: one_more() or ask(*a, **k)
        d.brain.think = lambda *a, think=think, one_more=one_more: one_more() or think(*a)
        results.append(d.dive(said))
        assert results[-1] and not d.hands.told and not d.hands.sent
        if count[0] <= last:
            break
    assert "the model has stopped" in results[0] and "stopped" not in results[-1] and len(results) < 40


# what is done already
def test_the_opposite_is_never_pressed(small):
    d = small("Google Chrome", page="https://www.youtube.com/watch?v=1 Cats", ways={"pause": ["Play"]})
    d.hands.playing, heard = False, []
    d.on_answer = lambda text, whole: heard.append(text)
    assert d.dive("pause") == ALREADY.format("Play (k)") and heard == [ALREADY.format("Play (k)")]
    assert not d.hands.did and not d.hands.playing


def test_the_video_that_you_asked_for_is_the_last_press(small):
    """What is new after it are more videos, and one of them could be "the video" as well."""
    said = "play the video about cats"
    d = small("Google Chrome", page="https://www.youtube.com", picks={said: "Video 1"}, ways={said: ["Video 8"]})
    d.dive(said)
    assert [what[0] for what in d.hands.did] == ["click"] and "Video 1" in d.hands.did[0][1]


def test_a_video_as_the_way_there_does_not_open_another_one(small):
    """After a guess, the same words fit the next page as well: it has a second video on the right too."""
    said = "the second one over there"
    d = small("Google Chrome", page="https://www.youtube.com", ways={said: ["Video 2", "Video 8"]})
    d.dive(said)
    assert [what[0] for what in d.hands.did] == ["click"] and "Video 2" in d.hands.did[0][1]


@pytest.mark.parametrize("button, then, presses, written", [
    ("close window", "Notes", 1, ""),  # what was behind it has a button "New Note", and nobody spoke of that
    ("close window", "Mail", 1, ""),  # or an empty letter
    ("close window", "", 2, ""),  # but the same app may ask something first
    ("Contact", "Mail", 1, "late"),  # and other buttons do open something in another app
])  # fmt: skip
def test_what_was_behind_a_window_that_is_closed_is_left_alone(small, monkeypatch, button, then, presses, written):
    said = "close the settings" if button == "close window" else "write that it is late"
    changes = {(FILL, said): "A changes\nB late\nC late", (TEXT, said): "late"}
    d = small("System Settings", ways={said: [button, "New Note", "Appearance"]}, changes=changes)
    d.hands.mail = letter = {"To": "", "Subject": "", "Message body": ""}
    look, click, pressed = d.hands.look, d.hands.click, []

    def shown():
        screen = look()
        if screen.app == "System Settings" and not pressed:
            screen.elements = [Element(99, "button", button)]
        return screen

    def press(screen, el, how="click"):
        pressed.append(el.label)
        d.hands.app = then or d.hands.app
        return click(screen, el, how)

    monkeypatch.setattr(d.hands, "look", shown)
    monkeypatch.setattr(d.hands, "click", press)
    d.dive(said)
    assert pressed == [button, "Appearance"][:presses] and letter["Message body"] == written


# without the file with sentences
def test_an_app_or_a_site_of_the_plan_needs_no_known_sentence(small, monkeypatch):
    monkeypatch.setattr("echodive.core.phrases._SAY", [])
    d = small("Finder")
    d.brain.plans = {"zeig mir Notes und dann YouTube": "APP Notes\nAPP YouTube"}
    d.dive("zeig mir Notes und dann YouTube")
    assert d.hands.did == [("open", "Notes"), ("open", "https://www.youtube.com")]
    assert d.phrases.move("open Mail") is None and d.phrases.move(to_open("Mail")).text == "Mail"


# what it writes
class Writes:
    """Says one thing after the other, and keeps the rules for each answer."""

    def __init__(self, *answers):
        self.answers, self.rules = list(answers), []

    def ask(self, turns, grammar="", slot=None, chances=0, most=160):
        if turns[0]["content"] == prompts.WHOM:
            return Answer("Paul")
        self.rules.append(grammar)
        return Answer(self.answers.pop(0))


def test_the_order_itself_is_no_message():
    brain = Writes("Dis à Paul que le train est là.", "Le train est là.")
    assert Meaning(brain).text("dis à Paul que le train est là", "Message") == "Le train est là."
    assert brain.rules[0] == "" and brain.rules[1].startswith("root ::= [^dD ")


def test_two_words_that_you_said_as_one_stay_one():
    assert Meaning(Writes("Je arrive à midi.")).text("dis-lui que j'arrive à midi", "Message") == "J'arrive à midi."
    assert Meaning(Writes("Je pars.")).text("dis-lui que je pars", "Message") == "Je pars."


@pytest.mark.parametrize("then, left", [("> send it", "send it"), ("> tell Ann", ""), ("> print it", "")])
def test_what_comes_after_the_writing_is_said_after_it(then, left):
    said, body = "tell Ann that I am late, then send it", Element(1, "textarea", "Body")
    assert Meaning(Writes(f"A changes\n{then}")).written(said, [(body, "")]) == ([(body, None)], left)


# what it reads
def test_a_window_is_read_without_passwords_and_menus():
    screen = Screen("Safari", elements=[
        Element(1, "menu", "File"), Element(2, "textfield", "Password", "1234", secure=True),
        Element(3, "textfield", "Name", "Ann"), Element(4, "link", "Prices"), Element(5, "link", "Prices"),
    ], texts=["Open until six"])  # fmt: skip
    assert screen.read(1000) == "Password\nName = Ann\nPrices\nOpen until six"
    assert len(screen.read(20)) <= 22
