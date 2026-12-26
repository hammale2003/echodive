"""Echodive talks: what it says, in which language, and how it hears you over its own voice."""

import time

import pytest
from fake_voice import Synthesizer, Voices, _voice

pytest.importorskip("objc")  # the voice of macOS

from echodive.core.echo import overlaps, without
from echodive.core.question import Question
from echodive.core.talk import SAY_IT, Talk
from echodive.mac import speech
from echodive.mac.speech import Speaker, aloud, language, language_name, voice

VIDEO = "This video was made by the Blender Foundation. It came out in 2008, and it is free for everybody."
MAIL = "Le mail de Julie parle du devis. Elle demande si tu peux répondre avant vendredi."


def said():
    return [text for text, _ in Synthesizer.last.said]


def test_the_voice_follows_the_language_of_the_answer():
    assert language("Le mail est court.") == "fr" and language("It is short.") == "en"
    assert language("Blender Foundation", "qui a fait la vidéo ?") == "fr"  # too short to tell, so as you asked
    assert language("Blender") == ""
    assert language_name("Le mail est court.") == "French" and language_name("Blender") == ""  # for the small model
    assert voice("fr").name() == "Thomas" and voice("zz") is None


def test_a_better_voice_is_taken_but_never_a_robot(monkeypatch):
    assert voice("en").name() == "Samantha"
    monkeypatch.setattr(Voices, "known", [*Voices.known, _voice("Ava", "en-US", 3)])
    assert voice("en").name() == "Ava"


def test_nobody_wants_to_hear_an_address():
    assert aloud("See “https://www.youtube.com/watch?v=1” and **this**") == "See youtube.com and this"


def test_a_long_answer_is_said_while_it_is_written():
    s = Speaker()
    s.follow("The first sent", over=False)
    assert s.text == "" and not s.busy  # half a sentence would sound like one
    s.follow("The first sentence. The sec", over=False)
    assert said() == ["The first sentence."] and s.busy
    s.follow("The first sentence. The second one. And", over=False)
    s.follow("The first sentence. The second one. And the last", over=True)
    assert said() == ["The first sentence.", "The second one.", "And the last"]
    s.follow("The first sentence. The second one. And the last", over=True)
    assert len(said()) == 3  # it is complete already


def test_another_answer_takes_the_place_of_the_old_one():
    s = Speaker()
    s.say("The first.")
    s.follow("Another one is here.")
    assert said() == ["The first.", "STOP", "Another one is here."] and s.text == "Another one is here."


def test_what_it_said_a_moment_ago_is_still_in_the_room(monkeypatch):
    s = Speaker()
    s.say("The first.")
    assert s.busy and s.recent() == "The first."
    s.stop()
    assert not s.busy and s.recent() == "The first."
    monkeypatch.setattr(speech, "FADES", 0.01)
    time.sleep(0.02)
    assert s.recent() == ""


def test_it_is_quiet_while_you_talk_and_then_goes_on(monkeypatch):
    s = Speaker()
    s.pause()
    s.go_on()  # it says nothing, so there is nothing to interrupt
    s.say("The first.")
    assert s.loud
    s.pause()
    assert s.busy and not s.loud and s.recent() == "The first."
    s.go_on()
    assert s.loud and said() == ["The first.", "PAUSE", "GO ON"]
    s.go_on()
    assert len(said()) == 3
    s.pause()
    s.stop()
    s.go_on()
    assert not s.busy and said()[3:] == ["PAUSE", "STOP"]
    monkeypatch.setattr(speech, "PATIENCE", -1)
    s.say("The second.")
    s.pause()
    s.go_on()
    assert not s.busy  # you talked for so long that nobody remembers what it was about


@pytest.mark.parametrize(
    "own, heard, yours",
    [
        (VIDEO, "This video was made by the Blender Foundation.", ""),
        (VIDEO, "this video was made by the blunder foundation", ""),
        (VIDEO, "It came out in 2008 and it's free for everybody", ""),
        (VIDEO, "This video was made by stop", "stop"),
        (VIDEO, "made by the Blender open the second one", "open the second one"),
        (VIDEO, "open the second one", "open the second one"),  # "the second" is in both by chance
        (VIDEO, "Stop.", "Stop."),
        (MAIL, "Le mel de juli parle du devi", ""),
        (MAIL, "elle demande si tu peux arrête", "arrête"),
        (
            MAIL,
            "Le mail de Julie parle du devis ouvre YouTube et cherche des chats",
            "ouvre YouTube et cherche des chats",
        ),
    ],
)
def test_the_microphone_also_hears_echodive(own, heard, yours):
    assert without(own, heard) == yours


class Room:
    """A pretend voice that is talking now."""

    loud = True

    def __init__(self, text):
        self.text, self.busy = text, True

    def recent(self):
        return self.text

    def stop(self):
        self.busy = False


def test_you_can_talk_over_it(diver):
    room = Room(VIDEO)
    talk = Talk(diver([[""]]), live=True, voice=room)
    assert talk.yours("this video was made by") == "" and room.busy
    assert talk.yours("this video was made by the blog") == "" and room.busy  # half a word of its own
    room.loud = False  # you talk, so it waits
    assert talk.yours("this video was made by the what do you think") == "what do you think" and room.busy
    assert talk.yours("this video was made by the open the second one") == "open the second one" and not room.busy
    room.text = ""  # it is quiet now, but this sentence still begins with its words
    assert talk.yours("this video was made by the open the second one please") == "open the second one please"


def test_it_never_answers_its_own_question(diver):
    d = diver([[""]])
    d.question = question = Question("confirm", "Click “Send”", {"what": "Click “Send”", "app": "Mail"})
    talk = Talk(d, live=True, voice=Room("Click Send, in Mail?"))
    assert talk.yours("click send in mail") == "" and talk.final("") == ""
    talk.yours("click send in mail click it")
    assert talk.final("click it") == SAY_IT and question.answer is None  # "click" may still be its own word
    assert talk.final("yes, do it") == "" and question.answer is True


def test_two_words_in_common():
    assert overlaps("Click Send, in Mail?", "click on it") and not overlaps("Click Send, in Mail?", "yes, do it")
