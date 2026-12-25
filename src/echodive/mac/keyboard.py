"""Which key types which letter on your keyboard.

macOS key codes are positions, not letters. Key 0 is "a" on QWERTY and "q" on AZERTY,
so sending a fixed code for cmd+a would quit the app on a French keyboard. The table
is read from the active layout. refresh() must run on the main thread.
"""

import ctypes
import ctypes.util

NAMED = {
    "enter": 36, "return": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51,
    "escape": 53, "esc": 53, "left": 123, "right": 124, "down": 125, "up": 126,
    "pageup": 116, "pagedown": 121, "home": 115, "end": 119,
}  # fmt: skip
MODS = {"cmd": 1 << 20, "command": 1 << 20, "shift": 1 << 17, "ctrl": 1 << 18,
        "control": 1 << 18, "alt": 1 << 19, "option": 1 << 19}  # fmt: skip
# Carbon modifier states to try, with the flags each one adds
STATES = ((1, 0), (0, 0), (2, MODS["shift"]), (8, MODS["alt"]))


class Keyboard:
    def __init__(self, translate=None):
        self.translate = translate or _carbon()
        self.table = {}

    def refresh(self):
        table = {}
        for state, flags in STATES:
            for code in range(51):
                if code in (36, 48, 49):
                    continue
                char = self.translate(code, state)
                if char and char.isprintable():
                    table.setdefault(char.lower(), (code, flags))
        if table:
            self.table = table

    def find(self, combo):
        """(key code, modifier flags) for something like cmd+shift+t."""
        *mods, key = combo.split("+")
        if any(m not in MODS for m in mods):
            raise ValueError(f"unknown key {combo}")
        code, flags = (NAMED[key], 0) if key in NAMED else self.table.get(key, (None, 0))
        if code is None:
            raise ValueError(f"your keyboard has no key for {key!r}")
        for m in mods:
            flags |= MODS[m]
        return code, flags

    def name(self, code, flags):
        """The other way round: cmd+shift+t for a key code and its flags."""
        key = next((n for n, c in NAMED.items() if c == code), None)
        key = key or next((k for k, (c, _) in self.table.items() if c == code), None)
        mods = [m for m in ("ctrl", "alt", "shift", "cmd") if flags & MODS[m]]
        return "+".join([*mods, key]) if key else ""


def _carbon():
    lib = ctypes.cdll.LoadLibrary(ctypes.util.find_library("Carbon"))
    ptr = ctypes.c_void_p
    lib.TISCopyCurrentKeyboardLayoutInputSource.restype = ptr
    lib.TISGetInputSourceProperty.argtypes, lib.TISGetInputSourceProperty.restype = [ptr, ptr], ptr
    lib.CFDataGetBytePtr.argtypes, lib.CFDataGetBytePtr.restype = [ptr], ptr
    lib.CFRelease.argtypes, lib.CFRelease.restype = [ptr], None
    lib.LMGetKbdType.restype = ctypes.c_uint8
    lib.UCKeyTranslate.argtypes = [
        ptr, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32), ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_uint16),
    ]  # fmt: skip
    layout_key = ptr.in_dll(lib, "kTISPropertyUnicodeKeyLayoutData")

    def translate(code, state):
        source = lib.TISCopyCurrentKeyboardLayoutInputSource()
        if not source:
            return ""
        try:
            data = lib.TISGetInputSourceProperty(source, layout_key)
            if not data:
                return ""
            dead, length, chars = ctypes.c_uint32(), ctypes.c_ulong(), (ctypes.c_uint16 * 4)()
            err = lib.UCKeyTranslate(
                lib.CFDataGetBytePtr(data), code, 3, state, lib.LMGetKbdType(), 1,
                ctypes.byref(dead), 4, ctypes.byref(length), chars,
            )  # fmt: skip
            return "" if err else "".join(chr(c) for c in chars[: length.value])
        finally:
            lib.CFRelease(source)

    return translate
