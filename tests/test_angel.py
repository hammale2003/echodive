"""The guardian that warns you when somebody tries to trick you. It must be right, it must stay on this Mac, and it may
never be in your way."""

import threading
import time

import pytest

from echodive.brains import BrainError
from echodive.brains.openai import Answer
from echodive.core import tricks
from echodive.core.angel import Angel
from echodive.core.meaning import Meaning
from echodive.core.screen import Element, Screen
from echodive.mac.watch import RESTS, Watch, _rest
from echodive.sim import PretendDesk

FORM = "FROM: {}\nADDRESS: colis-suivi.top\nTO: {}\nWANTS: 1.99 €\nWHY: not the address of the post\nTRICK: {}"


class Judge:
    """Answers the three questions, and remembers which ones came."""

    def __init__(self, first="yes", form=None):
        self.first, self.form, self.asked = first, form or FORM.format("Colissimo", "the owner", "yes"), []
        self.language = ""

    def ask(self, turns, grammar="", slot=None, chances=0, most=160):
        rules, about = turns[0]["content"], turns[-1]["content"]
        kind = {tricks.TRICK: "first", tricks.TRICK_FORM: "form", tricks.CAREFUL: "warn"}[rules]
        self.asked.append(kind)
        if kind == "warn":
            self.language = about.rsplit("Warn them in ", 1)[1].rstrip(".")
        return Answer({"first": self.first, "form": self.form, "warn": "Do not pay."}[kind])


@pytest.mark.parametrize(
    "first, form, trick, asked",
    [
        ("no", None, False, ["first"]),  # nearly always, and it takes a tenth of a second
        ("yes", FORM.format("Colissimo", "the owner", "yes"), True, ["first", "form"]),
        ("yes", FORM.format("Colissimo", "the owner", "no"), False, ["first", "form"]),
        ("yes", FORM.format("a film", "nobody", "yes"), False, ["first", "form"]),  # it only tells about a trick
    ],
)
def test_it_must_say_it_twice(first, form, trick, asked):
    judge = Judge(first, form)
    assert bool(Meaning(judge).trick("App: Mail")) == trick and judge.asked == asked


def test_it_steps_aside_between_its_two_questions():
    judge = Judge()
    assert Meaning(judge).trick("App: Mail", go_on=lambda: False) is None and judge.asked == ["first"]


def mail(*texts, app="Mail", hidden=False):
    return Screen(app, 1, "Inbox", [Element(1, "button", "Reply")], list(texts), hidden=hidden)


PARCEL = "Your parcel waits. Pay 1.99 € today."


@pytest.fixture
def desk(diver):
    """Codex drives. The model on this Mac is the judge."""
    d = diver([['done "x"']], PretendDesk(), driver="codex")
    d.helper, d.on, d.judge, d.warnings = "local", True, Judge(), []
    used = d.make_brain
    d.make_brain = lambda cfg, name: d.judge if name == "local" else used(cfg, name)
    d.angel = Angel(d, d.warnings.append, lambda: "French")

    def shows(screen):
        d.seen_ahead = screen, time.monotonic()
        looked = d.angel.look(screen)
        with d.angel.working:  # it is done
            return looked

    d.shows = shows
    return d


def test_it_warns_you_once_in_your_language_and_asks_only_this_mac(desk):
    assert desk.shows(mail(PARCEL))
    assert desk.warnings == ["Do not pay."] and desk.judge.language == "French"
    assert desk.brain.prompts == []  # nothing went to the cloud
    assert not desk.shows(mail(PARCEL))  # there is nothing new
    assert desk.shows(mail(PARCEL, "Sent from my new phone, thank you"))
    assert desk.warnings == ["Do not pay."] and desk.judge.asked.count("warn") == 1


def test_somebody_else_who_tries_it_is_told_too(desk):
    desk.shows(mail(PARCEL))
    desk.judge.form = FORM.format("your bank", "the owner", "yes")
    desk.shows(mail("Give me the code that you got."))
    assert len(desk.warnings) == 2


def test_a_clock_is_nothing_new_but_a_short_message_is(desk):
    desk.judge.first = "no"
    assert desk.shows(mail(PARCEL, "10:41"))
    assert not desk.shows(mail(PARCEL, "10:42"))
    assert desk.shows(mail(PARCEL, "10:42", "tell me the code"))
    assert desk.warnings == []


def test_it_does_not_look_when_it_should_not(desk):
    assert not desk.angel.look(None)
    assert not desk.shows(mail(PARCEL, hidden=True))  # a password app
    with desk.busy:  # the model has something better to do
        assert not desk.angel.look(mail(PARCEL))
    desk.helper = ""  # only a model in the cloud
    assert not desk.shows(mail(PARCEL))
    desk.helper, desk.cfg["guard"] = "local", False
    assert not desk.shows(mail(PARCEL))
    desk.cfg["guard"], desk.on = True, False
    assert not desk.shows(mail(PARCEL))
    assert desk.judge.asked == [] and desk.brain.prompts == []


def test_when_you_talk_the_model_is_yours_and_the_window_is_read_later(desk):
    talking = [True]
    desk.angel.talking = lambda: talking[0]
    desk.shows(mail(PARCEL))
    assert desk.judge.asked == ["first"] and desk.warnings == []
    talking[0] = False
    desk.shows(mail(PARCEL))
    assert desk.warnings == ["Do not pay."]


@pytest.mark.parametrize("while_it_asks", ["first", "form"])
def test_no_warning_about_a_window_that_you_left(desk, while_it_asks):
    asked = desk.judge.ask

    def leaves(*args, **more):
        answer = asked(*args, **more)
        if desk.judge.asked[-1] == while_it_asks:
            desk.seen_ahead = mail("The weather", app="Safari"), time.monotonic()
        return answer

    desk.judge.ask = leaves
    desk.shows(mail(PARCEL))
    assert desk.warnings == []
    desk.judge.ask = asked
    desk.shows(mail(PARCEL))
    assert desk.warnings == ["Do not pay."]


def test_a_model_that_fails_stops_nothing(desk, capsys):
    def broken(*args, **more):
        raise BrainError("no room")

    works, desk.judge.ask = desk.judge.ask, broken
    desk.shows(mail(PARCEL))
    assert desk.warnings == [] and "guardian: no room" in capsys.readouterr().out
    desk.judge.ask = works
    desk.shows(mail(PARCEL))
    assert desk.warnings == ["Do not pay."]


def test_what_it_read_never_reaches_the_journal(desk, tmp_path, capsys):
    desk.shows(mail(PARCEL))
    assert "parcel" not in capsys.readouterr().out
    assert not any("parcel" in f.read_text(errors="ignore") for f in tmp_path.rglob("*") if f.is_file())


def test_a_window_is_read_when_it_is_at_rest_and_again_from_time_to_time(monkeypatch):
    monkeypatch.setattr("echodive.mac.watch.EVERY", 0.005)
    monkeypatch.setattr("echodive.mac.watch.RESTS", (0.03, 0.06))
    monkeypatch.setattr("echodive.mac.watch.AGAIN", 0.03)

    class Desk:
        on, busy, seen_ahead, looks = True, threading.Lock(), ("the window", 0.0), []

        def look_ahead(self, read):
            self.looks.append(read)

    read, d, hands = [], Desk(), type("Hands", (), {"signs": lambda self: 1})()
    watch = Watch(d, hands, lambda screen: read.append((screen, len(d.looks), watch.talking)))
    watch.start()
    try:
        end = time.monotonic() + 3
        while len(read) < 4 and time.monotonic() < end:
            time.sleep(0.005)
        assert read[0] == ("the window", 1, False)  # what was looked at already is enough the first time
        assert [looks for _, looks, _ in read[:4]] == [1, 2, 3, 4]  # and then it looks again before
        watch.speaks(True)
        time.sleep(0.02)
        before = len(read)
        time.sleep(0.1)
        assert len(read) == before  # never while you talk
    finally:
        watch.stop()


def test_it_reads_soon_then_when_a_slow_page_is_there_then_rarely():
    assert [_rest(n) for n in range(4)] == [*RESTS, RESTS[1] + 20, RESTS[1] + 40]
