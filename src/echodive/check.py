"""echodive check: proves on your own Mac that each part works.

It opens one empty test note in TextEdit and types only there.
"""

import subprocess
import time

from . import brains
from .config import HOME, load
from .core.logbook import Logbook

TEXT = "Bonjour, ça marche : é à ç € 123"


class Report:
    def __init__(self):
        self.failed = 0

    def line(self, good, what, fix=""):
        self.failed += not good
        print(("PASS  " if good else "FAIL  ") + what + ("" if good or not fix else f"\n      {fix}"), flush=True)
        return good


def main():
    from .mac import ax, permission
    from .mac.hands import MacHands
    from .mac.listener import Listener

    report, cfg = Report(), load()
    Logbook()
    if not report.line(
        ax.trusted(prompt=True), f"Permission ({permission.name()})",
        permission.how() + " Then rerun this check.",
    ):  # fmt: skip
        return 1

    hands = MacHands(cfg)
    letters = hands.keyboard.table
    kind = {0: "QWERTY", 12: "AZERTY"}.get(letters.get("a", (None,))[0], "other")
    report.line("a" in letters and "t" in letters, f"Keyboard layout ({kind})")

    pressed = []
    listener = Listener(pressed.append, hands.activity)
    if report.line(listener.start(), "Listening for Esc Esc"):
        print("      Press Esc twice now (you have 15 seconds)...", flush=True)
        end = time.monotonic() + 15
        while "stop" not in pressed and time.monotonic() < end:
            time.sleep(0.05)
        report.line("stop" in pressed, "Esc Esc stops Echodive")

    print("      Hands off for a few seconds: testing in TextEdit...", flush=True)
    if _textedit(report, hands) and cfg["see"]:
        _eyes(report, hands)
    _model(report, cfg)
    if cfg["see"] and brains.on_this_mac(cfg, cfg["brain"]):
        _sight(report, cfg)
    print("\nEverything works." if not report.failed else f"\n{report.failed} problem(s) to fix.")
    return 1 if report.failed else 0


def _textedit(report, hands):
    """True when its window is in front and can be read."""
    note = HOME / "Echodive test.txt"
    note.write_text("")
    subprocess.run(["open", "-a", "TextEdit", str(note)])
    area = None
    for _ in range(20):
        time.sleep(0.4)
        screen = hands.look()
        area = next((e for e in screen.elements if e.role == "textarea"), None)
        if screen.app == "TextEdit" and note.stem in screen.title and area:
            break
    else:
        report.line(False, "Reading a window", f"The front window was {screen.app}: {screen.title}")
        return False
    report.line(True, f"Reading a window ({len(screen.elements)} buttons and fields)")

    start = time.monotonic()
    commands = hands.commands(screen)
    took = f"{len(commands)} commands in {time.monotonic() - start:.1f}s"
    report.line(len(commands) > 20, f"Reading the menus ({took})", "Only a few came back. TextEdit has about 100.")

    def value():
        time.sleep(0.4)
        seen = hands.look()
        return next((e.value for e in seen.elements if e.role == "textarea"), "")

    try:
        hands.type(screen, area, TEXT)
        got = value()
        report.line(got == TEXT, "Typing, with accents", f"Expected {TEXT!r}, found {got!r}")
        hands.press(screen, "cmd+a")
        hands.type(screen, area, "OK")
        got = value()
        report.line(got == "OK", "Shortcuts on your keyboard (cmd+a)", f"Found {got!r}")
    except Exception as e:
        report.line(False, "Typing", str(e))
    return True


def _eyes(report, hands):
    """The same window as a picture, and the words in it. Without your leave it works with names alone."""
    from .mac import eyes, permission

    if not eyes.allowed(ask=True):
        print(f"SKIP  Seeing the window as a picture\n      {permission.how_to_see()}", flush=True)
        return
    screen, start = hands.look(), time.monotonic()
    picture = hands.picture(screen)
    took = f" ({len(picture.data) // 1000} kB in {time.monotonic() - start:.2f}s)" if picture else ""
    report.line(bool(picture), "Seeing the window as a picture" + took, "macOS gave no picture of it.")
    read = " ".join(e.label for e in hands.words(screen))
    report.line("Echodive" in read, "Reading the words in a picture", f"Found {read[:80]!r}")


def _model(report, cfg):
    from .bench import CASES
    from .core import prompts
    from .core.language import grammar, lines, parse

    goal, screen, good = CASES[0]
    try:
        brain = brains.make(cfg, cfg["brain"])
        if hasattr(brain, "resolve"):
            brain.resolve()  # loading the model is not part of its speed
        start = time.monotonic()
        prompt = prompts.turn("", screen.render(), [], [], "", goal, False)
        move = next((m for x in lines(brain.think(prompts.RULES, prompt, grammar(screen))) if (m := parse(x))), None)
        name = getattr(brain, "model", "") or cfg["brain"]
        report.line(
            bool(move and good(move)), f"Model {name}, first move in {time.monotonic() - start:.1f}s",
            f"It answered: {move or 'nothing valid'}. Try: echodive bench",
        )  # fmt: skip
    except brains.BrainError as e:
        report.line(False, "Model", str(e))


def _sight(report, cfg):
    """Without the internet, another model on this Mac looks at what has no name."""
    from .core.picture import a_dot
    from .core.sight import Sight

    sight = Sight(brains.make(cfg, cfg["brain"]))
    try:
        name = sight.brain.eyes().model
        sight.read(a_dot()[0])
        start = time.monotonic()
        found = sight.find("click on the red dot", a_dot()[0])
        took = f"{time.monotonic() - start:.1f}s"
        report.line(bool(found), f"Model {name} finds a red dot in a picture, in {took}", "It answers questions only.")
    except (brains.BrainError, AttributeError) as e:  # not every brain can be asked that
        print(f"SKIP  A model on this Mac that looks at pictures\n      {e}", flush=True)
