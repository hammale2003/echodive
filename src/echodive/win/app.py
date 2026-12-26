"""Echodive on a PC: the bar that you write in, the hands, and the diver between them."""

import threading

from .. import brains
from ..brains import engine
from ..brains.command import READY
from ..config import load
from ..core import prompts
from ..core.choose import NOT_FOR_US
from ..core.diver import Diver
from ..core.instinct import is_stop
from ..links import bridge
from . import apps
from .bar import Bar
from .hands import WinHands

PRACTICE = "Practice: Echodive only says what it would do. Click the blue button when you want it for real."
FOR_REAL = "For real: Echodive works in your apps now. Esc Esc stops it."


def _others(cfg):
    """What else on this PC can think, for who has no model file."""
    there = [name for name in cfg["brains"] if not brains.on_this_mac(cfg, name) and not brains.missing(cfg, name)]
    return f" Or use what you have already: .venv\\Scripts\\echodive use {there[0]}" if there else ""


class App:
    def __init__(self):
        self.cfg = load()
        self.hands = WinHands(self.cfg)
        self.diver = Diver(self.cfg, self.hands)
        self.server = bridge.serve(self.diver)
        self.order, self.says = "", "One moment..."
        self.bar = Bar(self, practice=self.cfg["mode"] != "act")
        self.hands.card = self.hands.halo = self.bar
        self.diver.on_step = self._step_done
        self.diver.switch(True)
        threading.Thread(target=self._warm_up, daemon=True).start()

    def _warm_up(self):
        """Read the list of your apps and load the model now, so that your first order does not wait for them."""
        self.tell(PRACTICE if self.bar.practice else FOR_REAL)
        brain = brains.make(self.cfg, self.cfg["brain"])
        try:
            apps.installed()
            if brains.on_this_mac(self.cfg, self.cfg["brain"]):
                brain.resolve()
                print(f"Your model is ready: {brain.model}", flush=True)
                return
            if hasattr(brain, "get_ready"):
                brain.get_ready(prompts.HANDS)
        except (brains.BrainError, OSError, RuntimeError) as e:
            self.tell(str(e) + _others(self.cfg))
            return
        try:
            self.diver.wake_model()
            print("Your local model reads your orders, and the driver does the work", flush=True)
        except (brains.BrainError, OSError) as e:  # that is fine: the driver does both
            print("No model on this PC beside the driver:", e, flush=True)

    # what you do in the bar
    def go(self, text):
        question = self.diver.question
        if question and question.kind == "text":
            question.put(text)
        elif question and not is_stop(text):
            self.diver.answer(text)
        else:
            self.order = text if not self.diver.busy.locked() else self.order
            print(f"\n> {text}", flush=True)
            self.tell(self.diver.tell(text), text)

    def stop(self):
        self.diver.stop()

    def practise(self, on):
        self.cfg["mode"] = "practice" if on else "act"
        self.tell(PRACTICE if on else FOR_REAL)

    def leave(self):
        self.diver.switch(False)
        self.server.shutdown()
        engine.stop()
        READY.stop()
        bridge.SOCK.unlink(missing_ok=True)
        self.bar.end()

    # what you see in it
    def status(self):
        """One line: your order while it is being done, and then how it ended."""
        if self.diver.status in ("ready", "off"):
            return self.says
        return f"“{self.order[:50]}”   {self.diver.status[:90]}"

    def tell(self, text, order=""):
        if text:
            self.says = f"“{order[:60]}”: {text}" if text in NOT_FOR_US else text
            print(text, flush=True)

    def _step_done(self, step, good):
        """One step of several. For a single one, the result says it all."""
        if not good or len(self.diver.todo or []) > 1:
            print(f"{'Done' if good else 'Not done'}: {step}", flush=True)


def main():
    app = App()
    try:
        app.bar.run()
    except KeyboardInterrupt:  # Ctrl+C in the black window
        app.leave()
