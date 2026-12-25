"""The microphone, in a small program of its own.

On macOS, PortAudio can wait for itself forever while it stops a recording, above all when Python is
busy with Whisper. Ending a whole program always works, and macOS then switches the microphone off.
"""

import collections
import os
import subprocess
import sys
import threading
import time

RATE = 16000
TAIL = 0.2  # seconds. Your last word is still on its way when you let go


class Microphone:
    """Records from the moment it is made."""

    def __init__(self, command=(sys.executable, "-P", "-m", "echodive.ui.microphone")):
        self.parts, self.left, self.began = collections.deque(), b"", time.monotonic()
        pipe = subprocess.PIPE
        self.program = subprocess.Popen(command, stdin=pipe, stdout=pipe, stderr=pipe)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        while part := os.read(self.program.stdout.fileno(), 65536):
            self.parts.append(part)

    def sound(self):
        """Everything so far, as 32-bit floats."""
        data = b"".join(list(self.parts))
        return data[: len(data) // 4 * 4]

    def take(self):
        """The sound since the last call, for a microphone that stays on."""
        if self.program.poll() is not None:
            raise RuntimeError(self._why())
        data = self.left + b"".join(self.parts.popleft() for _ in range(len(self.parts)))
        whole = len(data) // 4 * 4
        self.left = data[whole:]
        return data[:whole]

    def close(self):
        """Switch the microphone off at once."""
        self.program.kill()
        self.program.wait()

    def _why(self):
        why = self.program.stderr.read().decode(errors="replace").strip().splitlines() or ["no reason given"]
        return f"The microphone did not start: {why[-1]}"

    def stop(self):
        """Switch the microphone off, and give everything that was said."""
        time.sleep(TAIL)
        stopped_alone = self.program.poll() is not None
        self.program.kill()
        self.reader.join(1)
        if stopped_alone:
            raise RuntimeError(self._why())
        self.program.wait()
        if not self.parts and time.monotonic() - self.began > 2:
            raise RuntimeError("The microphone did not answer. Try again, or choose another one in Sound settings.")
        return self.sound()


def main():
    """The small program: sound goes to stdout until stdin closes, so it never outlives Echodive."""
    try:
        import sounddevice as sd  # here, so a headset that you connected a minute ago is found

        device = sys.argv[1] if len(sys.argv) > 1 else None
        stream = sd.RawInputStream(
            samplerate=RATE, channels=1, dtype="float32", device=device, callback=lambda data, *_: send(data)
        )
        stream.start()
        sys.stdin.read()
    except Exception as e:
        print(e, file=sys.stderr, flush=True)
        os._exit(1)
    os._exit(0)  # a normal exit would stop the recording first, which is what can hang


def send(data):
    try:
        os.write(1, data)
    except OSError:
        os._exit(0)


if __name__ == "__main__":
    main()
