"""Work done before it is needed, so that an answer is ready when you stop talking.

The same questions are asked while you speak and again when you are done. The second time, the answer is
known already, or is waited for when somebody is still working on it.
"""

import threading
import time
from collections import OrderedDict
from itertools import count

from .language import lines, parse


class Dropped(Exception):
    """There is something newer to do, so this answer is not needed any more."""


class Known:
    """The last few answers. Kept in memory only: what is said around a Mac is not written down."""

    def __init__(self, most=60):
        self.most, self.lock, self.answers = most, threading.Lock(), OrderedDict()

    def get(self, key, work):
        with self.lock:
            entry = self.answers.get(key)
            mine = entry is None
            if mine:
                entry = self.answers[key] = {"done": threading.Event()}
                while len(self.answers) > self.most:
                    self.answers.popitem(last=False)
        if mine:
            try:
                entry["answer"] = work()
            except BaseException:
                with self.lock:
                    self.answers.pop(key, None)
                raise
            finally:
                entry["done"].set()
            return entry["answer"]
        entry["done"].wait()
        return entry["answer"] if "answer" in entry else work()

    def ready(self, key):
        """The answer when it is there, else None. Never waits."""
        with self.lock:
            return self.answers.get(key, {}).get("answer")

    def forget(self):
        with self.lock:
            self.answers.clear()


class Newest:
    """One worker that always takes the newest job. An older one that did not start is dropped."""

    def __init__(self):
        self.lock, self.running = threading.Lock(), False
        self.next = self.now = None  # (what it is about, the job)

    def do(self, about, job):
        with self.lock:
            self.next = about, job
            if self.running:
                return
            self.running = True
        threading.Thread(target=self._work, daemon=True).start()

    def go_on(self):
        """For a long job, between two parts of it: stops when a job about something else waits."""
        newer, now = self.next, self.now
        if newer and now and newer[0] != now[0]:
            raise Dropped

    def _work(self):
        while True:
            with self.lock:
                self.now, self.next = self.next, None
                if self.now is None:
                    self.running = False
                    return
            try:
                self.now[1]()
            except Dropped:
                pass
            except Exception as e:  # nothing depends on it: the same is asked again when you are done
                print("ahead:", e, flush=True)


class Silent(Exception):
    """The model takes too long for its next word."""


class Answer:
    """What a big model writes, read on a thread of its own, so that "stop" is heard while it is silent.
    `cancel()` ends the program that writes it."""

    def __init__(self, chunks, cancel=None, on_first=lambda move: None):
        self.chunks, self.cancel, self.on_first = chunks, cancel, on_first
        self.parts, self.over, self.problem, self.dropped = [], False, None, False
        self.more = threading.Condition()
        self.first = None  # its first move, as soon as that is written
        threading.Thread(target=self._read, daemon=True).start()

    def drop(self):
        """Nobody needs it any more."""
        self.dropped = True
        if self.cancel and not self.over:
            self.cancel()

    def _read(self):
        problem = None
        try:
            for chunk in self.chunks:
                if self.dropped:
                    break
                with self.more:
                    self.parts.append(chunk)
                    self.more.notify_all()
                if self.first is None and "\n" in chunk:
                    self._look_at_the_first()
        except Exception as e:  # whoever reads the answer hears about it
            problem = e
        finally:
            if close := getattr(self.chunks, "close", None):
                close()
            with self.more:
                self.over, self.problem = True, problem
                self.more.notify_all()
        if self.first is None and not problem:
            self._look_at_the_first()

    def _look_at_the_first(self):
        text = "".join(self.parts)
        whole = text if self.over else text[: text.rfind("\n") + 1]  # "click 1" may still become "click 12"
        self.first = next(filter(None, map(parse, lines([whole]))), None)
        if self.first and not self.dropped:
            self.on_first(self.first)

    def until(self, stopped=lambda: False, patience=None):
        """Its pieces, until you say stop. `patience`: seconds that one piece may take."""
        for n in count():
            end = patience and time.monotonic() + patience
            with self.more:
                while not self.over and len(self.parts) == n:
                    self.more.wait(0.1)
                    if stopped():
                        return
                    if end and time.monotonic() > end:
                        raise Silent
                if len(self.parts) == n:
                    if self.problem:
                        raise self.problem
                    return
                chunk = self.parts[n]
            yield chunk

    def __iter__(self):
        return self.until()


class Early(Answer):
    """The answer to words that you may still be saying. It is written while you finish, and nothing in it is
    done before you stop talking."""

    def __init__(self, said, screen, chunks, on_first=lambda move: None, cancel=None):
        self.said, self.screen, self.began = said, screen, time.monotonic()
        self.facts = screen.steady()  # as it was then: the same Screen may be brought up to date meanwhile
        super().__init__(chunks, cancel, on_first)

    @property
    def age(self):
        return time.monotonic() - self.began
