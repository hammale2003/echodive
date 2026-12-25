"""echodive check, on a pretend Mac: what it says about seeing the window."""

import types

import pytest

pytest.importorskip("Quartz")

from echodive import check  # noqa: E402
from echodive.brains import BrainError  # noqa: E402
from echodive.core.picture import Picture  # noqa: E402
from echodive.core.screen import Element, Screen  # noqa: E402


@pytest.mark.parametrize("leave, picture, read, lines, failed", [
    (False, None, [], ["SKIP  Seeing the window as a picture"], 0),  # your choice, not a problem
    (True, Picture(b"x" * 40000, (9, 9), (0, 0, 9, 9)), ["Echodive test.txt", "OK"],
     ["PASS  Seeing the window as a picture (40 kB", "PASS  Reading the words"], 0),
    (True, Picture(b"x" * 40000, (9, 9), (0, 0, 9, 9)), [], ["PASS  Seeing", "FAIL  Reading the words"], 1),
    (True, None, [], ["FAIL  Seeing", "FAIL  Reading"], 2),
])  # fmt: skip
def test_it_proves_that_it_can_see(monkeypatch, capsys, leave, picture, read, lines, failed):
    monkeypatch.setattr("echodive.mac.eyes.allowed", lambda ask=False: leave)
    hands = types.SimpleNamespace(
        look=lambda: Screen("TextEdit", 1), picture=lambda screen: picture,
        words=lambda screen: [Element(n, "words", text) for n, text in enumerate(read)],
    )  # fmt: skip
    report = check.Report()
    check._eyes(report, hands)
    said = capsys.readouterr().out
    assert report.failed == failed and all(line in said for line in lines)
    assert leave or "Screen & System Audio Recording" in said


@pytest.mark.parametrize("dot, line, failed", [
    ((750, 250), "PASS  Model Qwen-VL finds a red dot", 0),
    ((250, 750), "FAIL  Model Qwen-VL finds a red dot", 1),  # it counts places in another way
    (None, "SKIP  A model on this Mac that looks at pictures\n      No model", 0),  # you need not have one
])  # fmt: skip
def test_it_proves_that_the_model_on_this_mac_sees(monkeypatch, capsys, dot, line, failed):
    from test_seen import Eyes

    brain = Eyes({"click on the red dot": ("the red dot", *(dot or ()))}, dot=dot)
    brain.model = "Qwen-VL"
    if dot is None:
        brain.eyes = lambda: (_ for _ in ()).throw(BrainError("No model on this Mac looks at pictures."))
    monkeypatch.setattr("echodive.brains.make", lambda cfg, name: brain)
    report = check.Report()
    check._sight(report, {"brain": "local"})
    assert line in capsys.readouterr().out and report.failed == failed
