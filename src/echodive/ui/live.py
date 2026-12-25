"""Hands-free: the microphone stays on, and each sentence is followed while you say it.

The sound stays in the memory of this Mac, and a sentence is forgotten as soon as it is over.

Two threads share the work. One takes the sound from the microphone and notices when you stop talking, so
it never waits for a model. The other does the slow jobs in order: it reads your words and gives them to
the Talk.
"""

import collections
import queue
import threading
import time

import numpy as np

from ..core.spoken import unfinished
from .microphone import RATE, Microphone

WINDOW = RATE * 30 // 1000
READ_EVERY = 0.3  # seconds of new sound between two readings of the same sentence
BREATH = 0.12  # a silence this long: read at once, you may be done
QUICK = 0.32  # a silence this long: the sentence is over, if the Talk knows already what these words press
OVER = 0.5  # a silence this long: the sentence is over
WAIT = 1.8  # but not when it stops in the middle, as in "open Chrome and"
ENOUGH = 1.3  # seconds of sound before the first reading: from less, Whisper invents words
LONGEST = 25  # seconds, a little less than what Whisper reads at once
CLOSER = 1.5  # dB. You are at least this much louder than the loudest moments of the video
LEARNS = 50  # windows. The voice of Echodive starts up to half a second after it was asked to
OVER_IT = 2.5  # dB, for two windows in a row: then you talk over that voice. In 158 seconds it was wrong twice
ONE_VOICE = 6  # seconds. A louder sound that lasts longer is not an order
SILENT = -60  # dB. Quieter than any room, so a microphone that cuts out the noise shows no louder voice
LOUDEST = 30  # dB above the quiet of the room, where the level that is shown reaches 1
SHOW_EVERY = 1 / 30  # seconds between two levels
CUT = 5  # seconds without any sound data, not even silence: the microphone was unplugged
UNPLUGGED = "The microphone stopped. Click the button to start it again."
MUTED = "The microphone gives no sound. Look at System Settings > Privacy & Security > Microphone."


class Ear:
    """Finds sentences in a sound that never ends. A voice rises above the quietest moments of the
    last seconds, whatever the noise of the room. When a video talks (`loud`), yours is the voice that
    is clearly louder than it, because you are closer to the microphone. The words of Echodive itself (`own`) are
    known, so it may hear those too (see core/echo.py), and only notices when you begin to talk over them."""

    def __init__(self):
        self.loud = self.own = False
        self.levels = collections.deque(maxlen=100)  # 3 seconds
        self.around = collections.deque(maxlen=100)  # the same, without what you said
        self.rest = np.zeros(0, "float32")
        self.louder, self.interrupted = 0, False  # windows in a row that are louder than Echodive itself
        self.forget()

    def forget(self):
        self.parts = collections.deque(maxlen=12)  # what came just before the voice: a soft first letter
        self.talking, self.run, self.length, self.voiced = False, 0, 0, 0

    def echodive_talks(self, own):
        if own and not self.own:
            self.around.clear()  # first it learns how loud that is in this room
        if own != self.own:
            self.own, self.louder, self.interrupted = own, 0, False

    def feed(self, sound):
        self.rest = np.concatenate([self.rest, sound])
        while len(self.rest) >= WINDOW:
            window, self.rest = self.rest[:WINDOW], self.rest[WINDOW:]
            self._hear(window)

    def _hear(self, window):
        level = 20 * np.log10(np.sqrt((window**2).mean()) + 1e-6)
        self.levels.append(level)
        before = self.levels[-min(12, len(self.levels))]  # your first sounds must not hide the next ones
        if self.own or not self.talking or len(self.parts) * WINDOW > ONE_VOICE * RATE:
            self.around.append(before)  # nobody gives an order for so long: this is the video
        loudest = np.percentile(self.around, 95) if self.loud or self.own else 0
        above = loudest + CLOSER if self.loud else np.percentile(self.levels, 10) + 10
        voice = level > max(-45.0, above) and not (self.loud and len(self.around) < 30)
        over_it = self.own and len(self.around) >= LEARNS and level > loudest + OVER_IT
        self.louder = self.louder + 1 if over_it else 0
        self.interrupted = self.interrupted or self.louder >= 2
        self.run = self.run + 1 if voice else 0
        self.parts.append(window)
        if not self.talking and self.run >= 4:
            self.talking, self.parts = True, list(self.parts)
        self.length = len(self.parts) * WINDOW
        if voice:
            self.voiced = self.length

    @property
    def quiet(self):
        return (self.length - self.voiced) / RATE

    @property
    def level(self):
        """How far the sound is above the quiet of the room, up to 1. Never 0, which means that you are done."""
        room = max(SILENT, np.percentile(self.levels, 10))
        return float(np.clip((self.levels[-1] - room) / LOUDEST, 0.01, 1))

    def sound(self):
        return np.concatenate(list(self.parts))


class Sentence:
    """What the two threads tell each other about one sentence."""

    def __init__(self):
        self.talk = self.reader = None  # made by the thread for the slow jobs, when it gets to this sentence
        self.waiting = collections.deque(maxlen=1)  # the sound to read next: a newer one takes the place of an older
        self.known = "", 0  # the words so far, and how much of the sound they cover. Always changed together


class Live:
    def __init__(self, voice, begin, on_words, on_end, is_loud=lambda: False, microphone=None, on_level=None, own=None):
        """`begin()` gives a Talk for a new sentence. `on_words(words)` gets the words so far, and
        `on_end(words, answer)` the whole sentence. All of these, and the Talk itself, are used on the thread
        for the slow jobs, one sentence after the other. Only `talk.ready(words)`, "do you know already what
        these words press?", is asked on the microphone thread.
        `on_end("", problem)` means that it stopped. It comes once, and nothing comes after it.
        `is_loud()`: does another app play sound now? It is asked once a second. `on_level(level)` gets the
        level of your voice up to 1 while you say a sentence, and one 0 when it is over, before its `on_end`.
        Both are called on the microphone thread, so they must be quick. `own` is the voice of Echodive itself: it
        is quiet as soon as you begin to talk, and goes on when that was nothing."""
        self.voice, self.begin, self.on_words, self.on_end, self.own = voice, begin, on_words, on_end, own
        self.is_loud, self.on_level = is_loud, on_level or (lambda level: None)
        self.level = self.shown = 0  # the last level that was shown, and when
        self.make_microphone, self.microphone, self.off = microphone or Microphone, None, threading.Event()
        self.jobs, self.problem = queue.SimpleQueue(), ""
        self.program = threading.Thread(target=self._run, daemon=True)
        self.worker = threading.Thread(target=self._work, daemon=True)

    def start(self):
        self.program.start()
        return self

    def stop(self):
        self.off.set()

    @property
    def on(self):
        return self.program.is_alive() and not self.off.is_set()

    @property
    def process(self):
        """The small program that holds the microphone."""
        return (self.microphone.program.pid,) if self.microphone else ()

    # the microphone thread
    def _run(self):
        problem = ""
        self.worker.start()
        try:
            self.microphone = self.make_microphone()
            try:
                problem = self._listen(self.microphone)
            finally:
                self.microphone.close()
                self._show(0)
        except Exception as e:  # whatever it was, you are told, and the worker ends
            problem = f"Voice problem: {e}"
        self.jobs.put(None)
        self.worker.join()  # when the microphone fails, a sentence that was over is still done
        self.off.set()
        self.on_end("", problem or self.problem)

    def _listen(self, microphone):
        ear, sentence, asked_for = Ear(), None, 0
        started = fed = asked = time.monotonic()
        alive = False
        while not self.off.wait(0.02):
            sound = np.frombuffer(microphone.take(), "float32")
            alive = alive or bool(sound.any())  # a real microphone is never perfectly silent
            now = time.monotonic()
            if not alive and now - started > 5:
                return MUTED
            fed = now if len(sound) or not alive else fed
            if now - fed > CUT:
                return UNPLUGGED
            if now - asked > 1:
                ear.loud, asked = self.is_loud(), now
            ear.echodive_talks(self.own is not None and self.own.loud)
            ear.feed(sound)
            if not ear.talking:
                continue
            if now - self.shown >= SHOW_EVERY:
                self.shown = now
                self._show(ear.level)
            if sentence is None:
                sentence, asked_for = Sentence(), 0
                self.jobs.put((self._start, sentence))
            if ear.interrupted:
                self.own.pause()
            full = ear.length > LONGEST * RATE
            more = not ear.quiet and ear.length > ENOUGH * RATE and ear.length - asked_for >= READ_EVERY * RATE
            if ear.voiced > asked_for and (more or full or ear.quiet >= BREATH):
                asked_for = ear.length
                sentence.waiting.append((ear.sound(), ear.length, ear.quiet >= BREATH))
                self.jobs.put((self._read, sentence))
            if full or self._is_over(sentence, ear):
                self._show(0)
                self.jobs.put((self._finish, sentence))
                ear.forget()
                sentence = None
        return ""

    def _is_over(self, sentence, ear):
        """The words decide how long a silence must be. Until all your voice was read, it is the longest one, so
        when Whisper is slow, two sentences do not become one. The reading still comes before the end."""
        words, covered = sentence.known
        if covered < ear.voiced or unfinished(words):
            return ear.quiet >= WAIT
        return ear.quiet >= OVER or ear.quiet >= QUICK and _ready(sentence.talk, words)

    def _show(self, level):
        if level or self.level:  # only one 0
            self.level = level
            self.on_level(level)

    # the thread for the slow jobs
    def _work(self):
        while (job := self.jobs.get()) and not self.off.is_set():
            do, sentence = job
            try:
                do(sentence)
            except Exception as e:
                self.problem = f"Voice problem: {e}"
                self.off.set()

    def _start(self, sentence):
        sentence.talk, sentence.reader = self.begin(), self.voice.reader()

    def _read(self, sentence):
        if not sentence.waiting:
            return  # an earlier job took this sound, because it was the newest
        sound, covered, paused = sentence.waiting.pop()
        words = _yours(sentence.talk, sentence.reader(sound))
        if self.off.is_set():
            return
        sentence.known = words, covered
        self.on_words(words)
        sentence.talk.partial(words, paused)

    def _finish(self, sentence):
        words, _ = sentence.known
        answer = sentence.talk.final(words)
        if self.own is not None:
            self.own.go_on()
        if not self.off.is_set():
            self.on_end(words, answer)


def _ready(talk, words):
    return getattr(talk, "ready", lambda words: False)(words)


def _yours(talk, words):
    return getattr(talk, "yours", lambda words: words)(words)
