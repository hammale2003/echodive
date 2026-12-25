"""The microphone program, played by other small programs. No sound is recorded here."""

import sys
import time

import pytest

from echodive.ui.microphone import Microphone

FROZEN = """
import os, signal, time
for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, signal.SIG_IGN)
os.write(1, b"abcdefghij")
time.sleep(60)
"""


def play(code):
    mic = Microphone((sys.executable, "-c", code))
    end = time.monotonic() + 10
    while not mic.parts and mic.program.poll() is None and time.monotonic() < end:
        time.sleep(0.01)
    return mic


def test_a_frozen_microphone_never_freezes_echodive():
    """What happened on a real Mac: the recording could not be stopped, and the words were lost."""
    mic = play(FROZEN)
    start = time.monotonic()
    assert mic.stop() == b"abcdefgh"  # whole samples of 4 bytes only
    assert time.monotonic() - start < 2 and mic.program.poll() is not None


def test_a_microphone_that_does_not_start_says_why():
    mic = play("import sys; sys.exit('Error opening the device')")
    with pytest.raises(RuntimeError, match="did not start: Error opening the device"):
        mic.stop()


def test_the_microphone_goes_off_when_echodive_is_gone():
    mic = play("import os, sys; os.write(1, b'1234'); sys.stdin.read()")
    mic.program.stdin.close()
    assert mic.program.wait(5) == 0


def test_a_silent_program_is_not_taken_for_a_quiet_room():
    mic = Microphone((sys.executable, "-c", "import time; time.sleep(60)"))
    mic.began -= 5  # as if you had talked for five seconds
    with pytest.raises(RuntimeError, match="did not answer"):
        mic.stop()
