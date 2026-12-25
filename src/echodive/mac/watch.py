"""Keeps the map of the front window fresh while your voice is on, so nothing has to be looked up when you
speak. It asks macOS a few cheap questions several times a second, and reads the window again only when an
answer changes, or while you talk. Password apps are never read, and nothing leaves the Mac or is saved."""

import threading
import time

EVERY = 0.25  # seconds between two cheap looks
WHILE_YOU_TALK = 0.5  # and between two real ones


class Watch:
    def __init__(self, diver, hands):
        self.diver, self.hands = diver, hands
        self.round, self.talking, self.wake = None, False, threading.Event()  # which round of watching goes on

    def start(self):
        if self.round is None:
            self.round = object()
            threading.Thread(target=self._work, args=(self.round,), daemon=True).start()

    def stop(self):
        self.round, self.talking = None, False
        self.wake.set()

    def speaks(self, yes):
        """You begin or end a sentence."""
        if yes and not self.talking:
            self.wake.set()
        self.talking = yes

    def _work(self, mine):
        before, looked = None, 0.0
        while self.round is mine:
            self.wake.wait(EVERY)
            began = self.wake.is_set()
            self.wake.clear()
            if self.round is not mine or not self.diver.on or self.diver.busy.locked():
                before = None  # look again after a move: it changed the window
                continue
            try:
                signs = self.hands.signs()
                if began or signs != before or self.talking and time.monotonic() - looked > WHILE_YOU_TALK:
                    self.diver.look_ahead(read=began or signs != before)
                    before, looked = signs, time.monotonic()
            except Exception as e:  # the same look is taken again when you ask for something
                print("watch:", e, flush=True)
                time.sleep(1)
