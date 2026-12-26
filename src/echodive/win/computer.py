"""What only Windows itself can tell or keep: its memory, whether a program still runs, and your keys."""

import ctypes
from ctypes import wintypes

MAY_WAIT, MAY_ASK, WAITING, NOT_YOURS = 0x100000, 0x1000, 0x102, 5
GENERIC, ON_THIS_PC = 1, 2  # an entry of the Credential Manager that stays on this PC


class _Memory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
        (name, ctypes.c_uint64) for name in ("all", "free", "page", "page_free", "virtual", "virtual_free", "more")
    ]


class _Entry(ctypes.Structure):
    _fields_ = [
        ("flags", wintypes.DWORD), ("kind", wintypes.DWORD), ("target", wintypes.LPWSTR), ("comment", wintypes.LPWSTR),
        ("written", wintypes.FILETIME), ("size", wintypes.DWORD), ("secret", ctypes.POINTER(ctypes.c_char)),
        ("stays", wintypes.DWORD), ("extra", wintypes.DWORD), ("extras", ctypes.c_void_p),
        ("alias", wintypes.LPWSTR), ("user", wintypes.LPWSTR),
    ]  # fmt: skip


def _dll(name):
    return ctypes.WinDLL(name, use_last_error=True)


def memory():
    """(all of it, what is free now), in bytes."""
    there = _Memory(length=ctypes.sizeof(_Memory))
    _dll("kernel32").GlobalMemoryStatusEx(ctypes.byref(there))
    return there.all, there.free


def alive(pid):
    """Does this program still run?"""
    kernel = _dll("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    program = kernel.OpenProcess(MAY_WAIT | MAY_ASK, False, pid)
    if not program:
        return ctypes.get_last_error() == NOT_YOURS  # it is there, and belongs to somebody else
    try:
        return kernel.WaitForSingleObject(wintypes.HANDLE(program), 0) == WAITING
    finally:
        kernel.CloseHandle(wintypes.HANDLE(program))


def read_key(name):
    """A key that write_key() saved, or an empty string."""
    keeper, found = _dll("advapi32"), ctypes.POINTER(_Entry)()
    if not keeper.CredReadW(name, GENERIC, 0, ctypes.byref(found)):
        return ""
    try:
        return ctypes.string_at(found.contents.secret, found.contents.size).decode("utf-8", "replace")
    finally:
        keeper.CredFree(found)


def write_key(name, key):
    """Into the Credential Manager, where Windows locks it with your own sign-in. True when that worked."""
    secret = key.encode()
    entry = _Entry(kind=GENERIC, target=name, size=len(secret), stays=ON_THIS_PC, user=name)
    entry.secret = ctypes.cast(ctypes.create_string_buffer(secret), ctypes.POINTER(ctypes.c_char))
    return bool(_dll("advapi32").CredWriteW(ctypes.byref(entry), 0))
