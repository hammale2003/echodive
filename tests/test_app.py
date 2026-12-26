"""The menu bar app with a pretend menu: every item and shortcut is wired to something real."""

import sys
import time
import types
from pathlib import Path

import fake_voice
import pytest
from test_mac import forget, hands, world  # noqa: F401  (fixtures)

from echodive.brains.engine import ModelFile
from echodive.config import defaults
from echodive.core.choose import NOT_AN_ORDER
from echodive.core.question import Question
from echodive.core.screen import Element, Screen


class Item(dict):
    def __init__(self, title, callback=None):
        super().__init__()
        self.title, self.callback, self.state = title, callback, 0

    def add(self, item):
        self[item.title] = item

    def update(self, items):
        for item in items:
            self.add(item)

    def press(self):
        self.callback(self)


class RumpsApp:
    def __init__(self, name, icon=None, template=None, quit_button=None):
        self.icon, self.title = icon, None


class Cursor:
    """Remembers what it was asked to show."""

    def __init__(self):
        self.shown = []

    def __getattr__(self, name):
        return lambda *args, **more: self.shown.append((name, *args)) or 0.0

    def names(self):
        return [name for name, *_ in self.shown]


@pytest.fixture
def app(world, monkeypatch):  # noqa: F811
    rumps = types.ModuleType("rumps")
    rumps.App, rumps.MenuItem = RumpsApp, Item
    rumps.Timer = lambda fn, every: types.SimpleNamespace(start=lambda: None)
    overlay = types.ModuleType("echodive.ui.overlay")
    pill = types.SimpleNamespace(text="", show=lambda text: setattr(pill, "text", text))
    overlay.Halo, overlay.Pill = Cursor, lambda: pill
    button = types.ModuleType("echodive.ui.button")

    class Round:
        def __init__(self, pressed):
            self.pressed, self.on = pressed, None

        def show(self, on):
            self.on = on

    button.Button = Round
    card = types.ModuleType("echodive.ui.card")
    card.Card = Cursor
    pretend = {"overlay": overlay, "button": button, "card": card}
    monkeypatch.setitem(sys.modules, "rumps", rumps)
    for name, module in pretend.items():
        monkeypatch.setitem(sys.modules, f"echodive.ui.{name}", module)
    monkeypatch.delitem(sys.modules, "echodive.ui.app", raising=False)
    from echodive.ui import app as ui

    monkeypatch.setattr(ui, "load", defaults)
    monkeypatch.setattr(ui.App, "warm_up", lambda self: warmed.append(self.cfg["brain"]))
    monkeypatch.setattr(ui, "remember", lambda *a: saved.append(a))
    monkeypatch.setattr(ui.engine, "files", lambda: [ModelFile("Qwen-test", Path("/x"), 2 * 10**9)])
    monkeypatch.setattr(ui.engine, "program", lambda: None)  # never a real model
    watched = types.SimpleNamespace(start=lambda: None, stop=lambda: None, speaks=lambda yes: None)
    monkeypatch.setattr(ui, "Watch", lambda *_: watched)
    monkeypatch.setattr(ui.Listener, "start", lambda self: True)
    monkeypatch.setattr(ui.dialogs, "notify", lambda text: said.append(text))
    monkeypatch.setattr(ui.sounds, "hush", lambda: None)  # never the real sound of this Mac
    said, warmed, saved = [], [], []
    monkeypatch.setattr(ui, "load_voice", lambda cfg: Ear())
    a = ui.App()
    a.ui, a.rumps, a.told, a.warmed, a.saved = ui, ui.rumps, said, warmed, saved
    a.items = {i.title: i for i in a.menu if i is not None}
    yield a
    a.phone.stop()
    a.server.shutdown()
    ui.bridge.SOCK.unlink(missing_ok=True)
    sys.modules.pop("echodive.ui.app", None)


def test_the_switch(app):
    app.shortcut("switch")
    app.refresh(None)
    assert app.diver.on and app.icon.endswith("on.png") and app.switch_item.title.startswith("Switch off")
    app.items["Switch on"].press()
    app.refresh(None)
    assert not app.diver.on and app.icon.endswith("off.png")


def test_its_questions_come_on_a_card(app):
    app.hands.card.works, question = True, Question("confirm", "Send?")
    question.put(True)
    app.hands.ask(question, app.diver.stopping)
    assert app.hands.card.names() == ["ask", "close"]


def test_the_voice_knows_the_names_on_the_screen(app, monkeypatch):
    monkeypatch.setattr(app.ui.apps, "running", lambda: ["WhatsApp"])
    assert app.voice.names() == ["WhatsApp"]
    rows = [Element(n, "row", f"Friend {n}") for n in range(50)]
    around = [
        Element(90, "button", "Call"),
        Element(91, "textarea", "Message", "secret"),
        Element(92, "button", "Call"),
    ]
    app.diver.screen = Screen("WhatsApp", 1, "Oumaima", [*around, *rows])
    names = app.voice.names()
    assert names[:2] == ["Oumaima", "Friend 0"] and names[-2:] == ["Call", "WhatsApp"] and len(names) <= 33
    app.diver.screen = Screen("1Password", 1, hidden=True)
    assert app.voice.names() == ["WhatsApp"]


def spoken():
    last = fake_voice.Synthesizer.last
    return [text for text, _ in last.said if text != "STOP"] if last else []


@pytest.fixture
def quiet_room(app, monkeypatch):
    fake_voice.Synthesizer.last = None
    monkeypatch.setattr(app.ui.sounds, "in_a_call", lambda: False)
    return app


def test_a_single_order_is_told_once(app, capsys):
    app.diver.todo = ["open Notes"]
    app._step_done("open Notes", True)
    assert capsys.readouterr().out == ""  # the result says it: "Opened: Notes"
    app._step_done("open Notes", False)
    app.diver.todo = ["open Notes", "write hello"]
    app._step_done("open Notes", True)
    assert capsys.readouterr().out == "Not done: open Notes\nDone: open Notes\n"


def test_it_says_what_you_asked_to_know(quiet_room):
    app = quiet_room
    app.diver.on_answer("It is by Blender. And it", False)
    app.diver.on_answer("It is by Blender. And it is free.", True)
    assert spoken() == ["It is by Blender.", "And it is free."]
    app.result = "Done: Pause"
    app.refresh(None)
    assert len(spoken()) == 2  # you see that yourself
    app.shortcut("quiet")
    assert not app.speaker.busy


def test_it_says_everything_when_you_want_that(quiet_room):
    app = quiet_room
    app.items["Settings"]["Say out loud"]["Everything"].press()
    assert app.saved[-1] == ("talk", "everything", None)
    app.result = "Done: Pause"
    app.refresh(None)
    app.diver.on_answer("It is by Blender.", True)
    app.result = "It is by Blender."
    app.refresh(None)
    assert spoken() == ["Done: Pause", "It is by Blender."]  # and not twice


def test_it_is_quiet_when_it_should_be(quiet_room, monkeypatch):
    app = quiet_room
    app.words = "open the"  # you are talking
    app.diver.on_answer("It is by Blender.", True)
    app.words = ""
    monkeypatch.setattr(app.ui.sounds, "in_a_call", lambda: True)
    app.diver.on_answer("It is by Blender.", True)
    monkeypatch.setattr(app.ui.sounds, "in_a_call", lambda: False)
    app.items["Settings"]["Say out loud"]["Never"].press()
    app.diver.on_answer("It is by Blender.", True)
    assert spoken() == []


def test_it_asks_out_loud_while_you_talk_to_it(quiet_room):
    app, question = quiet_room, Question("confirm", "Click “Send”", {"what": "Click “Send”", "app": "Mail"})
    app.diver.on_question(question)
    assert spoken() == []  # you clicked, so you look at the screen
    app.live = types.SimpleNamespace(on=True, stop=lambda: None)
    app.diver.on_question(question)
    assert spoken() == ["Click Send, in Mail?"]
    app.diver.on_question(None)
    assert not app.speaker.busy
    app.live = None


def test_a_lesson_from_the_menu(app):
    app.items["Switch on"].press()
    lesson = app.items["Teach by showing"]
    lesson.press()
    app.refresh(None)
    assert lesson.title == "Finish the lesson" and app.listener.witness and app.pill.text == "watching you"
    app.shortcut("stop")
    app.refresh(None)
    assert lesson.title == "Teach by showing" and app.listener.witness is None
    lesson.press()
    lesson.press()
    end = time.monotonic() + 3
    while time.monotonic() < end and "did not see" not in str(app.result):
        pass
    assert "did not see" in app.result


def test_settings(app, monkeypatch):
    monkeypatch.setattr(app.ui.brains, "missing", lambda cfg, name: "")
    deep = app.items["Settings"]["Deep brain when stuck"]
    deep["claude"].press()
    assert app.cfg["deep"] == "claude" and deep["claude"].state and not deep["nobody"].state
    deep["nobody"].press()
    assert app.cfg["deep"] == ""
    app.items["Practice mode (touch nothing)"].press()
    assert app.diver.acting


def test_the_phone(app, monkeypatch):
    monkeypatch.setattr("echodive.links.phone.my_address", lambda: "127.0.0.1")
    item = app.items["Use my phone as a remote"]
    item.press()
    assert app.phone.on and item.state
    item.press()
    assert not app.phone.on and not item.state


def test_results_are_shown(app):
    app.result = "Learned"
    app.refresh(None)
    assert app.told == ["Learned"] and app.result is None


def test_without_permission_it_says_where_to_go(app):
    app.ready = False
    app.items["Switch on"].press()
    assert not app.diver.on and "Privacy & Security >" in app.result and "Cmd+Q" in app.result


def test_a_brain_that_needs_a_key_asks_for_it(app, monkeypatch):
    keys, answer = [], types.SimpleNamespace(clicked=0, text=" sk-test-123 ")
    app.rumps.Window = lambda *a, **k: types.SimpleNamespace(run=lambda: answer)
    monkeypatch.setattr(app.ui.brains, "missing", lambda cfg, name: "needs a key")
    monkeypatch.setattr(app.ui.brains.base, "store_key", lambda name, key: keys.append((name, key)))
    driver = app.items["Settings"]["Driver"]
    driver["deepseek"].press()
    assert app.cfg["brain"] == "local" and driver["local"].state and not app.saved  # cancelled
    answer.clicked = 1
    driver["deepseek"].press()
    assert keys == [("deepseek", "sk-test-123")] and app.cfg["brain"] == "deepseek"
    assert driver["deepseek"].state and not driver["local"].state and app.saved == [("brain", "deepseek", None)]


def test_choosing_a_model_file(app):
    app.warmed.clear()
    menu = app.items["Settings"]["Local model"]
    assert menu["Choose by itself"].state
    menu["Qwen-test  (2.0 GB)"].press()
    assert app.cfg["brains"]["local"]["file"] == "Qwen-test" and app.warmed == ["local"]
    assert app.saved == [("file", "Qwen-test", "local")] and not menu["Choose by itself"].state


def test_a_result_stays_visible_for_a_moment(app):
    app.result = "Practice mode\nmore"
    app.refresh(None)
    assert app.pill.text == "Practice mode"
    for _ in range(app.ui.READING_TIME):
        app.refresh(None)
    assert app.pill.text == ""


def test_a_request_while_off_offers_to_switch_on(app):
    app.rumps.alert = lambda *a, **k: 0
    app.items["Tell Echodive…"].press()
    assert not app.diver.on
    app.rumps.alert = lambda *a, **k: 1
    app.rumps.Window = lambda *a, **k: types.SimpleNamespace(run=lambda: types.SimpleNamespace(clicked=0, text=""))
    app.items["Tell Echodive…"].press()
    assert app.diver.on


class Ear:
    """A pretend microphone that hears one sentence."""

    said = "ouvre Notes"

    def start(self, on_partial):
        self.on = True

    def finish(self):
        return self.said


def calm(app):
    end = time.monotonic() + 5
    while (app.diver.todo is not None or app.diver.busy.locked()) and time.monotonic() < end:
        time.sleep(0.005)


def test_talking(app, monkeypatch):
    app.voice = None
    app.shortcut("talk_start")
    assert "bash install.sh voice" in app.result
    app.voice = Ear()
    app.shortcut("talk_start")
    assert "Echodive is off" in app.result and "round button" in app.result
    app.diver.switch(True)
    app.shortcut("talk_start")
    assert app.diver.status == "listening"
    app._partly("ouvre No")
    app.refresh(None)
    assert app.pill.text == "“ouvre No”"  # your words, while you say them
    asked, app.result, app.said_until = [], None, 0
    work = lambda todo, *_: asked.append(todo) or app.refresh(None) or "done"  # noqa: E731
    monkeypatch.setattr(app.diver, "_one_by_one", work)
    app.shortcut("talk_end")
    calm(app)
    assert asked == [["ouvre Notes"]] and "“ouvre Notes”" in app.pill.text and app.result == "done"
    app.refresh(None)
    assert app.diver.status == "ready" and app.heard == ""


class PretendLive:
    def __init__(self, voice, begin, on_words, on_end, is_loud, microphone=None, on_level=None, own=None):
        self.begin, self.on_words, self.on_end, self.on, self.process = begin, on_words, on_end, True, (1,)
        self.on_level, self.is_loud = on_level, is_loud

    def start(self):
        return self

    def stop(self):
        self.on = False

    def say(self, words):
        talk = self.begin()
        self.on_words(words)
        talk.partial(words)
        self.on_end(words, talk.final(words))


@pytest.fixture
def live(app, monkeypatch):
    monkeypatch.setattr(app.ui, "load_live", PretendLive)
    monkeypatch.setattr(app.ui.sounds, "who_talks", lambda: app.plays)
    monkeypatch.setattr(app.ui.sounds, "who_calls", lambda mine=(): app.calls)
    app.voice, app.plays, app.calls, app.cfg["mode"], app.orders = Ear(), "", "", "act", []
    monkeypatch.setattr(app.diver, "_one_by_one", lambda todo, *_: app.orders.extend(todo) or "done")
    app.items[app.ui.LIVE].press()
    app.refresh(None)
    return app


def test_talking_without_a_key(live):
    app = live
    assert app.diver.on and app.live.on and app.pill.text == "Listening" and app.live_item.state
    app.live.say("Ouvre Notes.")
    calm(app)
    assert app.orders == ["Ouvre Notes"] and app.result == "done"
    app.refresh(None)
    assert app.pill.text == "done" and app.told == []  # the pill says it, so no notification
    app.diver._one_by_one = lambda todo, *_: NOT_AN_ORDER  # the model decides
    app.live.say("Il fait beau.")
    calm(app)
    app.refresh(None)
    assert app.pill.text == "“Il fait beau.”: not an order" and app.told == [] and len(app.orders) == 1
    app.shortcut("talk_start")
    assert not app.voice.__dict__.get("on")  # it hears you already
    app.shortcut("live")
    app.refresh(None)
    assert app.live is None and not app.live_item.state


def test_the_open_microphone_goes_off(live):
    app, first = live, live.live
    first.say("Stop listening.")
    app.refresh(None)
    assert not first.on and app.live is None and "voice is off" in app.pill.text and app.orders == []
    app.shortcut("live")
    second = app.live
    app.toggle()  # Echodive itself goes off
    app.refresh(None)
    assert not second.on and app.live is None


def test_one_click_and_it_keeps_listening(app, monkeypatch):
    monkeypatch.setattr(app.ui, "load_live", PretendLive)
    monkeypatch.setattr(app.ui.sounds, "programs", lambda: [])
    app.orders = []
    monkeypatch.setattr(app.diver, "_one_by_one", lambda todo, *_: app.orders.extend(todo) or "done")
    app.refresh(None)
    assert app.button.on is False and not app.diver.on
    app.button.pressed()  # Echodive was off: one click does it all
    app.refresh(None)
    assert app.button.on and app.diver.on and app.live_item.state
    for said in ("Open Chrome.", "Search for cats", "Open the first video", "Ouvre Notes"):
        app.live.say(said)
        calm(app)
        app.refresh(None)
        assert app.button.on  # nothing to press between two orders
    assert app.orders == ["Open Chrome", "Search for cats", "Open the first video", "Ouvre Notes"]
    app.button.pressed()
    app.refresh(None)
    assert app.button.on is False and app.live is None and app.diver.on


def test_nobody_is_heard_while_the_mac_is_locked(live, monkeypatch):
    monkeypatch.setattr(live.ui.permission, "locked", lambda: True)
    for _ in range(9):
        live.refresh(None)
    assert live.live is None and not live.button.on and "locked" in live.pill.text


def test_while_music_plays_you_just_talk(live):
    app = live
    app.plays = "Music"
    app.live.say("Open Safari.")
    calm(app)
    assert app.loud == "Music" and app.orders == ["Open Safari"]
    app._hears("Open Notes")
    app.refresh(None)
    assert app.pill.text == "“Open Notes”"
    app.said_until = 0
    app._begin()
    app._hears("La la la")  # the song
    app.refresh(None)
    assert app.pill.text == "Listening"
    app.live.say("La la la.")
    app.refresh(None)
    assert app.pill.text == "Listening" and len(app.orders) == 1


def test_only_a_call_needs_the_name(live):
    app = live
    app.calls = "Zoom"
    app.refresh(None)
    app.live.say("Open Safari.")
    app.refresh(None)
    assert app.orders == [] and app.pill.text == "“Open Safari.”: say “Echodive” first"
    assert app.live.is_loud()  # it takes the voice that is closest, also when macOS does not know that the others talk
    app.said_until = 0
    app.refresh(None)
    assert app.pill.text == "In a call (Zoom): say “Echodive” first"
    app.live.say("Echodive, open Safari.")
    calm(app)
    assert app.orders == ["open Safari"]
    app.diver.question = types.SimpleNamespace(kind="confirm", short="Click “Send”")
    assert "Echodive, yes" in app._now(True, "")
    app.calls = ""
    app._listen_around()
    assert app._now(True, "") == "Say “yes” or “no”"


def test_only_noise(app, monkeypatch):
    monkeypatch.setattr(app.ui.threading, "Thread", lambda target, daemon: types.SimpleNamespace(start=target))
    app.voice, app.result = Ear(), None
    app.diver.switch(True)
    for app.voice.said in ("", "Thank you."):
        app.shortcut("talk_start")
        app.shortcut("talk_end")
        assert app.diver.status == "ready"


@pytest.mark.parametrize("after", ["talk_end", "stop", "switch"])
def test_the_mac_is_silent_while_you_hold_the_keys(app, monkeypatch, after):
    sound = []
    monkeypatch.setattr(app.ui.sounds, "hush", lambda: sound.append("off") or (lambda: sound.append("on")))
    app.voice = types.SimpleNamespace(start=lambda partly: sound.append("microphone"), finish=lambda: "")
    app.shortcut("switch")
    app.shortcut("talk_start")
    assert sound == ["microphone", "off"]
    app.shortcut(after)
    app.shortcut("talk_end")
    assert sound == ["microphone", "off", "on"]  # once, whatever you do next


def test_the_cursor_shows_that_it_hears_you_and_how_it_ended(live):
    app = live
    app.live.on_level(0.6)
    assert app.halo.shown == [("listens", 0.6, "")]
    app.diver._one_by_one = lambda todo, *_: NOT_AN_ORDER
    app.live.say("Il fait beau.")
    calm(app)
    assert app.halo.names()[-1] == "hide"  # nothing stays on the screen for what was not an order
    app.diver.latest = types.SimpleNamespace(reached_goal=True, saw_nothing=False, told=[], says="")
    app._show("Done: Send")
    assert app.halo.names()[-1] == "done"
    app.diver.latest.saw_nothing = True
    app._show("I pressed “Send”. I see no change in the window.")
    assert app.halo.names()[-1] == "hide"  # no green check for something that nobody saw
    app.diver.latest.reached_goal = app.diver.latest.saw_nothing = False
    app._show("I got stuck.")
    assert app.halo.names()[-1] == "fails"


def test_after_stop_the_cursor_does_not_stay_on_a_button(live):
    live.live.say("Stop.")
    assert live.halo.names()[-1] == "hide"
    live.diver.question = types.SimpleNamespace(kind="confirm", short="Click “Send”")
    live.halo.shown.clear()
    live._heard("Perhaps.", "Say “yes” or “no”.")
    assert live.halo.shown == []  # the question is still open, and the cursor asks it


def test_the_voice_of_a_video_does_not_move_the_cursor(live):
    live.loud = "Safari"
    live.live.on_level(0.6)
    assert live.halo.shown == []
    live.words = "open Notes"  # but your words do
    live.live.on_level(0.6)
    assert live.halo.shown == [("listens", 0.6, "open Notes")]


def test_practice_mode_never_shows_a_green_check(live):
    live.cfg["mode"] = "practice"
    live.diver.latest = types.SimpleNamespace(reached_goal=True, saw_nothing=False, told=[], says="")
    live._show("would do: click Send")
    assert live.halo.names() == ["hide"]


def test_your_guardian_warns_with_words_and_a_voice(app, monkeypatch):
    said = []
    monkeypatch.setattr(app.speaker, "say", lambda text, like="": said.append(text))
    monkeypatch.setattr(app.ui.sounds, "in_a_call", lambda: False)
    app._warns("Do not pay.")
    assert ("warns", "Do not pay.") in app.halo.shown and said == ["Do not pay."] and app.result == "Do not pay."
    monkeypatch.setattr(app.ui.sounds, "in_a_call", lambda: True)  # the others need not hear it
    app._warns("Do not sign in.")
    assert app.halo.shown[-1] == ("warns", "Do not sign in.") and said == ["Do not pay."]


def test_your_guardian_can_be_sent_away(app):
    settings = {i.title: i for i in app.items["Settings"].values()}
    item = settings[app.ui.GUARD]
    assert item.state and app.cfg["guard"]
    item.press()
    assert not item.state and not app.cfg["guard"] and app.saved[-1][:2] == ("guard", False)
