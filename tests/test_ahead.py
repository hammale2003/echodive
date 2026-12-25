"""What is done before you stop talking: looking, reading, and sending the cursor."""

import contextlib
import threading
import time

import pytest

from echodive.brains import BrainError
from echodive.core.ahead import Dropped, Known, Newest
from echodive.core.talk import Talk
from echodive.mac.watch import Watch
from echodive.sim import PretendDesk, ScriptedBrain


def until(true, seconds=2):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.005)
    return true()


def test_an_answer_is_worked_out_once():
    known, asked, go = Known(), [], threading.Event()

    def work():
        asked.append(1)
        go.wait(1)
        return "Send"

    first = threading.Thread(target=lambda: known.get("send it", work))
    first.start()
    assert until(lambda: asked) and known.ready("send it") is None
    threading.Timer(0.05, go.set).start()
    assert known.get("send it", work) == "Send" and asked == [1]  # it waited for the first one
    assert known.ready("send it") == "Send"


def test_a_failure_is_not_remembered():
    known = Known()
    with pytest.raises(ValueError):
        known.get("x", lambda: int("no number"))
    assert known.get("x", lambda: 7) == 7


def test_only_the_last_answers_are_kept():
    known = Known(most=2)
    for n in range(5):
        known.get(n, lambda n=n: n)
    assert known.ready(4) == 4 and known.ready(0) is None


def test_the_newest_job_goes_first():
    newest, done, go = Newest(), [], threading.Event()
    newest.do("first", lambda: go.wait(1) and done.append("first"))
    time.sleep(0.02)
    for n in range(5):
        newest.do(n, lambda n=n: done.append(n))
    go.set()
    assert until(lambda: len(done) == 2) and done == ["first", 4]


def test_a_job_stops_between_two_parts_when_a_newer_one_waits(capsys):
    newest, done, go = Newest(), [], threading.Event()

    def long():
        go.wait(1)
        newest.go_on()
        done.append("too late")

    newest.do("open", long)
    time.sleep(0.02)
    newest.do("open Mail", lambda: done.append("new"))
    go.set()
    assert until(lambda: done) and done == ["new"] and not capsys.readouterr().out


def test_the_same_words_again_do_not_stop_the_work_on_them():
    newest, done, go = Newest(), [], threading.Event()

    def long():
        go.wait(1)
        newest.go_on()
        done.append("first")

    newest.do("open Mail", long)
    time.sleep(0.02)
    newest.do("open Mail", lambda: done.append("again"))
    go.set()
    assert until(lambda: len(done) == 2) and done == ["first", "again"]


def test_who_waits_for_a_dropped_answer_works_it_out(shop):
    screen, stopped = shop.hands.look(), threading.Event()

    def drop():
        stopped.set()
        time.sleep(0.05)
        raise Dropped

    first = threading.Thread(target=_quiet, args=(shop, screen, drop))
    first.start()
    assert stopped.wait(1) and shop.choose("pause the film", screen).sure


def _quiet(shop, screen, drop):
    with contextlib.suppress(Dropped):
        shop.choose("pause the film", screen, drop)


@pytest.fixture
def shop(diver):
    """You look at a video, and the pretend model knows what you mean."""
    mac = PretendDesk("Google Chrome")
    mac.page = "https://www.youtube.com/watch?v=1 Video 1"
    d = diver(ScriptedBrain([[""]], {"ause the film": "Pause (k)", "lose": "File > Close Window"}), mac, driver="local")
    d.brain.means = {"pause the film": "yes", "Pause the film.": "yes", "pause the film.": "yes"}
    return d


def test_the_cursor_goes_there_while_you_talk_and_presses_at_the_end(shop):
    talk = Talk(shop, live=True)
    shop.look_ahead()
    talk.partial("pause the film")
    talk.partial("pause the film")  # the same words twice: they will not change much
    assert until(lambda: shop.hands.pointed) and shop.hands.pointed == ["Pause (k)"] and not shop.hands.did
    assert talk.ready("pause the film") and not talk.ready("pause the")
    asked = []
    shop.brain.ask = lambda *a, **k: asked.append(a)  # nothing more has to be asked
    talk.final("Pause the film.")
    assert until(lambda: shop.hands.did) and shop.hands.did == [("click", "Pause (k)")] and asked == []


def test_a_video_that_plays_does_not_undo_the_early_answer(shop):
    look, second = shop.hands.look, iter(range(100))

    def playing():
        screen = look()
        screen.texts = [f"0:{next(second):02} / 3:20"]
        return screen

    shop.hands.look = playing
    shop.look_ahead()
    shop.aim("pause the film")
    shop.look_ahead(read=False)
    assert shop.aimed("pause the film") and shop.hands.pointed == ["Pause (k)"]
    shop.brain.ask = None  # nothing more has to be asked
    assert shop.choose("Pause the film.", shop.seen_ahead[0]).element.label == "Pause (k)"


def test_the_guess_without_a_model_is_not_remembered(shop):
    ask, shop.brain.ask = shop.brain.ask, None
    said = "the film may stop here"
    shop.brain.means[said + "."] = "yes"

    def broken(*_, **__):
        raise BrainError("still starting")

    shop.brain.ask = broken
    assert not shop.is_for_me(said) and shop.cut(said, think=True) == [said]
    shop.brain.ask = ask
    assert shop.is_for_me(said)


def test_it_thinks_at_every_reading_but_shows_only_steady_words(shop):
    talk = Talk(shop, live=True)
    shop.look_ahead()
    talk.partial("pause the film")  # the first reading: Whisper may still change its mind
    assert until(lambda: shop.aimed("pause the film")) and not shop.hands.pointed
    talk.partial("pause the film", paused=True)
    assert until(lambda: shop.hands.pointed) and not shop.hands.did


def test_the_name_of_a_button_alone_moves_the_cursor_too(shop):
    shop.brain.picks["Mute"] = "Mute (m)"
    talk = Talk(shop, live=True)
    shop.look_ahead()
    talk.partial("Mute")
    time.sleep(0.05)
    assert not shop.aimed("Mute")  # one word may be the beginning of many things
    talk.partial("Mute", paused=True)
    assert until(lambda: shop.hands.pointed == ["Mute (m)"])


def test_a_sentence_that_goes_on_is_not_aimed(shop):
    talk = Talk(shop, live=True)
    shop.brain.plans = {"pause the film, then close it": "DO pause the film\nDO close it"}
    shop.look_ahead()
    for words in ("pause the film and", "open Notes", "pause the film, then close it"):
        talk.partial(words, paused=True)
    time.sleep(0.05)
    assert not shop.hands.pointed


def test_people_who_talk_do_not_move_the_cursor(shop):
    shop.look_ahead()
    shop.aim("we close the shop at seven")
    assert not shop.hands.pointed and not shop.hands.did


def test_practice_mode_points_at_nothing(shop):
    shop.cfg["mode"] = "practice"
    shop.look_ahead()
    shop.aim("pause the film")
    assert not shop.hands.pointed


def test_a_fresh_look_is_used_and_an_old_one_is_not(shop):
    looks, look = [], shop.hands.look
    shop.hands.look = lambda: looks.append(1) or look()
    shop.look_ahead()
    assert shop.glance() is shop.screen and len(looks) == 1
    shop.glance()
    assert len(looks) == 2  # the first look was used up
    shop.look_ahead()
    shop.hands.same_window = lambda screen: False
    shop.glance()
    assert len(looks) == 4


def test_a_window_that_did_not_change_keeps_its_answers(shop):
    shop.look_ahead()
    first = shop.seen_ahead[0]
    shop.look_ahead()
    assert shop.seen_ahead[0] is first
    shop.hands.app = "Notes"
    shop.look_ahead()
    assert shop.seen_ahead[0] is not first


class Diver:
    def __init__(self):
        self.on, self.busy, self.looks = True, threading.Lock(), []

    def look_ahead(self, read):
        self.looks.append(read)


def test_the_watcher_looks_only_when_something_changes_or_you_talk(monkeypatch):
    monkeypatch.setattr("echodive.mac.watch.EVERY", 0.005)
    monkeypatch.setattr("echodive.mac.watch.WHILE_YOU_TALK", 0.02)
    diver, hands = Diver(), type("Hands", (), {"signs": lambda self: self.now, "now": 1})()
    watch = Watch(diver, hands)
    watch.start()
    try:
        assert until(lambda: diver.looks == [True])
        time.sleep(0.05)
        assert len(diver.looks) == 1
        hands.now = 2
        assert until(lambda: len(diver.looks) == 2)
        with diver.busy:  # it never looks while something is being done
            hands.now = 3
            time.sleep(0.03)
            assert len(diver.looks) == 2
        assert until(lambda: len(diver.looks) == 3)
        watch.speaks(True)
        assert until(lambda: False in diver.looks)  # again and again while you talk, without the model
        watch.speaks(False)
    finally:
        watch.stop()
