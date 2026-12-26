"""A question for the owner. It can be shown in several places; the first answer wins."""

import secrets
import threading


class Question:
    def __init__(self, kind, text, details=None):
        self.kind, self.text = kind, text  # kind is "confirm" or "text"
        self.details = details or {}  # the same question in parts, for a screen that can lay it out
        self.id = secrets.token_hex(8)
        self.answer = None  # True or False for confirm, a string for text, None for silence
        self._done, self._lock = threading.Event(), threading.Lock()

    @property
    def short(self):
        """In one line, for the model that listens to your answer."""
        parts = self.details
        return f"{parts['what']}, in {parts['app']}" if parts else " ".join(self.text.split())

    @property
    def parts(self):
        """What it wants to do, where and why, and the words that go out."""
        d = self.details
        if not d:
            first, _, rest = self.text.partition("\n\n")
            return first, rest, ""
        why = "" if d["why"].startswith("the button says") else f". {d['why'][:1].upper()}{d['why'][1:]}"
        return f"{d['what']}?", f"In {d['app']}{why}", "\n".join(f"“{text}”" for text in d["written"])

    @property
    def done(self):
        return self._done.is_set()

    def put(self, answer):
        """Returns True when this was the first answer."""
        with self._lock:
            if self.done:
                return False
            self.answer = answer
            self._done.set()
            return True
