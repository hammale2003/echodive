import os
import sys
import tempfile
from pathlib import Path

os.environ["ECHODIVE_HOME"] = tempfile.mkdtemp()  # never touch the real logbook
sys.path.insert(0, str(Path(__file__).parent))

import fake_voice  # noqa: E402
import pytest  # noqa: E402

from echodive import system  # noqa: E402

system.HERE = system.MAC  # the pretend Mac is a Mac on every computer

from echodive.config import defaults  # noqa: E402
from echodive.core.diver import Diver  # noqa: E402
from echodive.core.logbook import Logbook  # noqa: E402
from echodive.sim import PretendDesk, PretendMac, ScriptedBrain  # noqa: E402


@pytest.fixture(autouse=True)
def nobody_waits(monkeypatch):
    """The pretend Mac answers at once."""
    monkeypatch.setattr("echodive.core.diver.USUAL", 0.02)
    monkeypatch.setattr("echodive.core.diver.SOON", 0.02)
    monkeypatch.setattr("echodive.core.diver.GROWS", 0.05)
    monkeypatch.setattr("echodive.core.diver.ANSWERS", {})
    monkeypatch.setattr("echodive.core.diver.STILL", 0.05)
    monkeypatch.setattr("echodive.core.diver.APPEARS", 0.2)
    monkeypatch.setattr("echodive.core.diver.READING", 0)
    monkeypatch.setattr("echodive.core.diver.READS", 1e9)
    monkeypatch.setattr("echodive.core.diver.TALKS", 1e9)
    monkeypatch.setattr("echodive.core.diver.RESTS", 0)
    monkeypatch.setattr("echodive.core.diver.LOOKS_AGAIN", 0)


@pytest.fixture(autouse=True)
def no_name_is_looked_up(monkeypatch):
    """A server of Python first asks the network for its own name, and on some computers that takes a minute."""
    monkeypatch.setattr("socket.getfqdn", lambda name="": name)


@pytest.fixture(autouse=True)
def silent(monkeypatch):
    """No test makes a sound."""
    try:
        from echodive.mac import speech
    except ImportError:  # only a Mac has such a voice
        monkeypatch.setattr(PretendDesk, "language", staticmethod(fake_voice.language_name))
    else:
        monkeypatch.setattr(speech, "_classes", fake_voice.classes)


@pytest.fixture
def diver(tmp_path):
    def make(brain, mac=None, deep=None, **settings):
        if isinstance(brain, list):
            brain = ScriptedBrain(brain)
        # codex: a brain that may answer with several moves. Tests of local models say driver="local".
        cfg = defaults() | {"mode": "act", "brain": settings.pop("driver", "codex")} | settings
        d = Diver(cfg, mac or PretendMac(), Logbook(tmp_path), lambda c, n: deep if n == "claude" else brain)
        d.switch(True)
        d.brain = brain
        return d

    return make
