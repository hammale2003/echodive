"""echodive check: proves on your own PC that each part works, and says what to send when one does not.

It opens one empty test note in Notepad and types only there.
"""

import os
import platform
import sys
import time

from .. import __version__
from ..check import TEXT, Report, _model
from ..config import HOME, load
from ..core.logbook import Logbook
from . import api, apps, uia
from .hands import WinHands

WHERE = "https://github.com/hammale2003/echodive/issues"
MORE = "Zweite Zeile, 你好 😀"


def main():
    api.in_pixels()
    report, cfg = Report(), load()
    Logbook()
    print(f"Echodive {__version__}, Windows {platform.version()} {platform.machine()}, Python {sys.version.split()[0]}")
    try:
        uia.start()
        report.line(True, "Windows says what is in its windows")
    except RuntimeError as e:
        report.line(False, "Windows says what is in its windows", str(e))
        return 1
    start = time.monotonic()
    names = apps.installed()
    report.line(len(names) > 5, f"The apps of your Start menu ({len(names)} names in {time.monotonic() - start:.1f}s)")
    print("      Hands off for a few seconds: testing in Notepad...", flush=True)
    hands = WinHands(cfg)
    try:
        _notepad(report, hands, cfg)
    except Exception as e:  # what went wrong is what you should see
        report.line(False, "Notepad", f"{type(e).__name__}: {e}")
    _model(report, cfg)
    print("\nEverything works." if not report.failed else f"\n{report.failed} problem(s).")
    print(f"Please tell how it went, and paste these lines: {WHERE}")
    return 1 if report.failed else 0


def _notepad(report, hands, cfg):
    note = HOME / "Echodive test.txt"
    note.write_text("", encoding="utf-8")
    os.startfile("notepad.exe", arguments=f'"{note}"')
    for _ in range(25):
        time.sleep(0.4)
        screen = hands.look()
        area = next((e for e in screen.elements if e.role == "textarea"), None)
        if note.stem in screen.title and area:
            break
    else:
        report.line(False, "Reading a window", f"The front window was {screen.app}: {screen.title}")
        return
    report.line(True, f"Reading a window ({screen.app}, {len(screen.elements)} buttons and fields)")

    def written():
        time.sleep(0.4)
        return next((e.text for e in hands.look().elements if e.role == "textarea"), "")

    hands.type(screen, area, f"{TEXT}\n{MORE}")
    got = written()
    report.line(got == f"{TEXT}\n{MORE}", "Typing, with accents and two lines", f"Found {got!r}")
    hands.replace(screen, area, "marche", "roule")
    got = written()
    report.line("ça roule" in got and MORE in got, "Changing one word in a text", f"Found {got!r}")
    hands.press(screen, "ctrl+a")
    hands.type(screen, area, "OK")
    got = written()
    report.line(got == "OK", "Shortcuts on your keyboard (ctrl+a)", f"Found {got!r}")
    if cfg["see"]:
        start, picture = time.monotonic(), hands.picture(hands.look())
        took = f" ({len(picture.data) // 1000} kB in {time.monotonic() - start:.2f}s)" if picture else ""
        report.line(bool(picture), "Seeing the window as a picture" + took, "Windows gave no picture of it.")
