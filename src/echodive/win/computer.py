"""What only Windows itself can tell or keep: its memory, whether a program still runs, your keys, and which language a
text is in."""

import ctypes
import functools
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


class _Id(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


class _Wanted(ctypes.Structure):
    """Which of its services Windows should find for us."""

    _fields_ = [
        ("size", ctypes.c_size_t),
        *((name, wintypes.LPWSTR) for name in ("category", "input", "output", "from_", "to", "script", "into")),
        ("id", ctypes.POINTER(_Id)), ("bits", ctypes.c_uint),
    ]  # fmt: skip


class _Part(ctypes.Structure):
    _fields_ = [
        ("start", wintypes.DWORD), ("end", wintypes.DWORD), ("about", wintypes.LPWSTR), ("length", wintypes.DWORD),
        ("data", ctypes.c_void_p), ("size", wintypes.DWORD), ("kind", wintypes.LPWSTR), ("ids", ctypes.c_void_p),
        ("actions", wintypes.DWORD), ("names", ctypes.c_void_p),
    ]  # fmt: skip


class _Answer(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_size_t), ("parts", ctypes.POINTER(_Part)), ("count", wintypes.DWORD),
        ("service", ctypes.c_void_p), ("caller_size", wintypes.DWORD), ("caller", ctypes.c_void_p),
        ("own_size", wintypes.DWORD), ("own", ctypes.c_void_p),
    ]  # fmt: skip


class _Limits(ctypes.Structure):
    """What may be asked of a group of programs. Only `flags` is used."""

    _fields_ = [
        ("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("sizes", ctypes.c_size_t * 2),
        ("most", wintypes.DWORD), ("place", ctypes.c_size_t), ("rank", wintypes.DWORD * 2),
        ("traffic", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4),
    ]  # fmt: skip


THE_LANGUAGE = _Id(0xCF7E00B1, 0x909B, 0x4D95, (ctypes.c_ubyte * 8)(0xA8, 0xF4, 0x61, 0x1F, 0x7C, 0x37, 0x77, 0x02))
IN_ENGLISH = 0x1001  # the name of a language: "French", and not "français"
ALL_LIMITS, END_TOGETHER = 9, 0x2000  # of a group of programs: they end when the last one that holds it does


def _dll(name):
    return ctypes.WinDLL(name, use_last_error=True)


@functools.lru_cache(maxsize=1)
def _reader():
    """The part of Windows that knows languages. It works without the internet."""
    reader, service, many = _dll("elscore"), ctypes.c_void_p(), wintypes.DWORD()
    wanted = _Wanted(size=ctypes.sizeof(_Wanted), id=ctypes.pointer(THE_LANGUAGE))
    reader.MappingGetServices(ctypes.byref(wanted), ctypes.byref(service), ctypes.byref(many))
    return reader, service if many.value else None


def language_name(text):
    """ "French" for a French sentence, or an empty string when it is too short to tell."""
    reader, service = _reader()
    answer, code, name = _Answer(size=ctypes.sizeof(_Answer)), "", ctypes.create_unicode_buffer(100)
    if service is None or reader.MappingRecognizeText(service, text, len(text), 0, None, ctypes.byref(answer)):
        return ""
    if answer.count and answer.parts[0].size:
        code = ctypes.wstring_at(answer.parts[0].data, answer.parts[0].size // 2).partition("\0")[0]
    reader.MappingFreePropertyBag(ctypes.byref(answer))
    _dll("kernel32").GetLocaleInfoEx(code, IN_ENGLISH, name, 100) if code else None
    return name.value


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


@functools.lru_cache(maxsize=1)
def _group():
    kernel = _dll("kernel32")
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    group, limits = wintypes.HANDLE(kernel.CreateJobObjectW(None, None)), _Limits(flags=END_TOGETHER)
    kernel.SetInformationJobObject(group, ALL_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
    return group


def end_with_us(process):
    """When you close the black window of Echodive, it ends at once and cannot clean up. Windows does it then, or a
    model would stay in your memory. True when Windows agreed."""
    return bool(_dll("kernel32").AssignProcessToJobObject(_group(), wintypes.HANDLE(int(process._handle))))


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
