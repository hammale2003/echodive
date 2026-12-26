"""The menu bar app. Only the timer and menu clicks touch the interface."""

import subprocess
import threading
from importlib.resources import files

import rumps

from .. import brains
from ..brains import engine
from ..brains.command import READY
from ..config import HOME, ConfigError, load, remember
from ..core import prompts
from ..core.angel import Angel
from ..core.choose import NOT_FOR_US
from ..core.diver import Diver
from ..core.spoken import heard
from ..core.talk import NEEDS_NAME, NOT_AN_ORDER, Talk
from ..links import bridge
from ..links.phone import Phone, qr
from ..mac import apps, ax, dialogs, eyes, permission, sounds, speech
from ..mac.hands import MacHands
from ..mac.listener import Listener
from ..mac.speech import Speaker
from ..mac.watch import Watch
from ..mac.witness import Witness
from . import NO_VOICE, load_live, load_voice
from .button import Button
from .card import Card
from .overlay import Halo, Pill

TALK = "Hold Ctrl+Option and talk"
LIVE = "Keep listening   (or click the round button)"
HOW_TO_TALK = "Click the round button and talk: open Notes, create a note, and write milk. Click again to stop."
OFF = "Echodive is off. Click the round button and talk."
TEACH, FINISH = "Teach by showing", "Finish the lesson"
SEE = "Look at the window as a picture too"
GUARD = "Warn me of tricks and fake messages"
ALLOW_PICTURES = "Echodive reads the text of your windows. To let it see pictures, drawings and videos too: "
BY_ITSELF = "Choose by itself"
TALKS = {"Answers and questions": "answers", "Everything": "everything", "Never": "never"}
TICK = 0.15  # seconds
READING_TIME = 40  # ticks of the timer: about 6 seconds


def icon(name):
    return str(files(__package__) / "icons" / f"{name}.png")


class App(rumps.App):
    def __init__(self):
        super().__init__("Echodive", icon=icon("off"), template=True, quit_button=None)
        self.cfg = load()
        self.halo = Halo() if self.cfg["halo"] else None
        self.hands = MacHands(self.cfg, self.halo)
        self.hands.card = Card()
        self.diver = Diver(self.cfg, self.hands)
        self.angel = Angel(
            self.diver,
            self._warns,
            language=lambda: self.hands.language(self.heard) or speech.yours(),
            talking=lambda: self.watch.talking,
        )
        self.watch = Watch(self.diver, self.hands, self.angel.look)
        self.voice = load_voice(self.cfg)
        if self.voice:
            self.voice.names = self._names
        self.server = bridge.serve(self.diver)
        self.phone = Phone(self.diver, self.go)
        self.pill = Pill() if self.cfg["pill"] else None
        self.button = Button(self.flip_live) if self.voice and self.cfg["button"] else None
        self.result, self.ticks, self.shown = None, 0, "off"
        self.said, self.said_until = "", 0
        self.heard = ""  # your last spoken request, shown while it is being done
        self.words, self.talk, self.live = "", None, None
        self.loud = self.call = ""  # the app that plays sound, and the one in which you talk to other people
        self.asked = ""  # the last words, for when the model says that they were no order
        self.hushed = None  # gives the sound of the Mac back
        self.speaker = Speaker()
        self.diver.on_step, self.diver.on_result = self._step_done, self._show
        self.diver.on_answer, self.diver.on_question, self.diver.on_say = self._answers, self._asks, self._says
        self._build_menu()
        self.listener = Listener(self.shortcut, self.hands.activity)
        self.ready = ax.trusted(prompt=True) and self.listener.start()
        self.timer = rumps.Timer(self.refresh, TICK)
        self.timer.start()
        self.open_eyes()
        self.warm_up()

    def open_eyes(self):
        """macOS asks you once whether Echodive may look at the screen. Without it, it goes on with the text."""
        if self.cfg["see"] and not eyes.allowed(ask=True):
            print(ALLOW_PICTURES + permission.how_to_see(), flush=True)

    def warm_up(self):
        """Load your local model and your voice now, so the first request does not wait for them."""
        if self.voice:
            threading.Thread(target=self._warm_up_voice, daemon=True).start()
        brain = brains.make(self.cfg, self.cfg["brain"])
        if not brains.on_this_mac(self.cfg, self.cfg["brain"]):
            if hasattr(brain, "get_ready"):
                threading.Thread(target=brain.get_ready, args=(prompts.HANDS,), daemon=True).start()
            if self.voice:
                threading.Thread(target=self._wake_model, daemon=True).start()
            return

        def work():
            try:
                brain.resolve()
                print(f"Your model is ready: {brain.model}", flush=True)
            except (brains.BrainError, OSError) as e:
                self.result = str(e)

        threading.Thread(target=work, daemon=True).start()

    def _wake_model(self):
        """Your words are understood on this Mac, also when a brain in the cloud does the work."""
        try:
            self.diver.wake_model()
            print("Your local model listens to you, and the driver does the work", flush=True)
        except (brains.BrainError, OSError) as e:
            print("No model on this Mac to understand what you say:", e, flush=True)
            self.result = (
                f"No model on this Mac to tell an order from other talk. While your voice is on, every sentence that "
                f"begins like an order goes to {self.cfg['brain']}."
            )

    def _names(self):
        """The names that you may say now: what is in the window in front, and the apps that run."""
        screen = self.diver.seen_ahead[0] or self.diver.screen
        return [*(screen.names() if screen else []), *apps.running()]

    def _warm_up_voice(self):
        try:
            self.voice.warm_up()
            print("Your voice is ready: click the round button and talk", flush=True)
        except Exception as e:
            print("voice:", e, flush=True)

    # menu
    def _build_menu(self):
        item = rumps.MenuItem
        self.switch_item = item("Switch on", callback=self.toggle)
        self.lesson_item = item(TEACH, callback=self.flip_lesson)
        self.practice_item = item("Practice mode (touch nothing)", callback=self.flip_practice)
        self.practice_item.state = self.cfg["mode"] != "act"
        self.live_item = item(LIVE, callback=self.flip_live)
        see_item = item(SEE, callback=self.flip_see)
        see_item.state = self.cfg["see"] and eyes.allowed()
        guard_item = item(GUARD, callback=self.flip_guard)
        guard_item.state = self.cfg["guard"]
        settings = item("Settings")
        settings.update([
            self._brains("Driver", "brain", []),
            self._brains("Deep brain when stuck", "deep", [""]),
            self._model_files(),
            self._what_it_says(),
            see_item,
            guard_item,
            item("Open my logbook", callback=lambda _: subprocess.Popen(["open", str(HOME)])),
        ])  # fmt: skip
        self.menu = [
            self.switch_item,
            None,
            item(TALK if self.voice else TALK + " (not installed)", callback=self.explain_talking),
            self.live_item,
            item("Tell Echodive…", callback=self.ask_goal),
            self.lesson_item,
            item("Stop   (Esc Esc)", callback=lambda _: self.diver.stop()),
            None,
            self.practice_item,
            item("Use my phone as a remote", callback=self.flip_phone),
            settings,
            None,
            item("Quit", callback=self.leave),
        ]

    def _brains(self, title, role, extra):
        menu = rumps.MenuItem(title)

        def choose(chosen):
            name = "" if chosen.title == "nobody" else chosen.title
            if name and not self._prepare(name):
                return
            self.cfg[role] = name
            for entry in menu.values():
                entry.state = entry is chosen
            self._save(role, name)
            if role == "brain":
                self.warm_up()

        for name in [*extra, *self.cfg["brains"]]:
            entry = rumps.MenuItem(name or "nobody", callback=choose)
            entry.state = self.cfg[role] == name
            menu.add(entry)
        return menu

    def _prepare(self, name):
        """Ask for what is missing. Returns False when this brain cannot be used yet."""
        missing = brains.missing(self.cfg, name)
        if missing == "needs a key":
            where = brains.urlparse(self.cfg["brains"][name]["url"]).hostname
            answer = rumps.Window(
                f"Paste your key for {where}. It is saved in your Keychain.\n"
                "During a dive, the text of the front window goes to that company.",
                f"Echodive: {name}", ok="Save", cancel="Cancel", dimensions=(320, 24), secure=True,
            ).run()  # fmt: skip
            if not answer.clicked:
                return False
            try:
                brains.base.store_key(name, answer.text.strip())
            except brains.BrainError as e:
                self.result = str(e)
                return False
        elif missing:
            self.result = f"{name} is {missing}."
            return False
        return True

    def _model_files(self):
        """The models on this Mac that Echodive can start by itself."""
        menu, local = rumps.MenuItem("Local model"), self.cfg["brains"]["local"]
        found = {BY_ITSELF: "auto"} | {str(m): m.name for m in engine.files()}

        def choose(chosen):
            local["file"] = found[chosen.title]
            for entry in menu.values():
                entry.state = entry is chosen
            self._save("file", local["file"], "local")
            self.warm_up()

        for title, name in found.items():
            entry = rumps.MenuItem(title, callback=choose)
            entry.state = local.get("file", "auto") == name
            menu.add(entry)
        return menu

    def _what_it_says(self):
        menu = rumps.MenuItem("Say out loud")

        def choose(chosen):
            self.cfg["talk"] = TALKS[chosen.title]
            for entry in menu.values():
                entry.state = entry is chosen
            self._save("talk", self.cfg["talk"])
            self.speaker.stop()

        for title, value in TALKS.items():
            entry = rumps.MenuItem(title, callback=choose)
            entry.state = self.cfg["talk"] == value
            menu.add(entry)
        return menu

    def _save(self, key, value, brain=None):
        try:
            remember(key, value, brain)
        except (ConfigError, OSError) as e:
            self.result = str(e)

    def flip_practice(self, item):
        self.cfg["mode"] = "practice" if self.cfg["mode"] == "act" else "act"
        item.state = self.cfg["mode"] != "act"

    def flip_see(self, item):
        self.cfg["see"] = not (self.cfg["see"] and eyes.allowed())  # ticked only when it really sees
        self._save("see", self.cfg["see"])
        item.state = self.cfg["see"] and eyes.allowed(ask=True)
        if self.cfg["see"] and not item.state:
            self.result = ALLOW_PICTURES + permission.how_to_see()

    def flip_guard(self, item):
        self.cfg["guard"] = not self.cfg["guard"]
        self._save("guard", self.cfg["guard"])
        item.state = self.cfg["guard"]

    def flip_phone(self, item):
        try:
            if self.phone.on:
                self.phone.stop()
            else:
                print("\nScan this with your phone, on the same Wi-Fi:\n" + qr(self.phone.start()), flush=True)
                self.result = "Scan the code in the Terminal window with your phone."
        except (OSError, RuntimeError) as e:
            self.result = f"Phone remote: {e}"
        item.state = self.phone.on

    def toggle(self, _=None):
        if self.ready:
            self.diver.switch(not self.diver.on)
        else:
            self.result = "Echodive needs permission. " + permission.how() + " Then start Echodive."

    def refresh(self, _):
        on, status = self.diver.on, self.diver.status
        if self.shown != (look := "on" if on else "off"):
            self.shown, self.icon = look, icon(look)
        if not self.pill:
            self.title = " " + status[:28] if on and status != "ready" else None
        self.lesson_item.title = FINISH if self.diver.lesson else TEACH
        if self.diver.lesson is None:
            self.listener.witness = None  # finished, or forgotten with Esc Esc
        self.switch_item.title = ("Switch off" if on else "Switch on") + "   (tap Ctrl+Option+Cmd)"
        if self.live and self.ticks % 7 == 0 and permission.locked():  # you left, so nobody here should be heard
            self.live.stop()
            self.result = "You locked the Mac, so your voice is off. Click the round button to talk again."
        if self.result:  # macOS may hide notifications, so it also stays in the pill for a moment
            self.said, self.said_until = self.result.splitlines()[0][:110], self.ticks + READING_TIME
        if self.live and not (on and self.live.on):
            self.live.stop()
            self.watch.stop()
            self.live = None
        self.live_item.state = bool(self.live)
        if self.button:
            self.button.show(bool(self.live))
        if self.live and self.ticks % 7 == 0:
            self._listen_around()
        if self.pill:
            self.pill.show(self._now(on, status))
        self.ticks += 1
        if self.ticks % 20 == 0:
            self.hands.keyboard.refresh()  # you may have changed the keyboard layout
        if self.result:
            text, self.result = self.result, None
            print(text, flush=True)
            if not (self.live and self.pill):  # you are looking at the pill already
                dialogs.notify(text)
            said = text == self.speaker.given or self.diver.latest and text == self.diver.latest.says
            if self.cfg["talk"] == "everything" and self._may_talk() and not said:
                self.speaker.say(text.splitlines()[0], self.heard)

    def _now(self, on, status):
        """One line: your words while you say them, then what is being done, then the result."""
        if self.words:
            return f"“{self.words[-90:]}”"
        if self.live and self.diver.question and self.diver.question.kind == "confirm":
            return "Say “Echodive, yes” or “Echodive, no”" if self.call else "Say “yes” or “no”"
        if status == "ready":
            self.heard = ""
        elif on:
            return f"“{self.heard[:45]}”   {status[:50]}" if self.heard else status[:70]
        if self.ticks < self.said_until:
            return self.said
        if not self.live:
            return ""
        return f"In a call ({self.call}): say “Echodive” first" if self.call else "Listening"

    # lessons
    def flip_lesson(self, _):
        witness = self.listener.witness
        if self.diver.lesson is None:
            self.result = self.diver.start_lesson()
            if self.diver.lesson:
                self.listener.witness = Witness(self.diver.lesson, self.hands.keyboard)
            return
        self.listener.witness = None

        def work():
            if witness:
                witness.finish()
            self.result = self.diver.finish_lesson()

        threading.Thread(target=work, daemon=True).start()

    # goals
    def go(self, goal, how=None):
        def work():
            self.result = (how or self.diver.tell)(goal)
            if self.diver.status in ("listening", "understanding") and not self.diver.busy.locked():
                self.diver.status = "ready" if self.diver.on else "off"  # "stop", or only noise

        threading.Thread(target=work, daemon=True).start()

    def ask_goal(self, _):
        if not self.diver.on:
            if not rumps.alert("Echodive is off", "Switch it on now?", ok="Switch on", cancel="Cancel"):
                return
            self.toggle()
            if not self.diver.on:
                return  # permission is missing, and toggle() said so
        title = "Add a note to this dive" if self.diver.busy.locked() else "What should I do?"
        answer = rumps.Window(title, "Echodive", ok="Dive", cancel="Cancel", dimensions=(320, 60)).run()
        if answer.clicked and answer.text.strip():
            self.go(answer.text.strip())

    def explain_talking(self, _):
        self.result = HOW_TO_TALK if self.voice else NO_VOICE

    def shortcut(self, event):
        self.speaker.stop()  # one Esc, or you want to say something
        if event == "quiet":
            return
        self._sound_again()  # whatever happens after "talk_start"
        if event == "stop":
            self.diver.stop()
        elif event == "live":
            self.flip_live()
        elif event == "switch":
            self.toggle()
        elif self.voice and self.diver.on:
            self._talk(event)
        elif event == "talk_start":
            self.result = OFF if self.voice else NO_VOICE

    def _talk(self, event):
        if self.live:
            return  # it hears you already
        busy = self.diver.busy.locked()
        try:
            if event == "talk_start":
                if not busy:
                    self.diver.status = "listening"
                self.talk = Talk(self.diver)
                self.voice.start(self._partly)
                self.watch.start()
                self.watch.speaks(True)
                self.hushed = sounds.hush()  # after the microphone, which must not miss your first word
                return
            if not busy:
                self.diver.status = "understanding"
            said, self.words = self.voice.finish(), ""
            self.watch.stop()
            if said:
                print(f"Heard: {said}", flush=True)
                self.heard = said if not busy else self.heard
                self.result = self.talk.final(said) or self.result
            elif not busy:
                self.result = "I did not hear any words."
        except Exception as e:
            self.watch.stop()
            self.result = f"Voice problem: {e}"
        self._calm_down()

    def _sound_again(self):
        if self.hushed:
            self.hushed()
            self.hushed = None

    def _partly(self, words):
        self.words = words
        if self.halo:
            self.halo.listens(0.5, words)
        self.talk.partial(words)

    def _calm_down(self):
        """ "Stop", or only noise: nothing was started, so nothing else will say that it is over."""
        if self.diver.status in ("listening", "understanding") and self.diver.todo is None:
            self.diver.status = "ready" if self.diver.on else "off"
            self._leave_it()

    def _leave_it(self):
        """Nothing will be pressed, so the cursor must not stay on the button that you seemed to mean."""
        if self.halo and self.diver.todo is None and not self.diver.question:
            self.halo.hide()

    def _mark(self, result):
        """The cursor shows how it ended. No green check when nothing was seen to change."""
        last = self.diver.latest
        if not self.halo:
            return
        if not last or result in NOT_FOR_US or not self.diver.acting or last.saw_nothing or last.told:
            self.halo.hide()
        elif last.reached_goal:
            self.halo.done()
        else:
            self.halo.fails()

    def _show(self, result):
        self._mark(result)
        if result not in NOT_FOR_US:
            self.result = result
        else:  # the model decided, a moment after you stopped talking
            self.said, self.said_until = f"“{self.asked[:60]}”: {result}", self.ticks + READING_TIME // 2

    def _may_talk(self):
        """Not while you talk yourself, and never into a call."""
        return self.cfg["talk"] != "never" and not self.words and not sounds.in_a_call()

    def _answers(self, text, over):
        """The model tells you something. It is said while the rest is still being written."""
        if self.speaker.given and text.startswith(self.speaker.given) or self._may_talk():
            self.speaker.follow(text, self.heard, over)

    def _says(self, text):
        """One sentence of an explanation. What comes back tells how far it is: True while it is being said, False when
        it is over, and None when you talked over it. Nothing comes back when it has to be read."""
        if not self._may_talk():
            return None
        self.speaker.say(text, self.heard)
        return lambda: self.speaker.busy if self.speaker.given else None

    def _warns(self, text):
        """Your guardian saw somebody who tries to trick you."""
        print("Careful:", text, flush=True)
        self.result = text
        if self.halo:
            self.halo.warns(text)
        if self._may_talk():
            self.speaker.say(text, self.heard)

    def _asks(self, question):
        """A question of Echodive itself, when you are talking anyway. None: it was answered."""
        if question is None:
            self.speaker.stop()
        elif (self.live or self.talk) and self._may_talk():
            self.speaker.say(question.short.rstrip("?") + "?", question.short)

    def _step_done(self, step, good):
        """One step of several. For a single one, the result says it all."""
        if not good or len(self.diver.todo or []) > 1:
            print(f"{'Done' if good else 'Not done'}: {step}", flush=True)

    # hands-free
    def flip_live(self, _=None):
        if self.live:
            self.live.stop()
            return
        if not self.voice:
            self.result = NO_VOICE
            return
        if not self.diver.on:
            self.toggle()
            if not self.diver.on:
                return  # permission is missing, and toggle() said so
        self.words = self.loud = self.call = ""
        self.live = load_live(
            self.voice,
            self._begin,
            self._hears,
            self._heard,
            lambda: bool(self.loud or self.call),
            on_level=self._level,
            own=self.speaker,
        )
        self.watch.start()
        print("Listening until you click the round button again, or say “stop listening”.", flush=True)

    def _listen_around(self):
        self.loud, self.call = sounds.who_talks(), sounds.who_calls(mine=self.live.process if self.live else ())

    def _begin(self):
        self._listen_around()
        self.talk = Talk(self.diver, live=True, loud=bool(self.loud), voice=self.speaker, call=bool(self.call))
        return self.talk

    def _level(self, level):
        """How loud you talk, many times a second while you do, and 0 when you stop."""
        self.watch.speaks(level > 0)
        if self.halo and (self.words or not self.loud):
            self.halo.listens(level, self.words)

    def _hears(self, words):
        self.asked, self.words = words, words if self.talk.seems_yours(words) else ""

    def _heard(self, words, answer):
        """The end of a sentence, or of the listening itself."""
        self.words = ""
        if self.halo and words and self.diver.todo is not None:
            self.halo.thinks()
        elif answer or not words:
            self._leave_it()
        if not words:
            self.result = answer or self.result
        elif self.diver.phrases.is_quiet(heard(words)):
            self.live.stop()
            self.result = "Your voice is off."
        elif answer == NEEDS_NAME:
            print(f"Heard: {words}\n  but you are in a call in {self.call}, so start with “Echodive”", flush=True)
            self.said, self.said_until = f"“{words[:50]}”: say “Echodive” first", self.ticks + READING_TIME
        elif answer == NOT_AN_ORDER:
            if not self.loud:  # else it was a video
                self.said, self.said_until = f"“{words[:60]}”: that is not an order", self.ticks + READING_TIME // 2
        elif self.talk.given or answer:
            print(f"Heard: {words}", flush=True)
            self.heard, self.result = words, answer or self.result
        else:
            self.heard = words  # the model is asked whether that was an order

    def leave(self, _):
        self._sound_again()
        self.speaker.stop()
        if self.live:
            self.live.stop()
        self.watch.stop()
        self.diver.switch(False)
        self.phone.stop()
        self.server.shutdown()
        engine.stop()
        READY.stop()
        bridge.SOCK.unlink(missing_ok=True)
        rumps.quit_application()


def main():
    App().run()
