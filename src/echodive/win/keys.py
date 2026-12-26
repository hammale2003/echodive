"""Which key of Windows is which. A code stands for a letter and not for a place, so ctrl+a is the same on every
keyboard. Only signs such as [ are somewhere else on each of them."""

import ctypes
import functools
import re

from ..core.language import shortcut
from . import api

NAMED = {
    "enter": 0x0D, "tab": 0x09, "escape": 0x1B, "space": 0x20, "delete": 0x2E, "backspace": 0x08, "insert": 0x2D,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "pageup": 0x21, "pagedown": 0x22, "end": 0x23,
    "home": 0x24, "plus": 0x6B, "minus": 0x6D, "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
}  # fmt: skip
HELD = ("ctrl", "shift", "alt", "win")
# These stand twice on a keyboard: with the arrows, and with the numbers, where shift makes numbers of them.
WITH_THE_ARROWS = {"delete", "insert", "left", "up", "right", "down", "pageup", "pagedown", "end", "home", "win"}


def find(combo):
    """The keys for something like ctrl+shift+t, in the order they go down: (code, with the arrows)."""
    *held, key = shortcut(combo).split("+")
    if any(name not in HELD for name in held):
        raise ValueError(f"unknown key {combo}")
    code, more = _code_of(key)
    if code is None:
        raise ValueError(f"your keyboard has no key for {key!r}")
    held = [name for name in HELD if name in held or name in more]
    return [(NAMED[name], name in WITH_THE_ARROWS) for name in held] + [(code, key in WITH_THE_ARROWS)]


def _code_of(key):
    """The code of one key, and what has to be held for it on this keyboard."""
    if key in NAMED:
        return NAMED[key], ()
    if m := re.fullmatch(r"f([1-9]|1\d|2[0-4])", key):
        return 0x6F + int(m[1]), ()
    if re.fullmatch("[a-z0-9]", key):
        return ord(key.upper()), ()
    found = api.user32.VkKeyScanW(key) if len(key) == 1 else -1
    if found & 0xFF == 0xFF:
        return None, ()
    return found & 0xFF, [name for bit, name in ((1, "shift"), (2, "ctrl"), (4, "alt")) if found >> 8 & bit]


@functools.lru_cache(maxsize=1)
def _here():
    """What your Windows writes on these keys: "Strg" and "Umschalt" on a German one."""
    names = {}
    for name, code in NAMED.items():
        place = api.user32.MapVirtualKeyW(code, 0) << 16 | (1 << 24 if name in WITH_THE_ARROWS else 0)
        letters = ctypes.create_unicode_buffer(60)
        if name not in ("plus", "minus") and api.user32.GetKeyNameTextW(place, letters, 60):
            names[letters.value.lower()] = name
    return names


def told(keys, names=None):
    """A shortcut as a button says it, in our words: "Strg+Umschalt+N" is "ctrl+shift+n". Empty when it is none."""
    if not keys.strip():
        return ""
    names = _here() if names is None else names
    *held, key = (names.get(part.strip().lower(), part.strip().lower()) for part in keys.split("+"))
    known = key in NAMED or len(key) == 1 or re.fullmatch(r"f\d+", key)
    return shortcut("+".join([*held, key])) if known and all(part in HELD for part in held) else ""
